"""Ghi nhận sau đăng (đặc tả mục 17.8, PUB-04; D-049).

`posted` bắt buộc có `tiktok_video_id` và `posted_by`. Video ảnh AI (`aigc_label_required`) chỉ được ghi `posted` khi
người đăng xác nhận đã bật nhãn AI: đây là chặn xuất bản thiếu nhãn (13.5, G-4).
"""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from typing import Any

POSTER_ROLES = {"operator", "poster"}


class PostingError(ValueError):
    pass


def _poster(by: str, team_cfg: dict[str, Any]) -> str:
    for m in team_cfg.get("members") or []:
        if by and by in (m.get("id"), m.get("name")) and POSTER_ROLES & set(m.get("roles") or []):
            return str(m["id"])
    raise PostingError(f"{by!r} không có vai operator hoặc poster trong configs/team.yaml")


def _item(conn: sqlite3.Connection, publish_id: str) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM publish_items WHERE publish_id = ?", (publish_id,)).fetchone()
    if row is None:
        raise PostingError(f"không có publish_item {publish_id}")
    found: sqlite3.Row = row
    return found


def mark_posted(
    conn: sqlite3.Connection,
    publish_id: str,
    *,
    tiktok_video_id: str,
    posted_by: str,
    team_cfg: dict[str, Any],
    aigc_label_applied: bool = False,
    posted_at: datetime | None = None,
) -> None:
    item = _item(conn, publish_id)
    if item["status"] != "queued":
        raise PostingError(f"{publish_id} đang ở trạng thái {item['status']}, chỉ ghi posted từ queued")
    vid = (tiktok_video_id or "").strip()
    if not vid:
        raise PostingError("thiếu tiktok_video_id")
    who = _poster(posted_by, team_cfg)
    if item["aigc_label_required"] and not aigc_label_applied:
        raise PostingError("aigc_label_missing: video ảnh AI phải bật nhãn AI trước khi đăng (D-049)")
    if conn.execute(
        "SELECT 1 FROM publish_items WHERE tiktok_video_id = ? AND publish_id != ?", (vid, publish_id)
    ).fetchone():
        raise PostingError("duplicate_tiktok_video_id")
    when = (posted_at or datetime.now(UTC)).strftime("%Y-%m-%d %H:%M:%S")
    conn.execute(
        "UPDATE publish_items SET status = 'posted', tiktok_video_id = ?, posted_by = ?, posted_at = ?, "
        "aigc_label_confirmed = ? WHERE publish_id = ?",
        (vid, who, when, int(bool(item["aigc_label_required"]) and aigc_label_applied), publish_id),
    )
    conn.commit()


def _close(conn: sqlite3.Connection, publish_id: str, status: str, allowed: tuple[str, ...], note: str) -> None:
    item = _item(conn, publish_id)
    if item["status"] not in allowed:
        raise PostingError(f"{publish_id} đang ở trạng thái {item['status']}, không chuyển được sang {status}")
    conn.execute(
        "UPDATE publish_items SET status = ?, block_reason = ? WHERE publish_id = ?", (status, note or None, publish_id)
    )
    conn.commit()


def mark_failed(conn: sqlite3.Connection, publish_id: str, note: str = "") -> None:
    _close(conn, publish_id, "failed", ("queued",), note)


def withdraw(conn: sqlite3.Connection, publish_id: str, note: str = "") -> None:
    _close(conn, publish_id, "withdrawn", ("queued", "posted"), note)


def trace(conn: sqlite3.Connection, tiktok_video_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT p.publish_id, p.production_run_id, p.channel_id, p.product_id, r.genome_id, "
        "g.seed_blueprint_ids_json FROM publish_items p JOIN production_runs r ON r.run_id = p.production_run_id "
        "JOIN creative_genomes g ON g.genome_id = r.genome_id WHERE p.tiktok_video_id = ?",
        (tiktok_video_id,),
    ).fetchone()
    if row is None:
        return None
    seeds = [str(x) for x in json.loads(row["seed_blueprint_ids_json"] or "[]")]
    sources: list[str] = []
    for bp in seeds:
        b = conn.execute(
            "SELECT source_video_ids_json FROM creative_blueprints WHERE blueprint_id = ?", (bp,)
        ).fetchone()
        for v in json.loads(b[0] or "[]") if b else []:
            if v not in sources:
                sources.append(str(v))
    return {
        "tiktok_video_id": tiktok_video_id,
        "publish_id": row["publish_id"],
        "production_run_id": row["production_run_id"],
        "genome_id": row["genome_id"],
        "seed_blueprint_ids": seeds,
        "source_video_ids": sources,
        "channel_id": row["channel_id"],
        "product_id": row["product_id"],
    }
