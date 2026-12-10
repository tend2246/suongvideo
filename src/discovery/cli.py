"""Nhóm lệnh `source` (mục 21 nhóm 19): thử nguồn dữ liệu. Mặc định chỉ in kế hoạch và ước tính credit;
gọi FastMoss thật chỉ khi có `--live` (tốn credit, hỏi người dùng trước khi chạy)."""

from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path
from typing import Any

from src.discovery import probe
from src.discovery.credits import CreditLedger, CreditLimitExceeded
from src.discovery.providers import fastmoss
from src.discovery.sources import REPO_ROOT, fastmoss_cfg, load_budget


def add_parser(sub: Any) -> None:
    p = sub.add_parser("source", help="Nguồn dữ liệu D1: thử lệnh, đếm credit (mục 21 nhóm 19)")
    ss = p.add_subparsers(dest="source_cmd", required=True)
    pr = ss.add_parser("probe", help="gọi thử chuỗi lệnh của một sản phẩm, lưu phản hồi thô, đối soát credit")
    pr.add_argument("--provider", default="fastmoss_mcp", choices=["fastmoss_mcp"])
    pr.add_argument("--product-id", required=True)
    pr.add_argument("--videos", type=int, default=3)
    pr.add_argument("--out", default=None, help="thư mục kết quả (mặc định data/source_probe/<ngày>)")
    pr.add_argument("--live", action="store_true", help="gọi FastMoss thật (tốn credit)")
    pr.add_argument("--yes", action="store_true", help="xác nhận chạy thật (require_confirm_before_live)")
    pr.add_argument("--raw-dir", default=None, help="kho phản hồi thô dùng chung (mặc định data/raw/fastmoss_mcp)")


def cmd_probe(args: argparse.Namespace) -> int:
    cfg = fastmoss_cfg()
    budget = load_budget()
    ledger = CreditLedger(cfg, budget)
    keys = probe.plan(args.videos)
    est = ledger.estimate(keys)
    out = Path(args.out) if args.out else REPO_ROOT / "data" / "source_probe" / date.today().isoformat()
    print(f"Kế hoạch probe {args.provider} cho sản phẩm {args.product_id}:")
    for k in dict.fromkeys(keys):
        print(f"  {cfg['tools'][k]['tool']} × {keys.count(k)} ({cfg['tools'][k]['credit']} credit/lệnh)")
    print(f"Ước tính tối đa: {est} credit (lệnh rỗng 0 credit khi zero_result_free).")
    # Ngân sách ngày (mục 22.12) cần số dư gói và số ngày còn lại của kỳ; probe chỉ áp trần mỗi lần chạy.
    print("Ngân sách ngày: chưa áp cho probe (chỉ kiểm max_credits_per_run).")
    try:
        ledger.check(est)
    except CreditLimitExceeded as exc:
        print(f"Dừng: {exc}")
        return 2
    if not args.live:
        print("Chế độ thử (dry-run): không gọi FastMoss. Thêm --live để chạy thật.")
        return 0
    if not cfg.get("enabled", False):
        print("Dừng: fastmoss_mcp.enabled = false.")
        return 2
    if not cfg.get("terms_reviewed_at"):
        print("Dừng: fastmoss_mcp.terms_reviewed_at chưa điền; mục 5.1 bắt buộc điền trước khi bật nguồn.")
        return 2
    if (budget.get("rules") or {}).get("require_confirm_before_live", True) and not args.yes:
        answer = input(f"Gọi FastMoss thật, tối đa {est} credit? [y/N] ").strip().lower()
        if answer not in ("y", "yes", "c", "co", "có"):
            print("Đã hủy.")
            return 2
    raw_dir = Path(args.raw_dir) if args.raw_dir else REPO_ROOT / "data" / "raw" / "fastmoss_mcp"
    provider = fastmoss.FastMossProvider(
        cfg, fastmoss.cli_runner, raw_dir, ledger, balance_reader=fastmoss.whoami_balance
    )
    report = probe.run_probe(provider, args.product_id, args.videos, out)
    print(f"Đã gọi {len(report['calls'])} lệnh, ghi nhận {report['credits_recorded']} credit.")
    print(f"Đối soát: {report['reconcile']}")
    print(f"Báo cáo: {out / 'probe_report.json'}")
    rec = report["reconcile"]
    return 0 if rec is None or rec["ok"] else 1


def run(args: argparse.Namespace) -> int:
    return {"probe": cmd_probe}[args.source_cmd](args)
