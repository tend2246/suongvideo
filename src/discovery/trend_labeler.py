"""J7 – danh sách đầu ra (mục 6.6, 6.7; D-024).

Chế độ A pilot: danh sách sơ bộ theo sản phẩm `shortlist_product_<product_id>.json`, K = 10, `xac_nhan = false`,
sắp theo GMV cộng dồn của kỳ J2A (S-013), ưu tiên relevance class direct → equivalent → category → format.
Không phải Top Trend: Top Trend = RISING ∪ WINNER, cần ≥ 2 lần đo (TREND-01). Loại REPOST (TREND-02),
video trượt J4 và `irrelevant`.
"""

from __future__ import annotations

from typing import Any

CLASS_ORDER = ["direct_match", "equivalent_match", "category_match", "format_match"]
TOP_TREND_LABELS = {"RISING", "WINNER"}


def build_product_shortlist(videos: list[dict[str, Any]], n: int) -> list[dict[str, Any]]:
    eligible = [
        v
        for v in videos
        if v.get("trend_label") != "REPOST" and v.get("kept", True) and v.get("relevance_class") in CLASS_ORDER
    ]
    eligible.sort(
        key=lambda v: (
            CLASS_ORDER.index(v["relevance_class"]),
            v.get("gmv") is None,
            -(float(v.get("gmv") or 0)),
            str(v["video_id"]),
        )
    )
    out: list[dict[str, Any]] = []
    for v in eligible[:n]:
        item = dict(v)
        item["xac_nhan"] = False
        item["reason"] = f"{v['relevance_class']} + {v.get('trend_label') or 'NONE'}, sơ bộ theo GMV kỳ J2A"
        out.append(item)
    return out


def build_top_trend(videos: list[dict[str, Any]], n: int) -> list[dict[str, Any]]:
    """Top Trend = RISING ∪ WINNER (cần J6 và ≥ 2 lần đo); không bao giờ có REPOST."""
    return [v for v in build_product_shortlist(videos, len(videos)) if v.get("trend_label") in TOP_TREND_LABELS][:n]
