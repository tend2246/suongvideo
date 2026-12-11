"""Hợp đồng dữ liệu Pydantic v2 – đặc tả v3.6 mục 19.1–19.5, chép nguyên tên trường và luật.

Khác biệt duy nhất so với đặc tả là cú pháp kiểu (`X | None` thay `Optional[X]`, `dict[str, Any]` thay `dict`)
để qua mypy strict; hành vi giữ nguyên. Hợp đồng Model Gateway (19.6) nằm ở `src/models/config.py`.
"""

from __future__ import annotations

from typing import Any, Literal, Self

from pydantic import BaseModel, Field, model_validator

# ---------------------------------------------------------------------------
# 19.1. Shared enums
# ---------------------------------------------------------------------------

PipelineType = Literal["real_footage", "ai_character"]
GenomeOperation = Literal["seed", "mutation", "crossover", "refresh", "manual"]
RightsStatus = Literal["owned", "licensed", "shop_owned", "reference_only", "permission_pending", "restricted"]

# Hằng thêm ngoài đặc tả (tiện dùng): chỉ ba trạng thái này vào production pool (mục 5.8, 9.3).
PRODUCTION_RIGHTS: frozenset[str] = frozenset({"owned", "licensed", "shop_owned"})

# ---------------------------------------------------------------------------
# 19.2. Genome contract
# ---------------------------------------------------------------------------


class GenomeGenes(BaseModel):
    hook_gene_id: str
    body_gene_id: str
    persona_gene_id: str
    cta_gene_id: str
    visual_gene_id: str
    editing_gene_id: str
    pipeline_specific: dict[str, Any] = Field(default_factory=dict)


class CreativeGenome(BaseModel):
    genome_id: str
    product_id: str
    pipeline_type: PipelineType
    generation: int = Field(ge=0)
    parent_ids: list[str] = Field(default_factory=list)
    seed_blueprint_ids: list[str] = Field(default_factory=list)
    genes: GenomeGenes
    operation: GenomeOperation
    mutation_history: list[dict[str, Any]] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# 19.3. Edit slot contract
# ---------------------------------------------------------------------------


class SFXCue(BaseModel):
    anchor_text: str
    sfx_id: Literal["vine_boom", "whoosh", "pop", "ding", "record_scratch", "none"] = "none"
    volume: float = Field(default=0.4, ge=0.0, le=1.0)


class EditSlot(BaseModel):
    slot_id: int = Field(ge=1, le=20)
    module_block: Literal["HOOK", "BODY", "CTA"]
    role: str
    visual_asset_ids: list[str] = Field(default_factory=list)
    clip_ids: list[str] = Field(default_factory=list)
    speaker_id: str | None = None
    emotion: str | None = None
    voiceover_vi: str = ""
    claim_refs: list[str] = Field(default_factory=list)
    target_duration_sec: float | None = None
    caption_highlight: str | None = None
    sfx: SFXCue | None = None


# ---------------------------------------------------------------------------
# 19.4. Edit plan contract
# ---------------------------------------------------------------------------


class EditPlan(BaseModel):
    genome_id: str
    variant_code: str
    product_id: str
    pipeline_type: PipelineType
    blueprint_ids: list[str] = Field(default_factory=list)
    title_internal: str
    music_mood: str
    slots: list[EditSlot] = Field(min_length=3, max_length=20)
    aigc_status: Literal["none", "partial", "substantial", "unknown"] = "none"
    disclosure_required: bool = False


# ---------------------------------------------------------------------------
# 19.5. Discovery & Evaluation contracts (v3.3)
# ---------------------------------------------------------------------------

TrendLabel = Literal["REPOST", "PAID_DRIVEN", "VIRAL_NO_SALE", "RISING", "WINNER", "COOLING", "WATCH", "NONE"]
# Năm nhãn đầu cho video cào về; DANG, SUA, HUY cho video tự làm (mục 7.10).
EvalLabel = Literal[
    "MAU_HOC",
    "THANG_NGOAI_NOI_DUNG",
    "CHUA_PHAN_PHOI",
    "LOAI",
    "LOAI_CONG",  # video cào về
    "DANG",
    "SUA",
    "HUY",  # video tự làm
]
ResultLabel = Literal["CHUA_DU_DU_LIEU", "KHONG_CAN", "TOT_CHUYEN_DOI", "TOT_CHU_Y", "TRUNG_BINH", "KEM"]
ProfileStatus = Literal["preset", "calibrated", "production", "retired"]
GateResult = Literal["pass", "fail", "unverified"]

# Hằng thêm ngoài đặc tả, nội dung đúng tập nhãn trong validator mục 19.5.
SCRAPED_LABELS: frozenset[str] = frozenset({"MAU_HOC", "THANG_NGOAI_NOI_DUNG", "CHUA_PHAN_PHOI", "LOAI", "LOAI_CONG"})
OWN_LABELS: frozenset[str] = frozenset({"DANG", "SUA", "HUY"})


class CategoryAxes(BaseModel):
    T1: Literal["thap", "cao"]
    T2: Literal["ly_tinh", "cam_tinh"]
    T3: Literal["nhin_la_biet", "phai_dung"]
    T4: Literal["thuong", "co_dieu_kien", "dac_biet"]
    T5: Literal["P0-33", "P33-66", "P66-100"] | None = None  # theo sản phẩm


class AdsParams(BaseModel):
    roi_target: float | None = None  # chuyên gia nhập theo ngành
    cpo_cut_multiplier: float = Field(default=1.5, gt=1)
    cut_bottom_pct: float = Field(default=20, ge=0, le=50)
    top_n_by_spend: int = Field(default=100, ge=10)
    eval_windows_days: list[int] = Field(default_factory=lambda: [1, 7])
    khong_can_days: int = Field(default=7, ge=1)


