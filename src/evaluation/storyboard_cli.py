"""Nhóm lệnh `storyboard` (mục 21 nhóm 20): draft (dự phòng của người vận hành) và approve."""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from src.core.db import DEFAULT_DB_PATH, open_db
from src.discovery.sources import REPO_ROOT
from src.evaluation.eval_config import load_eval_config
from src.evaluation.storyboard_draft import approve_storyboard, draft_storyboard


def _default_dir() -> str:
    return str(REPO_ROOT / load_eval_config()["j8a"]["storyboard_dir"])


def add_parser(sub: Any) -> None:
    p = sub.add_parser("storyboard", help="Storyboard của người vận hành khi không tải được video (mục 7.3)")
    ss = p.add_subparsers(dest="storyboard_cmd", required=True)
    d = ss.add_parser("draft", help="L2 điền mẫu storyboard từ phần mô tả")
    d.add_argument("--video-id", required=True)
    g = d.add_mutually_exclusive_group(required=True)
    g.add_argument("--notes", help="file mô tả bằng chữ")
    g.add_argument("--audio", help="file ghi âm mô tả (S1 chuyển chữ)")
    d.add_argument("--db", default=str(DEFAULT_DB_PATH))
    d.add_argument("--storyboard-dir", default=None)
    d.add_argument("--live", action="store_true", help="gọi model thật qua Model Gateway")
    d.add_argument("--allow-trial", action="store_true")
    a = ss.add_parser("approve", help="Người vận hành duyệt bản nháp")
    a.add_argument("--video-id", required=True)
    a.add_argument("--by", required=True)
    a.add_argument("--storyboard-dir", default=None)


def cmd_draft(args: argparse.Namespace) -> int:
    sdir = Path(args.storyboard_dir or _default_dir())
    src = args.notes or args.audio
    if not args.live:
        print(f"Kế hoạch: L2 điền storyboard cho {args.video_id} từ {src} → {sdir / (args.video_id + '.draft.json')}")
        print("Chế độ thử: không gọi model. Thêm --live để chạy.")
        return 0
    from src.models.cli import block_paid_calls
    from src.models.config import load_models_config
    from src.models.gateway import ModelGateway

    conn = open_db(args.db)
    try:
        gw = ModelGateway(
            load_models_config(), conn, live=True, allow_trial=args.allow_trial, cost_guard=block_paid_calls
        )
        notes = Path(args.notes).read_text(encoding="utf-8") if args.notes else None
        draft = draft_storyboard(
            conn,
            gw,
            args.video_id,
            notes_text=notes,
            audio_path=Path(args.audio) if args.audio else None,
            storyboard_dir=sdir,
            cfg=load_eval_config(),
        )
    finally:
        conn.close()
    print(f"Đã ghi bản nháp: {sdir / (args.video_id + '.draft.json')} ({len(draft.get('storyboard') or [])} cảnh)")
    if draft.get("review_flags"):
        print(f"Cần duyệt: {len(draft['review_flags'])} trường bị xóa vì trùng lời thoại nguồn")
    return 0


def cmd_approve(args: argparse.Namespace) -> int:
    sdir = Path(args.storyboard_dir or _default_dir())
    try:
        approve_storyboard(args.video_id, by=args.by, storyboard_dir=sdir, now=datetime.now(UTC))
    except (FileNotFoundError, ValueError) as exc:
        print(f"Lỗi: {exc}")
        return 2
    print(f"Đã duyệt: {sdir / (args.video_id + '.approved.json')}")
    return 0


def run(args: argparse.Namespace) -> int:
    return {"draft": cmd_draft, "approve": cmd_approve}[args.storyboard_cmd](args)
