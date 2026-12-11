"""Các nhóm lệnh còn thiếu của mục 21: `pipeline`, `pilot`, `product`, `cost`, `channel`, `evolve`, `metrics`.

- `pipeline run`: mặc định `--dry-run` (không mạng, provider fake, downloader giả, DB riêng trong thư mục chạy thử).
  `--live` chạy thật (tải video tham khảo, model, TTS), chỉ dùng khi người dùng yêu cầu; dừng ở các điểm dừng của
  skill pilot-run (duyệt blueprint 100%, hình sản phẩm hợp lệ) thay vì tự quyết.
- `evolve`, `metrics`: ngoài phạm vi pilot / chờ file D3, D4 thật (T11); trả mã 2 kèm lý do, không giả lập.
Mã thoát: 0 xong; 2 dừng ở điểm dừng hoặc thiếu điều kiện; 1 lỗi khác.
"""

from __future__ import annotations

import argparse
import csv
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from src.core.db import DEFAULT_DB_PATH, open_db
from src.discovery.run_manager import DEFAULT_DATA_DIR
from src.pilot import report as report_mod
from src.pilot.runner import PipelineResult, resolve_product, run_pipeline, stamp

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PILOT_DIR = REPO_ROOT / "data" / "pilot_runs"


def add_parser(sub: Any) -> None:
    p = sub.add_parser("pipeline", help="Một lệnh: link sản phẩm → blueprint 1:1 → video → hàng chờ (mục 21 nhóm 0)")
    ps = p.add_subparsers(dest="pipeline_cmd", required=True)
    r = ps.add_parser("run", help="Chạy P2–P7 cho một hoặc nhiều sản phẩm")
    r.add_argument("--product-url", default=None)
    r.add_argument("--product-id", default=None)
    r.add_argument("--product-list", default=None, help="CSV như data/input/pilot_products.csv (cột product_url)")
    r.add_argument("--shop", default=None)
    r.add_argument("--channel", default=None, help="kênh nhận video; chạy thử tự dựng kênh giả CH_DRY")
    r.add_argument("--n", type=int, default=10)
    r.add_argument("--pipeline", choices=["auto", "A", "B"], default="auto")
    mode = r.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", dest="live", action="store_false", help="(mặc định) không mạng, dữ liệu giả")
    mode.add_argument("--live", dest="live", action="store_true", help="chạy thật; chỉ khi người dùng yêu cầu")
    r.set_defaults(live=False)
    r.add_argument("--db", default=str(DEFAULT_DB_PATH), help="chỉ dùng với --live; chạy thử luôn dùng DB riêng")
    r.add_argument("--data-dir", default=str(DEFAULT_DATA_DIR))
    r.add_argument("--out", default=str(DEFAULT_PILOT_DIR))
    r.add_argument("--allow-trial", action="store_true")
    r.add_argument("--yes", action="store_true", help="xác nhận chi phí và tải thật khi dùng --live")

    pl = sub.add_parser("pilot", help="Báo cáo pilot (mục 2.6, 23.1)")
    pls = pl.add_subparsers(dest="pilot_cmd", required=True)
    rep = pls.add_parser("report", help="In báo cáo pilot của lần chạy gần nhất")
    rep.add_argument("--shop", default=None)
    rep.add_argument("--out", default=str(DEFAULT_PILOT_DIR))
    rep.add_argument("--run-dir", default=None, help="thư mục một lần chạy; mặc định lần gần nhất")

    pr = sub.add_parser("product", help="Sản phẩm và hồ sơ (mục 21 nhóm 1)")
    prs = pr.add_subparsers(dest="product_cmd", required=True)
    imp = prs.add_parser("import", help="Nạp sản phẩm từ data/input (pilot CSV); không gọi FastMoss")
    imp.add_argument("--url", default=None)
    imp.add_argument("--product-id", default=None)
    imp.add_argument("--sku", default=None)
    imp.add_argument("--data-dir", default=str(DEFAULT_DATA_DIR))
    imp.add_argument("--db", default=str(DEFAULT_DB_PATH))

    co = sub.add_parser("cost", help="Báo cáo chi phí (mục 21 nhóm 15)")
    cs = co.add_subparsers(dest="cost_cmd", required=True)
    cr = cs.add_parser("report", help="Chi phí model, credit theo tháng")
    cr.add_argument("--month", default=None, help="YYYY-MM")
    cr.add_argument("--db", default=str(DEFAULT_DB_PATH))

    ch = sub.add_parser("channel", help="Kênh đăng (mục 21 nhóm 16)")
    chs = ch.add_subparsers(dest="channel_cmd", required=True)
    add = chs.add_parser("add", help="Thêm hoặc cập nhật một kênh")
    add.add_argument("--shop", required=True)
    add.add_argument("--handle", required=True)
    add.add_argument("--category", required=True, help="mã danh mục chính (main_category_id)")
    add.add_argument("--category-name", action="append", default=[], help="tên danh mục kênh nhận (D-056); lặp được")
    add.add_argument("--channel-id", default=None)
    add.add_argument("--cart-enabled", action="store_true")
    add.add_argument("--daily-post-cap", type=int, default=10)
    add.add_argument("--db", default=str(DEFAULT_DB_PATH))

    ev = sub.add_parser("evolve", help="Evolution (mục 21 nhóm 9, 10, 14): ngoài phạm vi pilot")
    ev.add_argument("evolve_cmd", choices=["seed", "next-generation"])
    ev.add_argument("rest", nargs=argparse.REMAINDER)

    me = sub.add_parser("metrics", help="Số liệu sau đăng D3/D4 (mục 21 nhóm 12): chờ file thật (T11)")
    me.add_argument("metrics_cmd", choices=["update", "import-gmvmax"])
    me.add_argument("rest", nargs=argparse.REMAINDER)


