"""T1: hợp đồng Pydantic v2 (đặc tả mục 19.1–19.5).

Mục 24 không có mã test riêng cho T1 nên tên hàm dùng tiền tố `test_T1_`.
Dữ liệu là bản ghi tối thiểu dựng tay theo đúng tên trường của đặc tả.
"""

from __future__ import annotations

from typing import Any, get_args

import pytest
from pydantic import ValidationError

from src.core import schemas
from src.core.schemas import (
    AdsParams,
    CategoryProfile,
    Channel,
    CriterionScore,
    CriterionSpec,
    EditPlan,
    PublishItem,
    VideoEval,
)

# ---------- 19.1, 19.5: enum giữ nguyên giá trị ----------


@pytest.mark.parametrize(
    ("name", "values"),
    [
        ("PipelineType", {"real_footage", "ai_character"}),
        ("GenomeOperation", {"seed", "mutation", "crossover", "refresh", "manual"}),
        (
            "RightsStatus",
            {"owned", "licensed", "shop_owned", "reference_only", "permission_pending", "restricted"},
        ),
        (
            "TrendLabel",
            {"REPOST", "PAID_DRIVEN", "VIRAL_NO_SALE", "RISING", "WINNER", "COOLING", "WATCH", "NONE"},
        ),
        (
            "EvalLabel",
            {
                "MAU_HOC",
                "THANG_NGOAI_NOI_DUNG",
                "CHUA_PHAN_PHOI",
                "LOAI",
                "LOAI_CONG",
                "DANG",
                "SUA",
                "HUY",
            },
        ),
        (
            "ResultLabel",
            {"CHUA_DU_DU_LIEU", "KHONG_CAN", "TOT_CHUYEN_DOI", "TOT_CHU_Y", "TRUNG_BINH", "KEM"},
        ),
        ("ProfileStatus", {"preset", "calibrated", "production", "retired"}),
        ("GateResult", {"pass", "fail", "unverified"}),
    ],
)
def test_T1_enum_literals_match_spec(name: str, values: set[str]) -> None:
    """Mục 19.1, 19.5: các Literal chép nguyên từ đặc tả."""
    assert set(get_args(getattr(schemas, name))) == values


def test_T1_all_contracts_exported() -> None:
    """Mục 19.1–19.5: đủ tên hợp đồng."""
    for name in [
        "PipelineType",
        "GenomeOperation",
        "RightsStatus",
        "GenomeGenes",
        "CreativeGenome",
        "SFXCue",
        "EditSlot",
        "EditPlan",
        "TrendLabel",
        "EvalLabel",
        "ResultLabel",
        "ProfileStatus",
        "GateResult",
        "CategoryAxes",
        "AdsParams",
        "CategoryProfile",
        "CriterionSpec",
        "EvalProfile",
        "CriterionScore",
        "VideoEval",
        "Channel",
        "PublishItem",
    ]:
        assert hasattr(schemas, name), name


# ---------- 19.5: VideoEval ----------


def _scraped(**over: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "eval_id": "E1",
        "subject_type": "scraped",
        "video_id": "7400000000000000001",
        "profile_id": "dien_tu",
        "profile_version": "v1",
        "profile_status": "preset",
        "gates": {"G-1": "pass", "G-2": "unverified"},
        "scores": {"A-1": {"score": 2, "evidence": "0-2s: cận cảnh sản phẩm", "by": "llm"}},
        "A": 0.8,
        "C": 0.7,
        "cqi": 0.75,
        "cqi_completeness": 0.9,
        "eval_label": "MAU_HOC",
    }
    base.update(over)
    return base


def _own(**over: Any) -> dict[str, Any]:
    base = _scraped(subject_type="own", video_id=None, genome_id="G1", eval_label="DANG")
    base.update(over)
    return base


def test_T1_video_eval_valid_scraped_mau_hoc_preset() -> None:
    """Mục 19.5: video cào về, MAU_HOC, hồ sơ preset, CQI tư vấn -> hợp lệ."""
    ev = VideoEval.model_validate(_scraped())
    assert ev.cqi_advisory is True
    assert ev.eval_label == "MAU_HOC"
    assert ev.gates_failed == []


