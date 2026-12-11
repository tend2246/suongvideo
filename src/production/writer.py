"""Writer (L7; đặc tả mục 11.4 bước 3): viết lời theo slot, sau khi hình đã chọn.

Chỉ nhận visual sequence, claim đã xác minh (trừ `claims_excluded`), `target_criteria`, ngân sách âm tiết và persona.
Không nhận `claims_excluded` hay lời thoại nguồn (mục 8.2, REF-06). Validator báo lỗi thì viết lại tối đa
`writer.max_rewrites` lần, kèm danh sách lỗi theo slot.
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel

from src.analysis.blueprint_schema import Blueprint
from src.models.task_registry import register_task
from src.production.director import VisualPlan
from src.production.pipeline_a import _parse_time
from src.production.validator import SlotIssue, budget_range, load_clips, validate_script


class SlotText(BaseModel):
    slot_id: int
    voiceover_vi: str
    claim_refs: list[str] = []
    caption_highlight: str | None = None


class L7Output(BaseModel):
    slots: list[SlotText]


class WriterError(RuntimeError):
    pass


def allowed_claims(
    conn: sqlite3.Connection, product_id: str, blueprint: Blueprint, now: datetime | None = None
) -> list[dict[str, Any]]:
    """Claim đã verified, chưa hết hạn, loại trừ loại claim nằm trong `claims_excluded` (D-039)."""
    now = now or datetime.now(UTC)
    excluded_types = {str(e["claim_type"]) for e in blueprint.claims_excluded if e.get("claim_type")}
    excluded_ids = {str(e["claim_id"]) for e in blueprint.claims_excluded if e.get("claim_id")}
    rows = conn.execute(
        "SELECT * FROM product_claims WHERE product_id = ? AND verification_status = 'verified' ORDER BY claim_id",
        (product_id,),
    ).fetchall()
    out: list[dict[str, Any]] = []
    for r in rows:
        if r["claim_type"] in excluded_types or r["claim_id"] in excluded_ids:
            continue
        expires = _parse_time(r["expires_at"])
        if expires is not None and expires < now:
            continue
        out.append({"claim_id": r["claim_id"], "claim_type": r["claim_type"], "claim_value": r["claim_value"]})
    return out


def write_script(
    conn: sqlite3.Connection,
    *,
    plan: VisualPlan,
    blueprint: Blueprint,
    gateway: Any,
    cfg: dict[str, Any],
    persona: dict[str, Any],
    now: datetime | None = None,
) -> list[SlotText]:
    claims = allowed_claims(conn, plan.product_id, blueprint, now)
    allowed_ids = {c["claim_id"] for c in claims}
    clips = load_clips(conn, [s.clip_id for s in plan.slots])
    slot_vars = []
    for s in plan.slots:
        lo, hi = budget_range(float(s.target_duration_sec or 0.0), cfg, persona.get("voice_id"))
        slot_vars.append(
            {
                "slot_id": s.slot_id,
                "role": s.role,
                "visual_action": s.visual_action,
                "budget_min": lo,
                "budget_max": hi,
            }
        )
    variables: dict[str, Any] = {
        "slots": slot_vars,
        "claims": claims,
        "target_criteria": [t.model_dump() for t in blueprint.target_criteria],
        "persona": persona,
    }
    max_rewrites = int(cfg["writer"]["max_rewrites"])
    issues: list[SlotIssue] = []
    for _ in range(max_rewrites + 1):
        result = gateway.json("L7", L7Output, variables, subject_ref=plan.genome_id)
        if result.output is None:
            raise WriterError(f"L7 thất bại (status={result.status})")
        texts = [SlotText.model_validate(x) for x in result.output["slots"]]
        by_id = {t.slot_id: t for t in texts}
        script = [
            {
                "slot_id": s.slot_id,
                "role": s.role,
                "clip_id": s.clip_id,
                "voiceover_vi": by_id[s.slot_id].voiceover_vi if s.slot_id in by_id else "",
                "claim_refs": by_id[s.slot_id].claim_refs if s.slot_id in by_id else [],
                "target_duration_sec": s.target_duration_sec,
            }
            for s in plan.slots
        ]
        issues = _check(conn, plan, script, clips, blueprint, allowed_ids, cfg, now)
        if not issues:
            return [by_id[s.slot_id] for s in plan.slots]
        variables = {
            **variables,
            "errors": [{"slot_id": i.slot_id, "code": i.code, "detail": i.detail} for i in issues],
        }
    detail = "; ".join(f"slot {i.slot_id}: {i.code}" for i in issues)
    raise WriterError(f"Writer vẫn lỗi sau {max_rewrites} lần viết lại: {detail}")


def _check(
    conn: sqlite3.Connection,
    plan: VisualPlan,
    script: list[dict[str, Any]],
    clips: dict[str, dict[str, Any]],
    blueprint: Blueprint,
    allowed_ids: set[str],
    cfg: dict[str, Any],
    now: datetime | None,
) -> list[SlotIssue]:
    issues = validate_script(
        conn,
        product_id=plan.product_id,
        slots=script,
        clips=clips,
        claims_excluded=blueprint.claims_excluded,
        cfg=cfg,
        now=now,
    )
    # claim ngoài danh sách được dùng luôn là claim_not_verified (thay mã claim_excluded/claim_expired)
    outside = {(s["slot_id"], r) for s in script for r in s["claim_refs"] if r not in allowed_ids}
    out_slots = {sid for sid, _ in outside}
    issues = [i for i in issues if not (i.slot_id in out_slots and i.code.startswith("claim_"))]
    for sid, ref in sorted(outside):
        issues.append(SlotIssue(sid, "claim_not_verified", f"claim {ref} không nằm trong danh sách claim được dùng"))
    return issues


def score_l7(pairs: list[tuple[Any, Any]], thresholds: dict[str, float] | None = None) -> tuple[dict[str, Any], bool]:
    """Kiểm định L7 (mục 11.10): tỉ lệ đầu ra qua Validator và độ tự nhiên trung bình do người chấm.
    expected = {"naturalness_score": 1..5, "validator_ok": bool}; `validator_ok` do bộ chạy kiểm định điền."""
    if thresholds is None:
        from src.evaluation.eval_config import load_eval_config

        thresholds = load_eval_config()["l7_qualify"]
    if not pairs:
        return {"validator_pass_rate": None, "mean_naturalness": None, "n": 0}, False
    n = len(pairs)
    rate = sum(bool(exp.get("validator_ok")) for exp, _ in pairs) / n
    scores = [float(exp["naturalness_score"]) for exp, _ in pairs if exp.get("naturalness_score") is not None]
    mean = sum(scores) / len(scores) if scores else None
    metrics: dict[str, Any] = {"validator_pass_rate": rate, "mean_naturalness": mean, "n": n}
    passed = (
        mean is not None
        and rate >= float(thresholds["validator_pass_min"]) - 1e-9
        and mean >= float(thresholds["mean_naturalness_min"]) - 1e-9
    )
    return metrics, passed


register_task("L7", L7Output, score_l7)
