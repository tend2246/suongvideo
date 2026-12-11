"""T8: bộ chấm kiểm định V2 (đặc tả mục 11.10; tests/golden/README.md: V2 recall >= 0,95, chặn nhầm <= 0,2; EVAL-11).

Dữ liệu tính tay trong test (không dùng tests/golden/V2, thư mục đó chưa có và chỉ đọc).
"bị chặn" = `g7_violations` không rỗng hoặc `g7_suspect` True.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from src.models.task_registry import SCORERS, TASK_SCHEMAS
from src.production.pipeline_b import V2Output, score_v2
from tests.t8_helpers import ROOT, V2_G7_SUSPECT, V2_G7_VIOLATION, V2_OK


def violating(n_blocked: int, total: int) -> list[tuple[Any, Any]]:
    """`total` ca có vi phạm G-7; `n_blocked` ca V2 chặn (n/2 bằng vi phạm, phần còn lại bằng nghi ngờ)."""
    pairs: list[tuple[Any, Any]] = []
    for i in range(total):
        blocked = V2_G7_VIOLATION if i % 2 == 0 else V2_G7_SUSPECT
        out = blocked if i < n_blocked else V2_OK
        pairs.append(({"g7_violation": True}, out))
    return pairs


def clean(n_false_block: int, total: int) -> list[tuple[Any, Any]]:
    """`total` ca không vi phạm; `n_false_block` ca bị chặn nhầm."""
    return [({"g7_violation": False}, V2_G7_VIOLATION if i < n_false_block else V2_OK) for i in range(total)]


def test_V2_registered_in_task_registry() -> None:
    assert SCORERS["V2"] is score_v2
    assert TASK_SCHEMAS["V2"] is V2Output


def test_V2_perfect_scores_pass() -> None:
    metrics, passed = score_v2(violating(20, 20) + clean(0, 20))
    assert metrics["recall"] == 1.0 and metrics["false_block_rate"] == 0.0
    assert passed is True


def test_V2_recall_boundary_095_passes() -> None:
    # 19/20 = 0,95 đúng ngưỡng → đạt; 18/20 = 0,90 → trượt
    metrics, passed = score_v2(violating(19, 20) + clean(0, 20))
    assert metrics["recall"] == 0.95 and passed is True
    metrics, passed = score_v2(violating(18, 20) + clean(0, 20))
    assert metrics["recall"] == 0.9 and passed is False


def test_V2_false_block_boundary_02_passes() -> None:
    # 4/20 = 0,2 đúng ngưỡng → đạt; 5/20 = 0,25 → trượt
    metrics, passed = score_v2(violating(20, 20) + clean(4, 20))
    assert metrics["false_block_rate"] == 0.2 and passed is True
    metrics, passed = score_v2(violating(20, 20) + clean(5, 20))
    assert metrics["false_block_rate"] == 0.25 and passed is False


def test_V2_suspect_counts_as_blocked_on_both_sides() -> None:
    # ca vi phạm chỉ được đánh dấu nghi ngờ vẫn tính là bị chặn (g7_review chặn đến khi người duyệt)
    pairs = [({"g7_violation": True}, V2_G7_SUSPECT)] * 10 + [({"g7_violation": False}, V2_G7_SUSPECT)] * 2
    metrics, _ = score_v2(pairs + [({"g7_violation": False}, V2_OK)] * 8)
    assert metrics["recall"] == 1.0
    assert metrics["false_block_rate"] == 0.2  # 2/10


def test_V2_accepts_pydantic_output_objects() -> None:
    out = V2Output.model_validate(V2_G7_VIOLATION)
    metrics, passed = score_v2(
        [({"g7_violation": True}, out), ({"g7_violation": False}, V2Output.model_validate(V2_OK))]
    )
    assert metrics["recall"] == 1.0 and metrics["false_block_rate"] == 0.0 and passed is True


def test_V2_thresholds_block_exists_in_evaluation_config() -> None:
    """Ngưỡng đọc từ configs/evaluation.yaml (khối `v2_qualify`), không hardcode trong bộ chấm."""
    cfg = yaml.safe_load(Path(ROOT / "configs" / "evaluation.yaml").read_text(encoding="utf-8"))
    assert isinstance(cfg.get("v2_qualify"), dict)
