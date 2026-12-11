"""Validator của Writer–Director (đặc tả mục 11.4 bước 4, 12.3): lời từng slot so với clip, claim, ngân sách âm tiết.

Mỗi lỗi có mã để Micro-repair (L9) biết sửa gì. Ngưỡng đọc từ configs/production.yaml (speech, fitting, validator).
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from src.production.pipeline_a import _claims_for, _parse_time
from src.production.text_normalizer import normalize_text, syllable_count


@dataclass(frozen=True)
class SlotIssue:
    slot_id: int
    code: str
    detail: str


def budget_range(duration_sec: float, cfg: dict[str, Any], voice_id: str | None = None) -> tuple[float, float]:
    """Khoảng âm tiết cho phép của slot = thời lượng × tốc độ nói (min, max); `per_voice` ưu tiên khi có."""
    rates = cfg["speech"]["syllables_per_sec"]
    per_voice = (cfg["speech"].get("per_voice") or {}).get(voice_id or "")
    if per_voice:
        rates = per_voice
    return duration_sec * float(rates["min"]), duration_sec * float(rates["max"])


def validate_script(
    conn: sqlite3.Connection,
    *,
    product_id: str,
    slots: list[dict[str, Any]],
    clips: dict[str, dict[str, Any]],
    claims_excluded: list[dict[str, Any]],
    cfg: dict[str, Any],
    now: datetime | None = None,
) -> list[SlotIssue]:
    now = now or datetime.now(UTC)
    proof_types = set(cfg["validator"]["proof_claim_types"])
    proof_roles = set(cfg["validator"]["proof_roles"])
    excluded_ids = {str(e["claim_id"]) for e in claims_excluded if e.get("claim_id")}
    excluded_types = {str(e["claim_type"]) for e in claims_excluded if e.get("claim_type")}
    min_ratio = float(cfg["fitting"]["min_ratio"])
    issues: list[SlotIssue] = []
    for slot in slots:
        sid = int(slot["slot_id"])
        text = str(slot.get("voiceover_vi") or "")
        if not text.strip():
            issues.append(SlotIssue(sid, "empty_text", "slot không có lời"))
        clip = clips.get(str(slot.get("clip_id")))
        if clip is None:
            issues.append(SlotIssue(sid, "clip_unknown", f"clip {slot.get('clip_id')} không có trong danh sách"))
            tags: set[str] = set()
        else:
            tags = set(clip.get("role_tags") or [])
            if slot.get("role") not in tags:
                issues.append(SlotIssue(sid, "role_mismatch", f"vai trò {slot.get('role')} không nằm trong tag clip"))
        refs = [str(c) for c in (slot.get("claim_refs") or [])]
        found = _claims_for(conn, product_id, refs)
        for ref in refs:
            c = found.get(ref)
            if c is None:
                issues.append(SlotIssue(sid, "claim_not_verified", f"claim {ref} không có nguồn trong product_claims"))
                continue
            if ref in excluded_ids or c.get("claim_type") in excluded_types:
                issues.append(SlotIssue(sid, "claim_excluded", f"claim {ref} nằm trong claims_excluded của blueprint"))
                continue
            if c.get("verification_status") != "verified":
                issues.append(SlotIssue(sid, "claim_not_verified", f"claim {ref} chưa verified"))
                continue
            expires = _parse_time(c.get("expires_at"))
            if expires is not None and expires < now:
                issues.append(SlotIssue(sid, "claim_expired", f"claim {ref} đã hết hạn {c.get('expires_at')}"))
                continue
            if c.get("claim_type") in proof_types and not (tags & proof_roles):
                issues.append(SlotIssue(sid, "no_proof_visual", f"claim {ref} cần hình chứng minh nhưng clip không có"))
        target = slot.get("target_duration_sec")
        if target:
            target = float(target)
            if text.strip():
                lo, hi = budget_range(target, cfg)
                syl = syllable_count(normalize_text(text))
                if syl > hi + 1e-9:
                    issues.append(SlotIssue(sid, "budget_over", f"{syl} âm tiết vượt khoảng {lo:.1f}–{hi:.1f}"))
                elif syl < lo - 1e-9:
                    issues.append(SlotIssue(sid, "budget_under", f"{syl} âm tiết ít hơn khoảng {lo:.1f}–{hi:.1f}"))
            if clip is not None and float(clip.get("duration_sec") or 0.0) < target * min_ratio:
                issues.append(SlotIssue(sid, "duration_out_of_range", f"clip ngắn hơn {min_ratio:.0%} thời lượng slot"))
    return issues


def issues_by_slot(issues: list[SlotIssue]) -> dict[int, list[SlotIssue]]:
    out: dict[int, list[SlotIssue]] = {}
    for i in issues:
        out.setdefault(i.slot_id, []).append(i)
    return out


def load_clips(conn: sqlite3.Connection, clip_ids: list[str]) -> dict[str, dict[str, Any]]:
    """Hàng clips (kèm `role_tags` đã parse) theo clip_id; clip không có thì bỏ qua."""
    out: dict[str, dict[str, Any]] = {}
    for cid in clip_ids:
        row = conn.execute("SELECT * FROM clips WHERE clip_id = ?", (cid,)).fetchone()
        if row is None:
            continue
        d = dict(row)
        d["role_tags"] = json.loads(d.get("role_tags_json") or "[]")
        out[cid] = d
    return out
