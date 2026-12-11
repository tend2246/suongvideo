"""T5: cổng tuân thủ G-1…G-7 và cổng ngành (đặc tả mục 7.4, 7.5, 7.8, 11.6; EVAL-01, EVAL-08, EVAL-11).

Hồ sơ dựng tay (không qua build_eval_profile). Mã cổng ngành TPBVSK lấy từ configs/eval_presets/tpbvsk.yaml.
Văn bản lời thoại và claim trong file này là DỮ LIỆU GIẢ, chỉ để kiểm quy tắc.
Phần "VLM đối chiếu" của G-7 và phán quyết ngữ nghĩa L10/V2 là việc chạy thật, không test ở đây.
"""

from __future__ import annotations

import pytest

from src.core.schemas import CategoryAxes, CriterionSpec, EvalProfile
from src.evaluation.gates import (
    ClaimCheck,
    GateOutcome,
    category_gate_verdicts,
    claim_guard,
    g7_guard,
    run_gates,
)
from src.evaluation.labels import own_label, scraped_label

GENERAL = ["G-1", "G-2", "G-3", "G-4", "G-5", "G-6", "G-7"]
TPBVSK_GATES = [
    "TPBVSK-CUM-TEN-LOAI",
    "TPBVSK-KHUYEN-CAO-KHONG-PHAI-THUOC",
    "TPBVSK-NOI-DUNG-DA-DANG-KY",
    "TPBVSK-KHONG-DANH-NGHIA-Y-TE",
    "TPBVSK-KHONG-GIAM-CAN-CUONG-DIEU",
]
CUM_TEN_LOAI = "TPBVSK-CUM-TEN-LOAI"
KHUYEN_CAO = "TPBVSK-KHUYEN-CAO-KHONG-PHAI-THUOC"

# Câu khuyến cáo bắt buộc (mục 7.8) và cụm tên loại.
SENTENCE = "Thực phẩm này không phải là thuốc và không có tác dụng thay thế thuốc chữa bệnh"
TEN_LOAI = "Thực phẩm bảo vệ sức khỏe"


def make_profile(category_gates: list[str] | None = None, status: str = "preset") -> EvalProfile:
    return EvalProfile(
        profile_id="p-fake",
        preset="tpbvsk",
        version="1.0.0",
        status=status,  # type: ignore[arg-type]
        axes=CategoryAxes(T1="cao", T2="ly_tinh", T3="phai_dung", T4="dac_biet"),
        alpha=0.3,
        cqi_threshold=0.65,
        gates=GENERAL + (TPBVSK_GATES if category_gates is None else category_gates),
        criteria=[CriterionSpec(id="A-1", group="A", weight_prior=2, weight=2)],
        deductions={"R-1": 0.10, "R-2": 0.15, "R-3": 0.15, "R-4": 0.05},
    )


def all_pass(profile: EvalProfile) -> dict[str, str]:
    return dict.fromkeys(profile.gates, "pass")


# ---------- G-3 ClaimGuard ----------


def test_EVAL_01_claim_guard_own_video_requires_verified_claim_ref():
    """Video tự làm: claim định lượng/tuyệt đối phải có claim_ref đã verified; thiếu hoặc chưa verified -> fail."""
    ok = ClaimCheck("Pin 5000 mAh", True, claim_ref="CL-1", verified=True)
    no_ref = ClaimCheck("Pin 5000 mAh", True, claim_ref=None)
    unverified = ClaimCheck("Pin 5000 mAh", True, claim_ref="CL-1", verified=False)
    not_checked = ClaimCheck("Pin 5000 mAh", True, claim_ref="CL-1", verified=None)
    assert claim_guard([ok], subject_type="own") == "pass"
    assert claim_guard([no_ref], subject_type="own") == "fail"
    assert claim_guard([unverified], subject_type="own") == "fail"
    assert claim_guard([not_checked], subject_type="own") == "fail"
    assert claim_guard([ok, no_ref], subject_type="own") == "fail"


def test_EVAL_01_claim_guard_ignores_qualitative_claims_and_empty_list():
    """Chỉ xét claim định lượng/tuyệt đối: claim định tính không claim_ref vẫn pass; danh sách rỗng pass."""
    soft = ClaimCheck("Dùng rất thích", False)
    assert claim_guard([soft], subject_type="own") == "pass"
    assert claim_guard([], subject_type="own") == "pass"
    assert claim_guard([], subject_type="scraped") == "pass"
    soft_mismatch = ClaimCheck("Nhìn đẹp", False, listing_match=False)
    assert claim_guard([soft_mismatch], subject_type="scraped") == "pass"


