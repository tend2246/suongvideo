"""Schema đầu ra của tác vụ phân tích (mục 11.9). V3: Pass 3 trên khung hình video tham khảo (mục 8.1)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from src.models.task_registry import register_task


class V3Scene(BaseModel):
    index: int = Field(ge=0)
    mo_ta: str  # diễn giải hành động, đối tượng, góc máy; không chép chữ trên màn hình nguyên văn
    loai_canh: Literal["can", "trung", "toan", "pov", "man_hinh"] | None = None  # enum storyboard mục 7.3
    san_pham_xuat_hien: bool | None = None
    visual_hook: str | None = None  # mục 8.1 Pass 3: diễn giải, không chép chữ trên màn hình


class V3Output(BaseModel):
    """A-5 người thật, A-6 hình thức quay, C-2 chứng minh bằng hình: thang 0–2 (mục 7.6)."""

    a5: int | None = Field(default=None, ge=0, le=2)  # thiếu căn cứ → null, không chấm 0 (mục 7.4)
    a6: int | None = Field(default=None, ge=0, le=2)
    c2: int | None = Field(default=None, ge=0, le=2)
    scenes: list[V3Scene] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)


register_task("V3", V3Output)
