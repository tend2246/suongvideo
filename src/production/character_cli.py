"""Nhóm lệnh `character` (mục 9.4; D-048): nạp Character Bible do người vận hành cung cấp và ghi người duyệt."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from src.core.db import DEFAULT_DB_PATH, open_db
from src.production.character import (
    IdentityLocked,
    approve_character,
    load_bible,
    register_character,
)


def add_parser(sub: Any) -> None:
    p = sub.add_parser("character", help="Character Bible của Pipeline B (mục 9.4)")
    ss = p.add_subparsers(dest="character_cmd", required=True)
    r = ss.add_parser("register", help="nạp file bible YAML và ảnh tham chiếu")
    r.add_argument("--bible", required=True)
    r.add_argument("--db", default=str(DEFAULT_DB_PATH))
    r.add_argument(
        "--base-dir", default=None, help="thư mục gốc của đường dẫn ảnh tương đối (mặc định: cạnh file bible)"
    )
    a = ss.add_parser("approve", help="ghi approved_by sau khi người duyệt xem ảnh, trang phục, tư thế")
    a.add_argument("--character-id", required=True)
    a.add_argument("--by", required=True)
    a.add_argument("--db", default=str(DEFAULT_DB_PATH))


def run(args: argparse.Namespace) -> int:
    conn = open_db(args.db)
    try:
        if args.character_cmd == "register":
            bible_path = Path(args.bible)
            base = Path(args.base_dir) if args.base_dir else bible_path.parent
            try:
                bible = load_bible(bible_path)
                cid = register_character(conn, bible, base_dir=base)
            except (OSError, ValidationError, ValueError, IdentityLocked) as exc:
                print(f"Lỗi nạp nhân vật: {exc}")
                return 2
            print(f"Đã nạp nhân vật {cid} (chưa duyệt; chạy `character approve` sau khi xem ảnh).")
            return 0
        try:
            approve_character(conn, args.character_id, args.by)
        except KeyError as exc:
            print(f"Lỗi: {exc}")
            return 2
        print(f"Đã duyệt nhân vật {args.character_id} bởi {args.by}.")
        return 0
    finally:
        conn.close()
