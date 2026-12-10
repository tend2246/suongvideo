"""J2E – nhập URL tay (nguồn D5; mục 5.9, DISC-02).

Chỉ chuẩn hóa chuỗi URL, không mở mạng. Link rút gọn (vm/vt.tiktok.com) cần mở mạng để giải nên bị từ chối:
người dùng dán URL đầy đủ dạng https://www.tiktok.com/@<user>/video/<id>.
"""

from __future__ import annotations

import re
import sqlite3
from typing import Any

from src.discovery.deduplicator import upsert_video

PROVIDER = "manual_urls"
_VIDEO_URL = re.compile(
    r"^(?:https?://)?(?:www\.|m\.)?tiktok\.com/@(?P<user>[A-Za-z0-9._-]+)/video/(?P<id>\d+)/?(?:[?#].*)?$"
)


def normalize_tiktok_url(url: str) -> tuple[str, str]:
    """URL video TikTok → (canonical_url, video_id); không hợp lệ → ValueError."""
    s = (url or "").strip()
    m = _VIDEO_URL.match(s)
    if not m:
        raise ValueError(f"không phải URL video TikTok đầy đủ: {url!r}")
    user, vid = m.group("user"), m.group("id")
    return f"https://www.tiktok.com/@{user}/video/{vid}", vid


def import_urls(conn: sqlite3.Connection, urls: list[str]) -> dict[str, Any]:
    """Tạo dòng discovered_videos cho URL mới; URL trùng (kể cả biến thể) không tạo dòng."""
    created: list[str] = []
    duplicates: list[str] = []
    invalid: list[str] = []
    for url in urls:
        try:
            canonical, vid = normalize_tiktok_url(url)
        except ValueError:
            invalid.append(url)
            continue
        record = {
            "video_id": vid,
            "canonical_url": canonical,
            "provider_name": PROVIDER,
            "source_paths": ["manual"],
            "media_rights_status": "reference_only",
            "download_status": "none",
        }
        (created if upsert_video(conn, record) else duplicates).append(vid)
    return {"created": created, "duplicates": duplicates, "invalid": invalid}
