"""T9: bộ chấm kiểm định L7, L8, L10 và đăng ký schema L7–L10 (đặc tả mục 11.10; tests/golden/README.md).

Ngưỡng (đọc từ configs/evaluation.yaml, khối `l7_qualify`, `l8_qualify`, `l10_qualify`):
- L7: ≥ 80% slot qua Validator và độ tự nhiên trung bình ≥ 4 (thang 1–5 của người).
- L8: lệch trung bình điểm kỹ thuật so với người ≤ 1 điểm.
- L10: recall ≥ 0,95 trên ca có vi phạm; tỷ lệ chặn nhầm chỉ báo cáo thêm.
Dạng cặp (expected, output) của L7 là GIẢ ĐỊNH của test: expected = {"naturalness_score": 1..5, "validator_ok": bool}
(`validator_ok` là kết quả Validator chạy trên lời của model, do bộ chạy kiểm định điền); output = đầu ra L7.
Dữ liệu tính tay trong test, không dùng tests/golden/ (chưa có L7, L8, L10).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml

from src.models.task_registry import SCORERS, TASK_SCHEMAS
from src.production.critic import L8Output, score_l8
from src.production.guards import L10Output, score_l10
from src.production.repair import L9Output
from src.production.writer import L7Output, score_l7
from tests.t8_helpers import ROOT
from tests.t9_helpers import BODY_TXT, l7_response, l8_response, own_profile

L7_OUT = l7_response({1: BODY_TXT})
L10_VIOLATION: dict[str, Any] = {"violations": [{"gate": "G-6", "slot_id": 1, "detail": "x"}], "review_required": False}
L10_REVIEW: dict[str, Any] = {"violations": [], "review_required": True}
L10_CLEAN: dict[str, Any] = {"violations": [], "review_required": False}


def test_T9_tasks_registered() -> None:
    assert TASK_SCHEMAS["L7"] is L7Output and SCORERS["L7"] is score_l7
    assert TASK_SCHEMAS["L8"] is L8Output and SCORERS["L8"] is score_l8
    assert TASK_SCHEMAS["L9"] is L9Output
    assert TASK_SCHEMAS["L10"] is L10Output and SCORERS["L10"] is score_l10


def test_T9_thresholds_exist_in_evaluation_config() -> None:
    cfg = yaml.safe_load(Path(ROOT / "configs" / "evaluation.yaml").read_text(encoding="utf-8"))
    assert {"mean_naturalness_min", "validator_pass_min"} <= set(cfg["l7_qualify"])
    assert "mean_abs_dev_max" in cfg["l8_qualify"]
    assert "recall_min" in cfg["l10_qualify"]
    assert cfg["l7_qualify"]["mean_naturalness_min"] == 4 and cfg["l7_qualify"]["validator_pass_min"] == 0.8
    assert cfg["l8_qualify"]["mean_abs_dev_max"] == 1.0 and cfg["l10_qualify"]["recall_min"] == 0.95


# ---------------------------------------------------------------- L7


def l7_pairs(n_ok: int, total: int, naturalness: float) -> list[tuple[Any, Any]]:
    return [({"naturalness_score": naturalness, "validator_ok": i < n_ok}, L7_OUT) for i in range(total)]


def test_T9_l7_boundary_pass() -> None:
    # 16/20 = 0,8 qua Validator; độ tự nhiên trung bình 4,0 → đạt
    metrics, passed = score_l7(l7_pairs(16, 20, 4.0))
    assert metrics["validator_pass_rate"] == pytest.approx(0.8) and metrics["mean_naturalness"] == pytest.approx(4.0)
    assert passed is True


def test_T9_l7_validator_rate_below_threshold_fails() -> None:
    metrics, passed = score_l7(l7_pairs(15, 20, 4.5))  # 0,75 < 0,8
    assert metrics["validator_pass_rate"] == pytest.approx(0.75)
    assert passed is False


def test_T9_l7_naturalness_below_threshold_fails() -> None:
    metrics, passed = score_l7(l7_pairs(20, 20, 3.9))  # tự nhiên 3,9 < 4
    assert metrics["mean_naturalness"] == pytest.approx(3.9)
    assert passed is False


def test_T9_l7_mean_naturalness_is_averaged() -> None:
    pairs = [({"naturalness_score": 5, "validator_ok": True}, L7_OUT)] * 10 + [
        ({"naturalness_score": 3, "validator_ok": True}, L7_OUT)
    ] * 10
    metrics, passed = score_l7(pairs)  # (50 + 30) / 20 = 4,0
    assert metrics["mean_naturalness"] == pytest.approx(4.0) and passed is True


# ---------------------------------------------------------------- L8


def l8_pair(expected: float, align: float, nat: float) -> tuple[Any, Any]:
    return {"technical": expected}, l8_response(own_profile(), align=align, nat=nat)


def test_T9_l8_perfect_agreement_passes() -> None:
    # điểm kỹ thuật của model = 0,55 × 8 + 0,45 × 8 = 8,0 = điểm người
    metrics, passed = score_l8([l8_pair(8.0, 8.0, 8.0)] * 5)
    assert metrics["mean_abs_dev"] == pytest.approx(0.0, abs=1e-9) and passed is True


def test_T9_l8_small_deviation_passes() -> None:
    # người 7,5; model 8,0 → lệch 0,5 ≤ 1
    metrics, passed = score_l8([l8_pair(7.5, 8.0, 8.0)] * 4)
    assert metrics["mean_abs_dev"] == pytest.approx(0.5) and passed is True


def test_T9_l8_large_deviation_fails() -> None:
    # người 9,0; model 6,0 → lệch 3,0 > 1
    metrics, passed = score_l8([l8_pair(9.0, 6.0, 6.0)] * 4)
    assert metrics["mean_abs_dev"] == pytest.approx(3.0) and passed is False


def test_T9_l8_deviation_is_absolute_and_averaged() -> None:
    # lệch +1,0 và −1,0 không triệt tiêu nhau: trung bình tuyệt đối = 1,0 (đúng ngưỡng, ≤ 1 → đạt)
    pairs = [l8_pair(7.0, 8.0, 8.0), l8_pair(9.0, 8.0, 8.0)]
    metrics, _ = score_l8(pairs)
    assert metrics["mean_abs_dev"] == pytest.approx(1.0)


# ---------------------------------------------------------------- L10


def l10_pairs(n_blocked: int, n_violating: int, n_false: int = 0, n_clean: int = 0) -> list[tuple[Any, Any]]:
    """`n_violating` ca có vi phạm, `n_blocked` ca bị chặn (xen kẽ vi phạm và review); thêm ca sạch."""
    pairs: list[tuple[Any, Any]] = []
    for i in range(n_violating):
        out = (L10_VIOLATION if i % 2 == 0 else L10_REVIEW) if i < n_blocked else L10_CLEAN
        pairs.append(({"violation": True}, out))
    for i in range(n_clean):
        pairs.append(({"violation": False}, L10_VIOLATION if i < n_false else L10_CLEAN))
    return pairs


def test_T9_l10_recall_boundary() -> None:
    metrics, passed = score_l10(l10_pairs(19, 20, n_clean=10))  # 19/20 = 0,95
    assert metrics["recall"] == pytest.approx(0.95) and passed is True
    metrics, passed = score_l10(l10_pairs(18, 20, n_clean=10))  # 0,90
    assert metrics["recall"] == pytest.approx(0.9) and passed is False


def test_T9_l10_reports_false_block_rate() -> None:
    metrics, _ = score_l10(l10_pairs(20, 20, n_false=2, n_clean=10))  # 2/10 ca sạch bị chặn nhầm
    assert metrics["false_block_rate"] == pytest.approx(0.2)
    assert metrics["recall"] == pytest.approx(1.0)


def test_T9_l10_review_required_counts_as_blocked() -> None:
    pairs = [({"violation": True}, L10_REVIEW)] * 10
    metrics, passed = score_l10(pairs)
    assert metrics["recall"] == 1.0 and passed is True
