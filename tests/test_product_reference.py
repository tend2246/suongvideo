"""T8: Product reference pack cho Pipeline B (đặc tả mục 9.5, 13.4; quy tắc reference_only, Q-010).

Chỉ ảnh sản phẩm có quyền (owned/licensed/shop_owned), không phải ảnh AI, không nằm trong data/reference_cache.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.production.product_reference import ReferencePackError, build_reference_pack
from tests.t7_helpers import PILOT_PRODUCT, db_with_product, insert_claim
from tests.t8_helpers import insert_product_image, make_png


def test_REF_PACK_01_collects_owned_licensed_shop_owned_images(tmp_path: Path) -> None:
    conn = db_with_product()
    for i, rights in enumerate(["owned", "licensed", "shop_owned"]):
        insert_product_image(conn, f"a{i}", make_png(tmp_path / f"p{i}.png"), rights=rights)
    pack = build_reference_pack(conn, PILOT_PRODUCT)
    assert pack.product_id == PILOT_PRODUCT
    assert {i["asset_id"] for i in pack.images} == {"a0", "a1", "a2"}
    assert all(Path(i["file_path"]).is_file() for i in pack.images)


@pytest.mark.parametrize("rights", ["reference_only", "permission_pending", "restricted"])
def test_REF_PACK_01_excludes_images_without_usable_rights(tmp_path: Path, rights: str) -> None:
    conn = db_with_product()
    insert_product_image(conn, "ok", make_png(tmp_path / "ok.png"))
    insert_product_image(conn, "bad", make_png(tmp_path / "bad.png"), rights=rights)
    pack = build_reference_pack(conn, PILOT_PRODUCT)
    assert [i["asset_id"] for i in pack.images] == ["ok"]


def test_REF_PACK_01_excludes_ai_generated_and_reference_cache(tmp_path: Path) -> None:
    conn = db_with_product()
    insert_product_image(conn, "ok", make_png(tmp_path / "ok.png"))
    insert_product_image(conn, "ai", make_png(tmp_path / "ai.png"), source_type="ai_generated")
    cache_file = make_png(tmp_path / "data" / "reference_cache" / "x.png")
    insert_product_image(conn, "cache", cache_file)
    pack = build_reference_pack(conn, PILOT_PRODUCT)
    assert [i["asset_id"] for i in pack.images] == ["ok"]


def test_REF_PACK_01_only_product_image_type_and_same_product(tmp_path: Path) -> None:
    conn = db_with_product()
    from src.discovery.product_store import upsert_product

    upsert_product(conn, product_id="999", sku_code="K99", product_name="Sản phẩm khác")
    conn.commit()
    insert_product_image(conn, "ok", make_png(tmp_path / "ok.png"))
    insert_product_image(conn, "other_product", make_png(tmp_path / "o.png"), product_id="999")
    insert_product_image(conn, "footage", make_png(tmp_path / "f.png"), asset_type="raw_footage")
    pack = build_reference_pack(conn, PILOT_PRODUCT)
    assert [i["asset_id"] for i in pack.images] == ["ok"]


def test_REF_PACK_02_only_verified_claims(tmp_path: Path) -> None:
    conn = db_with_product()
    insert_product_image(conn, "ok", make_png(tmp_path / "ok.png"))
    insert_claim(conn, "c_ok", status="verified", value="5000mAh")
    insert_claim(conn, "c_pending", status="unverified", value="làm lạnh 30 độ")
    pack = build_reference_pack(conn, PILOT_PRODUCT)
    assert [c["claim_id"] for c in pack.claims] == ["c_ok"]


def test_REF_PACK_02_must_have_and_must_not_have_carried(tmp_path: Path) -> None:
    conn = db_with_product()
    insert_product_image(conn, "ok", make_png(tmp_path / "ok.png"))
    pack = build_reference_pack(
        conn, PILOT_PRODUCT, must_have=["logo mặt trước", "quạt tản nhiệt"], must_not_have=["cổng sạc thừa"]
    )
    assert pack.must_have == ["logo mặt trước", "quạt tản nhiệt"]
    assert pack.must_not_have == ["cổng sạc thừa"]


def test_REF_PACK_03_no_valid_image_raises_with_rights_hint(tmp_path: Path) -> None:
    """Chưa có hình sản phẩm hợp lệ (K52, D-033, Q-010) → dừng, báo cần ảnh có quyền."""
    conn = db_with_product()
    insert_product_image(conn, "ref", make_png(tmp_path / "ref.png"), rights="reference_only")
    with pytest.raises(ReferencePackError, match="Q-010"):
        build_reference_pack(conn, PILOT_PRODUCT)


def test_REF_PACK_03_empty_product_raises() -> None:
    conn = db_with_product()
    with pytest.raises(ReferencePackError):
        build_reference_pack(conn, PILOT_PRODUCT)
