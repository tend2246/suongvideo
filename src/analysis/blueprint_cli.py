"""Nhóm lệnh `blueprint` (mục 21): build blueprint one_to_one. Mặc định chỉ in kế hoạch; `--live` gọi model thật."""

from __future__ import annotations

import argparse
from typing import Any

from src.core.db import DEFAULT_DB_PATH, open_db


def add_parser(sub: Any) -> None:
    p = sub.add_parser("blueprint", help="Creative Blueprint one_to_one (mục 8.2, 8.5)")
    ss = p.add_subparsers(dest="blueprint_cmd", required=True)
    b = ss.add_parser("build", help="Dựng blueprint cho các video MAU_HOC")
    b.add_argument("--product-id", required=True, help="sản phẩm gắn giỏ (phải có trong bảng products)")
    b.add_argument("--video-id", default=None, help="chỉ một video; mặc định mọi video MAU_HOC")
    b.add_argument("--db", default=str(DEFAULT_DB_PATH))
    b.add_argument("--live", action="store_true", help="gọi L5 và E1 thật qua Model Gateway")
    b.add_argument("--allow-trial", action="store_true")
    a = ss.add_parser("approve", help="Duyệt blueprint (100%%, mục 16.6)")
    a.add_argument("--blueprint-id", required=True)
    a.add_argument("--by", required=True, help="id hoặc tên người duyệt (vai reviewer trong configs/team.yaml)")
    a.add_argument("--db", default=str(DEFAULT_DB_PATH))


def _candidates(conn: Any, only: str | None) -> list[tuple[str, bool]]:
    from src.evaluation.feature_extractor import storyboard_ready

    rows = conn.execute(
        "SELECT DISTINCT video_id FROM video_evals WHERE subject_type = 'scraped' AND eval_label = 'MAU_HOC' "
        "ORDER BY video_id"
    ).fetchall()
    ids = [r["video_id"] for r in rows if only is None or r["video_id"] == only]
    return [(v, storyboard_ready(conn, v)) for v in ids]


def cmd_build(args: argparse.Namespace) -> int:
    conn = open_db(args.db)
    try:
        if not args.live:
            cands = _candidates(conn, args.video_id)
            print(f"Kế hoạch: {len(cands)} video MAU_HOC cho sản phẩm {args.product_id}")
            for vid, ready in cands:
                print(f"  {vid}: {'sẵn sàng' if ready else 'chờ storyboard (PILOT-03)'}")
            print("Chế độ thử: không gọi model. Thêm --live để chạy.")
            return 0
        from src.analysis.blueprint_builder import BlueprintError, build_blueprint, build_pilot_blueprints
        from src.models.cli import block_paid_calls
        from src.models.config import load_models_config
        from src.models.gateway import ModelGateway, SourceTextLeak

        gw = ModelGateway(
            load_models_config(), conn, live=True, allow_trial=args.allow_trial, cost_guard=block_paid_calls
        )
        if args.video_id:
            try:
                bp = build_blueprint(conn, gw, args.video_id, args.product_id)
            except (BlueprintError, SourceTextLeak) as exc:
                print(f"Lỗi: {type(exc).__name__}: {exc}")
                return 2
            print(f"Đã ghi {bp.blueprint_id} (chờ duyệt 100%)")
            return 0
        results = build_pilot_blueprints(conn, gw, args.product_id)
        for r in results:
            print(f"  {r.video_id}: {r.status}" + (f" ({r.reason})" if r.reason else ""))
        return 0 if all(r.status in ("built", "exists", "waiting_storyboard") for r in results) else 1
    finally:
        conn.close()


def cmd_approve(args: argparse.Namespace) -> int:
    from src.production.approval import ApprovalError, approve_blueprint
    from src.production.review_cli import load_team

    conn = open_db(args.db)
    try:
        try:
            approve_blueprint(conn, args.blueprint_id, args.by, load_team())
        except ApprovalError as exc:
            print(f"Dừng: {exc}")
            return 2
        print(f"Đã duyệt blueprint {args.blueprint_id}")
        return 0
    finally:
        conn.close()


def run(args: argparse.Namespace) -> int:
    return {"build": cmd_build, "approve": cmd_approve}[args.blueprint_cmd](args)