def test_T1_video_eval_valid_own_dang() -> None:
    """Mục 19.5: video tự làm có genome_id, nhãn DANG -> hợp lệ."""
    ev = VideoEval.model_validate(_own())
    assert ev.subject_type == "own"


def test_T1_video_eval_scraped_requires_video_id() -> None:
    """Mục 19.5: video cào về cần video_id."""
    with pytest.raises(ValidationError, match="video_id"):
        VideoEval.model_validate(_scraped(video_id=None))


def test_T1_video_eval_own_requires_genome_id() -> None:
    """Mục 19.5: video tự làm cần genome_id."""
    with pytest.raises(ValidationError, match="genome_id"):
        VideoEval.model_validate(_own(genome_id=None))


def test_T1_video_eval_gates_failed_scraped_needs_loai_cong() -> None:
    """Mục 19.5: trượt cổng chỉ nhận LOAI_CONG (video cào về)."""
    with pytest.raises(ValidationError, match="LOAI_CONG"):
        VideoEval.model_validate(_scraped(gates_failed=["G-1"], eval_label="MAU_HOC"))
    ev = VideoEval.model_validate(_scraped(gates_failed=["G-1"], eval_label="LOAI_CONG"))
    assert ev.eval_label == "LOAI_CONG"


def test_T1_video_eval_gates_failed_own_needs_huy() -> None:
    """Mục 19.5: trượt cổng chỉ nhận HUY (video tự làm)."""
    with pytest.raises(ValidationError, match="HUY"):
        VideoEval.model_validate(_own(gates_failed=["G-7"], eval_label="DANG"))
    ev = VideoEval.model_validate(_own(gates_failed=["G-7"], eval_label="HUY"))
    assert ev.eval_label == "HUY"


@pytest.mark.parametrize("label", ["DANG", "SUA", "HUY"])
def test_T1_video_eval_own_label_rejected_for_scraped(label: str) -> None:
    """Mục 19.5: eval_label phải khớp subject_type (nhãn video tự làm không dùng cho video cào)."""
    with pytest.raises(ValidationError, match="subject_type"):
        VideoEval.model_validate(_scraped(eval_label=label))


@pytest.mark.parametrize("label", ["MAU_HOC", "THANG_NGOAI_NOI_DUNG", "CHUA_PHAN_PHOI", "LOAI"])
def test_T1_video_eval_scraped_label_rejected_for_own(label: str) -> None:
    """Mục 19.5: nhãn video cào về không dùng cho video tự làm."""
    with pytest.raises(ValidationError, match="subject_type"):
        VideoEval.model_validate(_own(eval_label=label, non_content_cause="paid"))


def test_T1_video_eval_low_completeness_needs_reviewer() -> None:
    """Mục 19.5: cqi_completeness < 0,7 cần reviewed_by."""
    with pytest.raises(ValidationError, match="0,7"):
        VideoEval.model_validate(_scraped(cqi_completeness=0.6))
    ev = VideoEval.model_validate(_scraped(cqi_completeness=0.6, reviewed_by="chuyen_gia"))
    assert ev.reviewed_by == "chuyen_gia"
    # Biên: 0,7 không cần người duyệt (điều kiện là < 0,7)
    VideoEval.model_validate(_scraped(cqi_completeness=0.7))


def test_T1_video_eval_production_profile_not_advisory() -> None:
    """Mục 19.5: hồ sơ production thì cqi_advisory phải False."""
    with pytest.raises(ValidationError, match="cqi_advisory"):
        VideoEval.model_validate(_scraped(profile_status="production", cqi_advisory=True))
    with pytest.raises(ValidationError, match="cqi_advisory"):
        # Mặc định cqi_advisory = True
        VideoEval.model_validate(_scraped(profile_status="production"))
    ev = VideoEval.model_validate(_scraped(profile_status="production", cqi_advisory=False))
    assert ev.cqi_advisory is False


