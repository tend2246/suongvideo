"""T5: nhãn kết luận mục 7.10 (EVAL-01, EVAL-04, EVAL-05, EVAL-07, EVAL-10; D-012, D-037, D-038).

Hồ sơ dựng tay, ngưỡng CQI = 0,60. CQI và các cờ đầu vào là DỮ LIỆU GIẢ, chỉ để kiểm bảng nhãn.
Biên "≥ ngưỡng": CQI = 0,60 thuộc nhóm đạt; 0,59 thuộc nhóm dưới.
Biên SUA của video tự làm production: [ngưỡng − 0,10; ngưỡng) = [0,50; 0,60).
"""

from __future__ import annotations

import pytest

from src.core.schemas import CategoryAxes, CriterionSpec, EvalProfile
from src.evaluation.labels import (
    LabelResult,
    can_enter_publish_queue,
    non_content_cause,
    own_label,
    scraped_label,
)

THRESHOLD = 0.60


def make_profile(status: str = "production", t4: str = "thuong") -> EvalProfile:
    return EvalProfile(
        profile_id="p-fake",
        preset="dien_tu",
        version="1.0.0",
        status=status,  # type: ignore[arg-type]
        axes=CategoryAxes(T1="cao", T2="ly_tinh", T3="nhin_la_biet", T4=t4),  # type: ignore[arg-type]
        alpha=0.3,
        cqi_threshold=THRESHOLD,
        gates=["G-1", "G-2", "G-3", "G-4", "G-5", "G-6", "G-7"],
        criteria=[CriterionSpec(id="A-1", group="A", weight_prior=2, weight=2)],
        deductions={"R-1": 0.10, "R-2": 0.15, "R-3": 0.15, "R-4": 0.05},
    )


ADVISORY_STATUSES = ["preset", "calibrated"]


def cause(**kw):
    base = {
        "trend_label": "NONE",
        "ad_share": None,
        "in_ad_cohort": False,
        "p_reach": None,
        "event_window": False,
        "sale_only": False,
    }
    base.update(kw)
    return non_content_cause(**base)


# ---------- nguyên nhân ngoài nội dung (D-037, D-038) ----------


def test_EVAL_10_cause_none_by_default():
    """Không có tín hiệu nào -> None."""
    assert cause() is None


def test_EVAL_10_cause_paid_driven_outside_ad_cohort():
    """PAID_DRIVEN và video không thuộc nhóm so sánh quảng cáo -> "paid"."""
    assert cause(trend_label="PAID_DRIVEN", in_ad_cohort=False) == "paid"


def test_EVAL_10_cause_paid_driven_inside_ad_cohort_is_not_a_cause():
    """D-037: pilot top 10 thuộc nhóm quảng cáo (in_ad_cohort = True) -> PAID_DRIVEN và ad_share cao không tính."""
    assert cause(trend_label="PAID_DRIVEN", in_ad_cohort=True) is None
    assert cause(trend_label="PAID_DRIVEN", ad_share=0.9, in_ad_cohort=True) is None


def test_EVAL_10_cause_ad_share_boundary_0_5():
    """ad_share ≥ 0,5 (ngoài nhóm quảng cáo): 0,5 đúng biên -> paid; 0,49 -> None; thiếu số liệu -> None."""
    assert cause(ad_share=0.5) == "paid"
    assert cause(ad_share=0.8) == "paid"
    assert cause(ad_share=0.49) is None
    assert cause(ad_share=None) is None


def test_EVAL_10_cause_ad_share_thresholds_are_parameters():
    """Ngưỡng ad_share_min và p_reach_max truyền vào (đọc từ configs/), không hardcode."""
    assert cause(ad_share=0.5, ad_share_min=0.6) is None
    assert cause(ad_share=0.6, ad_share_min=0.6) == "paid"
    assert cause(p_reach=0.15, p_reach_max=0.1) is None
    assert cause(p_reach=0.1, p_reach_max=0.1) == "follower_reach"


def test_EVAL_10_cause_p_reach_none_is_not_evaluated():
    """D-038: pilot chưa tính p(reach) -> None không xét, không thành nguyên nhân."""
    assert cause(p_reach=None) is None


def test_EVAL_10_cause_p_reach_boundary_0_2():
    """p(reach) ≤ 0,2: 0,2 đúng biên -> follower_reach; 0,0 -> follower_reach; 0,21 -> None."""
    assert cause(p_reach=0.2) == "follower_reach"
    assert cause(p_reach=0.0) == "follower_reach"
    assert cause(p_reach=0.21) is None


