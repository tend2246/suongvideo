"""J4 – lọc cứng (mục 6.3). Dữ liệu thiếu không làm loại video: ghi cảnh báo, không đoán.

Lý do loại: `region_not_vn`, `language_not_vi`, `no_product`, `age_gt_W`, `slideshow_or_live_clip`, `no_sales_data`.
Cảnh báo: `region_unknown`, `language_unknown`, `age_unknown`, `format_unknown`, `product_gate_pending`.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any


def window_days(mode: str, profile: dict[str, Any], cfg_trend: dict[str, Any]) -> int:
    """Pilot: W = kỳ J2A (D-021); chế độ A/B: W_days của hồ sơ danh mục."""
    if mode == "pilot":
        return int(cfg_trend["j4_filter"]["pilot_age_days"])
    return int(profile["W_days"])


def hard_filter(
    items: list[dict[str, Any]],
    *,
    mode: str,
    profile: dict[str, Any],
    cfg_trend: dict[str, Any],
    now: datetime,
    n_view_snapshots: dict[str, int] | None = None,
    eval_profile: dict[str, Any] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    cfg = cfg_trend["j4_filter"]
    w = window_days(mode, profile, cfg_trend)
    now_ts = now.timestamp()
    views_count = n_view_snapshots or {}
    banned = {str(x) for x in ((eval_profile or {}).get("banned_product_ids") or [])}
    kept: list[dict[str, Any]] = []
    log: list[dict[str, Any]] = []
    for item in items:
        rec, snap = item["record"], item["snapshot"]
        vid = str(rec["video_id"])
        reasons: list[str] = []
        warnings: list[str] = []

        region = rec.get("region")
        if region is None:
            warnings.append("region_unknown")
        elif str(region).upper() != str(cfg["region"]).upper():
            reasons.append("region_not_vn")

        lang = rec.get("language")
        if lang is None:
            warnings.append("language_unknown")
        elif str(lang) not in [str(x) for x in cfg["languages"]]:
            reasons.append("language_not_vi")

        products = [str(p) for p in rec.get("product_ids") or []]
        if not products:
            reasons.append("no_product")

        posted = rec.get("posted_at")
        if posted is None:
            warnings.append("age_unknown")
        elif (now_ts - float(posted)) / 86400.0 > w:
            reasons.append("age_gt_W")

        flags = [rec.get("is_slideshow"), rec.get("is_live_clip")]
        if any(f is True for f in flags):
            reasons.append("slideshow_or_live_clip")
        elif all(f is None for f in flags):
            warnings.append("format_unknown")

        if eval_profile is None:
            warnings.append("product_gate_pending")  # cổng cấp sản phẩm của hồ sơ đánh giá: T5
        elif banned & set(products):
            reasons.append("product_banned")

        has_sales = snap.get("gmv") is not None or snap.get("units_sold") is not None
        if not has_sales and views_count.get(vid, 0) < int(cfg["min_view_snapshots"]):
            reasons.append("no_sales_data")

        entry = {"video_id": vid, "kept": not reasons, "reasons": reasons, "warnings": warnings, "W_days": w}
        log.append(entry)
        if not reasons:
            kept.append(item)
    return kept, log
