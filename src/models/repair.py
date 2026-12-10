"""Kiểm đầu ra JSON bằng Pydantic và dựng thông báo lỗi để gửi lại (đặc tả mục 11.9 bước 6)."""

from __future__ import annotations

import json
import re
from typing import Any

from pydantic import BaseModel, ValidationError

_FENCE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.DOTALL)


class OutputInvalid(ValueError):
    pass


def parse_output(text: str, schema: type[BaseModel]) -> dict[str, Any]:
    """Parse chuỗi JSON (bỏ rào ```json nếu có) và kiểm schema; sai thì raise OutputInvalid kèm lỗi."""
    m = _FENCE.match(text)
    raw = m.group(1) if m else text
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        raise OutputInvalid(f"Không phải JSON hợp lệ: {e}") from e
    try:
        return schema.model_validate(data).model_dump(mode="json")
    except ValidationError as e:
        raise OutputInvalid(f"Sai schema: {e}") from e


def repair_prompt(original_prompt: str, error: str) -> str:
    return (
        f"{original_prompt}\n\n"
        "LƯU Ý: phản hồi trước không hợp lệ. Lỗi kiểm tra:\n"
        f"{error}\n"
        "Trả lại đúng một đối tượng JSON theo schema, không thêm chữ nào khác."
    )