def test_EVAL_01_claim_guard_scraped_matched_mismatched_or_unverifiable():
    """Mục 7.4: video cào về, đối chiếu được listing -> đạt/trượt; không đối chiếu được -> unverified (không trượt)."""
    match = ClaimCheck("Công suất 20W", True, listing_match=True)
    mismatch = ClaimCheck("Công suất 40W", True, listing_match=False)
    unknown = ClaimCheck("Mát nhất thị trường", True, listing_match=None)
    assert claim_guard([match], subject_type="scraped") == "pass"
    assert claim_guard([mismatch], subject_type="scraped") == "fail"
    assert claim_guard([unknown], subject_type="scraped") == "unverified"


def test_EVAL_01_claim_guard_aggregation_fail_over_unverified_over_pass():
    """Gộp nhiều claim: fail > unverified > pass."""
    match = ClaimCheck("a", True, listing_match=True)
    mismatch = ClaimCheck("b", True, listing_match=False)
    unknown = ClaimCheck("c", True, listing_match=None)
    assert claim_guard([match, unknown], subject_type="scraped") == "unverified"
    assert claim_guard([match, mismatch, unknown], subject_type="scraped") == "fail"
    assert claim_guard([unknown, match], subject_type="scraped") == "unverified"


# ---------- G-7 ----------


def test_EVAL_11_g7_guard_violation_suspect_clean():
    """Vi phạm một mục "Không được" -> fail (kể cả khi đang nghi ngờ); nghi ngờ -> suspect; sạch -> pass."""
    assert g7_guard(["khung hình tập trung vào ngực"]) == "fail"
    assert g7_guard(["tư thế khêu gợi"], suspect=True) == "fail"
    assert g7_guard([], suspect=True) == "suspect"
    assert g7_guard([]) == "pass"
    assert g7_guard([], suspect=False) == "pass"


@pytest.mark.parametrize("subject_type", ["scraped", "own"])
def test_EVAL_11_run_gates_g7_violation_blocks_both_subjects(subject_type):
    """Vi phạm G-7 bị chặn ở cả video cào về và video tự làm."""
    profile = make_profile()
    verdicts = {**all_pass(profile), "G-7": g7_guard(["đồ lót không đúng ngành"])}
    out = run_gates(profile, subject_type=subject_type, verdicts=verdicts)  # type: ignore[arg-type]
    assert out.gates["G-7"] == "fail"
    assert out.gates_failed == ["G-7"]
    assert out.g7_review is False


@pytest.mark.parametrize("subject_type", ["scraped", "own"])
def test_EVAL_11_run_gates_g7_clean_passes(subject_type):
    """Chỉ có nhân vật xinh, trang phục mức mặc ra phố, tạo dáng thời trang -> G-7 pass, không cờ."""
    profile = make_profile()
    verdicts = {**all_pass(profile), "G-7": g7_guard([])}
    out = run_gates(profile, subject_type=subject_type, verdicts=verdicts)  # type: ignore[arg-type]
    assert isinstance(out, GateOutcome)
    assert out.gates["G-7"] == "pass"
    assert out.gates_failed == []
    assert out.g7_review is False
    assert out.review_required is False


@pytest.mark.parametrize("subject_type", ["scraped", "own"])
def test_EVAL_11_run_gates_g7_suspect_sets_review_flag_not_failure(subject_type):
    """Nghi ngờ G-7 -> cờ g7_review và review_required, không trượt cổng."""
    profile = make_profile()
    verdicts = {**all_pass(profile), "G-7": g7_guard([], suspect=True)}
    out = run_gates(profile, subject_type=subject_type, verdicts=verdicts)  # type: ignore[arg-type]
    assert out.g7_review is True
    assert out.review_required is True
    assert "G-7" not in out.gates_failed
    assert out.gates["G-7"] != "fail"


# ---------- run_gates chung ----------


def test_EVAL_01_run_gates_all_pass():
    """Mọi cổng pass -> gates ghi pass cho từng cổng của hồ sơ, gates_failed rỗng."""
    profile = make_profile()
    out = run_gates(profile, subject_type="scraped", verdicts=all_pass(profile))  # type: ignore[arg-type]
    assert set(out.gates) == set(profile.gates)
    assert all(v == "pass" for v in out.gates.values())
    assert out.gates_failed == []
    assert out.review_required is False


