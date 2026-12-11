"""Micro-repair (L9; đặc tả mục 11.4 bước 6, 7.10): chỉ sửa slot gắn với tiêu chí thấp hoặc slot Validator báo lỗi.

L9 chỉ nhận slot lỗi kèm lý do; không nhận slot khác, `claims_excluded` hay lời thoại nguồn (REF-06).
"""

from __future__ import annotations

import sqlite3
from typing import Any

from pydantic import BaseModel

from src.analysis.blueprint_schema import Blueprint
from src.models.task_registry import register_task
from src.production.critic import OwnGrade
from src.production.validator import SlotIssue, budget_range, load_clips
from src.production.writer import SlotText, WriterError, allowed_claims


class L9Output(BaseModel):
    slot: SlotText


def slots_to_repair(grade: OwnGrade, issues_by_slot: dict[int, list[SlotIssue]]) -> list[int]:
    return sorted(set(grade.weak_slots) | set(issues_by_slot))


def repair_slot(
    conn: sqlite3.Connection,
    *,
    slot: dict[str, Any],
    issues: list[str],
    blueprint: Blueprint,
    gateway: Any,
    cfg: dict[str, Any],
    persona: dict[str, Any],
) -> SlotText:
    clip = load_clips(conn, [str(slot["clip_id"])]).get(str(slot["clip_id"])) or {}
    lo, hi = budget_range(float(slot.get("target_duration_sec") or 0.0), cfg, persona.get("voice_id"))
    variables = {
        "slot": {
            "slot_id": slot["slot_id"],
            "role": slot["role"],
            "visual_action": clip.get("action_vi"),
            "voiceover_vi": slot.get("voiceover_vi"),
            "budget_min": lo,
            "budget_max": hi,
        },
        "issues": issues,
        "claims": allowed_claims(conn, blueprint.product_id, blueprint),
        "persona": persona,
    }
    res = gateway.json("L9", L9Output, variables, subject_ref=str(slot.get("genome_id") or slot["slot_id"]))
    if res.output is None:
        raise WriterError(f"L9 thất bại ở slot {slot['slot_id']} (status={res.status})")
    return SlotText.model_validate(res.output["slot"])


register_task("L9", L9Output)
