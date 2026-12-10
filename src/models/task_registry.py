"""Đăng ký schema đầu ra và bộ chấm kiểm định theo tác vụ (đặc tả mục 11.9, 11.10).

Mỗi task dùng tác vụ (T4: L2, T6: L5, …) đăng ký schema Pydantic và bộ chấm của mình ở đây,
để `models test/benchmark/qualify` biết kiểm đầu ra thế nào.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from pydantic import BaseModel

# Bộ chấm nhận danh sách (expected, output) và trả (metrics, passed).
Scorer = Callable[[list[tuple[Any, Any]]], tuple[dict[str, Any], bool]]

TASK_SCHEMAS: dict[str, type[BaseModel]] = {}
SCORERS: dict[str, Scorer] = {}


def register_task(task_id: str, schema: type[BaseModel] | None = None, scorer: Scorer | None = None) -> None:
    if schema is not None:
        TASK_SCHEMAS[task_id] = schema
    if scorer is not None:
        SCORERS[task_id] = scorer
