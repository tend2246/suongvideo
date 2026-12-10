"""Khử trùng theo video_id và gộp bản ghi (mục 5.7 bước 1–2; DISC-03).

Gom cụm reup (J3) làm ở T3. Ở đây chỉ: cùng video_id → một dòng discovered_videos, gộp `source_paths`,
giữ `first_seen_at`, cập nhật `last_seen_at`, không ghi đè giá trị đã có bằng None.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from src.discovery.timeutil import epoch_to_iso, utc_now_iso

# trường record → cột discovered_videos (giá trị vô hướng)
_SCALAR = {
    "canonical_url": "canonical_url",
    "creator_id": "creator_id",
    "creator_name": "creator_name",
    "follower_count": "follower_count",
    "caption": "caption",
    "category_id": "category_id",
    "category_level": "category_level",
    "sound_id": "sound_id",
    "duration_sec": "duration_sec",
    "region": "region",
    "language": "language",
    "access_status": "access_status",
}
# trường danh sách → cột *_json, gộp không lặp
_LISTS = {
    "source_paths": "source_paths_json",
    "product_ids": "product_ids_json",
    "hashtags": "hashtags_json",
    "mentioned_products": "mentioned_products_json",
}


def _bool_int(v: Any) -> int | None:
    return None if v is None else int(bool(v))


def _merge_list(old_json: str | None, new: list[Any] | None) -> list[Any]:
    merged: list[Any] = list(json.loads(old_json)) if old_json else []
    for x in new or []:
        if x not in merged:
            merged.append(x)
    return merged


def _row_values(record: dict[str, Any]) -> dict[str, Any]:
    vals: dict[str, Any] = {col: record.get(key) for key, col in _SCALAR.items()}
    vals["posted_at"] = epoch_to_iso(record["posted_at"]) if isinstance(record.get("posted_at"), int) else None
    if isinstance(record.get("posted_at"), str):
        vals["posted_at"] = record["posted_at"]
    vals["source_updated_at"] = record.get("source_updated_at")  # epoch giây, như snapshot
    vals["is_ad"] = _bool_int(record.get("is_ad"))
    vals["is_brand_official"] = _bool_int(record.get("is_brand_official"))
    vals["media_rights_status"] = record.get("media_rights_status")
    vals["download_status"] = record.get("download_status")
    return vals


def upsert_video(conn: sqlite3.Connection, record: dict[str, Any]) -> bool:
    """Ghi video record; True nếu tạo dòng mới."""
    video_id = record.get("video_id")
    if not video_id:
        raise ValueError("record thiếu video_id")
    now = utc_now_iso()
    vals = _row_values(record)
    row = conn.execute("SELECT * FROM discovered_videos WHERE video_id = ?", (video_id,)).fetchone()
    if row is None:
        if not vals.get("canonical_url"):
            raise ValueError(f"video {video_id}: thiếu canonical_url")
        cols: dict[str, Any] = {k: v for k, v in vals.items() if v is not None}
        cols["video_id"] = video_id
        cols["provider_name"] = record.get("provider_name")
        for key, col in _LISTS.items():
            cols[col] = json.dumps(_merge_list(None, record.get(key)), ensure_ascii=False)
        # D-002, mục 5.8: video tham khảo luôn bắt đầu ở reference_only; đổi quyền chỉ qua rights guard
        cols["media_rights_status"] = "reference_only"
        cols["first_seen_at"] = now
        cols["last_seen_at"] = now
        names = ", ".join(cols)
        marks = ", ".join("?" for _ in cols)
        conn.execute(f"INSERT INTO discovered_videos ({names}) VALUES ({marks})", list(cols.values()))
        conn.commit()
        return True

    updates: dict[str, Any] = {}
    for col, v in vals.items():
        if v is None:
            continue  # không ghi đè giá trị có sẵn bằng None
        if col == "is_brand_official":
            v = max(int(row[col] or 0), v)
        if col in ("media_rights_status", "download_status") and row[col] is not None:
            continue  # trạng thái quyền và tải do rights guard và reference_fetcher quản lý
        updates[col] = v
    if row["provider_name"] is None and record.get("provider_name"):
        updates["provider_name"] = record["provider_name"]
    for key, col in _LISTS.items():
        if record.get(key):
            updates[col] = json.dumps(_merge_list(row[col], record.get(key)), ensure_ascii=False)
    updates["last_seen_at"] = now
    sets = ", ".join(f"{c} = ?" for c in updates)
    conn.execute(f"UPDATE discovered_videos SET {sets} WHERE video_id = ?", [*updates.values(), video_id])
    conn.commit()
    return False
