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
    p = sub.add_parser("trend", help="Discovery & Trend: chạy run chế độ A (mục 5.4, 5.9)")
    ts = p.add_subparsers(dest="trend_cmd", required=True)
    r = ts.add_parser("run", help="J0 → J5 cho một sản phẩm")
    r.add_argument("--mode", choices=["A"], default="A", help="chế độ B ngoài phạm vi giai đoạn pilot")
    r.add_argument("--product", required=True)
    r.add_argument("--pilot", action="store_true", help="biến thể pilot, đọc CSV, không mạng")
    r.add_argument("--live", action="store_true", help="gọi FastMoss thật (chưa nối ở T3)")
    r.add_argument("--data-dir", default=str(DEFAULT_DATA_DIR))
    r.add_argument("--out", default=str(DEFAULT_OUT_ROOT))
    r.add_argument("--db", default=str(DEFAULT_DB_PATH))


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


def run(args: argparse.Namespace) -> int:
    return {"run": cmd_run}[args.trend_cmd](args)
