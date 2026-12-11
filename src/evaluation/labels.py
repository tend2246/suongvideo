"""Nhãn kết luận mục 7.10 (EVAL-04, EVAL-05, EVAL-07, EVAL-10; D-037, D-038)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from src.core.schemas import EvalLabel, EvalProfile
from src.evaluation.eval_config import load_eval_config

NonContentCause = Literal["paid", "follower_reach", "sale_event"]


@dataclass(frozen=True)
class LabelResult:
    label: EvalLabel
    cqi_advisory: bool
    paid_reference: bool = False
    reason: str | None = None


def non_content_cause(
    *,
    trend_label: str | None,
    ad_share: float | None,
    in_ad_cohort: bool,
    p_reach: float | None,
    event_window: bool,
    sale_only: bool,
    ad_share_min: float | None = None,
    p_reach_max: float | None = None,
) -> NonContentCause | None:
    """Mục 7.10, xét theo thứ tự: (1) PAID_DRIVEN hoặc ad_share ≥ 0,5 khi video không thuộc nhóm so sánh quảng cáo
    (D-037: pilot top 10 thuộc nhóm quảng cáo → `in_ad_cohort = True` → không tính); (2) p_reach ≤ 0,2 (D-038:
    p_reach None → không xét); (3) event_window và sale_only."""
    cfg = load_eval_config()["labels"]
    ad_share_min = float(cfg["ad_share_min"]) if ad_share_min is None else ad_share_min
    p_reach_max = float(cfg["p_reach_max"]) if p_reach_max is None else p_reach_max
    paid = trend_label == "PAID_DRIVEN" or (ad_share is not None and ad_share >= ad_share_min)
    if paid and not in_ad_cohort:
        return "paid"
    if p_reach is not None and p_reach <= p_reach_max:
        return "follower_reach"
    if event_window and sale_only:
        return "sale_event"
    return None


def scraped_label(
    profile: EvalProfile,
    *,
    gates_failed: list[str],
    is_top: bool,
    cqi: float | None,
    cause: NonContentCause | None,
    paid_driven: bool = False,
) -> LabelResult:
    """Video cào về. `is_top`: preset/calibrated = thuộc top 10 GMV (pilot) hoặc top 20% (chế độ B);
    production = TrendScore top 20% nhóm so sánh. production mà cqi None → ValueError.
    paid_driven + MAU_HOC → paid_reference = True (D-037). cqi_advisory = (status != production)."""
    production = profile.status == "production"
    advisory = not production
    if gates_failed:
        return LabelResult("LOAI_CONG", advisory, reason="gate_failed")
    if production and cqi is None:
        raise ValueError("hồ sơ production cần CQI để gắn nhãn")
    thr = profile.cqi_threshold
    cqi_ok = cqi is not None and round(cqi, 6) >= round(thr, 6)
    if production:
        if is_top:
            return LabelResult("MAU_HOC", False, paid_driven) if cqi_ok else LabelResult("THANG_NGOAI_NOI_DUNG", False)
        return LabelResult("CHUA_PHAN_PHOI" if cqi_ok else "LOAI", False)
    if is_top:
        if cause is not None:
            return LabelResult("THANG_NGOAI_NOI_DUNG", True, reason=cause)
        return LabelResult("MAU_HOC", True, paid_driven)
    return LabelResult("CHUA_PHAN_PHOI" if cqi_ok else "LOAI", True)


def own_label(
    profile: EvalProfile,
    *,
    gates_failed: list[str],
    tech_ok: bool,
    cost_ok: bool = True,
    cqi: float | None = None,
    heavy_zero: bool = False,
    sua_rounds: int = 0,
) -> LabelResult:
    """Video tự làm trước đăng. `sua_rounds` = số vòng SUA đã qua; chưa DANG mà đã 2 vòng → HUY.
    cost_ok False → HUY, reason `cost_cap` (D-012)."""
    production = profile.status == "production"
    advisory = not production
    if gates_failed:
        return LabelResult("HUY", advisory, reason="gate_failed")
    if not cost_ok:
        return LabelResult("HUY", advisory, reason="cost_cap")
    if production:
        if cqi is None:
            raise ValueError("hồ sơ production cần CQI để gắn nhãn")
        thr = round(profile.cqi_threshold, 6)
        value = round(cqi, 6)
        if value < round(thr - float(load_eval_config()["labels"]["sua_band"]), 6):
            return LabelResult("HUY", False, reason="cqi_below_floor")
        needs_fix = value < thr or heavy_zero or not tech_ok
    else:
        needs_fix = not tech_ok
    if not needs_fix:
        return LabelResult("DANG", advisory)
    if sua_rounds >= int(load_eval_config()["labels"]["max_sua_rounds"]):
        return LabelResult("HUY", advisory, reason="sua_after_2_rounds")
    return LabelResult("SUA", advisory)


def can_enter_publish_queue(eval_label: str, *, t4: str, reviewed_by: str | None) -> bool:
    """EVAL-07: chỉ DANG mới vào hàng chờ; T4 = dac_biet cần reviewed_by khác rỗng."""
    if eval_label != "DANG":
        return False
    return t4 != "dac_biet" or bool(reviewed_by and reviewed_by.strip())
