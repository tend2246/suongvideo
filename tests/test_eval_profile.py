"""T5: dựng eval_profile từ 7 hồ sơ mẫu và 5 trục (đặc tả mục 7.2, 7.7, 7.8; EVAL-03, EVAL-06 phần phiên bản).

Mọi trọng số mong đợi được tính TAY từ bảng mục 7.6 (trọng số mặc định) và mục 7.7 (hệ số trục),
ghi phép tính ở comment; không suy ra từ code. Quy ước: nhân tất cả hệ số rồi giới hạn [0,5; 5].

Ghi chú S-018: T5 = P66-100 "theo T1" được hiểu là áp hệ số của T1 = Cao (C-1, C-2, C-4 x 1,5;
A-3 x 0,75; α = 0,3). Chỉ kiểm với hồ sơ có T1 = Thấp để tránh nhân đôi hệ số T1.
"""

from __future__ import annotations

import pytest

from src.evaluation.profile import PRESET_CODES, build_eval_profile, load_core, load_preset

GENERAL_GATES = ["G-1", "G-2", "G-3", "G-4", "G-5", "G-6", "G-7"]

# Trọng số mặc định mục 7.6.
CORE_WEIGHTS: dict[str, float] = {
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
CORE_GROUP = {k: k[0] for k in CORE_WEIGHTS}

# Tiêu chí bổ sung mục 7.8: mã -> (nhóm, trọng số).
EXTRAS: dict[str, dict[str, tuple[str, float]]] = {
    "thoi_trang": {"F-1": ("C", 2), "F-2": ("C", 2), "F-3": ("C", 2), "F-4": ("C", 2)},
    "lam_dep": {"B-1": ("C", 2), "B-2": ("C", 2), "B-3": ("C", 2), "B-4": ("C", 3)},
    "dien_tu": {"E-1": ("C", 3), "E-2": ("C", 2), "E-3": ("C", 2)},
    "nha_cua": {"H-1": ("C", 2), "H-2": ("C", 2), "H-3": ("C", 2)},
    "thuc_pham": {"D-1": ("A", 2), "D-2": ("C", 2), "D-3": ("A", 1)},
    "tpbvsk": {"S-1": ("C", 3)},
    "me_be": {"M-1": ("C", 2), "M-2": ("C", 3), "M-3": ("C", 2)},
}

# Số cổng ngành theo số gạch đầu dòng "Cổng riêng" của mục 7.8.
CATEGORY_GATE_COUNT = {
    "thoi_trang": 1,
    "lam_dep": 3,
    "dien_tu": 1,
    "nha_cua": 0,
    "thuc_pham": 2,
    "tpbvsk": 5,
    "me_be": 3,
}

# Bảng mục 7.8: ngưỡng CQI khởi điểm và trục (T1, T2, T3, T4).
THRESHOLDS = {
    "thoi_trang": 0.55,
    "lam_dep": 0.60,
    "dien_tu": 0.60,
    "nha_cua": 0.55,
    "thuc_pham": 0.55,
    "tpbvsk": 0.65,
    "me_be": 0.65,
}
AXES = {
    "thoi_trang": ("thap", "cam_tinh", "nhin_la_biet", "thuong"),
    "lam_dep": ("cao", "cam_tinh", "phai_dung", "co_dieu_kien"),
    "dien_tu": ("cao", "ly_tinh", "nhin_la_biet", "thuong"),
    "nha_cua": ("thap", "ly_tinh", "nhin_la_biet", "thuong"),
    "thuc_pham": ("thap", "cam_tinh", "phai_dung", "co_dieu_kien"),
    "tpbvsk": ("cao", "ly_tinh", "phai_dung", "dac_biet"),
    "me_be": ("cao", "ly_tinh", "phai_dung", "dac_biet"),  # T4 mặc định chặt hơn (S-018)
}

# (preset, t5, α mong đợi, {tiêu chí lõi đổi trọng số: giá trị tính tay})
WEIGHT_CASES = [
    pytest.param(
        "dien_tu",
        None,
        0.3,
        # T1 cao: C-1,C-2,C-4 x1,5; A-3 x0,75; α 0,3. T2 lý tính: C-1,C-2 x1,25. T3 nhìn là biết: C-2 x1,25.
        # C-1 = 3x1,5x1,25 = 5,625 -> giới hạn 5; C-2 = 3x1,5x1,25x1,25 = 7,03 -> 5;
        # C-4 = 3x1,5 = 4,5; A-3 = 3x0,75 = 2,25.
        {"C-1": 5.0, "C-2": 5.0, "C-4": 4.5, "A-3": 2.25},
        id="dien_tu-T5None",
    ),
    pytest.param(
        "thoi_trang",
        "P0-33",
        0.5,
        # T1 thấp: không đổi. T2 cảm tính: A-3,A-4,C-3 x1,25. T3 nhìn là biết: C-2 x1,25.
        # T5 P0-33: A-3,C-8 x1,25; α 0,5.
        # A-3 = 3x1,25x1,25 = 4,6875; A-4 = 3x1,25 = 3,75; C-3 = 2x1,25 = 2,5;
        # C-2 = 3x1,25 = 3,75; C-8 = 1x1,25 = 1,25.
        {"A-3": 4.6875, "A-4": 3.75, "C-3": 2.5, "C-2": 3.75, "C-8": 1.25},
        id="thoi_trang-P0-33",
    ),
    pytest.param(
        "thoi_trang",
        None,
        0.4,
        # Không trục nào quy định α (T1 thấp, T5 chưa biết) -> mặc định 0,4.
        # A-3 = 3,75; A-4 = 3,75; C-3 = 2,5; C-2 = 3,75; C-8 giữ 1.
        {"A-3": 3.75, "A-4": 3.75, "C-3": 2.5, "C-2": 3.75},
        id="thoi_trang-T5None",
    ),
    pytest.param(
        "thoi_trang",
        "P33-66",
        0.4,
        # P33-66 không điều chỉnh: giống T5 None.
        {"A-3": 3.75, "A-4": 3.75, "C-3": 2.5, "C-2": 3.75},
        id="thoi_trang-P33-66",
    ),
    pytest.param(
        "thoi_trang",
        "P66-100",
        0.3,
        # P66-100 theo T1 cao (S-018): C-1,C-2,C-4 x1,5; A-3 x0,75; α 0,3.
        # A-3 = 3x1,25(T2)x0,75 = 2,8125; A-4 = 3,75; C-3 = 2,5;
        # C-1 = 3x1,5 = 4,5; C-2 = 3x1,25(T3)x1,5 = 5,625 -> 5; C-4 = 3x1,5 = 4,5.
        {"A-3": 2.8125, "A-4": 3.75, "C-3": 2.5, "C-1": 4.5, "C-2": 5.0, "C-4": 4.5},
        id="thoi_trang-P66-100",
    ),
    pytest.param(
        "lam_dep",
        None,
        0.3,
        # T1 cao + T2 cảm tính + T3 phải dùng.
        # A-3 = 3x0,75x1,25 = 2,8125; A-4 = 3x1,25 = 3,75; C-3 = 2x1,25 = 2,5;
        # C-1 = 3x1,5 = 4,5; C-2 = 3x1,5 = 4,5; C-4 = 3x1,5x1,25 = 5,625 -> 5;
        # C-5 = 2x1,25 = 2,5; C-6 = 3x1,25 = 3,75.
        {"A-3": 2.8125, "A-4": 3.75, "C-3": 2.5, "C-1": 4.5, "C-2": 4.5, "C-4": 5.0, "C-5": 2.5, "C-6": 3.75},
        id="lam_dep-T5None",
    ),
    pytest.param(
        "lam_dep",
        "P0-33",
        0.3,
        # α = nhỏ nhất của {T1: 0,3; T5: 0,5} = 0,3. A-3 = 3x0,75x1,25x1,25 = 3,515625; C-8 = 1,25.
        {
            "A-3": 3.515625,
            "A-4": 3.75,
            "C-3": 2.5,
            "C-1": 4.5,
            "C-2": 4.5,
            "C-4": 5.0,
            "C-5": 2.5,
            "C-6": 3.75,
            "C-8": 1.25,
        },
        id="lam_dep-P0-33",
    ),
    pytest.param(
        "nha_cua",
        None,
        0.4,
        # T1 thấp, T2 lý tính, T3 nhìn là biết. C-1 = 3x1,25 = 3,75; C-2 = 3x1,25x1,25 = 4,6875. α mặc định 0,4.
        {"C-1": 3.75, "C-2": 4.6875},
        id="nha_cua-T5None",
    ),
    pytest.param(
        "thuc_pham",
        "P0-33",
        0.5,
        # T2 cảm tính: A-3,A-4,C-3 x1,25. T3 phải dùng: C-4,C-5,C-6 x1,25. T5 P0-33: A-3,C-8 x1,25; α 0,5.
        # A-3 = 3x1,25x1,25 = 4,6875; A-4 = 3,75; C-3 = 2,5; C-4 = 3,75; C-5 = 2,5; C-6 = 3,75; C-8 = 1,25.
        {"A-3": 4.6875, "A-4": 3.75, "C-3": 2.5, "C-4": 3.75, "C-5": 2.5, "C-6": 3.75, "C-8": 1.25},
        id="thuc_pham-P0-33",
    ),
    pytest.param(
        "thuc_pham",
        None,
        0.4,
        # Như trên nhưng không có T5: A-3 = 3,75; C-8 giữ 1; α mặc định 0,4 (mục 7.8: tính lại α khi giá khác P0-33).
        {"A-3": 3.75, "A-4": 3.75, "C-3": 2.5, "C-4": 3.75, "C-5": 2.5, "C-6": 3.75},
        id="thuc_pham-T5None",
    ),
    pytest.param(
        "tpbvsk",
        None,
        0.3,
        # T1 cao, T2 lý tính, T3 phải dùng.
        # C-1 = 3x1,5x1,25 = 5,625 -> 5; C-2 = 3x1,5x1,25 = 5,625 -> 5; C-4 = 3x1,5x1,25 = 5,625 -> 5;
        # C-5 = 2x1,25 = 2,5; C-6 = 3x1,25 = 3,75; A-3 = 3x0,75 = 2,25.
        {"C-1": 5.0, "C-2": 5.0, "C-4": 5.0, "C-5": 2.5, "C-6": 3.75, "A-3": 2.25},
        id="tpbvsk-T5None",
    ),
    pytest.param(
        "me_be",
        None,
        0.3,
        # Cùng trục T1-T3 với tpbvsk nên cùng trọng số.
        {"C-1": 5.0, "C-2": 5.0, "C-4": 5.0, "C-5": 2.5, "C-6": 3.75, "A-3": 2.25},
        id="me_be-T5None",
    ),
]


def _weights(profile) -> dict[str, float]:
    return {c.id: c.weight for c in profile.criteria}


# ---------- tệp dữ liệu cấu hình ----------


def test_EVAL_03_preset_codes_are_the_seven_of_D030():
    """Mục 7.8, D-030: đúng 7 mã hồ sơ mẫu."""
    assert set(PRESET_CODES) == set(AXES)
    assert len(PRESET_CODES) == 7


def test_EVAL_03_core_file_has_16_criteria_4_deductions_7_gates():
    """Mục 7.2, 7.6: lõi = 16 tiêu chí (trọng số mặc định), 4 điểm trừ, 7 cổng chung."""
    core = load_core()
    weights = {c["id"]: c["weight"] for c in core["criteria"]}
    assert weights == CORE_WEIGHTS
    assert core["deductions"] == {"R-1": 0.10, "R-2": 0.15, "R-3": 0.15, "R-4": 0.05}
    assert list(core["gates"]) == GENERAL_GATES


@pytest.mark.parametrize("code", PRESET_CODES)
def test_EVAL_03_preset_file_threshold_matches_table_7_8(code):
    """Mục 7.8: ngưỡng CQI khởi điểm của từng hồ sơ mẫu."""
    preset = load_preset(code)
    assert preset["cqi_threshold"] == pytest.approx(THRESHOLDS[code])


def test_EVAL_03_unknown_preset_code_raises_keyerror():
    """Mã hồ sơ lạ -> KeyError (cả load và build)."""
    with pytest.raises(KeyError):
        load_preset("khong_co_ma_nay")
    with pytest.raises(KeyError):
        build_eval_profile("khong_co_ma_nay", profile_id="p-x")


# ---------- trọng số, α, trục ----------


@pytest.mark.parametrize(("code", "t5", "alpha", "changed"), WEIGHT_CASES)
def test_EVAL_03_weights_alpha_and_axes_hand_computed(code, t5, alpha, changed):
    """Mục 7.7: nhân hệ số 5 trục, giới hạn [0,5; 5], α nhỏ nhất, ghi mức trục. Số tính tay ở tham số."""
    p = build_eval_profile(code, profile_id=f"p-{code}", t5=t5)
    w = _weights(p)
    for cid, base in CORE_WEIGHTS.items():
        expected = changed.get(cid, base)
        assert w[cid] == pytest.approx(expected), f"{code}/{t5}: {cid}"
    assert p.alpha == pytest.approx(alpha)
    assert p.cqi_threshold == pytest.approx(THRESHOLDS[code])
    t1, t2, t3, t4 = AXES[code]
    assert (t1, t2, t3, t4) == (p.axes.T1, p.axes.T2, p.axes.T3, p.axes.T4)
    assert t5 == p.axes.T5


def test_EVAL_03_dien_tu_example_from_spec_review():
    """dien_tu: C-1 = 5,625 -> 5; C-2 = 7,03 -> 5; A-3 = 2,25; α = 0,3; ngưỡng 0,60; weight_prior chưa nhân."""
    p = build_eval_profile("dien_tu", profile_id="p-dt")
    by_id = {c.id: c for c in p.criteria}
    assert by_id["C-1"].weight == pytest.approx(5.0)
    assert by_id["C-2"].weight == pytest.approx(5.0)
    assert by_id["A-3"].weight == pytest.approx(2.25)
    assert p.alpha == pytest.approx(0.3)
    assert p.cqi_threshold == pytest.approx(0.60)
    # trọng số mặc định chưa nhân hệ số
    assert by_id["C-1"].weight_prior == 3
    assert by_id["C-2"].weight_prior == 3
    assert by_id["A-3"].weight_prior == 3
    assert (p.axes.T1, p.axes.T2, p.axes.T3, p.axes.T4, p.axes.T5) == ("cao", "ly_tinh", "nhin_la_biet", "thuong", None)


@pytest.mark.parametrize("code", PRESET_CODES)
@pytest.mark.parametrize("t5", [None, "P0-33", "P33-66", "P66-100"])
def test_EVAL_03_all_weights_within_0_5_and_5(code, t5):
    """EVAL-03: mọi trọng số sau khi nhân nằm trong [0,5; 5], với cả 7 hồ sơ và mọi mức T5."""
    p = build_eval_profile(code, profile_id="p", t5=t5)
    for c in p.criteria:
        assert c.weight >= 0.5 and c.weight <= 5, f"{code}/{t5}/{c.id} = {c.weight}"


@pytest.mark.parametrize("code", PRESET_CODES)
def test_EVAL_03_weight_prior_is_unmultiplied_default(code):
    """weight_prior giữ trọng số mặc định mục 7.6 (lõi) hoặc 7.8 (bổ sung), chưa nhân hệ số."""
    p = build_eval_profile(code, profile_id="p", t5="P0-33")
    for c in p.criteria:
        base = CORE_WEIGHTS[c.id] if c.id in CORE_WEIGHTS else EXTRAS[code][c.id][1]
        assert c.weight_prior == pytest.approx(base), c.id


@pytest.mark.parametrize("code", PRESET_CODES)
def test_EVAL_03_alpha_matches_table_7_8_when_t5_fits(code):
    """Mục 7.8: α của bảng. Thời trang và thực phẩm giả định T5 = P0-33 (0,5); các nhóm khác không cần T5."""
    table_alpha = {
        "thoi_trang": 0.5,
        "lam_dep": 0.3,
        "dien_tu": 0.3,
        "nha_cua": 0.4,
        "thuc_pham": 0.5,
        "tpbvsk": 0.3,
        "me_be": 0.3,
    }[code]
    t5 = "P0-33" if code in ("thoi_trang", "thuc_pham") else None
    p = build_eval_profile(code, profile_id="p", t5=t5)
    assert p.alpha == pytest.approx(table_alpha)


# ---------- tiêu chí bổ sung và cổng ngành ----------


@pytest.mark.parametrize("code", PRESET_CODES)
def test_EVAL_03_extra_criteria_codes_groups_weights(code):
    """Mục 7.8: tiêu chí bổ sung đúng mã, nhóm, trọng số (mặc định nhóm C, trọng số 2)."""
    p = build_eval_profile(code, profile_id="p")
    got = {c.id: (c.group, c.weight_prior) for c in p.criteria if c.id not in CORE_WEIGHTS}
    assert got == EXTRAS[code]
    assert len(p.criteria) == 16 + len(EXTRAS[code])
    for cid, group in CORE_GROUP.items():
        assert {c.id: c.group for c in p.criteria}[cid] == group


@pytest.mark.parametrize("code", PRESET_CODES)
def test_EVAL_03_gates_are_general_plus_category(code):
    """gates = G-1…G-7 + mã cổng ngành; số cổng ngành theo khối "Cổng riêng" của mục 7.8."""
    p = build_eval_profile(code, profile_id="p")
    assert p.gates[:7] == GENERAL_GATES
    assert len(p.gates) - 7 == CATEGORY_GATE_COUNT[code]
    assert len(set(p.gates)) == len(p.gates)


def test_EVAL_03_deductions_copied_from_core():
    """Điểm trừ mục 7.6 nằm trong profile để compute_cqi đọc."""
    p = build_eval_profile("dien_tu", profile_id="p")
    assert p.deductions == {"R-1": 0.10, "R-2": 0.15, "R-3": 0.15, "R-4": 0.05}


# ---------- T4 của mẹ và bé, thông số truyền vào ----------


def test_EVAL_03_me_be_defaults_to_dac_biet_and_t4_override_thuong():
    """Mục 7.8: mẹ & bé T4 theo từng sản phẩm; mặc định dac_biet (S-018), t4='thuong' ghi đè (đồ dùng)."""
    assert build_eval_profile("me_be", profile_id="p").axes.T4 == "dac_biet"
    assert build_eval_profile("me_be", profile_id="p", t4="thuong").axes.T4 == "thuong"


def test_EVAL_03_identity_fields_pass_through():
    """profile_id, category_id, status, preset được ghi vào hồ sơ."""
    p = build_eval_profile("nha_cua", profile_id="p-990728", category_id="990728", status="calibrated")
    assert p.profile_id == "p-990728"
    assert p.category_id == "990728"
    assert p.status == "calibrated"
    assert p.preset == "nha_cua"
    default = build_eval_profile("nha_cua", profile_id="p-1")
    assert default.status == "preset"
    assert default.category_id is None
    assert default.version


def test_EVAL_06_version_override_is_recorded_in_profile():
    """Mục 7.4/EVAL-06 (phần hồ sơ): phiên bản hồ sơ mới ghi đúng vào eval_profile; không cần gọi nguồn D1."""
    v1 = build_eval_profile("dien_tu", profile_id="p", version="1.0.0")
    v2 = build_eval_profile("dien_tu", profile_id="p", version="1.1.0")
    assert (v1.version, v2.version) == ("1.0.0", "1.1.0")
    assert v1.criteria == v2.criteria  # dựng lại không làm đổi hồ sơ cũ
