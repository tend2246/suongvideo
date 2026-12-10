"""J1 – chuẩn hóa mặt hàng và hồ sơ danh mục (mục 4.6)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from src.discovery.sources import REPO_ROOT

DEFAULT_PROFILES_DIR = REPO_ROOT / "configs" / "category_profiles"


def load_category_profile(category_id: str, root: Path = DEFAULT_PROFILES_DIR) -> dict[str, Any]:
    path = Path(root) / f"{category_id}.yaml"
    if not path.is_file():
        raise FileNotFoundError(f"chưa có hồ sơ danh mục {category_id} ({path})")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    profile = data.get("category_profile") if isinstance(data, dict) else None
    if not isinstance(profile, dict):
        raise ValueError(f"{path}: thiếu khối category_profile")
    return profile


def price_band(price: float | None, peer_prices: list[float], cfg: dict[str, Any]) -> str | None:
    """Phân vị giá trong danh mục: P0-33 | P33-66 | P66-100. Mẫu quá nhỏ hoặc thiếu giá → None."""
    peers = [float(p) for p in peer_prices if p is not None]
    if price is None or len(peers) < int(cfg["j1_product"]["price_band_min_sample"]):
        return None
    pct = 100.0 * sum(1 for p in peers if p <= float(price)) / len(peers)
    if pct <= 100 / 3:
        return "P0-33"
    if pct <= 200 / 3:
        return "P33-66"
    return "P66-100"


def _to_int(v: Any) -> int | None:
    try:
        return None if v in (None, "") else int(float(v))
    except (TypeError, ValueError):
        return None


def build_product_context(
    product_row: dict[str, Any],
    fastmoss_row: dict[str, Any] | None,
    profile: dict[str, Any],
    peer_prices: list[float],
    cfg: dict[str, Any],
) -> dict[str, Any]:
    fm = fastmoss_row or {}
    price_min = _to_int(fm.get("gia_tu_dong"))
    return {
        "product_id": str(product_row["product_id"]),
        "product_name": product_row.get("product_name"),
        "shop_id": product_row.get("shop_id"),
        "nhom_hang": product_row.get("nhom_hang"),
        "category_id": str(profile["category_id"]),
        "category_level": int(profile["category_level"]),
        "product_category_l3_id": str(fm["category_l3_id"]) if fm.get("category_l3_id") else None,
        "price_min_vnd": price_min,
        "price_max_vnd": _to_int(fm.get("gia_den_dong")),
        "price_band": price_band(price_min, peer_prices, cfg),
        "has_footage": product_row.get("has_footage"),
        "shop_owned": product_row.get("shop_owned"),
        "axes": {k: product_row.get(k) or None for k in ("T1", "T2", "T3", "T4")},
        "eval_profile_id": profile.get("eval_profile_id"),
        "eval_profile_status": profile.get("eval_profile_status"),
    }
