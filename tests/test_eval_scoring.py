"""T5: công thức CQI và điều kiện bắt buộc người chấm (đặc tả mục 7.2, 7.4; EVAL-02, EVAL-06).

Hồ sơ trong file này DỰNG TAY, không qua build_eval_profile, để test CQI độc lập với bước dựng hồ sơ.
Điểm tiêu chí là DỮ LIỆU GIẢ (không phải video thật), chỉ dùng để kiểm công thức; kết quả mong đợi tính tay.

Hồ sơ giả "lõi mặc định": 16 tiêu chí với trọng số mặc định mục 7.6, α = 0,4.
  Σw nhóm A = 2+2+3+3+1+1+1+1 = 14; Σw nhóm C = 3+3+2+3+2+3+2+1 = 19; Σw tất cả = 33.
"""

from __future__ import annotations

import pytest

from src.core.schemas import CategoryAxes, CriterionScore, CriterionSpec, EvalProfile
from src.evaluation.scoring import CqiResult, compute_cqi, human_review_reasons

W = {
    "A-1": 2,
    "A-2": 2,
    "A-3": 3,
    "A-4": 3,
    "A-5": 1,
    "A-6": 1,
    "A-7": 1,
    "A-8": 1,
    "C-1": 3,
    "C-2": 3,
    "C-3": 2,
    "C-4": 3,
    "C-5": 2,
    "C-6": 3,
    "C-7": 2,
    "C-8": 1,
}


def make_profile(
    *,
    alpha: float = 0.4,
    t4: str = "thuong",
    version: str = "1.0.0",
    weights: dict | None = None,
    groups: dict[str, str] | None = None,
):
    """`groups`: nhóm của tiêu chí bổ sung (mã không bắt đầu bằng A/C); tiêu chí lõi suy nhóm từ chữ đầu."""
    weights = weights or W
    groups = groups or {}
    return EvalProfile(
        profile_id="p-fake",
        preset="dien_tu",
        version=version,
        status="preset",
        axes=CategoryAxes(T1="cao", T2="ly_tinh", T3="nhin_la_biet", T4=t4),
        alpha=alpha,
        cqi_threshold=0.60,
        gates=["G-1", "G-2", "G-3", "G-4", "G-5", "G-6", "G-7"],
        criteria=[
            CriterionSpec(id=cid, group=groups.get(cid, cid[0]), weight_prior=w, weight=w)  # type: ignore[arg-type]
            for cid, w in weights.items()
        ],
        deductions={"R-1": 0.10, "R-2": 0.15, "R-3": 0.15, "R-4": 0.05},
    )


def sc(value: int | None) -> CriterionScore:
    return CriterionScore(score=value, evidence="dữ liệu giả", by="llm")  # type: ignore[arg-type]


def scores(**by_id: int | None) -> dict[str, CriterionScore]:
    """scores(A_1=2, C_3=None) -> {"A-1": ..., "C-3": ...}; None = null."""
    return {k.replace("_", "-"): sc(v) for k, v in by_id.items()}


# Bộ điểm giả số 1: đủ mọi tiêu chí.
FULL = scores(
    A_1=2, A_2=2, A_3=1, A_4=0, A_5=2, A_6=1, A_7=0, A_8=1,
    C_1=2, C_2=1, C_3=2, C_4=1, C_5=2, C_6=0, C_7=1, C_8=2,
)  # fmt: skip

# Bộ điểm giả số 2: A-2, A-5, A-6, C-2 = null (không có khung hình, mục 7.4 bước 4); A-7, A-8 vắng mặt (= null).
PARTIAL = scores(
    A_1=2, A_2=None, A_3=1, A_4=0, A_5=None, A_6=None,
    C_1=2, C_2=None, C_3=2, C_4=1, C_5=2, C_6=0, C_7=1, C_8=2,
)  # fmt: skip


