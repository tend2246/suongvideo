"""Schema J8a (mục 7.3) và đầu ra tác vụ L2 (mục 11.9: J8a + J8b chung một lần gọi, tách hai khối).

Mọi trường nội dung cho phép null: chỉ điền khi có căn cứ (mục 7.3), thiếu thì null, không đoán.
Trường mô tả là diễn giải, không chép nguyên văn lời thoại hay chữ trên màn hình (mục 5.8, EVAL-09).
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from src.models.task_registry import register_task

HookType = Literal[
    "cau_hoi",
    "neu_van_de",
    "ket_qua_truoc",
    "so_sanh",
    "phan_ung",
    "gia_khuyen_mai",
    "mo_hop",
    "thu_test",
    "tinh_huong_pov",
    "khac",
]
FormatType = Literal[
    "review_noi",
    "demo_dung_thu",
    "try_on",
    "mo_hop",
    "so_sanh",
    "truoc_sau",
    "ke_chuyen",
    "tra_loi_binh_luan",
    "showcase_khong_loi",
    "khac",
]
KieuLoi = Literal["voiceover", "noi_truoc_camera", "khong_loi", "chi_chu_tren_man_hinh"]
CtaType = Literal["mem", "truc_tiep", "khuyen_mai", "khong_co"]
SampleRole = Literal["top_trend", "paid_trend", "hook", "control", "product_lookup"]
StoryboardSource = Literal["media", "operator", "mixed"]


def _all_required(schema: dict[str, Any]) -> None:
    """Bắt model viết đủ mọi khóa, thiếu căn cứ thì null (D-084).

    Khóa không bắt buộc cho phép bộ sinh JSON theo schema đóng ngoặc ngay: 57/57 video học ra storyboard rỗng mà
    trạng thái vẫn là ok. Chỉ đổi schema gửi model; khi đọc, khóa thiếu vẫn thành null như trước."""
    schema["required"] = list(schema.get("properties", {}))


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_extra=_all_required)


class J8aScene(_Strict):
    tu_giay: float | None = Field(default=None, ge=0)
    den_giay: float | None = Field(default=None, ge=0)
    loai_canh: Literal["can", "trung", "toan", "pov", "man_hinh"] | None = None
    hanh_dong: str | None = None
    san_pham_hien: bool | None = None
    chu_tren_man_hinh: str | None = None
    kieu_chu: Literal["tieu_de", "phu_de", "nhan_manh", "khong"] | None = None
    chuyen_canh: Literal["cat", "truot", "zoom", "khong"] | None = None
    nhip_nhac: Literal["cham", "vua", "nhanh", "khong_nhac"] | None = None


class J8aScriptPart(_Strict):
    phan: Literal["hook", "body", "proof", "cta"]
    tu_giay: float | None = Field(default=None, ge=0)
    den_giay: float | None = Field(default=None, ge=0)
    y_chinh: str | None = None


class J8aClaim(_Strict):
    tom_luoc: str | None = None
    claim_type: Literal["thong_so", "cong_dung", "ket_qua", "gia", "bao_hanh", "khac"] | None = None
    giay: float | None = Field(default=None, ge=0)


class J8aFeatures(_Strict):
    video_id: str | None = None
    schema_version: str = "j8a-v1"
    sample_role: SampleRole | None = None
    hook_type: HookType | None = None
    hook_dien_giai: str | None = None
    lo_san_pham_giay: float | None = Field(default=None, ge=0)
    format: FormatType | None = None
    kieu_loi: KieuLoi | None = None
    do_dai_giay: float | None = Field(default=None, ge=0)
    so_canh: int | None = Field(default=None, ge=0)
    asl_giay: float | None = Field(default=None, ge=0)
    cta_type: CtaType | None = None
    cta_giay: float | None = Field(default=None, ge=0)
    nhac_gia: bool | None = None
    nhac_khuyen_mai: bool | None = None
    chu_tren_man_hinh: bool | None = None
    claims: list[J8aClaim] = Field(default_factory=list)
    video_ai: bool | None = None
    storyboard: list[J8aScene] = Field(default_factory=list)
    kich_ban_dien_giai: list[J8aScriptPart] = Field(default_factory=list)
    nhac_mood: str | None = None
    storyboard_source: StoryboardSource | None = None
    transcript_has_timestamps: bool | None = None
    keyframe_count: int | None = Field(default=None, ge=0)
    d1_raw_ref: str | None = None
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)


class L2Output(_Strict):
    """Khối `features` (J8a). Khối `eval` (J8b) thêm ở T5."""

    features: J8aFeatures
    eval: dict[str, Any] | None = None


register_task("L2", L2Output)
