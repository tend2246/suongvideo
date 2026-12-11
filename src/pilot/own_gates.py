"""Phán quyết G-1, G-2, G-4 cho video tự làm (S-032, D-054; Dũng chốt 11/12/2026).

Chỉ `pass` khi nguồn có kết quả ĐẦY ĐỦ; thiếu dữ liệu hoặc lỗi thì `unverified`, mà video tự làm có cổng `unverified`
coi là trượt nên vẫn `HUY` (D-044):
- G-1 (không reup, nội dung nguyên bản): kiểm trùng lặp T10 (`check_duplicates`) sạch hoàn toàn;
- G-2 (hình thật, quyền hình): mọi clip của edit plan thuộc asset có quyền production; `reference_only` hoặc quyền
  khác/không rõ thì không pass;
- G-4 (nhãn AI): edit plan có `disclosure_required` rõ ràng; video ảnh AI bắt buộc `true` (D-049), video thật không AI
  thì `false` hợp lệ.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from pathlib import Path
from typing import Any

from src.publishing.duplicate import Embedder, check_duplicates

PRODUCTION_RIGHTS = {"owned", "shop_owned", "licensed"}


def _clip_ids(edit_plan: dict[str, Any]) -> list[str]:
    ids: list[str] = []
    for s in edit_plan.get("slots", []):
        ids += [str(c) for c in (s.get("clip_ids") or [])]
        ids += [str(c) for c in (s.get("fallback_clip_ids") or [])]
    for d in edit_plan.get("slot_details", []):
        ids += [str(d["clip_id"])] if d.get("clip_id") else []
    return list(dict.fromkeys(ids))


def rights_verdict(conn: sqlite3.Connection, edit_plan: dict[str, Any]) -> str:
    clips = _clip_ids(edit_plan)
    if not clips:
        return "unverified"
    rows = conn.execute(
        f"SELECT c.clip_id, a.rights_status FROM clips c LEFT JOIN media_assets a ON a.asset_id = c.asset_id "
        f"WHERE c.clip_id IN ({','.join('?' * len(clips))})",
        clips,
    ).fetchall()
    if len(rows) != len(clips):
        return "unverified"  # clip không có trong thư viện: không biết quyền
    if any(r["rights_status"] == "reference_only" for r in rows):
        return "fail"
    return "pass" if all(r["rights_status"] in PRODUCTION_RIGHTS for r in rows) else "unverified"


def ai_label_verdict(conn: sqlite3.Connection, edit_plan: dict[str, Any]) -> str:
    flag = edit_plan.get("disclosure_required")
    if not isinstance(flag, bool):
        return "unverified"
    row = conn.execute(
        "SELECT pipeline_type FROM creative_genomes WHERE genome_id = ?", (edit_plan.get("genome_id"),)
    ).fetchone()
    if row is None:
        return "unverified"
    if row["pipeline_type"] == "ai_character":
        return "pass" if flag else "fail"
    return "pass"


def make_own_verdicts(
    conn: sqlite3.Connection,
    *,
    variant_code: str,
    channel_id: str,
    embedder: Embedder | None,
    media: Any,
    pub_cfg: dict[str, Any],
) -> Callable[[Path, dict[str, Any]], dict[str, str]]:
    def verdicts(video_path: Path, edit_plan: dict[str, Any]) -> dict[str, str]:
        try:
            report = check_duplicates(
                conn,
                variant_code=variant_code,
                channel_id=channel_id,
                video_path=video_path,
                edit_plan=edit_plan,
                embedder=embedder,
                media=media,
                cfg=pub_cfg,
            )
            g1 = {"clean": "pass", "blocked": "fail"}.get(report.status, "unverified")
        except Exception:  # lỗi nguồn kiểm = không có kết quả đầy đủ
            g1 = "unverified"
        return {"G-1": g1, "G-2": rights_verdict(conn, edit_plan), "G-4": ai_label_verdict(conn, edit_plan)}

    return verdicts


__all__ = ["ai_label_verdict", "make_own_verdicts", "rights_verdict"]
