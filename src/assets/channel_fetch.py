"""Tải video của kênh TikTok mà chủ kênh đã đồng ý cho dùng làm footage (D-060, ngoại lệ của D-002).

- Chỉ tải link trong CSV, mọi link phải thuộc kênh khai ở `--channel`; bắt buộc ghi bằng chứng đồng ý (`--permission`).
- Tải qua `reference_fetcher.fetch_batch`: cùng giãn cách, trần/ngày (tính chung với video tham khảo trong `--db`),
  bị chặn thì dừng. File nằm trong `assets/`, không vào `data/reference_cache/` hay `discovered_videos` của `--db`.
- Đăng ký asset `licensed` rồi nạp vào pool với bộ lọc mặt người luôn bật.
"""

from __future__ import annotations

import argparse
import csv
import sqlite3
import time
from collections.abc import Callable
from datetime import UTC, datetime
from importlib.util import find_spec
from pathlib import Path
from typing import Any

from src.assets.pool_indexer import RightsInfo, index_asset, register_asset
from src.assets.short_links import resolve_csv
from src.core.db import DEFAULT_DB_PATH, open_db
from src.discovery import reference_fetcher as rf
from src.discovery.manual_import import normalize_tiktok_url
from src.discovery.sources import REPO_ROOT
from src.production.config import load_production_config

LEDGER_NAME = "downloads.db"  # sổ tải riêng của từng kênh, nằm cạnh file video
Indexer = Callable[[sqlite3.Connection, str, bool], int]


def add_parser(sub: Any) -> None:
    f = sub.add_parser("fetch", help="Tải video của kênh đã được chủ kênh đồng ý, lọc mặt người, nạp vào pool (D-060)")
    f.add_argument("--csv", default=None, type=Path, help="CSV có cột tiktok_url (không cần khi --index-only)")
    mode = f.add_mutually_exclusive_group()
    mode.add_argument("--download-only", action="store_true", help="chỉ tải, chưa lọc (máy không có GPU) (D-062)")
    mode.add_argument("--index-only", action="store_true", help="chỉ lọc và nạp video đã tải sẵn (Colab) (D-062)")
    f.add_argument("--channel", required=True, help="tên kênh, ví dụ @tainghehovan")
    f.add_argument("--permission", required=True, help="bằng chứng chủ kênh đồng ý: tin nhắn, ngày, nơi lưu")
    f.add_argument("--product-id", required=True)
    f.add_argument("--product-name", default=None)
    f.add_argument("--db", default=str(DEFAULT_DB_PATH))
    f.add_argument("--assets-dir", default=str(REPO_ROOT / "assets"))
    f.add_argument("--top", type=int, default=10)
    f.add_argument("--live", action="store_true", help="tải thật và chạy V1 thật")
    f.add_argument("--allow-trial", action="store_true")


def index_without_faces(conn: sqlite3.Connection, asset_id: str, allow_trial: bool) -> int:
    from src.models.cli import block_paid_calls
    from src.models.config import load_models_config
    from src.models.gateway import ModelGateway

    gw = ModelGateway(load_models_config(), conn, live=True, allow_trial=allow_trial, cost_guard=block_paid_calls)
    return len(index_asset(conn, asset_id, gw, load_production_config(), reject_faces=True))


def _check_links(path: Path, channel: str) -> None:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if "tiktok_url" not in (reader.fieldnames or []):
            raise ValueError("CSV thiếu cột tiktok_url")
        for row in reader:
            canonical, _ = normalize_tiktok_url(row["tiktok_url"] or "")
            user = canonical.split("/@", 1)[1].split("/", 1)[0]
            if user.lower() != channel.lower():
                raise ValueError(f"Dòng {reader.line_num}: link của @{user}, không phải kênh @{channel}")


def _check_ledger(ledger: sqlite3.Connection, channel: str) -> None:
    rows = ledger.execute("SELECT canonical_url FROM discovered_videos WHERE download_status = 'fetched'").fetchall()
    for row in rows:
        user = str(row["canonical_url"]).split("/@", 1)[-1].split("/", 1)[0]
        if user.lower() != channel.lower():
            raise ValueError(f"Thư mục có video của @{user}, không phải kênh @{channel}")


def _index_only(args: argparse.Namespace, channel: str, folder: Path, indexer: Indexer) -> int:
    ledger_path = folder / LEDGER_NAME
    if not ledger_path.is_file():
        print(f"Dừng: chưa có video đã tải trong {folder}. Chạy `make footage-download ...` ở máy của bạn trước.")
        return 2
    ledger = open_db(ledger_path)
    try:
        _check_ledger(ledger, channel)
        if not args.live:
            print("Chế độ thử: không chạy model. Thêm --live để lọc và nạp thật.")
            return 0
        _register_and_index(args, channel, folder, ledger, indexer)
        return 0
    except ValueError as exc:
        print(f"Dừng: {exc}")
        return 2
    finally:
        ledger.close()


