"""Nhóm lệnh `trend` (mục 21 nhóm 1–3): chạy run chế độ A.

- `--pilot`: biến thể pilot không mạng, đọc data/input/pilot_*.csv (dữ liệu đã lấy từ FastMoss 10/12/2026).
- Không `--pilot`, không `--live`: chỉ in kế hoạch và ước tính credit (J0), không gọi FastMoss.
- `--live`: gọi FastMoss thật – chưa nối ở T3; cần `source probe --live` đạt trước (G3, G27, G28).
"""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from src.core.db import DEFAULT_DB_PATH, open_db
from src.discovery.credits import CreditLedger
from src.discovery.run_manager import DEFAULT_DATA_DIR, DEFAULT_OUT_ROOT, run_pilot
from src.discovery.sources import fastmoss_cfg, load_budget


def add_parser(sub: Any) -> None:
    p = sub.add_parser("trend", help="Discovery & Trend: chạy run chế độ A và phân tích xu hướng lô đã inspect")
    ts = p.add_subparsers(dest="trend_cmd", required=True)
    r = ts.add_parser("run", help="J0 → J5 cho một sản phẩm")
    r.add_argument("--mode", choices=["A"], default="A", help="chế độ B ngoài phạm vi giai đoạn pilot")
    r.add_argument("--product", required=True)
    r.add_argument("--pilot", action="store_true", help="biến thể pilot, đọc CSV, không mạng")
    r.add_argument("--live", action="store_true", help="gọi FastMoss thật (chưa nối ở T3)")
    r.add_argument("--data-dir", default=str(DEFAULT_DATA_DIR))
    r.add_argument("--out", default=str(DEFAULT_OUT_ROOT))
    r.add_argument("--db", default=str(DEFAULT_DB_PATH))

    a = ts.add_parser("analyze", help="Lọc trùng kịch bản & phân tích xu hướng từ các video đã inspect")
    a.add_argument("--db", default=str(DEFAULT_DB_PATH))
    a.add_argument("--product", default=None, help="lọc theo product_id")
    a.add_argument("--video-id", action="append", default=None)
    a.add_argument("--limit", type=int, default=100)
    a.add_argument("--similarity", type=float, default=0.55, help="ngưỡng Jaccard 3-gram gom trùng kịch bản (0..1)")
    a.add_argument("--out-dir", default="data/trend_reports", help="thư mục lưu trend_report.md/.json")
    a.add_argument("--live", action="store_true", help="gọi LLM tổng hợp góc tiếp cận & công thức hook thắng")
    a.add_argument("--allow-trial", action="store_true", help="cho phép model ở trạng thái trial")
    a.add_argument("--no-write", action="store_true", help="chỉ in ra màn hình, không ghi file")

    sc = ts.add_parser("scripts", help="Sinh N kịch bản khác nhau (mặc định 10) từ phân tích xu hướng")
    sc.add_argument("--db", default=str(DEFAULT_DB_PATH))
    sc.add_argument("--trend-json", default="data/trend_reports/latest.json", help="file trend_report.json nếu đã có")
    sc.add_argument("--count", type=int, default=10, help="số lượng kịch bản khác nhau cần sinh")
    sc.add_argument("--product", default=None, help="product_id trong bảng products (nếu có)")
    sc.add_argument("--product-note", default=None, help="mô tả ngắn sản phẩm / ưu đãi của shop")
    sc.add_argument(
        "--persona",
        default="Tự nhiên, gần gũi như review thật trên TikTok, xưng 'mình' - gọi 'anh em' hoặc 'mọi người'",
        help="giọng điệu người nói",
    )
    sc.add_argument("--out-dir", default="data/generated_scripts", help="thư mục lưu kịch bản MD/JSON/SRT")
    sc.add_argument("--live", action="store_true", help="gọi LLM sinh kịch bản thật")
    sc.add_argument("--allow-trial", action="store_true", help="cho phép model ở trạng thái trial")
    sc.add_argument("--no-write", action="store_true", help="chỉ in ra màn hình, không ghi file")


