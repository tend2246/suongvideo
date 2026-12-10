"""Thử FastMoss trong 3 ngày dùng thử: gọi tool qua FastMoss CLI, ghi credit trước/sau từng lệnh, lưu phản hồi thô,
và lập báo cáo xác minh giả định G1–G4, G9, G10, G18, G27, G28 (đặc tả v3.6 mục 27).

Chỉ dùng thư viện chuẩn Python 3.10+. Chạy được trên Windows (PowerShell) và WSL, ở máy đã chạy `fastmoss login`.

Lệnh:
  python fastmoss_probe.py init                                  # whoami + danh sách tool (không gọi tool dữ liệu)
  python fastmoss_probe.py product --product-id <id> --videos 3  # 1 sản phẩm: chi tiết, danh sách video, lời thoại + chi tiết N video
  python fastmoss_probe.py batch --csv ../../data/input/pilot_products.csv --videos 10
  python fastmoss_probe.py call --tool <tên> --args-json "{...}" --label <nhãn>
  python fastmoss_probe.py report                                # báo cáo G và danh sách trường theo tool
  python fastmoss_probe.py copy-fixtures --dest ../../tests/fixtures/fastmoss

Kết quả nằm ở scripts/fastmoss_trial/out/<ngày>/ (không commit). Chỉ chép sang tests/fixtures sau khi đã xem.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

HERE = Path(__file__).resolve().parent
OUT_ROOT = HERE / "out"

# Tên tool theo FastMoss CLI 1.1.0; credit ước tính khi tools.json không ghi [GĐ] G3
TOOLS = {
    "product_detail": "product_detail_info",
    "product_video_list": "product_video_list",
    "video_script": "video_script_info",
    "video_detail": "video_detail_analysis",
    "video_trend": "video_data_trends",
}
DEFAULT_CREDIT = {
    "product_detail_info": 1,
    "product_video_list": 1,
    "video_script_info": 2,
    "video_detail_analysis": 2,
    "video_data_trends": 2,
}
SECRET_KEY = re.compile(r"(key|token|secret|authorization|password)", re.IGNORECASE)
CREDIT_KEY = re.compile(r"(credit|balance|remain|quota)", re.IGNORECASE)


# ---------------------------------------------------------------- CLI

def cli_prefix() -> list[str]:
    exe = shutil.which("fastmoss")
    if not exe:
        sys.exit("Không thấy lệnh 'fastmoss'. Cài: npm install -g @fastmoss/cli@latest, rồi chạy: fastmoss login")
    if exe.lower().endswith((".cmd", ".bat")):
        return ["cmd", "/c", exe]
    return [exe]


def run_cli(args: list[str], timeout: int = 180) -> tuple[int, str, str]:
    proc = subprocess.run(
        cli_prefix() + args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout
    )
    return proc.returncode, proc.stdout, proc.stderr


def parse_json(text: str) -> Any:
    text = text.strip()
    try:
        return json.loads(text)
    except Exception:
        m = re.search(r"(\{.*\}|\[.*\])", text, re.S)
        if m:
            try:
                return json.loads(m.group(1))
            except Exception:
                pass
    return None


def mask(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: ("***" if SECRET_KEY.search(str(k)) and isinstance(v, str) else mask(v)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [mask(v) for v in obj]
    return obj


def find_credits(obj: Any, path: str = "") -> dict[str, float]:
    found: dict[str, float] = {}
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = f"{path}.{k}" if path else str(k)
            if CREDIT_KEY.search(str(k)) and isinstance(v, (int, float)) and not isinstance(v, bool):
                found[p] = float(v)
            found.update(find_credits(v, p))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            found.update(find_credits(v, f"{path}[{i}]"))
    return found


def whoami() -> dict[str, Any]:
    code, out, err = run_cli(["whoami"])
    data = parse_json(out)
    if code != 0 or data is None:
        sys.exit(f"`fastmoss whoami` lỗi (mã {code}). Chạy `fastmoss login` trong terminal trước.\n{err or out}")
    return mask(data)


# ---------------------------------------------------------------- tools.json

def load_tools(run_dir: Path) -> dict[str, dict[str, Any]]:
    path = run_dir / "tools.json"
    if not path.exists():
        sys.exit(f"Chưa có {path}. Chạy: python fastmoss_probe.py init")
    raw = json.loads(path.read_text(encoding="utf-8"))
    items: list[dict[str, Any]] = []

    def walk(o: Any) -> None:
        if isinstance(o, list) and o and all(isinstance(x, dict) for x in o) and any("name" in x for x in o):
            items.extend(o)
            return
        if isinstance(o, dict):
            for v in o.values():
                walk(v)

    walk(raw)
    tools: dict[str, dict[str, Any]] = {}
    for t in items:
        name = t.get("name")
        if not name:
            continue
        schema = t.get("inputSchema") or t.get("input_schema") or t.get("parameters") or t.get("schema") or {}
        text = json.dumps(t, ensure_ascii=False)
        m = re.search(r"(\d+)\s*credits?", text, re.IGNORECASE)
        tools[name] = {"schema": schema, "credit": int(m.group(1)) if m else None, "raw": t}
    return tools


def props_of(schema: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    if not isinstance(schema, dict):
        return {}, []
    props = dict(schema.get("properties") or {})
    required = list(schema.get("required") or [])
    for key in ("filter", "filters"):  # FastMoss REST lồng tham số trong filter
        sub = props.get(key)
        if isinstance(sub, dict) and sub.get("properties"):
            for k, v in sub["properties"].items():
                props.setdefault(f"{key}.{k}", v)
            required += [f"{key}.{r}" for r in sub.get("required", [])]
    return props, required


def set_path(args: dict[str, Any], dotted: str, value: Any) -> None:
    parts = dotted.split(".")
    cur = args
    for p in parts[:-1]:
        cur = cur.setdefault(p, {})
    cur[parts[-1]] = value


def build_args(tools: dict[str, dict[str, Any]], tool: str, *, product_id: str | None = None,
               video_id: str | None = None, region: str = "VN", sort_gmv: bool = False,
               days: int | None = None) -> dict[str, Any]:
    if tool not in tools:
        sys.exit(f"Tool '{tool}' không có trong tools.json của tài khoản này. Xem lại gói hoặc tên tool.")
    props, required = props_of(tools[tool]["schema"])
    args: dict[str, Any] = {}
    filled: set[str] = set()

    def pick(pattern: str) -> str | None:
        for name in props:
            if re.search(pattern, name.split(".")[-1], re.IGNORECASE):
                return name
        return None

    if product_id:
        name = pick(r"^product_?id$") or pick(r"product.*id|goods.*id")
        if name:
            set_path(args, name, product_id)
            filled.add(name)
    if video_id:
        name = pick(r"^(video_?id|aweme_?id|item_?id)$") or pick(r"video.*id")
        if name:
            set_path(args, name, video_id)
            filled.add(name)
    name = pick(r"^(region|country|market|country_code)$")
    if name:
        enum = props[name].get("enum") if isinstance(props[name], dict) else None
        if not enum or region in enum:
            set_path(args, name, region)
            filled.add(name)
    if sort_gmv:
        name = pick(r"^(orderby|order_by|sort|sort_by|sortby)$")
        if name:
            spec = props[name] if isinstance(props[name], dict) else {}
            enum = spec.get("enum") or []
            if spec.get("type") == "array":
                set_path(args, name, [{"field": "gmv", "order": "desc"}])
            elif spec.get("type") == "object" or spec.get("properties"):
                set_path(args, name, {"field": "gmv", "order": "desc"})
            elif enum:
                gmv = [e for e in enum if "gmv" in str(e).lower() or "sale" in str(e).lower()]
                if gmv:
                    set_path(args, name, gmv[0])
            else:
                set_path(args, name, "gmv")
            filled.add(name)
    if days is not None:
        name = pick(r"^(time_range_days|days|period|period_days)$")
        if name:
            set_path(args, name, days)
            filled.add(name)
    name = pick(r"^(page_?size|pagesize|limit)$")
    if name:
        set_path(args, name, 10)
        filled.add(name)
    name = pick(r"^page$")
    if name:
        set_path(args, name, 1)
        filled.add(name)
    missing = [r for r in required if r not in filled]
    if missing:
        print(json.dumps(tools[tool]["schema"], ensure_ascii=False, indent=2))
        sys.exit(f"Tool '{tool}' cần tham số chưa tự điền được: {missing}. Gọi tay bằng lệnh `call --args-json`.")
    return args


# ---------------------------------------------------------------- gọi và lưu

class Runner:
    def __init__(self, run_dir: Path, tools: dict[str, dict[str, Any]]):
        self.run_dir = run_dir
        self.tools = tools
        self.seq = len(list(run_dir.glob("[0-9][0-9][0-9]_*.json")))

    def credit_of(self, tool: str) -> int:
        c = self.tools.get(tool, {}).get("credit")
        return c if c is not None else DEFAULT_CREDIT.get(tool, 1)

    def call(self, tool: str, args: dict[str, Any], label: str) -> Any:
        before = find_credits(whoami())
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
            json.dump(args, f, ensure_ascii=False)
            args_file = f.name
        started = dt.datetime.now(dt.timezone.utc)
        code, out, err = run_cli(["call", "--tool", tool, "--args-file", args_file, "--output", "data"])
        Path(args_file).unlink(missing_ok=True)
        after = find_credits(whoami())
        delta = {k: before[k] - after[k] for k in before if k in after and before[k] != after[k]}
        parsed = parse_json(out)
        self.seq += 1
        safe_label = re.sub(r"[^A-Za-z0-9_.-]+", "_", label)[:60]
        path = self.run_dir / f"{self.seq:03d}_{tool}_{safe_label}.json"
        record = {
            "meta": {
                "tool": tool, "label": label, "args": args, "exit_code": code,
                "called_at": started.isoformat(), "credits_before": before, "credits_after": after,
                "credit_delta": delta, "stderr": err[-2000:] if err else "",
            },
            "response": parsed if parsed is not None else out,
        }
        path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        spent = next(iter(delta.values()), 0)
        print(f"  {path.name}: mã {code}, credit trừ {spent:g}")
        if code != 0:
            print(f"  Lỗi: {(err or out)[:500]}")
        return parsed


def collect_video_ids(obj: Any) -> list[str]:
    ids: list[str] = []

    def walk(o: Any) -> None:
        if isinstance(o, dict):
            for key in ("video_id", "aweme_id", "item_id"):
                if key in o and o[key] not in (None, ""):
                    vid = str(o[key])
                    if vid not in ids:
                        ids.append(vid)
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(obj)
    return ids


def confirm(plan: list[tuple[str, str]], runner: Runner, yes: bool) -> None:
    total = sum(runner.credit_of(t) for t, _ in plan)
    print(f"Kế hoạch: {len(plan)} lệnh, ước tính ≈ {total} credit (theo tools.json hoặc giá mặc định).")
    if not yes:
        ans = input("Tiếp tục? (y/N): ").strip().lower()
        if ans != "y":
            sys.exit("Đã dừng.")


def probe_product(runner: Runner, product_id: str, videos: int, region: str, trends: bool,
                  check_g18: bool, yes: bool) -> None:
    plan = [(TOOLS["product_detail"], "detail"), (TOOLS["product_video_list"], "videos")]
    if check_g18:
        plan.append((TOOLS["product_video_list"], "videos_days28"))
    plan += [(TOOLS["video_script"], "script")] * videos + [(TOOLS["video_detail"], "detail")] * videos
    if trends:
        plan += [(TOOLS["video_trend"], "trend")] * videos
    confirm(plan, runner, yes)
    t = runner.tools
    print(f"Sản phẩm {product_id}")
    runner.call(TOOLS["product_detail"], build_args(t, TOOLS["product_detail"], product_id=product_id, region=region),
                f"{product_id}_detail")
    lst = runner.call(TOOLS["product_video_list"],
                      build_args(t, TOOLS["product_video_list"], product_id=product_id, region=region, sort_gmv=True, days=90),
                      f"{product_id}_videos_gmv_days90")
    if check_g18:
        runner.call(TOOLS["product_video_list"],
                    build_args(t, TOOLS["product_video_list"], product_id=product_id, region=region, sort_gmv=True, days=28),
                    f"{product_id}_videos_gmv_days28")
    vids = collect_video_ids(lst)[:videos]
    if not vids:
        print("  Không tìm thấy video_id trong danh sách video; dừng phần video.")
        return
    for vid in vids:
        runner.call(TOOLS["video_script"], build_args(t, TOOLS["video_script"], video_id=vid, region=region),
                    f"{product_id}_{vid}_script")
        runner.call(TOOLS["video_detail"], build_args(t, TOOLS["video_detail"], video_id=vid, region=region),
                    f"{product_id}_{vid}_detail")
        if trends:
            runner.call(TOOLS["video_trend"], build_args(t, TOOLS["video_trend"], video_id=vid, region=region),
                        f"{product_id}_{vid}_trend")


# ---------------------------------------------------------------- báo cáo

def key_paths(obj: Any, prefix: str = "") -> set[str]:
    paths: set[str] = set()
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = f"{prefix}.{k}" if prefix else str(k)
            paths.add(p)
            paths |= key_paths(v, p)
    elif isinstance(obj, list):
        for v in obj[:5]:
            paths |= key_paths(v, prefix + "[]")
    return paths


def list_lengths(obj: Any) -> list[int]:
    out: list[int] = []
    if isinstance(obj, list):
        if obj and all(isinstance(x, dict) for x in obj):
            out.append(len(obj))
        for v in obj:
            out += list_lengths(v)
    elif isinstance(obj, dict):
        for v in obj.values():
            out += list_lengths(v)
    return out


def write_report(run_dir: Path) -> None:
    files = sorted(run_dir.glob("[0-9][0-9][0-9]_*.json"))
    if not files:
        sys.exit("Chưa có kết quả gọi tool trong " + str(run_dir))
    by_tool: dict[str, list[dict[str, Any]]] = {}
    for f in files:
        rec = json.loads(f.read_text(encoding="utf-8"))
        by_tool.setdefault(rec["meta"]["tool"], []).append(rec)
    lines = [f"# Báo cáo thử FastMoss – {run_dir.name}", ""]
    who = run_dir / "whoami.json"
    if who.exists():
        lines += ["## G27 – credit bản thử", "", "Các trường credit trong `whoami` lúc init:", "",
                  "```json", json.dumps(find_credits(json.loads(who.read_text(encoding='utf-8'))), ensure_ascii=False, indent=2), "```", ""]
    lines += ["## G3 – credit thật theo tool", "", "| Tool | Số lệnh | Lệnh lỗi | Credit trừ mỗi lệnh (các giá trị thấy) |", "|---|---:|---:|---|"]
    for tool, recs in by_tool.items():
        deltas = sorted({v for r in recs for v in r["meta"]["credit_delta"].values()})
        errors = sum(1 for r in recs if r["meta"]["exit_code"] != 0)
        lines.append(f"| `{tool}` | {len(recs)} | {errors} | {', '.join(f'{d:g}' for d in deltas) or '0'} |")
    lines.append("")

    def text_of(o: Any) -> str:
        return json.dumps(o, ensure_ascii=False) if not isinstance(o, str) else o

    lst = by_tool.get(TOOLS["product_video_list"], [])
    if lst:
        lens = [max(list_lengths(r["response"]) or [0]) for r in lst]
        has_gmv = any(re.search(r'"(gmv|sale_amount)"', text_of(r["response"])) for r in lst)
        has_ad = any(re.search(r'"(is_ad|ad_|paid|organic)', text_of(r["response"])) for r in lst)
        has_units = any(re.search(r'"(units_sold|sold_count)"', text_of(r["response"])) for r in lst)
        has_orders = any(re.search(r'"(orders?|order_count)"', text_of(r["response"])) for r in lst)
        lines += ["## Danh sách video của sản phẩm", "",
                  f"- G1 (có dữ liệu VN): {'có' if any(lens) else 'chưa thấy bản ghi'}",
                  f"- G2 (số bản ghi tối đa/trang): {max(lens) if lens else 'không rõ'}",
                  f"- G18 (có GMV để sắp): {'có trường GMV' if has_gmv else 'không thấy trường GMV'}; so `videos_gmv_days90` với `videos_gmv_days28`: kỳ lọc theo ngày đăng video (D-017)",
                  f"- Q-002 (tách quảng cáo/tự nhiên): {'có trường liên quan' if has_ad else 'không thấy'}",
                  f"- Q-001 (số món bán / số đơn): số món bán {'có' if has_units else 'không'}; số đơn {'có' if has_orders else 'không'}", ""]
    scripts = by_tool.get(TOOLS["video_script"], [])
    if scripts:
        has_text = sum(1 for r in scripts if len(re.sub(r"\s", "", text_of(r["response"]))) > 80)
        has_ts = sum(1 for r in scripts if re.search(r'"(start|end|begin|offset|time|timestamp|start_time|end_time)"\s*:\s*[\d.]', text_of(r["response"])))
        lines += ["## Lời thoại", "",
                  f"- G4 (có lời thoại): {has_text}/{len(scripts)} video",
                  f"- G9 (lời thoại có mốc thời gian): {has_ts}/{len(scripts)} video", ""]
    details = by_tool.get(TOOLS["video_detail"], [])
    if details:
        frames = [len(re.findall(r'https?://[^"\s]+\.(?:jpe?g|png|webp)', text_of(r["response"]))) for r in details]
        lines += ["## Khung hình", "",
                  f"- G10 (số URL ảnh trong chi tiết video): {frames} (cần ≥ 1 khung hình/3 giây cho storyboard tự động)", ""]
    tools_file = run_dir / "tools.json"
    if tools_file.exists():
        names = re.findall(r'"name"\s*:\s*"([^"]+)"', tools_file.read_text(encoding="utf-8"))
        rank_video = [n for n in names if "video" in n and "rank" in n]
        lines += ["## G28 – xếp hạng video theo danh mục", "", f"- Tool tìm thấy: {rank_video or 'không có'}", ""]
    lines += ["## Danh sách trường theo tool (để viết adapter)", ""]
    for tool, recs in by_tool.items():
        paths = set()
        for r in recs:
            paths |= key_paths(r["response"])
        lines += [f"### `{tool}`", "", "```text", *sorted(paths)[:400], "```", ""]
    out = run_dir / "report.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"Đã ghi {out}")


# ---------------------------------------------------------------- main

def run_dir_for(arg: str | None) -> Path:
    d = Path(arg) if arg else OUT_ROOT / dt.date.today().strftime("%Y%m%d")
    d.mkdir(parents=True, exist_ok=True)
    return d


def latest_run_dir() -> Path:
    dirs = sorted(p for p in OUT_ROOT.glob("*") if p.is_dir()) if OUT_ROOT.exists() else []
    if not dirs:
        sys.exit("Chưa có thư mục kết quả. Chạy init trước.")
    return dirs[-1]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("init"); p.add_argument("--out")
    p = sub.add_parser("product")
    p.add_argument("--product-id", required=True); p.add_argument("--videos", type=int, default=3)
    p.add_argument("--region", default="VN"); p.add_argument("--trends", action="store_true")
    p.add_argument("--check-g18", action="store_true"); p.add_argument("--yes", action="store_true"); p.add_argument("--out")
    p = sub.add_parser("batch")
    p.add_argument("--csv", required=True); p.add_argument("--videos", type=int, default=10)
    p.add_argument("--region", default="VN"); p.add_argument("--yes", action="store_true"); p.add_argument("--out")
    p = sub.add_parser("call")
    p.add_argument("--tool", required=True); p.add_argument("--args-json", required=True)
    p.add_argument("--label", default="manual"); p.add_argument("--out")
    p = sub.add_parser("report"); p.add_argument("--out")
    p = sub.add_parser("copy-fixtures"); p.add_argument("--dest", required=True); p.add_argument("--out")
    a = ap.parse_args()

    if a.cmd == "init":
        d = run_dir_for(a.out)
        (d / "whoami.json").write_text(json.dumps(whoami(), ensure_ascii=False, indent=2), encoding="utf-8")
        code, out, err = run_cli(["tools", "--json"])
        data = parse_json(out)
        if code != 0 or data is None:
            sys.exit(f"`fastmoss tools --json` lỗi (mã {code}).\n{err or out}")
        (d / "tools.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        tools = load_tools(d)
        print(f"Đã lưu whoami.json, tools.json vào {d} ({len(tools)} tool).")
        print("Credit hiện có:", find_credits(json.loads((d / 'whoami.json').read_text(encoding='utf-8'))) or "không thấy trường credit")
        return
    d = run_dir_for(a.out) if a.cmd in ("product", "batch", "call") else (Path(a.out) if a.out else latest_run_dir())
    if a.cmd == "report":
        write_report(d)
        return
    if a.cmd == "copy-fixtures":
        dest = Path(a.dest)
        dest.mkdir(parents=True, exist_ok=True)
        for f in list(d.glob("*.json")) + list(d.glob("report.md")):
            shutil.copy2(f, dest / f.name)
        print(f"Đã chép {d} → {dest}. Xem lại để chắc không có khóa trong whoami.json.")
        return
    if not (d / "tools.json").exists():
        latest = latest_run_dir()
        shutil.copy2(latest / "tools.json", d / "tools.json")
    runner = Runner(d, load_tools(d))
    if a.cmd == "call":
        runner.call(a.tool, json.loads(a.args_json), a.label)
    elif a.cmd == "product":
        probe_product(runner, a.product_id, a.videos, a.region, a.trends, a.check_g18, a.yes)
    elif a.cmd == "batch":
        with open(a.csv, encoding="utf-8-sig") as f:
            rows = [r for r in csv.DictReader(f) if (r.get("product_id") or "").strip()]
        if not rows:
            sys.exit("CSV chưa có dòng nào có product_id.")
        for r in rows:
            probe_product(runner, r["product_id"].strip(), a.videos, a.region, False, False, a.yes)


if __name__ == "__main__":
    main()