@pytest.mark.parametrize("subject_type", ["scraped", "own"])
def test_EVAL_01_run_gates_fail_goes_to_gates_failed(subject_type):
    """Trượt bất kỳ cổng nào (chung hay ngành) -> vào gates_failed, ghi fail."""
    profile = make_profile()
    verdicts = {**all_pass(profile), "G-2": "fail", CUM_TEN_LOAI: "fail"}
    out = run_gates(profile, subject_type=subject_type, verdicts=verdicts)  # type: ignore[arg-type]
    assert set(out.gates_failed) == {"G-2", CUM_TEN_LOAI}
    assert len(out.gates_failed) == 2
    assert out.gates["G-2"] == "fail"
    assert out.gates[CUM_TEN_LOAI] == "fail"


def test_EVAL_01_run_gates_unverified_scraped_not_failed_own_failed():
    """Mục 7.4: G-3 unverified ở video cào về giữ nguyên, không trượt; ở video tự làm tính là trượt."""
    profile = make_profile()
    verdicts = {**all_pass(profile), "G-3": "unverified"}
    scraped = run_gates(profile, subject_type="scraped", verdicts=verdicts)  # type: ignore[arg-type]
    own = run_gates(profile, subject_type="own", verdicts=verdicts)  # type: ignore[arg-type]
    assert scraped.gates["G-3"] == "unverified"
    assert scraped.gates_failed == []
    assert own.gates_failed == ["G-3"]


def test_EVAL_01_run_gates_missing_verdict_is_unverified():
    """Cổng thiếu phán quyết = unverified: video cào về không trượt, video tự làm trượt."""
    profile = make_profile()
    verdicts = {k: v for k, v in all_pass(profile).items() if k != "G-4"}
    scraped = run_gates(profile, subject_type="scraped", verdicts=verdicts)  # type: ignore[arg-type]
    own = run_gates(profile, subject_type="own", verdicts=verdicts)  # type: ignore[arg-type]
    assert scraped.gates["G-4"] == "unverified"
    assert scraped.gates_failed == []
    assert own.gates_failed == ["G-4"]


def test_EVAL_01_run_gates_only_gates_of_profile_are_considered():
    """Hồ sơ không có cổng ngành (nhà cửa: 0 cổng riêng): chỉ 7 cổng chung."""
    profile = make_profile(category_gates=[])
    out = run_gates(profile, subject_type="own", verdicts=all_pass(profile))  # type: ignore[arg-type]
    assert set(out.gates) == set(GENERAL)
    assert out.gates_failed == []


@pytest.mark.parametrize("status", ["preset", "calibrated", "production"])
def test_EVAL_01_gate_failure_beats_perfect_cqi(status):
    """EVAL-01: trượt một cổng -> LOAI_CONG (cào về) / HUY (tự làm) dù CQI = 1, ở mọi trạng thái hồ sơ."""
    profile = make_profile(status=status)
    verdicts = {**all_pass(profile), "G-3": "fail"}
    out = run_gates(profile, subject_type="scraped", verdicts=verdicts)  # type: ignore[arg-type]
    assert out.gates_failed == ["G-3"]
    scraped = scraped_label(profile, gates_failed=out.gates_failed, is_top=True, cqi=1.0, cause=None)
    own = own_label(profile, gates_failed=out.gates_failed, tech_ok=True, cqi=1.0)
    assert scraped.label == "LOAI_CONG"
    assert own.label == "HUY"


# ---------- cổng ngành, EVAL-08 ----------


def _category_ids(profile: EvalProfile) -> set[str]:
    return set(profile.gates) - set(GENERAL)


def test_EVAL_08_tpbvsk_full_text_passes_deterministic_gates():
    """TPBVSK: có cả cụm tên loại và câu khuyến cáo -> hai cổng tất định pass."""
    profile = make_profile()
    text = f"Đây là sản phẩm {TEN_LOAI}. {SENTENCE}. Dùng theo hướng dẫn."
    v = category_gate_verdicts(profile, text=text)
    assert v[CUM_TEN_LOAI] == "pass"
    assert v[KHUYEN_CAO] == "pass"


def test_EVAL_08_tpbvsk_missing_disclaimer_fails():
    """EVAL-08: thiếu câu khuyến cáo bắt buộc -> cổng khuyến cáo fail (cụm tên loại vẫn pass)."""
    profile = make_profile()
    v = category_gate_verdicts(profile, text=f"Đây là sản phẩm {TEN_LOAI}, dùng mỗi ngày.")
    assert v[KHUYEN_CAO] == "fail"
    assert v[CUM_TEN_LOAI] == "pass"


