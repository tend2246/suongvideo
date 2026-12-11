"""Nạp sản phẩm pilot vào bảng `products` (mục 18.1; D-019, D-036). Dữ liệu: CSV thật data/input/."""

from __future__ import annotations

import json

from src.core.db import open_db
from src.discovery.product_store import load_pilot_products, upsert_product
from src.evaluation.anti_copy import allowed_phrases
from tests.j8a_fake_data import PILOT_PRODUCT, ROOT

CSV = ROOT / "data" / "input" / "pilot_products_fastmoss.csv"


def test_load_pilot_products_real_csv() -> None:
    conn = open_db(":memory:")
    ids = load_pilot_products(conn, CSV)
    assert PILOT_PRODUCT in ids and len(ids) == len(set(ids))
    row = conn.execute("SELECT * FROM products WHERE product_id = ?", (PILOT_PRODUCT,)).fetchone()
    assert row["product_name"].startswith("Quạt tản nhiệt điện thoại sò lạnh")
    assert row["sku_code"] == "K50/K51/K52 IMENSO"
    assert json.loads(row["category_path_json"]) == ["Cables, Chargers & Adapters"]
    profile = json.loads(row["product_profile_json"])
    assert profile["seller_shop_name"] == "IMENSO&XOOXI" and profile["price_min_vnd"] == 99000.0


def test_loaded_names_feed_anti_copy_allow_list() -> None:
    """D-036: tên sản phẩm và danh mục trong DB là cụm được phép."""
    conn = open_db(":memory:")
    load_pilot_products(conn, CSV, only={PILOT_PRODUCT})
    phrases = allowed_phrases(conn, [])
    assert any(p.startswith("Quạt tản nhiệt điện thoại sò lạnh") for p in phrases)
    assert "Cables, Chargers & Adapters" in phrases


def test_upsert_is_idempotent_and_keeps_missing_as_null() -> None:
    conn = open_db(":memory:")
    for _ in range(2):
        upsert_product(conn, product_id="p1", sku_code="S", product_name="Tên")
    assert conn.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 1
    row = conn.execute("SELECT * FROM products").fetchone()
    assert row["category_path_json"] is None and row["brand"] is None
