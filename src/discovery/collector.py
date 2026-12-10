"""J2A – video theo sản phẩm (mục 5.4 biến thể pilot, 5.9).

Pilot chạy thử không mạng: đọc `data/input/pilot_videos_fastmoss.csv` (xuất từ `product_video_list` kỳ 90 ngày,
sắp theo `window_gmv`, ngày 10/12/2026). Chạy thật: provider FastMoss (`list_product_videos`, T2).
Trường CSV không có (vùng, người theo dõi, lượt lưu) để None, không đoán.
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

from src.discovery.normalizer import PROVIDER, _ad_gmv, _hashtags, to_int
from src.discovery.sources import fastmoss_cfg


def _bool01(v: str | None) -> bool | None:
    if v is None or v == "":
        return None
    return v.strip() in ("1", "true", "True")


def load_pilot_videos(
    csv_path: Path,
    target_product_id: str,
    observed_at: str,
    raw_ref: str | None = None,
    window_days: int | None = None,
) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    out: list[tuple[dict[str, Any], dict[str, Any]]] = []
    with Path(csv_path).open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            vid = str(row["video_id"])
            pid = str(row["product_id"])
            is_ad = _bool01(row.get("is_ad"))
            gmv = to_int(row.get("window_gmv_90d"))
            record = {
                "video_id": vid,
                "canonical_url": row.get("tiktok_url") or None,
                "provider_name": PROVIDER,
                "creator_id": row.get("creator_uid") or None,
                "creator_name": row.get("creator_handle") or None,
                "follower_count": None,
                "caption": row.get("caption_text") or None,
                "hashtags": _hashtags(row.get("caption_text")),
                "product_ids": [pid],
                "duration_sec": to_int(row.get("duration_s")),
                "posted_at": to_int(row.get("published_at")),
                "region": None,  # CSV không có cột vùng
                "is_ad": is_ad,
                "is_brand_official": _bool01(row.get("nghi_brand_official")),  # Q-008: chỉ gắn nhãn
                "source_updated_at": None,
                "source_paths": ["product"],
                "is_equivalent": pid != str(target_product_id),  # D-022
                "media_rights_status": "reference_only",
                "download_status": "none",
                "linked_prices": [],
            }
            snapshot = {
                "video_id": vid,
                "observed_at": observed_at,
                "window_days": window_days if window_days is not None else int(fastmoss_cfg()["pilot_period_days"]),
                "gmv": gmv,
                "orders": None,  # Q-001
                "units_sold": to_int(row.get("window_units_90d")),
                "views": to_int(row.get("play_count")),
                "likes": to_int(row.get("like_count")),
                "comments": to_int(row.get("comment_count")),
                "shares": to_int(row.get("share_count")),
                "saves": None,
                "followers": None,
                "ad_flag": is_ad,
                "ad_gmv": _ad_gmv(is_ad, gmv),  # D-023
                "provider": PROVIDER,
                "call_type": "list",
                "raw_ref": raw_ref,
                "source_updated_at": None,
            }
            out.append((record, snapshot))
    return out


def check_pilot_product(snapshots_of_target: list[dict[str, Any]], min_videos: int = 10) -> dict[str, Any]:
    """Mục 5.4: sản phẩm pilot phải có ≥ 10 video trong danh sách 90 ngày; thiếu thì báo, không mở rộng."""
    n = len(snapshots_of_target)
    return {"ok": n >= min_videos, "n_videos": n}