def cmd_run(args: argparse.Namespace) -> int:
    if args.pilot:
        conn = open_db(args.db)
        try:
            manifest = run_pilot(
                conn,
                target_product_id=args.product,
                data_dir=Path(args.data_dir),
                out_root=Path(args.out),
                now=datetime.now(UTC),
            )
        finally:
            conn.close()
        print(f"run_id: {manifest['run_id']} ({manifest['status']})")
        print(f"counts: {manifest['counts']}")
        for w in manifest["warnings"]:
            print(f"cảnh báo: {w}")
        print(f"Kết quả: {Path(args.out) / manifest['run_id']}")
        return 0
    cfg = fastmoss_cfg()
    ledger = CreditLedger(cfg, load_budget())
    keys = ["product_detail", "product_video_list"]  # biến thể pilot: 2–3 credit/sản phẩm (mục 5.4)
    print(f"Kế hoạch chế độ A cho sản phẩm {args.product}: J0 → J1 → J2A (kỳ {cfg['pilot_period_days']} ngày) → J3–J5")
    print(f"Ước tính: {ledger.estimate(keys)} credit FastMoss.")
    if not args.live:
        print("Chế độ thử: không gọi FastMoss. Dùng --pilot để chạy trên dữ liệu pilot đã có.")
        return 0
    print("Dừng: chạy thật chế độ A chưa nối ở T3; chạy `source probe --live` trước để xác minh tham số (G3, G28).")
    return 2


def cmd_analyze(args: argparse.Namespace) -> int:
    from src.analysis.trend_report import run_trend_analysis

    db_path = Path(args.db)
    if not db_path.is_file():
        print(f"Lỗi: chưa có database {db_path}. Hãy chạy `make download` và `make inspect` trước.")
        return 2

    conn = open_db(db_path)
    try:
        gw = None
        if args.live:
            from src.models.cli import block_paid_calls, cmd_check
            from src.models.config import load_models_config
            from src.models.gateway import ModelGateway

            config = load_models_config()
            if cmd_check(argparse.Namespace(), config, conn) != 0:
                print("Dừng: `models check` không đạt; không gọi AI tổng hợp xu hướng.")
                return 2
            gw = ModelGateway(config, conn, live=True, allow_trial=args.allow_trial, cost_guard=block_paid_calls)

        out_dir = Path(args.out_dir)
        report = run_trend_analysis(
            conn,
            gateway=gw,
            video_ids=args.video_id,
            product_id=args.product,
            limit=args.limit,
            similarity_threshold=args.similarity,
            out_dir=out_dir,
            write_files=not args.no_write,
        )
    finally:
        conn.close()

    print(report["markdown"])
    if not args.no_write:
        print(f"\n[trend-analyze] Đã lưu báo cáo: {out_dir / 'latest.md'} và {out_dir / 'latest.json'}")
    if args.live and report["llm_status"] == "failed":
        return 1
    return 0


def cmd_scripts(args: argparse.Namespace) -> int:
    import json

    from src.production.trend_script_generator import generate_scripts_from_trends

    db_path = Path(args.db)
    if not db_path.is_file():
        print(f"Lỗi: chưa có database {db_path}. Hãy chạy `make download` và `make inspect` trước.")
        return 2

    trend_report: dict[str, Any] | None = None
    trend_json_path = Path(args.trend_json) if args.trend_json else None
    if trend_json_path is not None and trend_json_path.is_file():
        loaded = json.loads(trend_json_path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict) and loaded.get("summary"):
            trend_report = loaded

    conn = open_db(db_path)
    try:
        gw = None
        if args.live:
            from src.models.cli import block_paid_calls, cmd_check
            from src.models.config import load_models_config
            from src.models.gateway import ModelGateway

            config = load_models_config()
            if cmd_check(argparse.Namespace(), config, conn) != 0:
                print("Dừng: `models check` không đạt; không sinh kịch bản.")
                return 2
            gw = ModelGateway(config, conn, live=True, allow_trial=args.allow_trial, cost_guard=block_paid_calls)

        out_dir = Path(args.out_dir)
        res = generate_scripts_from_trends(
            conn,
            trend_report=trend_report,
            gateway=gw,
            count=args.count,
            product_id=args.product,
            product_note=args.product_note,
            persona=args.persona,
            out_dir=out_dir,
            write_files=not args.no_write,
        )
    finally:
        conn.close()

    if not args.live:
        print(
            f"Kế hoạch sinh {res['count_requested']} kịch bản khác nhau (từ {res['trend_clusters']} cụm xu hướng):"
        )
        for arch in res["archetypes"]:
            print(f"  {arch['slot']} [{arch['hook_type']}]: {arch['name']} — {arch['desc']}")
        print("Chế độ thử: không gọi model. Thêm --live để sinh kịch bản thật.")
        return 0

    print(res["markdown"])
    if not args.no_write and res["count_generated"] > 0:
        print(
            f"\n[trend-scripts] Đã lưu {res['count_generated']} kịch bản tại: "
            f"{out_dir / 'latest.md'}, {out_dir / 'latest.json'} và {out_dir / 'srt/'}"
        )
    return 0 if res["status"] in ("ok", "partial") else 1


def run(args: argparse.Namespace) -> int:
    return {"run": cmd_run, "analyze": cmd_analyze, "scripts": cmd_scripts}[args.trend_cmd](args)