def test_T1_video_eval_thang_ngoai_noi_dung_advisory_needs_cause() -> None:
    """Mục 19.5: CQI tư vấn + THANG_NGOAI_NOI_DUNG cần non_content_cause."""
    with pytest.raises(ValidationError, match="THANG_NGOAI_NOI_DUNG"):
        VideoEval.model_validate(_scraped(eval_label="THANG_NGOAI_NOI_DUNG"))
    for cause in ["paid", "follower_reach", "sale_event"]:
        VideoEval.model_validate(_scraped(eval_label="THANG_NGOAI_NOI_DUNG", non_content_cause=cause))
    # Hồ sơ production (không tư vấn) thì không bắt buộc nguyên nhân
    VideoEval.model_validate(
        _scraped(eval_label="THANG_NGOAI_NOI_DUNG", profile_status="production", cqi_advisory=False)
    )


def test_T1_video_eval_invalid_non_content_cause() -> None:
    """Mục 19.5: non_content_cause chỉ nhận paid | follower_reach | sale_event."""
    with pytest.raises(ValidationError):
        VideoEval.model_validate(_scraped(eval_label="THANG_NGOAI_NOI_DUNG", non_content_cause="seo"))


@pytest.mark.parametrize(
    ("field", "value"),
    [("A", 1.2), ("A", -0.1), ("C", 1.01), ("cqi", 1.5), ("cqi", -0.5), ("cqi_completeness", 1.1)],
)
def test_T1_video_eval_scores_in_unit_interval(field: str, value: float) -> None:
    """Mục 19.5: A, C, cqi, cqi_completeness trong [0, 1]."""
    with pytest.raises(ValidationError):
        VideoEval.model_validate(_scraped(**{field: value}))


def test_T1_video_eval_gate_result_literal() -> None:
    """Mục 19.5: giá trị cổng chỉ nhận pass | fail | unverified."""
    with pytest.raises(ValidationError):
        VideoEval.model_validate(_scraped(gates={"G-1": "ok"}))


def test_T1_criterion_score_range() -> None:
    """Mục 19.5: CriterionScore.score chỉ nhận 0, 1, 2 hoặc None (thiếu đầu vào)."""
    with pytest.raises(ValidationError):
        CriterionScore.model_validate({"score": 3, "evidence": "x", "by": "llm"})
    with pytest.raises(ValidationError):
        CriterionScore.model_validate({"score": 1, "evidence": "x", "by": "robot"})
    assert CriterionScore.model_validate({"score": None, "evidence": "thiếu", "by": "human"}).score is None
    assert CriterionScore.model_validate({"score": 0, "evidence": "x", "by": "llm"}).score == 0


# ---------- 19.5: Channel ----------


def _channel(**over: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "channel_id": "CH01",
        "shop_id": "SHOP01",
        "handle": "@kenh",
        "main_category_id": "990728",
        "cart_enabled": True,
    }
    base.update(over)
    return base


def test_T1_channel_valid_defaults() -> None:
    """Mục 19.5: Channel hợp lệ, mặc định daily_post_cap 10, P1, active."""
    ch = Channel.model_validate(_channel())
    assert ch.daily_post_cap == 10
    assert ch.posting_route == "P1"
    assert ch.status == "active"
    assert ch.category_level == 1
    assert Channel.model_validate(_channel(daily_post_cap=15)).daily_post_cap == 15


@pytest.mark.parametrize("cap", [16, 0])
def test_T1_channel_daily_post_cap_range(cap: int) -> None:
    """Mục 19.5, 17.3: daily_post_cap trong [1, 15]."""
    with pytest.raises(ValidationError):
        Channel.model_validate(_channel(daily_post_cap=cap))


def test_T1_channel_category_level_max_2() -> None:
    """Mục 19.5: category_level của kênh chỉ 1 hoặc 2."""
    with pytest.raises(ValidationError):
        Channel.model_validate(_channel(category_level=3))


def test_T1_channel_posting_route_p1_p2() -> None:
    """Mục 19.5: posting_route chỉ P1 | P2."""
    with pytest.raises(ValidationError):
        Channel.model_validate(_channel(posting_route="P3"))


