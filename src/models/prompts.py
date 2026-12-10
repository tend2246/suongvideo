"""Nạp prompt Jinja2 `prompts/<task_id>/v<n>.md` (đặc tả mục 11.9 bước 3).

`prompt_version` = tên file không đuôi. Phần cố định đứng đầu, phần thay đổi đứng cuối (để tận dụng cache).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from jinja2 import Environment, StrictUndefined

_ENV = Environment(undefined=StrictUndefined, keep_trailing_newline=True, autoescape=False)


def load_prompt(path: str | Path) -> tuple[str, str]:
    p = Path(path)
    return p.read_text(encoding="utf-8"), p.stem


def render(path: str | Path, variables: dict[str, Any]) -> tuple[str, str]:
    template, version = load_prompt(path)
    return _ENV.from_string(template).render(**variables), version
