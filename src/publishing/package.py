"""Gói đăng P1 (đặc tả mục 17.7): hệ thống xuất gói, người đăng thao tác trong app và gắn giỏ (D-006)."""

from __future__ import annotations

import json
import shutil
import sqlite3
from pathlib import Path
from typing import Any

from src.production.approval import ready_for_queue
from src.publishing.queue import run_t4


class PublishError(ValueError):
    pass


def build_package(conn: sqlite3.Connection, publish_id: str, out_dir: Path, cfg: dict[str, Any]) -> dict[str, Any]:
    item = conn.execute("SELECT * FROM publish_items WHERE publish_id = ?", (publish_id,)).fetchone()
    if item is None:
        raise PublishError(f"không có publish_item {publish_id}")
    if item["status"] != "queued":
        raise PublishError(f"{publish_id} đang ở trạng thái {item['status']}, chỉ xuất gói khi queued")
    run = conn.execute("SELECT * FROM production_runs WHERE run_id = ?", (item["production_run_id"],)).fetchone()
    if not ready_for_queue(conn, run["variant_code"], t4=run_t4(conn, run["run_id"])):
        raise PublishError(f"{publish_id} chưa qua duyệt bắt buộc (mục 16.6)")
    video = Path(run["output_mp4_path"] or "")
    if not video.is_file():
        raise PublishError(f"không thấy video {video}")
    manifest: dict[str, Any] = {}
    if run["manifest_path"] and Path(run["manifest_path"]).is_file():
        manifest = json.loads(Path(run["manifest_path"]).read_text(encoding="utf-8"))
    pkg_cfg = cfg["package"]
    music = str(manifest.get("music_source") or pkg_cfg["music_source_default"])
    if music not in pkg_cfg["music_sources"]:
        music = str(pkg_cfg["music_source_default"])
    product = conn.execute("SELECT source_url FROM products WHERE product_id = ?", (item["product_id"],)).fetchone()
    package = {
        "publish_id": publish_id,
        "production_run_id": item["production_run_id"],
        "channel_id": item["channel_id"],
        "product_id": item["product_id"],
        "product_url": product["source_url"] if product else None,
        "video_file": "final.mp4",
        "caption": item["caption"],
        "hashtags": list(pkg_cfg["hashtags_default"]),
        "aigc_label_required": bool(item["aigc_label_required"]),
        "music_source": music,
        "scheduled_at": item["scheduled_at"],
        "checklist": list(pkg_cfg["checklist"]),
        "approved_by": item["approved_by"],
        "status": item["status"],
        "tiktok_video_id": None,
        "posted_at": None,
        "posted_by": None,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(video, out_dir / "final.mp4")
    (out_dir / f"publish_{publish_id}.json").write_text(
        json.dumps(package, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return package