# ---------------------------------------------------------------- pipeline run


def _live_env(args: argparse.Namespace, conn: Any, work: Path) -> Any:
    import yaml

    from src.analysis.media_tools import FfmpegMediaTools
    from src.discovery import reference_fetcher as rf
    from src.models.config import load_models_config
    from src.models.cost_guard import BudgetGuard
    from src.models.gateway import ModelGateway
    from src.pilot.env import PipelineEnv
    from src.production import make_cli
    from src.production.config import load_persona
    from src.production.review_cli import load_team

    cfg = rf.fetcher_cfg()
    budget = yaml.safe_load((REPO_ROOT / "configs" / "budget.yaml").read_text(encoding="utf-8"))
    gateway = ModelGateway(
        load_models_config(), conn, live=True, allow_trial=args.allow_trial, cost_guard=BudgetGuard(conn, budget)
    )
    ns = argparse.Namespace(live=True)
    pair = make_cli._tts(ns, work, load_persona())
    if pair is None:
        return None
    tts, voice_id = pair
    return PipelineEnv(
        conn=conn, gateway=gateway, downloader=rf.default_downloader(), media=FfmpegMediaTools(cfg["analysis"]),
        tts=tts, voice_id=voice_id, team_cfg=load_team(), work_dir=work, cache_dir=rf.cache_dir_from(cfg),
        data_dir=Path(args.data_dir), live=True,
    )  # fmt: skip


def _products(args: argparse.Namespace) -> list[dict[str, str]]:
    data_dir = Path(args.data_dir)
    if args.product_list:
        with Path(args.product_list).open(encoding="utf-8", newline="") as f:
            return [resolve_product(data_dir, url=r["product_url"], product_id=None) for r in csv.DictReader(f)]
    return [resolve_product(data_dir, url=args.product_url, product_id=args.product_id)]


def cmd_pipeline_run(args: argparse.Namespace) -> int:
    from src.pilot.dry_run import build_dry_run_env

    if not (args.product_url or args.product_id or args.product_list):
        print("Dừng: cần --product-url, --product-id hoặc --product-list.")
        return 2
    try:
        products = _products(args)
    except ValueError as exc:
        print(f"Dừng: {exc}")
        return 2
    if args.live and not args.yes:
        print(
            f"Dừng: --live sẽ tải {args.n} video/sản phẩm (giãn cách 15 giây), gọi model và TTS qua cost guard "
            "(mục 22.12). Chạy thử trước (bỏ --live) để xem kế hoạch, rồi thêm --yes."
        )
        return 2
    code = 0
    for row in products:
        pid = row["product_id"]
        work = Path(args.out) / f"{stamp(datetime.now())}_{pid}"
        if args.live:
            conn = open_db(args.db)
            env = _live_env(args, conn, work)
            if env is None:
                return 2
            channel = args.channel
        else:
            env = build_dry_run_env(work, product_id=pid, data_dir=Path(args.data_dir))
            conn = env.conn
            channel = args.channel or "CH_DRY"
            print(f"Chạy thử (dry-run): DỮ LIỆU GIẢ, thư mục {work}; không chạm data/factory.db.")
        try:
            res = run_pipeline(
                env,
                product_id=pid,
                n=args.n,
                channel_id=channel,
                pipeline=args.pipeline,
                product_url=row["product_url"],
            )
            mode = "live" if args.live else "dry_run"
            cache_dirs = [env.cache_dir, REPO_ROOT / "data" / "reference_cache"]
            report = report_mod.build_report(res, conn, mode=mode, cache_dirs=cache_dirs)
            rj, rm = report_mod.write_reports(report, work / "reports")
            (Path(args.out)).mkdir(parents=True, exist_ok=True)
            (Path(args.out) / "latest.txt").write_text(str(work), encoding="utf-8")
        finally:
            conn.close()
        _print_summary(res, rj, rm)
        if res.stop_points:
            code = 2
    return code