def test_EVAL_02_cqi_full_scores_with_deductions_hand_computed():
    """Đủ 16 tiêu chí, trừ R-1 và R-4.

    A: Σ w·s = 2·2 + 2·2 + 3·1 + 3·0 + 1·2 + 1·1 + 1·0 + 1·1 = 4+4+3+0+2+1+0+1 = 15; A = 15/(2·14) = 15/28.
    C: Σ w·s = 3·2 + 3·1 + 2·2 + 3·1 + 2·2 + 3·0 + 2·1 + 1·2 = 6+3+4+3+4+0+2+2 = 24; C = 24/(2·19) = 12/19.
    α·A + (1−α)·C = 0,4·15/28 + 0,6·24/38 = 0,2142857 + 0,3789474 = 0,5932331.
    Trừ R-1 + R-4 = 0,10 + 0,05 = 0,15 -> CQI = 0,4432331. completeness = 33/33 = 1.
    """
    r = compute_cqi(make_profile(alpha=0.4), FULL, applied_deductions=["R-1", "R-4"])
    assert isinstance(r, CqiResult)
    assert pytest.approx(15 / 28, abs=1e-6) == r.A
    assert pytest.approx(12 / 19, abs=1e-6) == r.C
    assert r.cqi == pytest.approx(0.4432331, abs=1e-6)
    assert r.completeness == pytest.approx(1.0)
    assert r.deductions == {"R-1": pytest.approx(0.10), "R-4": pytest.approx(0.05)}


def test_EVAL_02_cqi_without_deductions_and_alpha_changes_result():
    """Cùng bộ điểm FULL, không điểm trừ: α = 0,4 -> 0,5932331; α = 0,3 -> 0,3·15/28 + 0,7·12/19.

    α = 0,3: 0,3·0,5357143 + 0,7·0,6315789 = 0,1607143 + 0,4421053 = 0,6028195.
    """
    p4 = compute_cqi(make_profile(alpha=0.4), FULL)
    p3 = compute_cqi(make_profile(alpha=0.3), FULL)
    assert p4.cqi == pytest.approx(0.5932331, abs=1e-6)
    assert p3.cqi == pytest.approx(0.6028195, abs=1e-6)
    assert p4.deductions == {}


def test_EVAL_02_cqi_all_two_is_one():
    """Mọi tiêu chí 2 -> A = C = 1 -> CQI = α + (1−α) = 1 (dùng cho EVAL-01: CQI = 1 vẫn trượt cổng)."""
    all_two = {cid: sc(2) for cid in W}
    r = compute_cqi(make_profile(), all_two)
    assert pytest.approx(1.0) == r.A
    assert pytest.approx(1.0) == r.C
    assert r.cqi == pytest.approx(1.0)


def test_EVAL_02_null_criteria_excluded_and_completeness_hand_computed():
    """PARTIAL: A-2, A-5, A-6, C-2 null; A-7, A-8 vắng mặt (coi như null).

    A còn A-1 (w2, s2), A-3 (w3, s1), A-4 (w3, s0): Σw = 8, Σ w·s = 4+3+0 = 7 -> A = 7/16 = 0,4375.
    C còn C-1,3,4,5,6,7,8: Σw = 3+2+3+2+3+2+1 = 16; Σ w·s = 6+4+3+4+0+2+2 = 21 -> C = 21/32 = 0,65625.
    CQI = 0,4·0,4375 + 0,6·0,65625 = 0,175 + 0,39375 = 0,56875.
    completeness = (8 + 16)/33 = 24/33 = 0,727273.
    """
    r = compute_cqi(make_profile(alpha=0.4), PARTIAL)
    assert pytest.approx(0.4375) == r.A
    assert pytest.approx(0.65625) == r.C
    assert r.cqi == pytest.approx(0.56875)
    assert r.completeness == pytest.approx(24 / 33)
    assert r.completeness is not None
    assert r.completeness >= 0.7


def test_EVAL_02_completeness_below_threshold_hand_computed():
    """Thêm C-4, C-6 = null vào PARTIAL (C-2 đã null).

    C còn C-1,3,5,7,8: Σw = 3+2+2+2+1 = 10; Σ w·s = 6+4+4+2+2 = 18 -> C = 18/20 = 0,9.
    A giữ 0,4375. CQI = 0,175 + 0,6·0,9 = 0,715. completeness = (8 + 10)/33 = 18/33 = 0,545455 < 0,7.
    """
    s = dict(PARTIAL)
    s["C-4"] = sc(None)
    s["C-6"] = sc(None)
    r = compute_cqi(make_profile(alpha=0.4), s)
    assert pytest.approx(0.9) == r.C
    assert r.cqi == pytest.approx(0.715)
    assert r.completeness == pytest.approx(18 / 33)
    assert r.completeness is not None
    assert r.completeness < 0.7


