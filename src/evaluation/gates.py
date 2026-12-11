"""Cổng tuân thủ G-1…G-7 và cổng ngành (đặc tả mục 7.5, 7.8, 11.6; EVAL-01, EVAL-07, EVAL-08, EVAL-11).

Phán quyết (verdict) do guard đưa ra: lớp từ khóa/quy tắc ở đây, lớp ngữ nghĩa (L10, V2) qua Model Gateway ở nơi gọi.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Literal

from src.core.schemas import EvalProfile, GateResult

GateVerdict = Literal["pass", "fail", "unverified", "suspect"]  # suspect chỉ dùng cho G-7
SubjectType = Literal["scraped", "own"]


@dataclass(frozen=True)
class ClaimCheck:
    text: str
    quantitative_or_absolute: bool
    claim_ref: str | None = None
    verified: bool | None = None  # claim_ref đã xác minh (D5)
    listing_match: bool | None = None  # đối chiếu được với listing: True/False; None = không đối chiếu được


@dataclass
class GateOutcome:
    gates: dict[str, GateResult]
    gates_failed: list[str]
    g7_review: bool = False
    review_required: bool = False
    notes: dict[str, str] = field(default_factory=dict)


def claim_guard(claims: list[ClaimCheck], *, subject_type: SubjectType) -> GateVerdict:
    """G-3. Chỉ xét claim định lượng/tuyệt đối. Video tự làm: thiếu claim_ref hoặc chưa verified → fail.
    Video cào về: đối chiếu được → đạt/trượt; không đối chiếu được → unverified (không trượt).
    Gộp: fail > unverified > pass."""
    results: list[GateVerdict] = []
    for c in claims:
        if not c.quantitative_or_absolute:
            continue
        if subject_type == "own":
            results.append("pass" if c.claim_ref and c.verified is True else "fail")
        elif c.listing_match is None:
            results.append("unverified")
        else:
            results.append("pass" if c.listing_match else "fail")
    if "fail" in results:
        return "fail"
    return "unverified" if "unverified" in results else "pass"


def g7_guard(violations: list[str], *, suspect: bool = False) -> GateVerdict:
    """G-7: có mục "Không được" vi phạm → fail; nghi ngờ → suspect; không → pass."""
    if violations:
        return "fail"
    return "suspect" if suspect else "pass"


def _norm(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.lower()))


_G_COMMON = {f"G-{i}" for i in range(1, 8)}


def category_gate_verdicts(
    profile: EvalProfile, *, text: str, semantic: Mapping[str, GateVerdict] | None = None
) -> dict[str, GateVerdict]:
    """Cổng ngành của hồ sơ. TPBVSK: kiểm tất định có cụm "Thực phẩm bảo vệ sức khỏe" và câu khuyến cáo trong `text`
    (hạ chữ thường, bỏ dấu câu, gộp khoảng trắng; giữ dấu tiếng Việt); thiếu → fail. Cổng còn lại lấy từ `semantic`
    (L10/V2); không có phán quyết → unverified."""
    from src.evaluation.profile import load_preset

    sem = dict(semantic or {})
    out: dict[str, GateVerdict] = {g: sem.get(g, "unverified") for g in profile.gates if g not in _G_COMMON}
    if profile.preset == "tpbvsk":
        phrases = load_preset("tpbvsk")["phrases"]
        body = _norm(text)
        for gate, key in (
            ("TPBVSK-CUM-TEN-LOAI", "ten_loai"),
            ("TPBVSK-KHUYEN-CAO-KHONG-PHAI-THUOC", "khuyen_cao"),
        ):
            if gate in out:
                out[gate] = "pass" if _norm(phrases[key]) in body else "fail"
    return out


def run_gates(profile: EvalProfile, *, subject_type: SubjectType, verdicts: Mapping[str, GateVerdict]) -> GateOutcome:
    """Gộp phán quyết theo `profile.gates`. fail → vào gates_failed. unverified: video cào về giữ nguyên, không trượt;
    video tự làm tính là trượt. G-7 suspect: không trượt, đặt g7_review và review_required.
    Cổng thiếu phán quyết = unverified."""
    gates: dict[str, GateResult] = {}
    failed: list[str] = []
    notes: dict[str, str] = {}
    g7_review = False
    for gate in profile.gates:
        v: GateVerdict = verdicts.get(gate, "unverified")
        if gate == "G-7" and v == "suspect":
            g7_review = True
            gates[gate] = "unverified"
            notes[gate] = "g7_review"
        elif v == "fail":
            gates[gate] = "fail"
            failed.append(gate)
        elif v == "pass":
            gates[gate] = "pass"
        elif subject_type == "own":  # video tự làm: không kiểm chứng được = trượt
            gates[gate] = "fail"
            failed.append(gate)
            notes[gate] = "unverified"
        else:
            gates[gate] = "unverified"
    return GateOutcome(gates=gates, gates_failed=failed, g7_review=g7_review, review_required=g7_review, notes=notes)