def _print_summary(res: PipelineResult, rj: Path, rm: Path) -> None:
    for s in res.steps:
        print(f"[{s.status}] {s.name}: {s.detail}")
    queued = sum(1 for v in res.videos if v.status == "queued")
    print(f"Blueprint: {len(res.videos)}; vào hàng chờ: {queued}")
    for sp in res.stop_points:
        print(f"ĐIỂM DỪNG {sp}")
    print(f"Báo cáo: {rm} (và {rj})")


# ---------------------------------------------------------------- các lệnh còn lại


def cmd_pilot_report(args: argparse.Namespace) -> int:
    base = Path(args.run_dir) if args.run_dir else None
    if base is None:
        latest = Path(args.out) / "latest.txt"
        if not latest.is_file():
            print("Chưa có lần chạy nào: chạy `pipeline run` trước.")
            return 2
        base = Path(latest.read_text(encoding="utf-8").strip())
    md = base / "reports" / "pilot_report.md"
    if not md.is_file():
        print(f"Không thấy {md}")
        return 2
    print(md.read_text(encoding="utf-8"))
    return 0


def cmd_product_import(args: argparse.Namespace) -> int:
    from src.discovery.product_store import load_pilot_products

    try:
        row = resolve_product(Path(args.data_dir), url=args.url, product_id=args.product_id)
    except ValueError as exc:
        print(f"Dừng: {exc}")
        return 2
    conn = open_db(args.db)
    try:
        loaded = load_pilot_products(
            conn, Path(args.data_dir) / "pilot_products_fastmoss.csv", only={row["product_id"]}
        )
    finally:
        conn.close()
    print(f"Đã nạp {loaded} (không gọi FastMoss; dữ liệu từ data/input)")
    return 0 if loaded else 2


def cmd_cost_report(args: argparse.Namespace) -> int:
    conn = open_db(args.db)
    try:
        print(json.dumps(report_mod.cost_report(conn, month=args.month), ensure_ascii=False, indent=2))
    finally:
        conn.close()
    return 0


def cmd_channel_add(args: argparse.Namespace) -> int:
    from src.publishing.channels import import_channels

    cid = args.channel_id or f"CH_{args.handle.lstrip('@').upper()}"
    data = {
        "shops": [{"shop_id": args.shop, "name": args.shop, "main_category_id": args.category, "status": "active"}],
        "channels": [{
            "channel_id": cid, "shop_id": args.shop, "handle": args.handle, "main_category_id": args.category,
            "category_level": 1, "cart_enabled": bool(args.cart_enabled), "special_category_ok": False,
            "daily_post_cap": args.daily_post_cap, "min_gap_minutes": 30,
            "post_window": ["11:00-13:00", "19:00-22:00"], "category_names": list(args.category_name),
            "posting_route": "P1", "status": "active",
        }],
    }  # fmt: skip
    conn = open_db(args.db)
    try:
        result = import_channels(conn, data)
    finally:
        conn.close()
    for chan, reason in result.skipped:
        print(f"Từ chối kênh {chan}: {reason}")
    print(f"Đã nạp {len(data['channels']) - len(result.skipped)} kênh ({cid})")
    return 2 if result.skipped else 0


def cmd_out_of_scope(args: argparse.Namespace) -> int:
    if args.group == "evolve":
        print("Dừng: Evolution (mutation nhiều thế hệ, crossover) ngoài phạm vi pilot (mục 23.1).")
    else:
        print("Dừng: chờ file xuất thật D3 (Shop Creative Hub) và D4 (GMV Max) để dựng bộ nhập (T11, Q-006).")
    return 2


def add_noop(sub: Any) -> None:
    """Các nhóm khác của module này đã được `add_parser` đăng ký cùng nhóm `pipeline`."""


def run(args: argparse.Namespace) -> int:
    if args.group == "pipeline":
        return cmd_pipeline_run(args)
    if args.group == "pilot":
        return cmd_pilot_report(args)
    if args.group == "product":
        return cmd_product_import(args)
    if args.group == "cost":
        return cmd_cost_report(args)
    if args.group == "channel":
        return cmd_channel_add(args)
    return cmd_out_of_scope(args)
