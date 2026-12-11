"""Khớp kênh – sản phẩm (đặc tả mục 17.3, PUB-01; D-056).

Mã danh mục cấp 1–2 của sản phẩm không có trong DB nên so TÊN danh mục đã chuẩn hóa, bằng nhau tuyệt đối, không so mờ.
Không có tên danh mục của sản phẩm hoặc không khớp thì từ chối (không đoán).
"""

from __future__ import annotations

import json
import re
import sqlite3
import unicodedata
from typing import Any


def normalize_name(s: str) -> str:
    text = unicodedata.normalize("NFD", str(s).replace("đ", "d").replace("Đ", "D"))
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    text = re.sub(r"[^0-9a-z\s]", " ", text.lower())
    return re.sub(r"\s+", " ", text).strip()


def product_category_names(conn: sqlite3.Connection, product_id: str) -> list[str]:
    row = conn.execute("SELECT category_path_json FROM products WHERE product_id = ?", (product_id,)).fetchone()
    if row is None or not row["category_path_json"]:
        return []
    try:
        data = json.loads(row["category_path_json"])
    except json.JSONDecodeError:
        data = [row["category_path_json"]]
    items = data if isinstance(data, list) else [data]
    names: list[str] = []
    for it in items:
        if isinstance(it, str):
            names.append(it)
        elif isinstance(it, dict):
            names += [str(it[k]) for k in ("name", "category_name") if it.get(k)]
    return [n for n in (normalize_name(x) for x in names) if n]


def match_channel(conn: sqlite3.Connection, *, product_id: str, t4: str, channel: dict[str, Any]) -> list[str]:
    reasons: list[str] = []
    if channel.get("warnings"):
        reasons.append("channel_warned")
    elif channel.get("status") != "active":
        reasons.append("channel_inactive")
    if not channel.get("cart_enabled"):
        reasons.append("cart_disabled")
    names = product_category_names(conn, product_id)
    if not names:
        reasons.append("category_unknown")
    else:
        accepted = {normalize_name(n) for n in channel.get("category_names") or []}
        if not accepted & set(names):
            reasons.append("category_mismatch")
    if t4 == "dac_biet" and not channel.get("special_category_ok"):
        reasons.append("special_category_not_allowed")
    return reasons


def eligible_channels(conn: sqlite3.Connection, *, product_id: str, t4: str) -> list[str]:
    from src.publishing.channels import get_channel

    out: list[str] = []
    for row in conn.execute("SELECT channel_id FROM channels ORDER BY channel_id").fetchall():
        ch = get_channel(conn, row["channel_id"])
        if ch is not None and not match_channel(conn, product_id=product_id, t4=t4, channel=ch):
            out.append(row["channel_id"])
    return out
