"""Ghi bảng `products` từ dữ liệu sản phẩm D1/D5 (mục 18.1). Số liệu thiếu để null, không nội suy."""

from __future__ import annotations

import csv
import json
import sqlite3
from pathlib import Path
from typing import Any


def upsert_product(
    conn: sqlite3.Connection,
    *,
    product_id: str,
    sku_code: str,
    product_name: str,
    category_path: list[str] | None = None,
    profile: dict[str, Any] | None = None,
    source_url: str | None = None,
    brand: str | None = None,
) -> None:
    conn.execute(
        "INSERT INTO products (product_id, sku_code, product_name, brand, category_path_json, source_url, "
        "product_profile_json) VALUES (?, ?, ?, ?, ?, ?, ?) "
        "ON CONFLICT(product_id) DO UPDATE SET sku_code = excluded.sku_code, product_name = excluded.product_name, "
        "brand = COALESCE(excluded.brand, brand), category_path_json = COALESCE(excluded.category_path_json, "
        "category_path_json), source_url = COALESCE(excluded.source_url, source_url), "
        "product_profile_json = excluded.product_profile_json, updated_at = CURRENT_TIMESTAMP",
        (
            product_id,
            sku_code,
            product_name,
            brand,
            json.dumps(category_path, ensure_ascii=False) if category_path else None,
            source_url,
            json.dumps(profile or {}, ensure_ascii=False),
        ),
    )
    conn.commit()


def _num(value: str | None) -> float | None:
    if value is None or value.strip() == "":
        return None
    try:
        return float(value)
    except ValueError:
        return None


def load_pilot_products(conn: sqlite3.Connection, csv_path: Path, *, only: set[str] | None = None) -> list[str]:
    """Nạp data/input/pilot_products_fastmoss.csv vào `products`: `product_name` = tên đầy đủ (title_ngan),
    `sku_code` = tên ngắn của shop. Cột trống → null."""
    loaded: list[str] = []
    with Path(csv_path).open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            pid = row["product_id"]
            if only is not None and pid not in only:
                continue
            profile = {
                "seller_shop_id": row.get("seller_shop_id") or None,
                "seller_shop_name": row.get("seller_shop_name") or None,
                "price_min_vnd": _num(row.get("gia_tu_dong")),
                "price_max_vnd": _num(row.get("gia_den_dong")),
                "commission_pct": _num(row.get("hoa_hong_pct")),
                "rating": _num(row.get("rating")),
                "reviews": _num(row.get("reviews")),
                "category_l3_id": row.get("category_l3_id") or None,
                "fetched_at": row.get("fetched_at") or None,
            }
            upsert_product(
                conn,
                product_id=pid,
                sku_code=row["product_name"],
                product_name=(row.get("title_ngan") or row["product_name"]).strip(),
                category_path=[row["category_l3_name"]] if row.get("category_l3_name") else None,
                profile=profile,
            )
            loaded.append(pid)
    return loaded
