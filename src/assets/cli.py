"""Nhóm lệnh `assets` (mục 21): nạp footage có quyền vào pool Pipeline A. Mặc định chỉ in kế hoạch; `--live` gọi V1."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from src.assets import channel_fetch
from src.assets.pool_indexer import RightsError, RightsInfo, index_asset, register_asset
from src.core.db import DEFAULT_DB_PATH, open_db
from src.core.schemas import PRODUCTION_RIGHTS
from src.production.config import load_production_config


def add_parser(sub: Any) -> None:
    p = sub.add_parser("assets", help="Footage pool cho Pipeline A (mục 9.1–9.3)")
    ss = p.add_subparsers(dest="assets_cmd", required=True)
    i = ss.add_parser("index", help="Đăng ký quyền và nạp một file footage vào pool")
    i.add_argument("--product-id", required=True)
    i.add_argument("--file", required=True, help="file footage (owned, licensed hoặc shop_owned)")
    i.add_argument("--rights-file", required=True, help="JSON các trường quyền mục 9.3")
    i.add_argument("--db", default=str(DEFAULT_DB_PATH))
    i.add_argument("--live", action="store_true", help="đăng ký asset và gọi V1 thật qua Model Gateway")
    i.add_argument("--allow-trial", action="store_true")
    i.add_argument("--no-face", action="store_true", help="loại cảnh có mặt người (theo tag V1)")
    channel_fetch.add_parser(ss)


def cmd_index(args: argparse.Namespace) -> int:
    path = Path(args.file)
    try:
        rights = RightsInfo.model_validate(json.loads(Path(args.rights_file).read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError, ValidationError) as exc:
        print(f"Lỗi file quyền: {exc}")
        return 2
    if rights.rights_status not in PRODUCTION_RIGHTS:
        print(
            f"Từ chối: quyền '{rights.rights_status}' không được vào production pool (mục 9.3); "
            f"chỉ nhận {sorted(PRODUCTION_RIGHTS)}"
        )
        return 2
    if not args.live:
        print(f"Kế hoạch: đăng ký {path.name} cho sản phẩm {args.product_id} (quyền {rights.rights_status}),")
        print("  tách cảnh bằng ffmpeg, đo chất lượng, gắn tag V1 cho từng clip.")
        print("Chế độ thử: chưa ghi DB, chưa gọi model. Thêm --live để chạy.")
        return 0
    from src.models.cli import block_paid_calls
    from src.models.config import load_models_config
    from src.models.gateway import ModelGateway

    conn = open_db(args.db)
    try:
        try:
            asset_id = register_asset(conn, path, args.product_id, rights)
        except RightsError as exc:
            print(f"Từ chối: {exc}")
            return 2
        gw = ModelGateway(
            load_models_config(), conn, live=True, allow_trial=args.allow_trial, cost_guard=block_paid_calls
        )
        ids = index_asset(conn, asset_id, gw, load_production_config(), reject_faces=args.no_face)
        counts: dict[str, int] = {}
        for cid in ids:
            row = conn.execute("SELECT review_status FROM clips WHERE clip_id = ?", (cid,)).fetchone()
            counts[row["review_status"]] = counts.get(row["review_status"], 0) + 1
        print(f"Đã nạp {asset_id}: {len(ids)} clip {counts}")
        return 0
    finally:
        conn.close()


def run(args: argparse.Namespace) -> int:
    return {"index": cmd_index, "fetch": channel_fetch.cmd_fetch}[args.assets_cmd](args)
