"""Nhóm lệnh `models` (đặc tả mục 21 nhóm 18; mục 11.9, 11.10).

`models list | check | test | benchmark | qualify | approve`.
Không có `--live`: tác vụ chạy bằng provider `fake` (không gọi model, không mạng).
`--live`: gọi model thật; tác vụ `trial` cần `--allow-trial` (riêng `qualify`, `benchmark` luôn cho phép trial).
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import statistics
import time
from pathlib import Path
from typing import Any

from src.core.db import DEFAULT_DB_PATH, open_db
from src.models.config import REPO_ROOT, ModelsConfig, load_models_config, resolve_models_yaml
from src.models.gateway import ModelGateway
from src.models.providers.ollama import OllamaProvider
from src.models.qualify import QualifyError, approve, run_qualification
from src.models.secrets import get_api_key
from src.models.task_registry import TASK_SCHEMAS

CACHE_DIR = REPO_ROOT / "data" / "model_cache"


class PaidCallBlocked(RuntimeError):
    pass


def block_paid_calls(task_id: str, model_ref: str, est_usd: float) -> None:
    """Cost guard tạm cho lệnh models: chặn mọi lệnh gọi API trả phí cho tới khi cost guard (T2, mục 22.12) có."""
    raise PaidCallBlocked(
        f"{task_id}: {model_ref} là model trả phí (ước tính {est_usd:.6f} USD/lần); "
        "lệnh models chưa nối cost guard (mục 22.12) nên không gọi"
    )


FAKE_MODEL_KEY = "fake_text"


def add_parser(sub: Any) -> None:
    p = sub.add_parser("models", help="Model Gateway: liệt kê, kiểm, thử, đo, kiểm định, duyệt (mục 11.9, 11.10)")
    p.add_argument("--config", default=None, help="đường dẫn models.yaml (mặc định SVF_MODELS_CONFIG hoặc configs/models.yaml)")
    p.add_argument("--db", default=str(DEFAULT_DB_PATH), help="đường dẫn factory.db")
    ms = p.add_subparsers(dest="models_cmd", required=True)

    ms.add_parser("list", help="liệt kê tác vụ, model, trạng thái kiểm định")
    ms.add_parser("check", help="kiểm Ollama, model đã kéo, digest, thư mục model local, khóa SVF_*")

    t = ms.add_parser("test", help="chạy thử một tác vụ với một input")
    t.add_argument("--task", required=True)
    t.add_argument("--input", required=True, help="file JSON làm biến của prompt")
    _live_flags(t)

    b = ms.add_parser("benchmark", help="đo thời gian, token, số lần sửa")
    b.add_argument("--task", required=True)
    b.add_argument("--n", type=int, default=10)
    b.add_argument("--input", help="file JSON; mặc định mẫu đầu tiên trong tests/golden/<task>/")
    _live_flags(b)

    q = ms.add_parser("qualify", help="chạy bộ dữ liệu chuẩn tests/golden/<task>/")
    q.add_argument("--task", required=True)
    q.add_argument("--model", required=True, help="khóa model trong models.yaml")
    q.add_argument("--live", action="store_true")

    a = ms.add_parser("approve", help="người duyệt xác nhận kết quả kiểm định; tác vụ chuyển qualified")
    a.add_argument("--task", required=True)
    a.add_argument("--model", required=True)
    a.add_argument("--by", required=True)


def _live_flags(p: argparse.ArgumentParser) -> None:
    p.add_argument("--live", action="store_true", help="gọi model thật (mặc định: provider fake)")
    p.add_argument("--allow-trial", action="store_true", help="cho phép tác vụ chưa qualified khi --live")


def dry_run_config(config: ModelsConfig, task_id: str) -> ModelsConfig:
    """Không --live: tác vụ trỏ sang provider fake, không fallback."""
    data = config.model_dump()
    data["tasks"][task_id]["model"] = FAKE_MODEL_KEY
    data["tasks"][task_id]["fallback"] = []
    return ModelsConfig.model_validate(data)


def _read_input(path: str) -> dict[str, Any]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {"input": data}


def _call(gw: ModelGateway, task_id: str, variables: dict[str, Any]) -> Any:
    schema = TASK_SCHEMAS.get(task_id)
    if schema is not None:
        return gw.json(task_id, schema, variables)
    return gw.text(task_id, variables)


def run(args: argparse.Namespace) -> int:
    config = load_models_config(args.config)
    conn = open_db(args.db)
    try:
        handler = {
            "list": cmd_list,
            "check": cmd_check,
            "test": cmd_test,
            "benchmark": cmd_benchmark,
            "qualify": cmd_qualify,
            "approve": cmd_approve,
        }[args.models_cmd]
        return handler(args, config, conn)
    except (QualifyError, PaidCallBlocked) as e:
        print(f"LỖI: {e}")
        return 2
    finally:
        conn.close()


def cmd_list(args: argparse.Namespace, config: ModelsConfig, conn: sqlite3.Connection) -> int:
    gw = ModelGateway(config, conn)
    print(f"{'Tác vụ':<6} {'Khóa model':<22} {'Model':<40} {'Fallback':<20} {'Trạng thái':<10}")
    for task_id, task in config.tasks.items():
        print(
            f"{task_id:<6} {task.model:<22} {gw.model_ref(task.model):<40} "
            f"{','.join(task.fallback) or '-':<20} {gw.effective_status(task_id):<10}"
        )
    return 0


def cmd_check(args: argparse.Namespace, config: ModelsConfig, conn: sqlite3.Connection) -> int:
    rows: list[tuple[str, str, str]] = []
    used_keys = {k for t in config.tasks.values() for k in [t.model, *t.fallback]}
    used_providers = {config.models[k].provider for k in used_keys}
    for pname in sorted(used_providers):
        pcfg = config.providers[pname]
        kind = pcfg.get("kind")
        if kind == "ollama":
            base = pcfg.get("base_url") or "http://localhost:11434"
            try:
                tags = OllamaProvider(base).tags()
            except Exception as e:
                rows.append((f"Ollama {base}", "THIẾU", f"không trả lời: {e}. Mở Ollama trên Windows"))
                continue
            rows.append((f"Ollama {base}", "ĐẠT", f"{len(tags)} model đã kéo"))
            by_name = {m.get("name") or m.get("model"): m for m in tags}
            for key in sorted(used_keys):
                spec = config.models[key]
                if spec.provider != pname:
                    continue
                tag = by_name.get(spec.model) or by_name.get(f"{spec.model}:latest")
                if tag is None:
                    rows.append((f"Model {spec.model}", "THIẾU", f"chạy: ollama pull {spec.model}"))
                elif spec.digest and not str(tag.get("digest", "")).startswith(spec.digest):
                    rows.append(
                        (f"Model {spec.model}", "CHÚ Ý", f"digest {tag.get('digest')} khác models.yaml; kiểm định lại")
                    )
                else:
                    note = "đã kéo" if spec.digest else f"đã kéo; ghi digest {tag.get('digest')} vào models.yaml"
                    rows.append((f"Model {spec.model}", "ĐẠT", note))
        elif kind in ("local_embedding", "local_asr"):
            d = pcfg.get("models_dir")
            path = REPO_ROOT / d if d else None
            ok = bool(path and path.is_dir() and any(path.iterdir()))
            rows.append((f"{kind} {d}", "ĐẠT" if ok else "THIẾU", "" if ok else "chạy scripts/download_models.py"))
        env = pcfg.get("api_key_env")
        if env:
            has = get_api_key(env) is not None
            rows.append((f"Khóa {env}", "ĐẠT" if has else "THIẾU", "có giá trị" if has else "điền vào .env"))
    width = max((len(r[0]) for r in rows), default=10)
    for item, status, note in rows:
        print(f"{item:<{width}}  {status:<6}  {note}")
    return 1 if any(r[1] == "THIẾU" for r in rows) else 0


def _gateway(config: ModelsConfig, conn: sqlite3.Connection, task_id: str, live: bool, allow_trial: bool) -> Any:
    if not live:
        return ModelGateway(dry_run_config(config, task_id), conn, cache_dir=None)
    return ModelGateway(
        config, conn, live=True, allow_trial=allow_trial, cache_dir=CACHE_DIR, cost_guard=block_paid_calls
    )


def cmd_test(args: argparse.Namespace, config: ModelsConfig, conn: sqlite3.Connection) -> int:
    gw = _gateway(config, conn, args.task, args.live, args.allow_trial)
    res = _call(gw, args.task, _read_input(args.input))
    print(json.dumps(res.model_dump(), ensure_ascii=False, indent=2, default=str))
    return 0 if res.status in ("ok", "repaired") else 1


def cmd_benchmark(args: argparse.Namespace, config: ModelsConfig, conn: sqlite3.Connection) -> int:
    if args.input:
        variables = _read_input(args.input)
    else:
        from src.models.qualify import load_cases

        variables = load_cases(args.task)[0]["input"]
    gw = _gateway(config, conn, args.task, args.live, args.allow_trial)
    gw.cache.cache_dir = None  # đo thật, không dùng cache
    lat: list[float] = []
    tin: list[int] = []
    tout: list[int] = []
    attempts: list[int] = []
    statuses: list[str] = []
    for _ in range(args.n):
        t0 = time.monotonic()
        res = _call(gw, args.task, variables)
        lat.append(time.monotonic() - t0)
        tin.append(res.tokens_in or 0)
        tout.append(res.tokens_out or 0)
        attempts.append(res.attempts)
        statuses.append(res.status)
    summary = {
        "task": args.task,
        "model_ref": gw.model_ref(gw.task(args.task).model),
        "n": args.n,
        "seconds_avg": round(statistics.mean(lat), 3),
        "seconds_max": round(max(lat), 3),
        "tokens_in_avg": statistics.mean(tin),
        "tokens_out_avg": statistics.mean(tout),
        "attempts_avg": statistics.mean(attempts),
        "ok_rate": sum(s in ("ok", "repaired") for s in statuses) / args.n,
        "live": args.live,
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


def cmd_qualify(args: argparse.Namespace, config: ModelsConfig, conn: sqlite3.Connection) -> int:
    def make(cfg: ModelsConfig) -> ModelGateway:
        if not args.live:
            return ModelGateway(dry_run_config(cfg, args.task), conn)
        return ModelGateway(cfg, conn, live=True, allow_trial=True, cost_guard=block_paid_calls)

    if args.live:
        report = run_qualification(config, args.task, args.model, conn, make)
    else:  # chạy thử quy trình: không ghi model_qualifications, báo cáo để riêng
        dry_out = REPO_ROOT / "data" / "model_qualification" / "_dry_run"
        report = run_qualification(config, args.task, args.model, None, make, out_root=dry_out)
    if not args.live:
        report["note_dry_run"] = "chạy bằng provider fake, chỉ để thử quy trình; kiểm định thật cần --live"
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["passed"] else 1


def cmd_approve(args: argparse.Namespace, config: ModelsConfig, conn: sqlite3.Connection) -> int:
    approve(conn, config, resolve_models_yaml(args.config), args.task, args.model, args.by)
    print(f"Đã duyệt {args.task}/{args.model} bởi {args.by}; tác vụ chuyển qualified.")
    return 0
