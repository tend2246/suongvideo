"""T9 trần chi phí 5.000đ/video (đặc tả mục 22.13, 11.4; COST-01; D-011, D-012, D-051).

Đơn giá đọc từ configs/production_cost.yaml (qua tests/t8_helpers.cost_cfg, copy sâu). Số tính tay:
- Ảnh Batch 1K: 0,034 USD × hệ số làm lại 1,3 × 27.068 (VND/USD đã gồm phí thẻ 3%) = 1.196,4056đ/ảnh.
- TTS Google Chirp 3: HD: 30 USD/triệu ký tự, miễn phí 1.000.000 ký tự đầu tháng.
- LLM API (Haiku): (16.500 × 0,1 + 3.900 × 0,5) / 1.000.000 USD × 27.068.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

import pytest
import yaml

from src.core.db import open_db
from src.production.cost_b import CostDecision
from src.production.cost_plan import estimate_plan_cost, gate_cost, run_models_by_task, write_cost_report
from tests.t8_helpers import ROOT, cost_cfg

IMG = 0.034 * 1.3 * 27068  # 1.196,4056đ


def test_COST_01_pipeline_a_free_tts_costs_zero() -> None:
    assert estimate_plan_cost(pipeline="A", tts_chars=450, new_images=0, cost_cfg=cost_cfg()) == 0.0


def test_COST_01_pipeline_a_tts_beyond_free_quota() -> None:
    # đã dùng 1.000.000 ký tự (hết hạn mức) + 10.000 ký tự: 10.000/1.000.000 × 30 = 0,3 USD → 0,3 × 27.068 = 8.120,4đ
    got = estimate_plan_cost(
        pipeline="A", tts_chars=10_000, new_images=0, cost_cfg=cost_cfg(), tts_used_chars_this_month=1_000_000
    )
    assert got == pytest.approx(8120.4)


def test_COST_01_pipeline_a_ignores_images() -> None:
    assert estimate_plan_cost(pipeline="A", tts_chars=450, new_images=3, cost_cfg=cost_cfg()) == 0.0


def test_COST_01_pipeline_a_llm_api_adds_cost() -> None:
    price = yaml.safe_load((ROOT / "configs" / "models.yaml").read_text(encoding="utf-8"))["models"][
        "api_claude_haiku"
    ]["price_usd_per_mtok"]
    expected = (
        (16500 * price["in"] + 3900 * price["out"]) / 1_000_000 * 27068
    )  # (16.500 × giá vào + 3.900 × giá ra) / 1e6 USD, nhân tỷ giá
    got = estimate_plan_cost(pipeline="A", tts_chars=450, new_images=0, cost_cfg=cost_cfg(), llm_api=True)
    assert got == pytest.approx(expected) and got > 0


def test_COST_01_pipeline_b_three_images() -> None:
    # 3 × 1.196,4056 = 3.589,2168đ; TTS 450 ký tự trong hạn mức miễn phí = 0
    got = estimate_plan_cost(pipeline="B", tts_chars=450, new_images=3, cost_cfg=cost_cfg())
    assert got == pytest.approx(3 * IMG, rel=1e-6)
    assert got == pytest.approx(3589.2, abs=0.1)


# ---------------------------------------------------------------- gate_cost


def gate(pipeline: str, **over: Any) -> CostDecision:
    kwargs: dict[str, Any] = {
        "pipeline": pipeline,
        "tts_chars": 450,
        "new_images": 0,
        "library_images_available": 0,
        "has_footage": False,
        "cost_cfg": cost_cfg(),
    }
    kwargs.update(over)
    return gate_cost(**kwargs)


def test_COST_01_pipeline_a_under_cap_proceeds() -> None:
    d = gate("A")
    assert d.action == "proceed" and d.est_cost_vnd == 0.0 and d.reason is None


def test_COST_01_pipeline_a_over_cap_is_cancelled_with_cost_cap() -> None:
    """Pipeline A không còn bậc để hạ: hết hạn mức TTS miễn phí, 10.000 ký tự = 8.120,4đ > 5.000đ → HUY cost_cap."""
    cfg = cost_cfg()
    cfg["tts"]["google_chirp3_hd"]["free_chars_per_month"] = 0
    d = gate("A", tts_chars=10_000, cost_cfg=cfg, has_footage=True)
    assert d.action == "cancel" and d.reason == "cost_cap" and d.label == "HUY"
    assert d.est_cost_vnd == pytest.approx(8120.4)


def test_COST_01_cap_is_read_from_config() -> None:
    cfg = cost_cfg()
    cfg["cost_cap_vnd_per_video"] = 3000
    d = gate("B", new_images=3, cost_cfg=cfg, has_footage=False)  # 3.589đ > 3.000đ, không có thư viện
    assert d.action == "cancel" and d.reason == "cost_cap"


def test_COST_01_pipeline_b_within_cap_proceeds() -> None:
    d = gate("B", new_images=3)  # 3.589đ ≤ 5.000đ
    assert d.action == "proceed" and d.new_images == 3 and d.steps == []


def test_COST_01_pipeline_b_reduces_new_images_using_library() -> None:
    # 5 ảnh mới = 5.982đ > 5.000đ; thư viện có sẵn 2 ảnh → hạ vừa đủ về 4 ảnh = 4.785,6đ ≤ 5.000đ
    d = gate("B", new_images=5, library_images_available=2)
    assert d.action == "proceed" and d.new_images == 4 and d.steps == ["reduce_new_images"]
    assert d.est_cost_vnd == pytest.approx(4 * IMG, rel=1e-6)


def test_COST_01_pipeline_b_switches_to_a_when_footage_exists() -> None:
    d = gate("B", new_images=7, has_footage=True)  # 7 × 1.196,4 = 8.374,8đ
    assert d.action == "switch_to_pipeline_a"


def test_COST_01_pipeline_b_cancelled_without_footage() -> None:
    d = gate("B", new_images=7, has_footage=False)
    assert d.action == "cancel" and d.reason == "cost_cap" and d.label == "HUY"
    assert d.est_cost_vnd == pytest.approx(7 * IMG, rel=1e-6)


# ---------------------------------------------------------------- báo cáo chi phí


def report(tmp_path: Path, **over: Any) -> dict[str, Any]:
    kwargs: dict[str, Any] = {
        "run_id": "run_t9",
        "pipeline": "B",
        "estimated_vnd": 3589.2,
        "actual_images_vnd": 3589.2,
        "tts_vnd": 0.0,
        "models_by_task": {
            "L7": {"calls": 1, "repaired": 0, "failed": 0, "tokens_in": 10, "tokens_out": 5, "usd": 0.0}
        },
        "cost_cfg": cost_cfg(),
    }
    kwargs.update(over)
    path = tmp_path / "cost_report.json"
    ret = write_cost_report(path, **kwargs)
    on_disk = json.loads(path.read_text(encoding="utf-8"))
    assert on_disk == ret  # giá trị trả về chính là nội dung file
    return on_disk


def test_COST_01_report_fields(tmp_path: Path) -> None:
    r = report(tmp_path)
    assert r["run_id"] == "run_t9" and r["mode"] == "B"
    assert r["fx"]["usd_vnd"] == 26280 and r["fx"]["card_fee_pct"] == 3.0
    assert r["models"]["by_task"]["L7"]["calls"] == 1
    assert "local_seconds" in r["models"]
    assert r["cost"]["vnd_total"] == pytest.approx(3589.2)
    assert r["estimated_vnd"] == pytest.approx(3589.2)
    assert r["deviation_pct"] == pytest.approx(0.0, abs=0.01)
    assert r["warnings"] == []


def test_COST_01_report_warns_when_deviation_over_30_percent(tmp_path: Path) -> None:
    # thực tế 5.000đ so với ước tính 3.589,2đ: (5.000 − 3.589,2) / 3.589,2 = 39,3% > 30% → cảnh báo cập nhật đơn giá
    r = report(tmp_path, actual_images_vnd=5000.0)
    assert r["cost"]["vnd_total"] == pytest.approx(5000.0)
    assert r["deviation_pct"] == pytest.approx(39.3, abs=0.1)
    assert r["warnings"]


def test_COST_01_report_total_includes_tts(tmp_path: Path) -> None:
    r = report(tmp_path, actual_images_vnd=3000.0, tts_vnd=500.0, estimated_vnd=3500.0)
    assert r["cost"]["vnd_total"] == pytest.approx(3500.0)
    assert r["deviation_pct"] == pytest.approx(0.0, abs=0.01)


# ---------------------------------------------------------------- gom lệnh gọi model theo tác vụ


def add_call(
    conn: sqlite3.Connection, n: int, task: str, subject: str, status: str, tin: int, tout: int, usd: float
) -> None:
    conn.execute(
        "INSERT INTO model_calls (call_id, task_id, model_ref, prompt_version, input_hash, subject_ref, attempt, "
        "is_fallback, status, tokens_in, tokens_out, cost_usd) "
        "VALUES (?, ?, 'fake/fake@none', 'v1', ?, ?, 1, 0, ?, ?, ?, ?)",
        (f"call_{n}", task, f"h{n}", subject, status, tin, tout, usd),
    )
    conn.commit()


def test_COST_01_run_models_by_task_groups_by_prefix() -> None:
    conn = open_db(":memory:")
    add_call(conn, 1, "L7", "g_t9", "ok", 100, 50, 0.0)
    add_call(conn, 2, "L7", "g_t9", "repaired", 120, 60, 0.0)
    add_call(conn, 3, "L7", "g_t9", "failed", 10, 0, 0.0)
    add_call(conn, 4, "L8", "g_t9:final", "ok", 300, 40, 0.002)
    add_call(conn, 5, "L8", "g_khac", "ok", 999, 999, 9.0)  # khác genome → không tính
    got = run_models_by_task(conn, "g_t9")
    assert set(got) == {"L7", "L8"}
    assert got["L7"] == {"calls": 3, "repaired": 1, "failed": 1, "tokens_in": 230, "tokens_out": 110, "usd": 0.0}
    assert got["L8"]["calls"] == 1 and got["L8"]["tokens_in"] == 300
    assert got["L8"]["usd"] == pytest.approx(0.002)