def test_EVAL_10_cause_sale_event_needs_both_flags():
    """event_window và video chỉ thắng trong ngày sale (sale_only) -> sale_event; thiếu một cờ -> None."""
    assert cause(event_window=True, sale_only=True) == "sale_event"
    assert cause(event_window=True, sale_only=False) is None
    assert cause(event_window=False, sale_only=True) is None


def test_EVAL_10_cause_priority_order_paid_then_reach_then_sale():
    """Thứ tự mục 7.10: (1) paid, (2) follower_reach, (3) sale_event; có một là đủ."""
    assert cause(ad_share=0.7, p_reach=0.1, event_window=True, sale_only=True) == "paid"
    assert cause(p_reach=0.1, event_window=True, sale_only=True) == "follower_reach"
    assert cause(trend_label="PAID_DRIVEN", p_reach=0.1) == "paid"
    # in_ad_cohort bỏ điều kiện 1 -> điều kiện 2 lên trước
    assert (
        cause(
            trend_label="PAID_DRIVEN", ad_share=0.9, in_ad_cohort=True, p_reach=0.1, event_window=True, sale_only=True
        )
        == "follower_reach"
    )


# ---------- video cào về, hồ sơ production (EVAL-04) ----------


@pytest.mark.parametrize(
    ("is_top", "cqi", "label"),
    [
        (True, 0.60, "MAU_HOC"),  # top 20%, CQI == ngưỡng (biên) -> đạt
        (True, 0.85, "MAU_HOC"),
        (True, 0.59, "THANG_NGOAI_NOI_DUNG"),  # top 20%, CQI < ngưỡng
        (False, 0.60, "CHUA_PHAN_PHOI"),  # dưới top 20%, CQI == ngưỡng
        (False, 0.85, "CHUA_PHAN_PHOI"),
        (False, 0.59, "LOAI"),  # dưới top 20%, CQI < ngưỡng
    ],
)
def test_EVAL_04_production_four_combinations(is_top, cqi, label):
    """Bốn tổ hợp TrendScore top 20% x CQI ≥ ngưỡng 0,60 cho đúng 4 nhãn; production: CQI có quyền chặn."""
    r = scraped_label(make_profile("production"), gates_failed=[], is_top=is_top, cqi=cqi, cause=None)
    assert isinstance(r, LabelResult)
    assert r.label == label
    assert r.cqi_advisory is False


def test_EVAL_04_production_gate_failure_is_loai_cong():
    """Bất kỳ TrendScore, bất kỳ CQI: trượt cổng -> LOAI_CONG, ghi nhận cổng (cqi có thể None)."""
    p = make_profile("production")
    for is_top in (True, False):
        r = scraped_label(p, gates_failed=["G-3"], is_top=is_top, cqi=0.95, cause=None)
        assert r.label == "LOAI_CONG"
    assert scraped_label(p, gates_failed=["G-7"], is_top=True, cqi=None, cause=None).label == "LOAI_CONG"


def test_EVAL_04_production_requires_cqi():
    """Hồ sơ production mà cqi None (đã qua cổng) -> ValueError, không đoán nhãn."""
    with pytest.raises(ValueError):
        scraped_label(make_profile("production"), gates_failed=[], is_top=True, cqi=None, cause=None)


# ---------- video cào về, hồ sơ preset / calibrated (EVAL-10) ----------


@pytest.mark.parametrize("status", ADVISORY_STATUSES)
def test_EVAL_10_top_low_cqi_still_mau_hoc_advisory(status):
    """EVAL-10: top 10, qua cổng, không nguyên nhân ngoài nội dung, CQI 0,30 < 0,60 vẫn MAU_HOC, cqi_advisory = True."""
    r = scraped_label(make_profile(status), gates_failed=[], is_top=True, cqi=0.30, cause=None)
    assert r.label == "MAU_HOC"
    assert r.cqi_advisory is True


@pytest.mark.parametrize("status", ADVISORY_STATUSES)
def test_EVAL_10_top_without_cqi_still_mau_hoc(status):
    """CQI chỉ tư vấn: chưa có CQI (None) vẫn được MAU_HOC khi thuộc top và không có nguyên nhân ngoài nội dung."""
    r = scraped_label(make_profile(status), gates_failed=[], is_top=True, cqi=None, cause=None)
    assert r.label == "MAU_HOC"
    assert r.cqi_advisory is True


@pytest.mark.parametrize("status", ADVISORY_STATUSES)
@pytest.mark.parametrize("c", ["paid", "follower_reach", "sale_event"])
def test_EVAL_10_top_with_non_content_cause_is_thang_ngoai_noi_dung(status, c):
    """Top 10 nhưng có nguyên nhân ngoài nội dung -> THANG_NGOAI_NOI_DUNG (không sao cấu trúc), vẫn advisory."""
    r = scraped_label(make_profile(status), gates_failed=[], is_top=True, cqi=0.90, cause=c)
    assert r.label == "THANG_NGOAI_NOI_DUNG"
    assert r.cqi_advisory is True
    assert r.paid_reference is False


