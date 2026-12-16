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


def _similar_already_out(conn: sqlite3.Connection, item: sqlite3.Row) -> str | None:
    """publish_id của một video giống video này đã đăng hoặc đã xuất gói cho người đăng (mục 17.6)."""
    mine = set(json.loads(item["duplicate_check_json"] or "{}").get("similar_queued") or [])
    for r in conn.execute(
        "SELECT publish_id, status, duplicate_check_json FROM publish_items "
        "WHERE publish_id != ? AND status IN ('queued', 'posted') ORDER BY publish_id",
        (item["publish_id"],),
    ).fetchall():
        other = json.loads(r["duplicate_check_json"] or "{}")
        similar = r["publish_id"] in mine or item["publish_id"] in (other.get("similar_queued") or [])
        if similar and (r["status"] == "posted" or other.get("packaged")):
            return str(r["publish_id"])
    return None


def build_package(conn: sqlite3.Connection, publish_id: str, out_dir: Path, cfg: dict[str, Any]) -> dict[str, Any]:
    item = conn.execute("SELECT * FROM publish_items WHERE publish_id = ?", (publish_id,)).fetchone()
    if item is None:
        raise PublishError(f"không có publish_item {publish_id}")
    if item["status"] != "queued":
        raise PublishError(f"{publish_id} đang ở trạng thái {item['status']}, chỉ xuất gói khi queued")
    run = conn.execute("SELECT * FROM production_runs WHERE run_id = ?", (item["production_run_id"],)).fetchone()
    if not ready_for_queue(conn, run["variant_code"], t4=run_t4(conn, run["run_id"])):
        raise PublishError(f"{publish_id} chưa qua duyệt bắt buộc (mục 16.6)")
    twin = _similar_already_out(conn, item)
    if twin:
        raise PublishError(f"own_video_similar: {publish_id} giống {twin} đã đăng hoặc đã xuất gói (mục 17.6)")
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
    check = json.loads(item["duplicate_check_json"] or "{}")
    conn.execute(
        "UPDATE publish_items SET duplicate_check_json = ? WHERE publish_id = ?",
        (json.dumps({**check, "packaged": True}, ensure_ascii=False), publish_id),
    )
    conn.commit()
    return package