def test_T1_channel_cart_enabled_required() -> None:
    """Mục 19.5: cart_enabled bắt buộc (không có mặc định)."""
    data = _channel()
    del data["cart_enabled"]
    with pytest.raises(ValidationError):
        Channel.model_validate(data)


# ---------- 19.5: PublishItem ----------


def _publish(**over: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "publish_id": "PB1",
        "production_run_id": "R1",
        "channel_id": "CH01",
        "product_id": "1737346155651237176",
        "product_url": "https://shop.tiktok.com/view/product/1737346155651237176",
        "caption": "Sò lạnh tản nhiệt",
        "aigc_label_required": False,
        "music_source": "commercial_music_library",
    }
    base.update(over)
    return base


def test_T1_publish_item_queued_needs_no_tiktok_id() -> None:
    """Mục 19.5: queued (mặc định) không cần tiktok_video_id, posted_by."""
    item = PublishItem.model_validate(_publish())
    assert item.status == "queued"
    assert item.tiktok_video_id is None


@pytest.mark.parametrize(
    "over",
    [
        {"tiktok_video_id": None, "posted_by": "nguoi_dang"},
        {"tiktok_video_id": "7400000000000000009", "posted_by": None},
        {},
    ],
)
def test_T1_publish_item_posted_needs_id_and_poster(over: dict[str, Any]) -> None:
    """Mục 19.5: đã đăng phải có tiktok_video_id và posted_by."""
    with pytest.raises(ValidationError, match="tiktok_video_id"):
        PublishItem.model_validate(_publish(status="posted", **over))


def test_T1_publish_item_posted_ok() -> None:
    """Mục 19.5: posted đủ tiktok_video_id và posted_by -> hợp lệ."""
    item = PublishItem.model_validate(
        _publish(status="posted", tiktok_video_id="7400000000000000009", posted_by="nguoi_dang")
    )
    assert item.status == "posted"


def test_T1_publish_item_music_source_literal() -> None:
    """Mục 19.5: music_source chỉ commercial_music_library | original | none."""
    with pytest.raises(ValidationError):
        PublishItem.model_validate(_publish(music_source="trending_sound"))


def test_T1_publish_item_status_literal() -> None:
    """Mục 19.5: status ngoài danh sách -> lỗi."""
    with pytest.raises(ValidationError):
        PublishItem.model_validate(_publish(status="published"))


# ---------- 19.5: CategoryProfile, AdsParams, CriterionSpec ----------


def _category_profile(**over: Any) -> dict[str, Any]:
    # Theo configs/category_profiles/990728.yaml (D-018)
    base: dict[str, Any] = {
        "category_id": "990728",
        "category_level": 3,
        "nhip": "vua",
        "W_days": 14,
        "refresh_hours": 24,
        "metric_chinh": "GMV",
        "axes": {"T1": "cao", "T2": "ly_tinh", "T3": "nhin_la_biet", "T4": "thuong"},
        "eval_profile_id": "dien_tu",
        "eval_profile_status": "preset",
    }
    base.update(over)
    return base


def test_T1_category_profile_valid_with_default_ads() -> None:
    """Mục 19.5: CategoryProfile hợp lệ; ads mặc định theo AdsParams."""
    cp = CategoryProfile.model_validate(_category_profile())
    assert cp.ads.cpo_cut_multiplier == 1.5
    assert cp.ads.eval_windows_days == [1, 7]
    assert cp.ads.roi_target is None
    assert cp.axes.T5 is None


@pytest.mark.parametrize("w", [6, 31])
def test_T1_category_profile_w_days_range(w: int) -> None:
    """Mục 19.5: W_days trong [7, 30]."""
    with pytest.raises(ValidationError):
        CategoryProfile.model_validate(_category_profile(W_days=w))


def test_T1_category_profile_axes_literal() -> None:
    """Mục 19.5: trục T2 chỉ ly_tinh | cam_tinh."""
    with pytest.raises(ValidationError):
        CategoryProfile.model_validate(
            _category_profile(axes={"T1": "cao", "T2": "khac", "T3": "phai_dung", "T4": "thuong"})
        )