@pytest.mark.parametrize("status", ADVISORY_STATUSES)
def test_EVAL_10_not_top_chua_phan_phoi_or_loai(status):
    """Dưới top: CQI ≥ ngưỡng (biên 0,60) -> CHUA_PHAN_PHOI; CQI 0,59 hoặc None -> LOAI."""
    p = make_profile(status)
    assert scraped_label(p, gates_failed=[], is_top=False, cqi=0.60, cause=None).label == "CHUA_PHAN_PHOI"
    assert scraped_label(p, gates_failed=[], is_top=False, cqi=0.59, cause=None).label == "LOAI"
    assert scraped_label(p, gates_failed=[], is_top=False, cqi=None, cause=None).label == "LOAI"


@pytest.mark.parametrize("status", ADVISORY_STATUSES)
def test_EVAL_10_gate_failure_is_loai_cong_even_if_top_and_high_cqi(status):
    """Trượt cổng -> LOAI_CONG, bất kể top và CQI (cổng luôn có quyền chặn, mục 7.1 nguyên tắc 8)."""
    r = scraped_label(make_profile(status), gates_failed=["G-5"], is_top=True, cqi=1.0, cause=None)
    assert r.label == "LOAI_CONG"
    assert r.cqi_advisory is True


@pytest.mark.parametrize("status", ADVISORY_STATUSES)
def test_EVAL_10_paid_driven_mau_hoc_sets_paid_reference(status):
    """D-037: video PAID_DRIVEN thuộc nhóm quảng cáo (cause None) nhận MAU_HOC kèm paid_reference = True."""
    p = make_profile(status)
    flagged = scraped_label(p, gates_failed=[], is_top=True, cqi=0.30, cause=None, paid_driven=True)
    plain = scraped_label(p, gates_failed=[], is_top=True, cqi=0.30, cause=None, paid_driven=False)
    assert flagged.label == "MAU_HOC"
    assert flagged.paid_reference is True
    assert flagged.cqi_advisory is True
    assert plain.paid_reference is False


def test_EVAL_10_paid_reference_only_on_mau_hoc():
    """paid_reference chỉ gắn cho MAU_HOC; nhãn khác (THANG_NGOAI, LOAI) không có cờ."""
    p = make_profile("preset")
    assert (
        scraped_label(p, gates_failed=[], is_top=True, cqi=0.9, cause="sale_event", paid_driven=True).paid_reference
        is False
    )
    assert (
        scraped_label(p, gates_failed=[], is_top=False, cqi=0.1, cause=None, paid_driven=True).paid_reference is False
    )


# ---------- video tự làm, production (EVAL-05) ----------


def _own(profile, **kw):
    base = {"gates_failed": [], "tech_ok": True}
    base.update(kw)
    return own_label(profile, **base)


@pytest.mark.parametrize(
    ("cqi", "label"),
    [
        (0.70, "DANG"),
        (0.60, "DANG"),  # == ngưỡng
        (0.59, "SUA"),  # trong [0,50; 0,60)
        (0.55, "SUA"),
        (0.50, "SUA"),  # ngưỡng − 0,10 (biên dưới, thuộc SUA)
        (0.49, "HUY"),  # < ngưỡng − 0,10
        (0.10, "HUY"),
    ],
)
def test_EVAL_05_production_cqi_bands(cqi, label):
    """Production, qua cổng, kỹ thuật đạt: CQI ≥ 0,60 DANG; [0,50; 0,60) SUA; < 0,50 HUY."""
    r = _own(make_profile("production"), cqi=cqi)
    assert r.label == label
    assert r.cqi_advisory is False


def test_EVAL_05_production_heavy_zero_forces_sua():
    """Có tiêu chí trọng số ≥ 3 bị 0 điểm -> SUA dù CQI 0,70 ≥ ngưỡng."""
    assert _own(make_profile("production"), cqi=0.70, heavy_zero=True).label == "SUA"


def test_EVAL_05_production_tech_not_ok_forces_sua():
    """Điểm kỹ thuật chưa đạt (CQI 0,70 ≥ ngưỡng) -> SUA."""
    assert _own(make_profile("production"), cqi=0.70, tech_ok=False).label == "SUA"


