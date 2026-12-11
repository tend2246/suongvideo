"""Công thức CQI (đặc tả mục 7.2, 7.4; EVAL-02)."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from src.core.schemas import CriterionScore, EvalProfile
from src.evaluation.eval_config import load_eval_config


@dataclass(frozen=True)
class CqiResult:
    A: float | None
    C: float | None
    cqi: float | None
    completeness: float | None
    deductions: dict[str, float]


def compute_cqi(
    profile: EvalProfile,
    scores: Mapping[str, CriterionScore],
    applied_deductions: Iterable[str] = (),
) -> CqiResult:
    """A_cat, C_cat chỉ trên tiêu chí có điểm (khác null; tiêu chí thiếu trong `scores` coi như null);
    CQI = max(0, α·A + (1−α)·C − Σ r_k); completeness = Σ w (có điểm) / Σ w (mọi tiêu chí của hồ sơ).
    Một nhóm A/C không có điểm nào → A hoặc C = None và cqi = None (S-019); không bao giờ chấm 0 thay null.
    `applied_deductions`: các mã R-k áp dụng; mức trừ lấy từ profile.deductions."""
    num = {"A": 0.0, "C": 0.0}
    den = {"A": 0.0, "C": 0.0}
    scored_w = total_w = 0.0
    for c in profile.criteria:
        total_w += c.weight
        sc = scores.get(c.id)
        if sc is None or sc.score is None:
            continue
        scored_w += c.weight
        num[c.group] += c.weight * sc.score
        den[c.group] += c.weight
    a = num["A"] / (2 * den["A"]) if den["A"] else None
    c_ = num["C"] / (2 * den["C"]) if den["C"] else None
    applied = {k: profile.deductions[k] for k in dict.fromkeys(applied_deductions)}
    cqi: float | None = None
    if a is not None and c_ is not None:
        cqi = max(0.0, profile.alpha * a + (1 - profile.alpha) * c_ - sum(applied.values()))
    completeness = scored_w / total_w if total_w else None
    return CqiResult(A=a, C=c_, cqi=cqi, completeness=completeness, deductions=applied)


def human_review_reasons(
    profile: EvalProfile,
    *,
    cqi_completeness: float | None,
    in_consensus_sample: bool = False,
    human_only_criteria: Iterable[str] = (),
    always_human: bool = False,
) -> list[str]:
    """Lý do bắt buộc người chấm (mục 7.4): `completeness_lt_0_7`, `t4_special`, `consensus_sample`,
    `kappa_demoted`, `preset_always_human`. Rỗng = không bắt buộc."""
    reasons: list[str] = []
    floor = float(load_eval_config()["scoring"]["completeness_review_below"])
    if cqi_completeness is None or cqi_completeness < floor:
        reasons.append("completeness_lt_0_7")
    if profile.axes.T4 == "dac_biet":
        reasons.append("t4_special")
    if in_consensus_sample:
        reasons.append("consensus_sample")
    if list(human_only_criteria):
        reasons.append("kappa_demoted")
    if always_human:
        reasons.append("preset_always_human")
    return reasons
