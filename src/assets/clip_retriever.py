"""Truy xuất clip hợp lệ cho một slot (đặc tả mục 9.1 bước 6, 9.3, 12.2).

Lọc bằng SQL theo sản phẩm, quyền (chỉ owned | licensed | shop_owned), trạng thái clip và role tag; clip từ video
tham khảo (`reference_only`, file trong data/reference_cache/) không bao giờ được trả về. Clip ít dùng xếp trước để
các video cùng sản phẩm không lặp lại một nhóm clip (D-077).
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Collection
from typing import Any

from src.core.schemas import PRODUCTION_RIGHTS

REF_CACHE_MARK = "reference_cache"


def retrieve_clips(
    conn: sqlite3.Connection,
    product_id: str,
    role: str,
    *,
    limit: int = 5,
    include_review: bool = False,
    exclude: Collection[str] = (),
) -> list[dict[str, Any]]:
    statuses = ["usable", "approved"] + (["review"] if include_review else [])
    rights = sorted(PRODUCTION_RIGHTS)
    sql = (
        "SELECT c.*, a.rights_status AS rights_status, a.file_path AS asset_file_path FROM clips c "
        "JOIN media_assets a ON a.asset_id = c.asset_id "
        f"WHERE c.product_id = ? AND c.is_active = 1 AND c.review_status IN ({','.join('?' * len(statuses))}) "
        f"AND a.rights_status IN ({','.join('?' * len(rights))}) "
        "ORDER BY COALESCE(c.usage_count, 0) ASC, COALESCE(c.tag_confidence, 0) DESC, c.clip_id ASC"
    )
    rows = conn.execute(sql, (product_id, *statuses, *rights)).fetchall()
    out: list[dict[str, Any]] = []
    skip = set(exclude)
    for row in rows:
        d = dict(row)
        if d["clip_id"] in skip:
            continue
        if REF_CACHE_MARK in str(d["file_path"]).replace("\\", "/") or REF_CACHE_MARK in str(
            d.get("asset_file_path") or ""
        ).replace("\\", "/"):
            continue
        try:
            tags = json.loads(d.get("role_tags_json") or "[]")
        except json.JSONDecodeError:
            tags = []
        if role not in tags:
            continue
        d["role_tags"] = tags
        out.append(d)
        if len(out) >= limit:
            break
    return out