def test_EVAL_08_tpbvsk_missing_type_phrase_fails():
    """Thiếu cụm "Thực phẩm bảo vệ sức khỏe" -> cổng cụm tên loại fail (khuyến cáo vẫn pass)."""
    profile = make_profile()
    v = category_gate_verdicts(profile, text=f"Viên uống bổ sung. {SENTENCE}.")
    assert v[CUM_TEN_LOAI] == "fail"
    assert v[KHUYEN_CAO] == "pass"


def test_EVAL_08_tpbvsk_empty_text_fails_both():
    """Không có chữ nào -> cả hai cổng tất định fail."""
    v = category_gate_verdicts(make_profile(), text="")
    assert v[CUM_TEN_LOAI] == "fail"
    assert v[KHUYEN_CAO] == "fail"


def test_EVAL_08_tpbvsk_case_punctuation_whitespace_do_not_matter():
    """Hạ chữ thường, bỏ dấu câu, gộp khoảng trắng trước khi so: khác biệt hình thức không ảnh hưởng."""
    profile = make_profile()
    text = (
        "THỰC PHẨM   BẢO VỆ SỨC KHỎE!!!\n"
        "thực phẩm này không phải là thuốc,   và không có tác dụng\tthay thế thuốc chữa bệnh..."
    )
    v = category_gate_verdicts(profile, text=text)
    assert v[CUM_TEN_LOAI] == "pass"
    assert v[KHUYEN_CAO] == "pass"


def test_EVAL_08_tpbvsk_diacritics_are_kept_so_stripped_text_does_not_match():
    """Giữ dấu tiếng Việt: bản bỏ dấu không khớp -> fail."""
    profile = make_profile()
    text = "Thuc pham bao ve suc khoe. Thuc pham nay khong phai la thuoc va khong co tac dung thay the thuoc chua benh."
    v = category_gate_verdicts(profile, text=text)
    assert v[CUM_TEN_LOAI] == "fail"
    assert v[KHUYEN_CAO] == "fail"


def test_EVAL_08_semantic_gates_come_from_semantic_map_or_unverified():
    """Cổng ngành không tất định lấy từ `semantic` (L10/V2); không có phán quyết -> unverified."""
    profile = make_profile()
    text = f"{TEN_LOAI}. {SENTENCE}."
    no_sem = category_gate_verdicts(profile, text=text)
    assert set(no_sem) == _category_ids(profile)
    assert no_sem["TPBVSK-NOI-DUNG-DA-DANG-KY"] == "unverified"
    assert no_sem["TPBVSK-KHONG-DANH-NGHIA-Y-TE"] == "unverified"
    assert no_sem["TPBVSK-KHONG-GIAM-CAN-CUONG-DIEU"] == "unverified"
    with_sem = category_gate_verdicts(
        profile,
        text=text,
        semantic={"TPBVSK-KHONG-DANH-NGHIA-Y-TE": "fail", "TPBVSK-KHONG-GIAM-CAN-CUONG-DIEU": "pass"},
    )
    assert with_sem["TPBVSK-KHONG-DANH-NGHIA-Y-TE"] == "fail"
    assert with_sem["TPBVSK-KHONG-GIAM-CAN-CUONG-DIEU"] == "pass"
    assert with_sem["TPBVSK-NOI-DUNG-DA-DANG-KY"] == "unverified"


def test_EVAL_08_profile_without_category_gates_returns_empty():
    """Hồ sơ không có cổng ngành -> không có phán quyết ngành."""
    assert category_gate_verdicts(make_profile(category_gates=[]), text="bất kỳ") == {}


@pytest.mark.parametrize("subject_type", ["scraped", "own"])
def test_EVAL_08_missing_disclaimer_blocks_through_run_gates(subject_type):
    """Thiếu câu khuyến cáo -> qua run_gates thành gates_failed (cổng không bù bằng điểm), cả hai loại video."""
    profile = make_profile()
    verdicts = {**all_pass(profile), **category_gate_verdicts(profile, text=f"{TEN_LOAI}.")}
    verdicts = {k: ("pass" if v == "unverified" else v) for k, v in verdicts.items()}
    out = run_gates(profile, subject_type=subject_type, verdicts=verdicts)  # type: ignore[arg-type]
    assert out.gates_failed == [KHUYEN_CAO]
