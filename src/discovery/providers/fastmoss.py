"""Adapter nguồn D1: FastMoss qua CLI `fastmoss call --tool <tên> --args-file <json> --output data` (mục 5.1, 5.2).

Mỗi lệnh: kiểm cache phản hồi thô (cùng tool + tham số, trong `update_interval_hours`) → kiểm credit
(cost guard) → gọi runner → lưu phản hồi thô kèm meta → ghi credit (lệnh rỗng 0 khi `zero_result_free`).

Provider truyền cho runner tham số phẳng theo tên của nguồn (vd `time_range_days`); `cli_runner` dựng
payload lồng (`filter.*`, `orderby`) theo bảng `args` trong configs/discovery_sources.yaml.
Test thay runner bằng hàm đọc fixture; lệnh thật chỉ chạy khi người dùng cho phép (`--live`).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from src.discovery.credits import CreditLedger
from src.discovery.normalizer import is_empty_response
from src.discovery.sources import fastmoss_cfg

Runner = Callable[[str, dict[str, Any]], Any]


class FastMossError(RuntimeError):
    """Lệnh FastMoss lỗi (mã thoát khác 0, phản hồi không phải JSON)."""


class FastMossBlocked(FastMossError):
    """Rate limit hoặc chặn truy cập: dừng, không tăng request để vượt (mục 5.9)."""


# ---------------------------------------------------------------- CLI thật


def build_payload(cfg: dict[str, Any], tool_key: str, args: dict[str, Any]) -> dict[str, Any]:
    """Tham số phẳng → payload lồng theo `cfg["args"][tool_key]` (đường dẫn có dấu chấm)."""
    mapping: dict[str, str] = (cfg.get("args") or {}).get(tool_key) or {}
    payload: dict[str, Any] = {}
    for name, value in args.items():
        if value is None:
            continue
        path = mapping.get(name, name).split(".")
        cur = payload
        for part in path[:-1]:
            cur = cur.setdefault(part, {})
        cur[path[-1]] = value
    return payload


def _tool_key(cfg: dict[str, Any], tool: str) -> str:
    for key, spec in (cfg.get("tools") or {}).items():
        if spec.get("tool") == tool:
            return str(key)
    raise KeyError(f"tool {tool!r} không có trong fastmoss_mcp.tools")


def cli_runner(tool: str, args: dict[str, Any]) -> Any:
    """Gọi FastMoss CLI thật (tốn credit). Chỉ dùng khi người dùng chạy `--live`."""
    exe = shutil.which("fastmoss")
    if not exe:
        raise FastMossError("không thấy lệnh `fastmoss`; cài @fastmoss/cli và chạy `fastmoss login`")
    cfg = fastmoss_cfg()
    payload = build_payload(cfg, _tool_key(cfg, tool), args)
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False)
        args_file = f.name
    try:
        proc = subprocess.run(
            [exe, "call", "--tool", tool, "--args-file", args_file, "--output", "data"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=180,
            check=False,
        )
    finally:
        os.unlink(args_file)
    text = (proc.stdout or "").strip()
    err = (proc.stderr or "") + text[:500]
    if re.search(r"\b(429|403)\b|rate.?limit|captcha", err, re.IGNORECASE) and proc.returncode != 0:
        raise FastMossBlocked(err[-500:])
    if proc.returncode != 0:
        raise FastMossError(f"`fastmoss call --tool {tool}` mã {proc.returncode}: {err[-500:]}")
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise FastMossError(f"phản hồi của {tool} không phải JSON") from exc


def whoami_balance() -> int | None:
    """Số dư credit qua `fastmoss whoami` (0 credit). Không đọc được → None.

    Có `balance_path` trong config (vd "data.credits.remaining") thì đọc đúng khóa đó; chưa có thì lấy
    trường đầu tiên có tên chứa credit/balance/remain và in cảnh báo [GĐ] G27.
    """
    exe = shutil.which("fastmoss")
    if not exe:
        return None
    proc = subprocess.run([exe, "whoami"], capture_output=True, text=True, timeout=60, check=False)
    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return None
    path = fastmoss_cfg().get("balance_path")
    if path:
        cur: Any = data
        for part in str(path).split("."):
            cur = cur.get(part) if isinstance(cur, dict) else None
        return int(cur) if isinstance(cur, int | float) else None
    print("Cảnh báo: fastmoss_mcp.balance_path chưa điền; đoán trường số dư từ whoami [GĐ] G27.")
    found: list[float] = []

    def walk(o: Any) -> None:
        if isinstance(o, dict):
            for k, v in o.items():
                if re.search(r"credit|balance|remain", str(k), re.IGNORECASE) and isinstance(v, int | float):
                    found.append(float(v))
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(data)
    return int(found[0]) if found else None


# ---------------------------------------------------------------- provider


class FastMossProvider:
    provider_name = "fastmoss_mcp"

    def __init__(
        self,
        cfg: dict[str, Any],
        runner: Runner,
        raw_dir: Path,
        ledger: CreditLedger,
        balance_reader: Callable[[], int | None] | None = None,
        now: Callable[[], datetime] | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.cfg = cfg
        self.runner = runner
        self.raw_dir = Path(raw_dir)
        self.ledger = ledger
        self.balance_reader = balance_reader
        self.now = now or (lambda: datetime.now(UTC))
        self.sleep = sleep
        self._last_call_at: float | None = None
        self.calls: list[dict[str, Any]] = []  # nhật ký lệnh của provider (kể cả lần đọc cache)

    # ------------------------------------------------------------ tiện ích

    def tool(self, tool_key: str) -> str:
        return str(self.cfg["tools"][tool_key]["tool"])

    def round_period(self, days: int) -> int:
        """Kỳ làm tròn lên mức gần nhất trong `period_days_allowed`; quá mức cao nhất → mức cao nhất."""
        if days <= 0:
            raise ValueError(f"kỳ {days} ngày không hợp lệ; nguồn chỉ nhận {self.cfg['period_days_allowed']}")
        allowed = sorted(int(d) for d in self.cfg["period_days_allowed"])
        for d in allowed:
            if d >= days:
                return d
        return allowed[-1]

    def _page_size(self) -> int:
        return int(self.cfg["page_size_max"])

    @staticmethod
    def _cache_key(tool: str, args: dict[str, Any]) -> str:
        blob = json.dumps({"tool": tool, "args": args}, sort_keys=True, ensure_ascii=False, default=str)
        return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]

    def _find_cached(self, tool: str, key: str) -> tuple[Any, Path] | None:
        folder = self.raw_dir / tool
        if not folder.is_dir():
            return None
        ttl = timedelta(hours=float(self.cfg["update_interval_hours"]))
        now = self.now()
        for path in sorted(folder.glob(f"*_{key}.json"), reverse=True):
            try:
                saved = json.loads(path.read_text(encoding="utf-8"))
                called = datetime.fromisoformat(saved["meta"]["called_at"])
            except (OSError, ValueError, KeyError, TypeError):
                continue
            if now - called < ttl:
                return saved["response"], path
        return None

    # ------------------------------------------------------------ gọi một lệnh

    def call(self, tool_key: str, args: dict[str, Any]) -> tuple[Any, str]:
        tool = self.tool(tool_key)
        key = self._cache_key(tool, args)
        cached = self._find_cached(tool, key)
        if cached is not None:
            resp, path = cached
            self.calls.append(
                {
                    "tool": tool,
                    "tool_key": tool_key,
                    "args": dict(args),
                    "empty": is_empty_response(resp),
                    "credit_recorded": 0,
                    "raw_path": str(path),
                    "cached": True,
                }
            )
            return resp, str(path)

        called_at = self.now()
        resp = self._run_with_retry(tool_key, tool, args)
        empty = is_empty_response(resp)
        credit = self.ledger.record(tool_key, args, empty)
        path = self.raw_dir / tool / f"{called_at.strftime('%Y%m%dT%H%M%S%f')}_{key}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        record = {
            "meta": {
                "tool": tool,
                "tool_key": tool_key,
                "args": args,
                "called_at": called_at.isoformat(),
                "credit": credit,
                "empty": empty,
            },
            "response": resp,
        }
        path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        self.calls.append(
            {
                "tool": tool,
                "tool_key": tool_key,
                "args": dict(args),
                "empty": empty,
                "credit_recorded": credit,
                "raw_path": str(path),
                "cached": False,
            }
        )
        return resp, str(path)

    def _run_with_retry(self, tool_key: str, tool: str, args: dict[str, Any]) -> Any:
        """Thử lại tối đa `retry_limit` lần với backoff; bị chặn thì dừng ngay (mục 5.9).

        Mỗi lần thử đều kiểm trần credit trước khi gọi; lần lỗi được ghi credit theo hướng thận trọng
        (CLI có thể đã trừ credit dù trả lỗi).
        """
        retries = int(self.cfg["retry_limit"])
        for attempt in range(retries + 1):
            self.ledger.check(self.ledger.total + self.ledger.credit_of(tool_key))
            self._throttle()
            try:
                return self.runner(tool, args)
            except FastMossBlocked:
                self.ledger.record(tool_key, args, empty=False, failed=True)
                raise
            except FastMossError:
                self.ledger.record(tool_key, args, empty=False, failed=True)
                if attempt >= retries:
                    raise
                self.sleep(2.0**attempt)
        raise AssertionError("không tới được")  # pragma: no cover

    def _throttle(self) -> None:
        """Giãn cách theo `rate_limit_per_min` (mục 5.2); không tăng request để vượt hạn mức."""
        per_min = self.cfg.get("rate_limit_per_min")
        if per_min and self._last_call_at is not None:
            wait = 60.0 / float(per_min) - (time.monotonic() - self._last_call_at)
            if wait > 0:
                self.sleep(wait)
        self._last_call_at = time.monotonic()

    # ------------------------------------------------------------ method của mục 5.2

    def product_detail(self, product_id: str) -> tuple[Any, str]:
        return self.call("product_detail", {"product_id": str(product_id)})

    def list_product_videos(
        self, product_id: str, period_days: int, sort_by: str = "gmv", page: int = 1
    ) -> tuple[Any, str]:
        period = self.round_period(period_days)
        return self.call(
            "product_video_list",
            {
                "product_id": str(product_id),
                "time_range_days": period,
                "orderby": [{"field": sort_by, "order": "desc"}],
                "page": page,
                "pagesize": self._page_size(),
            },
        )

    def rank_products_by_category(
        self, category_id: str | None, region: str, date: str, page: int = 1, date_type: str = "day"
    ) -> tuple[Any, str]:
        args: dict[str, Any] = {
            "region": region,
            "date_type": date_type,
            "date_value": date,
            "page": page,
            "pagesize": self._page_size(),
        }
        if category_id is not None:
            args["category_id"] = int(category_id)
        return self.call("product_rank", args)

    def rank_videos_by_category(
        self,
        category_id: str,
        region: str,
        period_days: int,
        sort_by: str = "units_sold",
        search_after: Any = None,
    ) -> tuple[Any, str]:
        """J2B bước 1 qua video_search (G28): lọc danh mục, vùng, ngày đăng trong kỳ; sắp units_sold."""
        end = self.now().replace(hour=0, minute=0, second=0, microsecond=0)
        start = end - timedelta(days=period_days)
        args: dict[str, Any] = {
            "product_category_id": int(category_id),
            "region": region,
            "create_time_range": {"min": int(start.timestamp()), "max": int(end.timestamp())},
            "is_ecommerce": True,
            "orderby": [{"field": sort_by, "order": "desc"}],
            "pagesize": self._page_size(),
        }
        if search_after is not None:
            args["search_after"] = search_after
        return self.call("video_search", args)

    def get_video_detail(self, video_id: str) -> tuple[Any, str]:
        return self.call("video_detail", {"video_id": str(video_id)})

    def credit_balance(self) -> int | None:
        """Số dư credit (0 credit); không có reader → None."""
        return self.balance_reader() if self.balance_reader else None