def test_T1_ads_params_cpo_cut_multiplier_gt_1() -> None:
    """Mục 19.5: cpo_cut_multiplier > 1."""
    with pytest.raises(ValidationError):
        AdsParams.model_validate({"cpo_cut_multiplier": 1})
    assert AdsParams.model_validate({"cpo_cut_multiplier": 1.01}).cpo_cut_multiplier == 1.01


def test_T1_criterion_spec_weight_range() -> None:
    """Mục 19.5: weight và weight_prior trong [0,5; 5]."""
    ok = {"id": "A-1", "group": "A", "weight_prior": 1.0, "weight": 1.0}
    CriterionSpec.model_validate(ok)
    with pytest.raises(ValidationError):
        CriterionSpec.model_validate({**ok, "weight": 0.4})
    with pytest.raises(ValidationError):
        CriterionSpec.model_validate({**ok, "weight_prior": 5.1})
    with pytest.raises(ValidationError):
        CriterionSpec.model_validate({**ok, "group": "B"})


# ---------- 19.3, 19.4: EditPlan ----------


def _slot(i: int, block: str = "BODY") -> dict[str, Any]:
    return {"slot_id": i, "module_block": block, "role": f"role_{i}"}


def _edit_plan(n_slots: int) -> dict[str, Any]:
    blocks = ["HOOK"] + ["BODY"] * max(n_slots - 2, 0) + (["CTA"] if n_slots >= 2 else [])
    return {
        "genome_id": "G1",
        "variant_code": "V-1",
        "product_id": "1737346155651237176",
        "pipeline_type": "real_footage",
        "title_internal": "t",
        "music_mood": "upbeat",
        "slots": [_slot(i + 1, b) for i, b in enumerate(blocks[:n_slots])],
    }


def test_T1_edit_plan_min_3_slots() -> None:
    """Mục 19.4: slots tối thiểu 3."""
    with pytest.raises(ValidationError):
        EditPlan.model_validate(_edit_plan(2))
    plan = EditPlan.model_validate(_edit_plan(3))
    assert plan.aigc_status == "none"
    assert plan.disclosure_required is False


def test_T1_edit_plan_max_20_slots() -> None:
    """Mục 19.4: slots tối đa 20."""
    data = _edit_plan(20)
    EditPlan.model_validate(data)
    data["slots"].append(_slot(20))
    with pytest.raises(ValidationError):
        EditPlan.model_validate(data)


def test_T1_edit_slot_rules() -> None:
    """Mục 19.3: slot_id trong [1, 20]; module_block HOOK | BODY | CTA; SFX volume [0, 1]."""
    from src.core.schemas import EditSlot, SFXCue

    with pytest.raises(ValidationError):
        EditSlot.model_validate(_slot(21))
    with pytest.raises(ValidationError):
        EditSlot.model_validate({"slot_id": 1, "module_block": "INTRO", "role": "r"})
    with pytest.raises(ValidationError):
        SFXCue.model_validate({"anchor_text": "x", "volume": 1.5})
    assert SFXCue.model_validate({"anchor_text": "x"}).sfx_id == "none"


def test_T1_creative_genome_generation_non_negative() -> None:
    """Mục 19.2: generation >= 0; operation theo GenomeOperation."""
    from src.core.schemas import CreativeGenome

    genes = {
        "hook_gene_id": "h",
        "body_gene_id": "b",
        "persona_gene_id": "p",
        "cta_gene_id": "c",
        "visual_gene_id": "v",
        "editing_gene_id": "e",
    }
    base = {
        "genome_id": "G1",
        "product_id": "P1",
        "pipeline_type": "real_footage",
        "generation": 0,
        "genes": genes,
        "operation": "seed",
    }
    CreativeGenome.model_validate(base)
    with pytest.raises(ValidationError):
        CreativeGenome.model_validate({**base, "generation": -1})
    with pytest.raises(ValidationError):
        CreativeGenome.model_validate({**base, "operation": "clone"})
