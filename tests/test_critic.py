"""T9 Critic (L8; đặc tả mục 11.7, 7.10, 7.2, 7.4): điểm kỹ thuật, CQI video tự làm, nhãn DANG/SUA/HUY.

Mã test: EVAL-05 (nhãn trước đăng), EVAL-01/EVAL-02 (cổng, thiếu điểm để null), EVAL-07 (D-044: cổng chưa kiểm chứng
của video tự làm = trượt). CQI tính tay (chú thích từng ca). Phản hồi L8 giả: DỮ LIỆU GIẢ (D-034).
Hồ sơ dien_tu: α = 0,3; cqi_threshold = 0,60; vùng SUA của hồ sơ production = [0,50; 0,60).
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

import pytest

from src.core.schemas import VideoEval
from src.evaluation.eval_config import load_eval_config
from src.evaluation.labels import LabelResult
from src.production.critic import L8Criterion, L8Output, OwnGrade, grade_own_video, tech_ok, technical_score
from tests.t9_helpers import (
    grade_inputs,
    guard_verdict,
    install_fakes,
    l8_response,
    own_profile,
    seed_t9,
    t9_cfg,
)


@pytest.fixture
def conn(tmp_path: Path) -> sqlite3.Connection:
    return seed_t9(tmp_path)


def grade(
    conn: sqlite3.Connection,
    fake_cfg: dict[str, Any],
    tmp_path: Path,
    l8: Any,
    *,
    status: str = "preset",
    guard_over: dict[str, str] | None = None,
    run: bool = False,
    gateway: bool = True,
    **kw: Any,
) -> tuple[OwnGrade, Any, Any]:
    p = own_profile(status)
    gw, fake = install_fakes(fake_cfg, conn, l8=[l8])
    inputs = grade_inputs(conn, tmp_path, run=run)
    out = grade_own_video(
        conn,
        **inputs,
        profile=p,
        guard=guard_verdict(p, guard_over),
        gateway=gw if gateway else None,
        cfg=t9_cfg(),
        eval_cfg=load_eval_config(),
        **kw,
    )
    return out, fake, inputs


# ---------------------------------------------------------------- điểm kỹ thuật (mục 11.7)


def test_EVAL_05_technical_score_weights() -> None:
    cfg = t9_cfg()
    # 0,55 × 8 + 0,45 × 6 = 4,4 + 2,7 = 7,1
    assert technical_score(8.0, 6.0, cfg) == pytest.approx(7.1)
    assert technical_score(10.0, 0.0, cfg) == pytest.approx(5.5)
    assert technical_score(0.0, 10.0, cfg) == pytest.approx(4.5)


def test_EVAL_05_tech_ok_boundary_is_7() -> None:
    cfg = t9_cfg()
    assert tech_ok(7.0, cfg) is True
    assert tech_ok(6.99, cfg) is False
    assert tech_ok(None, cfg) is False


def test_EVAL_05_l8_output_schema() -> None:
    out = L8Output(
        criteria={"C-1": L8Criterion(score=2, evidence="0–2s: ok"), "A-7": L8Criterion(score=None, evidence="thiếu")},
        visual_audio_alignment=8.0,
        naturalness_pacing=7.5,
    )
    assert out.weak_slots == [] and out.g7_suspect is False
    with pytest.raises(ValueError):
        L8Output(criteria={}, visual_audio_alignment=11.0, naturalness_pacing=5.0)


# ---------------------------------------------------------------- nhãn trước đăng (EVAL-05)


def test_EVAL_05_preset_all_good_is_dang_and_advisory(
    conn: sqlite3.Connection, fake_cfg: dict[str, Any], tmp_path: Path
) -> None:
    p = own_profile()
    out, fake, _ = grade(conn, fake_cfg, tmp_path, l8_response(p, a=2, c=2, align=8, nat=8))
    assert isinstance(out, OwnGrade) and isinstance(out.eval, VideoEval) and isinstance(out.label, LabelResult)
    assert out.label.label == "DANG"
    assert out.eval.eval_label == "DANG" and out.eval.subject_type == "own"
    assert out.eval.cqi == pytest.approx(1.0)  # A = 1, C = 1 → 0,3 + 0,7
    assert out.technical == pytest.approx(8.0)  # 0,55×8 + 0,45×8
    assert out.tech_ok is True and out.l8_ok is True
    assert out.eval.cqi_advisory is True  # hồ sơ preset: CQI tư vấn
    assert out.weak_slots == []
    # contact sheet đã gửi cho L8 (VLM)
    l8_calls = [c for c in fake.calls if c.task_id == "L8"]
    assert len(l8_calls) == 1 and l8_calls[0].images


def test_EVAL_05_technical_below_7_is_sua_even_when_cqi_is_perfect(
    conn: sqlite3.Connection, fake_cfg: dict[str, Any], tmp_path: Path
) -> None:
    """0,55 × 6 + 0,45 × 6 = 6,0 < 7 [GĐ] G14 → SUA dù CQI = 1,0 (mục 11.7)."""
    p = own_profile()
    out, _, _ = grade(conn, fake_cfg, tmp_path, l8_response(p, align=6, nat=6, weak=[2]))
    assert out.label.label == "SUA"
    assert out.tech_ok is False and out.technical == pytest.approx(6.0)
    assert out.weak_slots == [2]
    assert out.eval.cqi == pytest.approx(1.0)


def test_EVAL_05_production_cqi_in_band_is_sua(
    conn: sqlite3.Connection, fake_cfg: dict[str, Any], tmp_path: Path
) -> None:
    """Mọi điểm 1: A = 0,5, C = 0,5, CQI = 0,3 × 0,5 + 0,7 × 0,5 = 0,50 ∈ [0,50; 0,60) → SUA."""
    p = own_profile("production")
    out, _, _ = grade(conn, fake_cfg, tmp_path, l8_response(p, a=1, c=1), status="production")
    assert out.eval.cqi == pytest.approx(0.5)
    assert out.label.label == "SUA"
    assert out.eval.cqi_advisory is False  # production: CQI có quyền chặn


def test_EVAL_05_production_cqi_below_band_is_huy(
    conn: sqlite3.Connection, fake_cfg: dict[str, Any], tmp_path: Path
) -> None:
    """A = 0 (mọi điểm 0), C = 0,5 (mọi điểm 1): CQI = 0,7 × 0,5 = 0,35 < 0,50 → HUY."""
    p = own_profile("production")
    out, _, _ = grade(conn, fake_cfg, tmp_path, l8_response(p, a=0, c=1), status="production")
    assert out.eval.cqi == pytest.approx(0.35)
    assert out.label.label == "HUY" and out.label.reason == "cqi_below_floor"


def test_EVAL_05_production_good_cqi_without_zero_is_dang(
    conn: sqlite3.Connection, fake_cfg: dict[str, Any], tmp_path: Path
) -> None:
    """A = 1,0 (mọi điểm 2), C = 0,5 (mọi điểm 1): CQI = 0,3 × 1,0 + 0,7 × 0,5 = 0,65 ≥ 0,60, không điểm 0 → DANG."""
    p = own_profile("production")
    out, _, _ = grade(conn, fake_cfg, tmp_path, l8_response(p, a=2, c=1), status="production")
    assert out.eval.cqi == pytest.approx(0.65)
    assert out.label.label == "DANG"


def test_EVAL_05_production_heavy_zero_criterion_is_sua_despite_high_cqi(
    conn: sqlite3.Connection, fake_cfg: dict[str, Any], tmp_path: Path
) -> None:
    """Tiêu chí trọng số ≥ 3 bị 0 điểm (C-1, trọng số 5) → SUA dù CQI vẫn trên ngưỡng (mục 7.10, hồ sơ production)."""
    p = own_profile("production")
    resp = l8_response(p, a=2, c=2)
    resp["criteria"]["C-1"] = {"score": 0, "evidence": "0–2s: không nêu thông số nào"}
    out, _, _ = grade(conn, fake_cfg, tmp_path, resp, status="production")
    assert out.eval.cqi is not None and out.eval.cqi >= 0.6
    assert out.label.label == "SUA"


def test_EVAL_05_first_sua_round_is_still_sua(
    conn: sqlite3.Connection, fake_cfg: dict[str, Any], tmp_path: Path
) -> None:
    p = own_profile()
    bad = l8_response(p, align=5, nat=5)
    first, _, _ = grade(conn, fake_cfg, tmp_path, bad, sua_rounds=1)
    assert first.label.label == "SUA"  # mới qua 1 vòng


def test_EVAL_05_after_two_sua_rounds_is_huy(
    conn: sqlite3.Connection, fake_cfg: dict[str, Any], tmp_path: Path
) -> None:
    p = own_profile()
    out, _, _ = grade(conn, fake_cfg, tmp_path, l8_response(p, align=5, nat=5), sua_rounds=2)
    assert out.label.label == "HUY" and out.label.reason == "sua_after_2_rounds"


def test_COST_01_cost_not_ok_is_huy_cost_cap(
    conn: sqlite3.Connection, fake_cfg: dict[str, Any], tmp_path: Path
) -> None:
    p = own_profile()
    out, _, _ = grade(conn, fake_cfg, tmp_path, l8_response(p), cost_ok=False)
    assert out.label.label == "HUY" and out.label.reason == "cost_cap"


# ---------------------------------------------------------------- cổng (EVAL-01, D-044)


def test_EVAL_01_failed_gate_is_huy_even_with_perfect_scores(
    conn: sqlite3.Connection, fake_cfg: dict[str, Any], tmp_path: Path
) -> None:
    p = own_profile()
    out, _, _ = grade(conn, fake_cfg, tmp_path, l8_response(p), guard_over={"G-3": "fail"})
    assert out.label.label == "HUY" and out.label.reason == "gate_failed"
    assert out.eval.gates_failed == ["G-3"] and out.eval.eval_label == "HUY"


def test_EVAL_07_unverified_gate_of_own_video_counts_as_failed(
    conn: sqlite3.Connection, fake_cfg: dict[str, Any], tmp_path: Path
) -> None:
    """D-044: video tự làm có cổng `unverified` coi là trượt → HUY."""
    p = own_profile()
    out, _, _ = grade(conn, fake_cfg, tmp_path, l8_response(p), guard_over={"G-5": "unverified"})
    assert "G-5" in out.eval.gates_failed
    assert out.label.label == "HUY"


def test_EVAL_07_g7_suspect_from_l8_requests_review_not_failure(
    conn: sqlite3.Connection, fake_cfg: dict[str, Any], tmp_path: Path
) -> None:
    p = own_profile()
    out, _, _ = grade(conn, fake_cfg, tmp_path, l8_response(p, g7_suspect=True))
    assert "G-7" not in out.eval.gates_failed
    assert "g7_review" in out.review_reasons


# ---------------------------------------------------------------- L8 lỗi, thiếu điểm (EVAL-02)


def test_EVAL_02_l8_failure_leaves_scores_null_and_needs_review(
    conn: sqlite3.Connection, fake_cfg: dict[str, Any], tmp_path: Path
) -> None:
    out, _, _ = grade(conn, fake_cfg, tmp_path, "đây không phải JSON")
    assert out.l8_ok is False and out.tech_ok is False and out.technical is None
    assert out.eval.scores == {} or all(s.score is None for s in out.eval.scores.values())
    assert out.eval.cqi is None and out.eval.cqi_completeness == 0
    assert "completeness_lt_0_7" in out.review_reasons
    assert out.label.label != "DANG"


def test_EVAL_02_missing_criterion_scores_stay_null_not_zero(
    conn: sqlite3.Connection, fake_cfg: dict[str, Any], tmp_path: Path
) -> None:
    p = own_profile()
    resp = l8_response(p)
    resp["criteria"]["C-1"] = {"score": None, "evidence": "thiếu đầu vào"}
    out, _, _ = grade(conn, fake_cfg, tmp_path, resp)
    assert out.eval.scores["C-1"].score is None  # null, không chấm 0
    assert out.eval.scores["C-1"].by == "llm"
    assert out.eval.cqi == pytest.approx(1.0)  # tiêu chí null không kéo CQI xuống
    assert out.eval.cqi_completeness is not None and out.eval.cqi_completeness < 1.0


# ---------------------------------------------------------------- ghi DB


def test_EVAL_05_grade_writes_video_evals_row(
    conn: sqlite3.Connection, fake_cfg: dict[str, Any], tmp_path: Path
) -> None:
    p = own_profile()
    out, _, inputs = grade(conn, fake_cfg, tmp_path, l8_response(p))
    row = conn.execute("SELECT * FROM video_evals WHERE genome_id = ?", (inputs["genome_id"],)).fetchone()
    assert row["subject_type"] == "own" and row["eval_label"] == "DANG"
    assert row["profile_id"] == p.profile_id and row["profile_version"] == p.version
    assert row["cqi"] == pytest.approx(1.0)
    assert json.loads(row["gates_json"]) == out.eval.gates


def test_EVAL_05_grade_updates_production_run(
    conn: sqlite3.Connection, fake_cfg: dict[str, Any], tmp_path: Path
) -> None:
    p = own_profile()
    out, _, inputs = grade(conn, fake_cfg, tmp_path, l8_response(p, align=8, nat=6), run=True)
    run = conn.execute("SELECT * FROM production_runs WHERE run_id = ?", (inputs["production_run_id"],)).fetchone()
    assert run["pre_publish_label"] == out.label.label == "DANG"  # 0,55×8 + 0,45×6 = 7,1 ≥ 7
    assert run["technical_score"] == pytest.approx(7.1)
    assert run["cqi"] == pytest.approx(1.0) and run["critic_score"] is not None
    assert (run["profile_id"], run["profile_version"]) == (p.profile_id, p.version)
    ev = conn.execute(
        "SELECT production_run_id FROM video_evals WHERE genome_id = ?", (inputs["genome_id"],)
    ).fetchone()
    assert ev["production_run_id"] == inputs["production_run_id"]


def test_EVAL_05_grade_without_run_leaves_production_runs_untouched(
    conn: sqlite3.Connection, fake_cfg: dict[str, Any], tmp_path: Path
) -> None:
    p = own_profile()
    grade(conn, fake_cfg, tmp_path, l8_response(p), run=False)
    assert conn.execute("SELECT COUNT(*) FROM production_runs").fetchone()[0] == 0
