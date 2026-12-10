"""Gán relevance class theo đường thu thập trước, rồi mới dùng điểm (mục 6.2; RANK-02; D-022)."""

from __future__ import annotations

from typing import Any

from src.discovery.scoring_config import load_trend_scoring


def classify_relevance(
    record: dict[str, Any], target_product_id: str, cfg_trend: dict[str, Any] | None = None
) -> tuple[str, float | None]:
    cfg_trend = cfg_trend if cfg_trend is not None else load_trend_scoring()
    threshold = (cfg_trend.get("relevance") or {}).get("irrelevant_below")
    score = record.get("relevance_score")
    if str(target_product_id) in [str(p) for p in record.get("product_ids") or []]:
        return "direct_match", score
    if record.get("is_equivalent"):
        return "equivalent_match", score
    paths = record.get("source_paths") or []
    if "category" in paths:
        return "category_match", score
    if score is not None and threshold is not None and float(score) < float(threshold):
        return "irrelevant", float(score)
    return "format_match", score