def _fetched_today_in(db: Path) -> int:
    if not db.is_file():
        return 0
    conn = open_db(db)
    try:
        return rf._fetched_today(conn, datetime.now(UTC).strftime("%Y-%m-%d"))
    finally:
        conn.close()


def _register_and_index(
    args: argparse.Namespace, channel: str, folder: Path, ledger: sqlite3.Connection, indexer: Indexer
) -> None:
    rows = ledger.execute(
        "SELECT video_id, canonical_url, media_fetched_at FROM discovered_videos "
        "WHERE download_status = 'fetched' ORDER BY video_id"
    ).fetchall()
    conn = open_db(args.db)
    try:
        conn.execute(
            "INSERT OR IGNORE INTO products (product_id, sku_code, product_name, product_profile_json) "
            "VALUES (?, ?, ?, '{}')",
            (args.product_id, args.product_id, args.product_name or args.product_id),
        )
        conn.commit()
        for row in rows:
            files = sorted((folder / row["video_id"]).glob("*.mp4"))
            if not files:
                continue
            rights = RightsInfo(
                source_type="tiktok_channel",
                owner=f"@{channel}",
                license_type="owner_permission",
                permission_reference=f"{args.permission.strip()} | {row['canonical_url']}",
                captured_at=str(row["media_fetched_at"])[:10],
                allowed_usage=["organic_video"],
                rights_status="licensed",
            )
            asset_id = register_asset(conn, files[0], args.product_id, rights)
            kept = indexer(conn, asset_id, args.allow_trial)
            print(f"[footage] {row['video_id']}: đã kiểm {kept} cảnh")
        counts = conn.execute(
            "SELECT review_status, COUNT(*) AS n FROM clips WHERE product_id = ? GROUP BY review_status",
            (args.product_id,),
        ).fetchall()
        summary = {r["review_status"]: r["n"] for r in counts}
        print(f"[footage] Kho cảnh của {args.product_id}: {summary} (reject gồm cảnh có mặt người hoặc hình kém)")
    finally:
        conn.close()


def cmd_fetch(
    args: argparse.Namespace,
    *,
    downloader: rf.Downloader | None = None,
    indexer: Indexer = index_without_faces,
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    channel = args.channel.strip().lstrip("@")
    folder = Path(args.assets_dir).resolve() / args.product_id / channel
    ledger_path = folder / LEDGER_NAME
    try:
        if not args.permission.strip():
            raise ValueError("--permission không được rỗng: ghi chủ kênh đồng ý ở đâu, ngày nào (D-060)")
        if not channel:
            raise ValueError("--channel không được rỗng")
        if not args.index_only:
            if args.csv is None:
                raise ValueError("Thiếu --csv")
            if args.live:
                resolve_csv(args.csv, interval=float(rf.fetcher_cfg()["min_interval_sec"]), sleep=sleep)
            _check_links(args.csv, channel)
        if args.live and not args.index_only and downloader is None and find_spec("videodl") is None:
            raise ValueError("Cần cài videodl bằng uv sync --extra videodl")
    except (ValueError, OSError, csv.Error) as exc:
        print(f"Dừng: {exc}")
        return 2

    if args.index_only:
        return _index_only(args, channel, folder, indexer)

    if args.live:
        folder.mkdir(parents=True, exist_ok=True)
    ledger = open_db(ledger_path if args.live or ledger_path.is_file() else ":memory:")
    try:
        videos = rf.select_csv(ledger, args.csv, product=None, top=args.top, live=args.live)
        print(f"{len(videos)} video của @{channel} sẽ tải vào {folder}")
        for v in videos:
            print(f"  {v['url']}")
        if not args.live:
            print("Chế độ thử: không tải. Thêm --live để tải thật.")
            return 0
        cfg = dict(rf.fetcher_cfg())
        cfg["max_videos_per_day"] = max(0, int(cfg["max_videos_per_day"]) - _fetched_today_in(Path(args.db)))
        report = rf.fetch_batch(
            ledger,
            videos,
            downloader or rf.VideoDLDownloader(),
            cfg=cfg,
            cache_dir=folder,
            sleep=sleep,
            clock=time.monotonic,
        )
        for key in ("fetched", "blocked", "failed", "skipped_daily_cap", "not_attempted"):
            print(f"{key}: {len(report[key])} {report[key]}")
        if not args.download_only:
            _register_and_index(args, channel, folder, ledger, indexer)
        return 1 if report["blocked"] or report["failed"] else 0
    finally:
        ledger.close()