def test_EVAL_05_production_second_sua_round_becomes_huy():
    """Vẫn SUA sau 2 vòng -> HUY. Cùng ca SUA (CQI 0,55): 0 hoặc 1 vòng -> SUA; 2 vòng -> HUY."""
    p = make_profile("production")
    assert _own(p, cqi=0.55, sua_rounds=0).label == "SUA"
    assert _own(p, cqi=0.55, sua_rounds=1).label == "SUA"
    assert _own(p, cqi=0.55, sua_rounds=2).label == "HUY"
    assert _own(p, cqi=0.70, heavy_zero=True, sua_rounds=2).label == "HUY"


def test_EVAL_05_two_rounds_but_now_dang_stays_dang():
    """Chỉ chưa DANG mà đã 2 vòng mới HUY; nếu lần chấm này đạt DANG thì vẫn DANG."""
    assert _own(make_profile("production"), cqi=0.70, sua_rounds=2).label == "DANG"
    assert _own(make_profile("preset"), sua_rounds=2).label == "DANG"


# ---------- video tự làm, preset / calibrated ----------


@pytest.mark.parametrize("status", ADVISORY_STATUSES)
def test_EVAL_05_advisory_dang_ignores_cqi(status):
    """Preset/calibrated: qua cổng + kỹ thuật đạt + chi phí ≤ trần -> DANG dù CQI thấp hay None; advisory = True."""
    p = make_profile(status)
    low = _own(p, cqi=0.10)
    none = _own(p, cqi=None)
    assert low.label == "DANG"
    assert none.label == "DANG"
    assert low.cqi_advisory is True
    assert low.reason is None


@pytest.mark.parametrize("status", ADVISORY_STATUSES)
def test_EVAL_05_advisory_tech_not_ok_is_sua_then_huy(status):
    """Preset/calibrated: kỹ thuật chưa đạt -> SUA; sau 2 vòng vẫn chưa đạt -> HUY."""
    p = make_profile(status)
    assert _own(p, tech_ok=False, sua_rounds=0).label == "SUA"
    assert _own(p, tech_ok=False, sua_rounds=1).label == "SUA"
    assert _own(p, tech_ok=False, sua_rounds=2).label == "HUY"


@pytest.mark.parametrize("status", ADVISORY_STATUSES)
def test_EVAL_05_advisory_heavy_zero_does_not_block(status):
    """Bảng preset/calibrated không có điều kiện "tiêu chí trọng số ≥ 3 bị 0 điểm": heavy_zero không đổi DANG."""
    assert _own(make_profile(status), cqi=0.70, heavy_zero=True).label == "DANG"


@pytest.mark.parametrize("status", ["preset", "calibrated", "production"])
def test_EVAL_05_gate_failure_is_huy(status):
    """Trượt cổng -> HUY ở mọi trạng thái, kể cả CQI = 1 và kỹ thuật đạt."""
    r = _own(make_profile(status), gates_failed=["G-4"], cqi=1.0)
    assert r.label == "HUY"


@pytest.mark.parametrize("status", ["preset", "calibrated", "production"])
def test_EVAL_05_cost_over_cap_is_huy_with_cost_cap_reason(status):
    """D-012: chi phí ước tính vượt trần (cost_ok False) -> HUY, reason `cost_cap`."""
    r = _own(make_profile(status), cqi=0.90, cost_ok=False)
    assert r.label == "HUY"
    assert r.reason == "cost_cap"


# ---------- EVAL-07: hàng chờ đăng ----------


def test_EVAL_07_dac_biet_needs_reviewer_before_publish_queue():
    """T4 = Đặc biệt (TPBVSK, dinh dưỡng trẻ): DANG mà chưa có người duyệt -> không vào hàng chờ; có -> vào."""
    assert can_enter_publish_queue("DANG", t4="dac_biet", reviewed_by=None) is False
    assert can_enter_publish_queue("DANG", t4="dac_biet", reviewed_by="") is False
    assert can_enter_publish_queue("DANG", t4="dac_biet", reviewed_by="nguoi_duyet_1") is True


@pytest.mark.parametrize("t4", ["thuong", "co_dieu_kien"])
def test_EVAL_07_other_t4_dang_enters_queue_without_reviewer(t4):
    """T4 thường / có điều kiện: DANG vào hàng chờ, không bắt buộc reviewer ở cổng này."""
    assert can_enter_publish_queue("DANG", t4=t4, reviewed_by=None) is True


@pytest.mark.parametrize("label", ["SUA", "HUY", "MAU_HOC", "LOAI_CONG", "CHUA_PHAN_PHOI"])
@pytest.mark.parametrize("t4", ["thuong", "dac_biet"])
def test_EVAL_07_only_dang_enters_queue(label, t4):
    """Chỉ nhãn DANG mới vào hàng chờ, dù đã có người duyệt."""
    assert can_enter_publish_queue(label, t4=t4, reviewed_by="nguoi_duyet_1") is False
