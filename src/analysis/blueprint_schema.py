"""Creative Blueprint (đặc tả mục 8.2) và đầu ra của tác vụ L5.

`L5Output`: phần sáng tạo model được phép điền (cấu trúc và ý, không lời thoại gốc).
`Blueprint`: bản đầy đủ; trường tất định (id, nguồn, source_eval, target_criteria, claims_excluded…) do code điền.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.models.task_registry import register_task


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class BlueprintHook(_Strict):
    pattern: str
    purpose: str
    target_duration_sec: tuple[float, float]
    spoken_hook_required: bool


class BlueprintBody(_Strict):
    sequence: list[str] = Field(min_length=1)
    proof_requirements: list[str] = Field(default_factory=list)
    objection_targets: list[str] = Field(default_factory=list)


class BlueprintVoiceover(_Strict):
    style: str
    tone: str
    speech_density: str


class BlueprintPacing(_Strict):
    target_asl_sec: tuple[float, float]
    cut_density: str


class BlueprintCta(_Strict):
    type: str
    placement: str


class L5Output(_Strict):
    """Phần model viết (L5). Không có lời thoại nguồn, không có claim."""

    format_family: str
    recommended_pipeline: str
    hook: BlueprintHook
    body: BlueprintBody
    voiceover: BlueprintVoiceover
    pacing: BlueprintPacing
    cta: BlueprintCta
    transfer_notes: list[str] = Field(default_factory=list)
    do_not_copy: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0, le=1)


class SourceEval(_Strict):
    video_id: str
    eval_label: str
    trend_label: str | None = None
    cqi: float | None = None
    profile_id: str
    profile_version: str
    paid_reference: bool = False
    strong_criteria: list[str] = Field(default_factory=list)


class TargetCriterion(_Strict):
    id: str
    weight: float
    how_to_reach_level_2: str | None = None  # None khi hồ sơ không có neo mức 2 (không bịa)


class Blueprint(L5Output):
    blueprint_id: str
    product_id: str
    blueprint_mode: Literal["one_to_one", "synthesized"] = "one_to_one"
    source_video_ids: list[str]
    reference_usage: Literal["analysis_only"] = "analysis_only"
    category_id: str | None = None
    source_eval: list[SourceEval]
    target_criteria: list[TargetCriterion]
    claims_excluded: list[dict[str, Any]] = Field(default_factory=list)
    profile_status: Literal["preset", "calibrated", "production"] = "preset"
    paid_reference: bool = False
    exploration: bool = False
    review_status: Literal["pending", "approved", "rejected"] = "pending"  # duyệt 100% (16.6); S-021
    approved_by: str | None = None  # người duyệt blueprint (16.6, APPR-01)

    @model_validator(mode="after")
    def _check(self) -> Blueprint:
        if self.blueprint_mode == "one_to_one" and len(self.source_video_ids) != 1:
            raise ValueError("one_to_one cần đúng 1 video nguồn")
        if {e.video_id for e in self.source_eval} != set(self.source_video_ids):
            raise ValueError("source_eval phải khớp source_video_ids")
        return self


register_task("L5", L5Output)
