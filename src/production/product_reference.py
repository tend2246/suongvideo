"""Product reference pack cho Pipeline B (đặc tả mục 9.5).

Ảnh sản phẩm thật nhiều góc, claim đã xác minh, chi tiết phải có và không được có. Ảnh phải có quyền production;
ảnh do AI sinh và file trong data/reference_cache/ không bao giờ là tham chiếu sản phẩm.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from typing import Any

PRODUCTION_RIGHTS = ("owned", "licensed", "shop_owned")


class ReferencePackError(RuntimeError):
    pass


@dataclass
class ProductReferencePack:
    product_id: str
    images: list[dict[str, Any]]
    claims: list[dict[str, Any]] = field(default_factory=list)
    must_have: list[str] = field(default_factory=list)
    must_not_have: list[str] = field(default_factory=list)


def build_reference_pack(
    conn: sqlite3.Connection,
    product_id: str,
    *,
    must_have: tuple[str, ...] | list[str] = (),
    must_not_have: tuple[str, ...] | list[str] = (),
) -> ProductReferencePack:
    marks = ",".join("?" for _ in PRODUCTION_RIGHTS)
    rows = conn.execute(
        "SELECT asset_id, file_path FROM media_assets WHERE product_id = ? AND asset_type = 'product_image' "
        f"AND rights_status IN ({marks}) AND COALESCE(source_type, '') != 'ai_generated' "
        "AND COALESCE(file_path, '') NOT LIKE '%reference_cache%' ORDER BY asset_id",
        (product_id, *PRODUCTION_RIGHTS),
    ).fetchall()
    if not rows:
        raise ReferencePackError(
            f"sản phẩm {product_id} chưa có ảnh sản phẩm thật có quyền (owned, licensed, shop_owned): "
            "cần hàng mẫu tự chụp hoặc văn bản đồng ý của shop (Q-010)"
        )
    claims = conn.execute(
        "SELECT claim_id, claim_type, claim_value FROM product_claims "
        "WHERE product_id = ? AND verification_status = 'verified' ORDER BY claim_id",
        (product_id,),
    ).fetchall()
    return ProductReferencePack(
        product_id=product_id,
        images=[{"asset_id": r["asset_id"], "file_path": r["file_path"]} for r in rows],
        claims=[dict(c) for c in claims],
        must_have=list(must_have),
        must_not_have=list(must_not_have),
    )
