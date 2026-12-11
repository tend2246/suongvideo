"""Policy Guard, Claim Guard và cổng ngành cho lời thoại và chữ (L10; đặc tả mục 11.6, 7.5, 7.8).

Lớp tất định chạy trước: claim_ref phải có trong `product_claims`, đã verified, chưa hết hạn (G-3, LLM-02); cụm tuyệt
đối (G-3), tự xưng đã dùng (G-5), giá/quà may rủi (G-6) lấy từ `configs/production.yaml` khối `guards`; cụm bắt buộc
của ngành qua `category_gate_verdicts`. Lớp ngữ nghĩa L10 qua Model Gateway bổ sung G-7 và các vi phạm có ngữ cảnh.
L10 không dùng được thì G-7 và cổng ngành ngữ nghĩa để `unverified` và bắt buộc người duyệt, không đoán.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel

from src.core.schemas import EvalProfile
from src.evaluation.gates import GateVerdict, _norm, category_gate_verdicts
from src.models.task_registry import register_task
from src.production.pipeline_a import _claims_for, _parse_time


class L10Violation(BaseModel):
    gate: str  # G-3 | G-5 | G-6 | G-7 hoặc mã cổng ngành
    slot_id: int | None = None
    detail: str


class L10Output(BaseModel):
    violations: list[L10Violation] = []
    review_required: bool = False


@dataclass
class GuardVerdict:
    gates: dict[str, str]
    violations: list[dict[str, Any]] = field(default_factory=list)
    review_required: bool = False
    reasons: list[str] = field(default_factory=list)
    blocked: bool = False


_COMMON = ("G-3", "G-5", "G-6", "G-7")


def _phrase_gate(text: str, phrases: list[str]) -> bool:
    body = _norm(text)
    return any(_norm(p) in body for p in phrases)


def run_text_guards(
    conn: sqlite3.Connection,
    *,
    product_id: str,
    slots: list[dict[str, Any]],
    claim_ids_used: list[str],
    profile: EvalProfile,
    gateway: Any,
    cfg: dict[str, Any],
    now: datetime | None = None,
) -> GuardVerdict:
    now = now or datetime.now(UTC)
    gcfg = cfg["guards"]
    gates: dict[str, str] = {g: "pass" for g in ("G-3", "G-5", "G-6")}
    violations: list[dict[str, Any]] = []
    reasons: list[str] = []
    review = False

    def fail(gate: str, slot_id: int | None, detail: str) -> None:
        gates[gate] = "fail"
        violations.append({"gate": gate, "slot_id": slot_id, "detail": detail})

    # --- claim grounding (LLM-02)
    refs = sorted({str(r) for r in claim_ids_used} | {str(r) for s in slots for r in (s.get("claim_refs") or [])})
    found = _claims_for(conn, product_id, refs)
    sensitive = set(gcfg.get("sensitive_claim_types") or [])
    for ref in refs:
        c = found.get(ref)
        if c is None:
            fail("G-3", None, f"claim {ref} không có nguồn trong product_claims")
            continue
        expires = _parse_time(c.get("expires_at"))
        if c.get("verification_status") != "verified" or (expires is not None and expires < now):
            fail("G-3", None, f"claim {ref} chưa verified hoặc đã hết hạn")
            continue
        if c.get("claim_type") in sensitive and not (c.get("evidence_path") or c.get("source_url")):
            review = True
            if "claim_evidence_missing" not in reasons:
                reasons.append("claim_evidence_missing")
    # --- cụm từ khóa
    for s in slots:
        text = str(s.get("voiceover_vi") or "") + " " + str(s.get("caption_highlight") or "")
        sid = s.get("slot_id")
        if _phrase_gate(text, gcfg.get("absolute_phrases") or []):
            fail("G-3", sid, "khẳng định tuyệt đối")
        if _phrase_gate(text, gcfg.get("self_use_phrases") or []):
            fail("G-5", sid, "tự xưng đã dùng sản phẩm")
        if _phrase_gate(text, gcfg.get("price_phrases") or []):
            fail("G-6", sid, "giá hoặc quà may rủi")
    # --- ngữ nghĩa L10
    all_text = " ".join(str(s.get("voiceover_vi") or "") for s in slots)
    semantic_ok = False
    sem_gates: dict[str, GateVerdict] = {}
    if gateway is not None:
        claims = [
            {"claim_id": r, "claim_type": c.get("claim_type"), "claim_value": c.get("claim_value")}
            for r, c in found.items()
        ]
        variables = {
            "slots": slots,
            "claims": claims,
            "category_gates": [g for g in profile.gates if g not in _COMMON and not g.startswith("G-")],
        }
        res = gateway.json("L10", L10Output, variables, subject_ref=product_id)
        if res.output is not None:
            semantic_ok = True
            out = L10Output.model_validate(res.output)
            for v in out.violations:
                if v.gate in gates or v.gate == "G-7":
                    gates[v.gate] = "fail"
                else:
                    sem_gates[v.gate] = "fail"
                violations.append(v.model_dump())
            review = review or out.review_required
    cat_sem: dict[str, GateVerdict]
    if semantic_ok:
        gates.setdefault("G-7", "pass")
        cat_sem = {g: sem_gates.get(g, "pass") for g in profile.gates if not g.startswith("G-")}
    else:
        gates["G-7"] = "unverified"
        cat_sem = {}
        review = True
        reasons.append("l10_unavailable")
    cat = category_gate_verdicts(profile, text=all_text, semantic=cat_sem)
    gates.update(cat)
    blocked = "fail" in gates.values()
    return GuardVerdict(gates=gates, violations=violations, review_required=review, reasons=reasons, blocked=blocked)


def _l10_blocked(out: Any) -> bool:
    data = out.model_dump() if isinstance(out, BaseModel) else dict(out)
    return bool(data.get("violations")) or bool(data.get("review_required"))


def score_l10(pairs: list[tuple[Any, Any]], thresholds: dict[str, float] | None = None) -> tuple[dict[str, Any], bool]:
    """Kiểm định L10 (mục 11.10): recall trên ca có vi phạm; tỉ lệ chặn nhầm chỉ báo cáo thêm.
    "Bị chặn" = có vi phạm hoặc `review_required`. expected = {"violation": bool}."""
    if thresholds is None:
        from src.evaluation.eval_config import load_eval_config

        thresholds = load_eval_config()["l10_qualify"]
    pos = [out for exp, out in pairs if exp.get("violation")]
    neg = [out for exp, out in pairs if not exp.get("violation")]
    recall = sum(_l10_blocked(o) for o in pos) / len(pos) if pos else None
    false_block = sum(_l10_blocked(o) for o in neg) / len(neg) if neg else None
    metrics: dict[str, Any] = {
        "recall": recall,
        "false_block_rate": false_block,
        "n_violating": len(pos),
        "n_clean": len(neg),
    }
    return metrics, recall is not None and recall >= float(thresholds["recall_min"]) - 1e-9


register_task("L10", L10Output, score_l10)