class CategoryProfile(BaseModel):
    category_id: str
    category_level: int = Field(ge=1, le=3)
    nhip: Literal["nhanh", "vua", "cham"]
    W_days: int = Field(ge=7, le=30)
    refresh_hours: int = Field(ge=12, le=72)
    metric_chinh: Literal["ORD", "GMV"]
    axes: CategoryAxes
    eval_profile_id: str | None = None
    eval_profile_status: ProfileStatus | None = None
    t_peak_days: float | None = None
    event_window: bool = False
    ads: AdsParams = Field(default_factory=AdsParams)


class CriterionSpec(BaseModel):
    id: str  # A-1…C-8 hoặc mã bổ sung (F-1, B-1…)
    group: Literal["A", "C"]
    weight_prior: float = Field(ge=0.5, le=5)
    weight_data: float | None = None
    weight: float = Field(ge=0.5, le=5)
    anchors: dict[Literal["0", "1", "2"], str] | None = None
    origin: str | None = None  # "lõi" | "bước 5, lift 1,6" | căn cứ nghiên cứu


class EvalProfile(BaseModel):
    profile_id: str
    category_id: str | None = None
    preset: str
    version: str
    status: ProfileStatus
    axes: CategoryAxes
    alpha: float = Field(ge=0, le=1)
    cqi_threshold: float = Field(ge=0.5, le=1)
    asl_percentiles: dict[str, float | None] = Field(default_factory=dict)
    gates: list[str]
    gate_refs: dict[str, str] = Field(default_factory=dict)
    criteria: list[CriterionSpec]
    deductions: dict[str, float]
    calibration: dict[str, Any] = Field(default_factory=dict)
    history: list[dict[str, Any]] = Field(default_factory=list)


class CriterionScore(BaseModel):
    score: Literal[0, 1, 2] | None = None  # None = thiếu đầu vào, không chấm 0
    evidence: str  # mốc giây + mô tả diễn giải
    by: Literal["llm", "human"]


class VideoEval(BaseModel):
    eval_id: str
    subject_type: Literal["scraped", "own"]
    video_id: str | None = None
    genome_id: str | None = None
    production_run_id: str | None = None
    profile_id: str
    profile_version: str
    profile_status: ProfileStatus
    gates: dict[str, GateResult]
    gates_failed: list[str] = Field(default_factory=list)
    scores: dict[str, CriterionScore] = Field(default_factory=dict)
    A: float | None = Field(default=None, ge=0, le=1)
    C: float | None = Field(default=None, ge=0, le=1)
    deductions: dict[str, float] = Field(default_factory=dict)
    cqi: float | None = Field(default=None, ge=0, le=1)
    cqi_completeness: float | None = Field(default=None, ge=0, le=1)
    cqi_advisory: bool = True
    non_content_cause: Literal["paid", "follower_reach", "sale_event"] | None = None
    trend_score: float | None = None
    trend_pct: float | None = None
    result_label: ResultLabel | None = None
    eval_label: EvalLabel
    paid_reference: bool = False
    reviewed_by: str | None = None

    @model_validator(mode="after")
    def check_rules(self) -> Self:
        if self.subject_type == "scraped" and not self.video_id:
            raise ValueError("video cào về cần video_id")
        if self.subject_type == "own" and not self.genome_id:
            raise ValueError("video tự làm cần genome_id")
        if self.gates_failed and self.eval_label not in ("LOAI_CONG", "HUY"):
            raise ValueError("trượt cổng chỉ nhận LOAI_CONG hoặc HUY")
        if (self.subject_type == "scraped") != (self.eval_label in SCRAPED_LABELS):
            raise ValueError("eval_label không khớp subject_type")
        if (
            self.subject_type == "scraped"
            and self.cqi_completeness is not None
            and self.cqi_completeness < 0.7
            and self.reviewed_by is None
        ):
            raise ValueError("cqi_completeness < 0,7 cần người duyệt")
        if self.profile_status == "production" and self.cqi_advisory:
            raise ValueError("hồ sơ production: CQI có quyền chặn, cqi_advisory phải là False")
        if self.eval_label == "THANG_NGOAI_NOI_DUNG" and self.cqi_advisory and not self.non_content_cause:
            raise ValueError("CQI tư vấn: THANG_NGOAI_NOI_DUNG cần nguyên nhân ngoài nội dung")
        return self


class Channel(BaseModel):
    channel_id: str
    shop_id: str | None = None
    handle: str
    main_category_id: str
    category_level: int = Field(default=1, ge=1, le=2)
    cart_enabled: bool
    special_category_ok: bool = False
    daily_post_cap: int = Field(default=10, ge=1, le=15)
    min_gap_minutes: int = Field(default=30, ge=0)
    posting_route: Literal["P1", "P2"] = "P1"
    status: Literal["active", "paused", "warned"] = "active"


class PublishItem(BaseModel):
    publish_id: str
    production_run_id: str
    channel_id: str
    product_id: str
    product_url: str
    caption: str
    hashtags: list[str] = Field(default_factory=list)
    aigc_label_required: bool
    music_source: Literal["commercial_music_library", "original", "none"]
    status: Literal["queued", "posted", "failed", "withdrawn", "blocked_duplicate"] = "queued"
    approved_by: str | None = None
    tiktok_video_id: str | None = None
    posted_by: str | None = None

    @model_validator(mode="after")
    def posted_needs_id(self) -> Self:
        if self.status == "posted" and not (self.tiktok_video_id and self.posted_by):
            raise ValueError("đã đăng phải có tiktok_video_id và posted_by")
        return self