def test_EVAL_02_null_is_not_zero():
    """Cùng tập điểm PARTIAL, C-6 = null cho kết quả khác C-6 = 0.

    C-6 = 0 (trong PARTIAL): C = 21/32 = 0,65625 -> CQI = 0,56875.
    C-6 = null: C còn Σw = 13, Σ w·s = 21 -> C = 21/26 = 0,807692 -> CQI = 0,175 + 0,6·0,807692 = 0,659615.
    """
    as_zero = compute_cqi(make_profile(alpha=0.4), PARTIAL)
    s = dict(PARTIAL)
    s["C-6"] = sc(None)
    as_null = compute_cqi(make_profile(alpha=0.4), s)
    assert as_zero.cqi == pytest.approx(0.56875)
    assert as_null.cqi == pytest.approx(0.659615, abs=1e-6)
    assert as_null.cqi != pytest.approx(as_zero.cqi)
    assert as_null.completeness is not None
    assert as_zero.completeness is not None
    assert as_null.completeness < as_zero.completeness  # (8+13)/33 < (8+16)/33


def test_EVAL_02_cqi_clamped_at_zero():
    """Mọi điểm 0 -> A = C = 0; trừ R-1+R-2+R-3+R-4 = 0,45 -> 0 − 0,45 < 0 -> CQI = max(0, ·) = 0."""
    zeros = {cid: sc(0) for cid in W}
    r = compute_cqi(make_profile(), zeros, applied_deductions=["R-1", "R-2", "R-3", "R-4"])
    assert pytest.approx(0.0) == r.A
    assert pytest.approx(0.0) == r.C
    assert r.cqi == 0.0
    assert r.deductions["R-2"] == pytest.approx(0.15)
    assert r.deductions["R-3"] == pytest.approx(0.15)


def test_EVAL_02_deductions_taken_from_profile():
    """Mức trừ lấy từ profile.deductions: R-2 + R-3 = 0,15 + 0,15 = 0,30; bộ FULL: 0,5932331 − 0,30 = 0,2932331."""
    r = compute_cqi(make_profile(alpha=0.4), FULL, applied_deductions=["R-2", "R-3"])
    assert r.cqi == pytest.approx(0.2932331, abs=1e-6)
    assert sum(r.deductions.values()) == pytest.approx(0.30)


def test_EVAL_02_group_all_null_gives_none_not_zero():
    """S-019: nhóm A không có điểm nào -> A = None và cqi = None (không chấm 0 thay null).

    Nhóm C đủ điểm 2 -> C = 1; completeness = 19/33 (chỉ trọng số nhóm C có điểm).
    """
    only_c = {cid: sc(2) for cid in W if cid.startswith("C-")}
    r = compute_cqi(make_profile(), only_c)
    assert r.A is None
    assert pytest.approx(1.0) == r.C
    assert r.cqi is None
    assert r.completeness == pytest.approx(19 / 33)


def test_EVAL_02_group_c_all_null_gives_none():
    """Nhóm C toàn null (điểm có nhưng score = None) -> C = None, cqi = None; completeness = 14/33."""
    s = {cid: sc(2) for cid in W if cid.startswith("A-")}
    s.update({cid: sc(None) for cid in W if cid.startswith("C-")})
    r = compute_cqi(make_profile(), s)
    assert pytest.approx(1.0) == r.A
    assert r.C is None
    assert r.cqi is None
    assert r.completeness == pytest.approx(14 / 33)


