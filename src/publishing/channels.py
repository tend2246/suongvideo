"""Quản lý shop và kênh (đặc tả mục 17.2, B2 configs/channels.yaml).

Kênh do chuyên gia cấp. Kênh thiếu dữ liệu bắt buộc bị bỏ qua kèm lý do (không đoán). Kênh có cảnh cáo chưa xử lý
dừng nhận video mới (17.3 điều 4).
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field
from typing import Any

from src.publishing.config import load_publishing_config

ROUTES = ("P1",)  # P2 chỉ khi G19 xác minh xong (17.4); ngoài phạm vi T10


@dataclass
class ImportResult:
    imported: list[str] = field(default_factory=list)
    skipped: list[tuple[str, str]] = field(default_factory=list)


def _skip_reason(ch: dict[str, Any], q: dict[str, Any]) -> str | None:
    if not str(ch.get("main_category_id") or "").strip():
        return "empty_main_category"
    handle = str(ch.get("handle") or "").strip()
    if handle in ("", "@"):
        return "empty_handle"
    cap = int(ch.get("daily_post_cap", q["default_daily_post_cap"]))
    if cap < 1 or cap > int(q["hard_daily_post_cap"]):
        return "daily_post_cap_out_of_range"
    if str(ch.get("posting_route", "P1")) not in ROUTES:
        return "bad_route"
    return None


def import_channels(conn: sqlite3.Connection, data: dict[str, Any], cfg: dict[str, Any] | None = None) -> ImportResult:
    q = (cfg or load_publishing_config())["queue"]
    result = ImportResult()
    for shop in data.get("shops") or []:
        sid = str(shop.get("shop_id") or "").strip()
        if not sid:
            continue
        conn.execute(
            "INSERT INTO shops (shop_id, shop_name, owner, main_category_id, status) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(shop_id) DO UPDATE SET shop_name = excluded.shop_name, owner = excluded.owner, "
            "main_category_id = excluded.main_category_id, status = excluded.status",
            (sid, shop.get("name") or sid, shop.get("owner"), shop.get("main_category_id") or None,
             shop.get("status") or "active"),
        )  # fmt: skip
    for ch in data.get("channels") or []:
        cid = str(ch.get("channel_id") or "").strip()
        reason = _skip_reason(ch, q)
        if reason:
            result.skipped.append((cid, reason))
            continue
        conn.execute(
            "INSERT INTO channels (channel_id, shop_id, handle, main_category_id, category_level, cart_enabled, "
            "special_category_ok, daily_post_cap, min_gap_minutes, post_window, category_names_json, posting_route, "
            "status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(channel_id) DO UPDATE SET shop_id = excluded.shop_id, handle = excluded.handle, "
            "main_category_id = excluded.main_category_id, category_level = excluded.category_level, "
            "cart_enabled = excluded.cart_enabled, special_category_ok = excluded.special_category_ok, "
            "daily_post_cap = excluded.daily_post_cap, min_gap_minutes = excluded.min_gap_minutes, "
            "post_window = excluded.post_window, category_names_json = excluded.category_names_json, "
            "posting_route = excluded.posting_route, status = excluded.status",
            (
                cid,
                ch.get("shop_id"),
                ch["handle"],
                str(ch["main_category_id"]),
                int(ch.get("category_level", 1)),
                int(bool(ch.get("cart_enabled", False))),
                int(bool(ch.get("special_category_ok", False))),
                int(ch.get("daily_post_cap", q["default_daily_post_cap"])),
                int(ch.get("min_gap_minutes", q["default_min_gap_minutes"])),
                json.dumps(ch.get("post_window") or [], ensure_ascii=False),
                json.dumps(ch.get("category_names") or [], ensure_ascii=False),
                str(ch.get("posting_route", "P1")),
                str(ch.get("status", "active")),
            ),
        )
        result.imported.append(cid)
    conn.commit()
    return result


def get_channel(conn: sqlite3.Connection, channel_id: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM channels WHERE channel_id = ?", (channel_id,)).fetchone()
    if row is None:
        return None
    d = dict(row)
    d["post_window"] = json.loads(d.get("post_window") or "[]")
    d["category_names"] = json.loads(d.get("category_names_json") or "[]")
    d["warnings"] = json.loads(d.get("warnings_json") or "[]")
    for k in ("cart_enabled", "special_category_ok"):
        d[k] = bool(d[k])
    return d


def set_channel_warning(conn: sqlite3.Connection, channel_id: str, warning: str | None) -> None:
    """Thêm một cảnh cáo chưa xử lý (kênh dừng nhận video, status = warned); `None` = xử lý xong, xóa hết."""
    ch = get_channel(conn, channel_id)
    if ch is None:
        raise KeyError(channel_id)
    warnings: list[str] = [] if warning is None else [*ch["warnings"], warning]
    status = "warned" if warnings else ("active" if ch["status"] == "warned" else ch["status"])
    conn.execute(
        "UPDATE channels SET warnings_json = ?, status = ? WHERE channel_id = ?",
        (json.dumps(warnings, ensure_ascii=False) if warnings else None, status, channel_id),
    )
    conn.commit()