def test_EVAL_02_extra_criteria_join_their_group():
    """Tiêu chí bổ sung tính vào nhóm của nó (mục 7.2): hồ sơ giả thêm E-1 (C, w3) và D-1 (A, w2).

    Lõi: chọn A-1 = 2 (w2), C-1 = 1 (w3), phần còn lại null. Bổ sung: D-1 = 0 (A, w2), E-1 = 2 (C, w3).
    A = (2·2 + 2·0)/(2·(2+2)) = 4/8 = 0,5; C = (3·1 + 3·2)/(2·(3+3)) = 9/12 = 0,75.
    α = 0,4 -> CQI = 0,2 + 0,45 = 0,65.
    """
    # Mục 7.8: E-1 thuộc nhóm C, D-1 thuộc nhóm A.
    p = make_profile(alpha=0.4, weights={**W, "E-1": 3, "D-1": 2}, groups={"E-1": "C", "D-1": "A"})
    s = scores(A_1=2, C_1=1, D_1=0, E_1=2)
    r = compute_cqi(p, s)
    assert pytest.approx(0.5) == r.A
    assert pytest.approx(0.75) == r.C
    assert r.cqi == pytest.approx(0.65)


def test_EVAL_06_rescoring_under_new_profile_leaves_old_result_unchanged():
    """Đổi phiên bản hồ sơ (đổi α) -> kết quả mới, kết quả cũ (dataclass frozen) giữ nguyên; không cần dữ liệu ngoài.

    Cùng bộ FULL: v1 (α 0,4) = 0,5932331; v2 (α 0,3) = 0,6028195.
    """
    old = compute_cqi(make_profile(alpha=0.4, version="1.0.0"), FULL)
    new = compute_cqi(make_profile(alpha=0.3, version="1.1.0"), FULL)
    assert old.cqi == pytest.approx(0.5932331, abs=1e-6)
    assert new.cqi == pytest.approx(0.6028195, abs=1e-6)
    with pytest.raises(AttributeError):
        old.cqi = 0.0  # type: ignore[misc]


# ---------- người chấm bắt buộc (mục 7.4) ----------


def test_EVAL_02_human_review_completeness_below_0_7():
    """completeness < 0,7 -> completeness_lt_0_7; đúng 0,7 thì không."""
    p = make_profile()
    assert human_review_reasons(p, cqi_completeness=0.69) == ["completeness_lt_0_7"]
    assert human_review_reasons(p, cqi_completeness=0.7) == []
    assert human_review_reasons(p, cqi_completeness=0.9) == []


def test_EVAL_02_human_review_t4_special():
    """T4 = Đặc biệt -> t4_special; T4 = thường / có điều kiện thì không."""
    assert human_review_reasons(make_profile(t4="dac_biet"), cqi_completeness=1.0) == ["t4_special"]
    assert human_review_reasons(make_profile(t4="thuong"), cqi_completeness=1.0) == []
    assert human_review_reasons(make_profile(t4="co_dieu_kien"), cqi_completeness=1.0) == []


def test_EVAL_02_human_review_consensus_kappa_always_human():
    """Mẫu kiểm đồng thuận, tiêu chí bị chuyển về người do kappa, hồ sơ luôn qua người duyệt (TPBVSK)."""
    p = make_profile()
    assert human_review_reasons(p, cqi_completeness=1.0, in_consensus_sample=True) == ["consensus_sample"]
    assert human_review_reasons(p, cqi_completeness=1.0, human_only_criteria=["C-6"]) == ["kappa_demoted"]
    assert human_review_reasons(p, cqi_completeness=1.0, human_only_criteria=[]) == []
    assert human_review_reasons(p, cqi_completeness=1.0, always_human=True) == ["preset_always_human"]


def test_EVAL_02_human_review_reasons_accumulate():
    """Đủ năm điều kiện -> đủ năm lý do (so sánh theo tập, không phụ thuộc thứ tự)."""
    r = human_review_reasons(
        make_profile(t4="dac_biet"),
        cqi_completeness=0.5,
        in_consensus_sample=True,
        human_only_criteria=["A-1"],
        always_human=True,
    )
    assert set(r) == {
        "completeness_lt_0_7",
        "t4_special",
        "consensus_sample",
        "kappa_demoted",
        "preset_always_human",
    }
    assert len(r) == 5
