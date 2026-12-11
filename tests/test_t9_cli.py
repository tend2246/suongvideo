"""T9: lệnh CLI `production plan|make`, `eval score`, `approval ...`, `blueprint approve` (đặc tả mục 21).

Mã thoát: 0 thành công; 2 dừng vì thiếu điều kiện (chưa duyệt blueprint, thiếu khóa, vượt trần...); không in traceback.
Gateway chạy bằng provider `fake` qua `--fake-responses DIR` (DIR = thư mục phản hồi giả trong tmp_path); mọi đường gọi
API trả phí (TTS Google, ảnh Gemini) bị chặn bằng monkeypatch. Tên người duyệt: `dung` (id trong configs/team.yaml).
Hồ sơ đánh giá mà `production make` tự chọn chưa nằm trong hợp đồng nên không có test chạy trọn `make` qua CLI ở đây;
chạy trọn đã kiểm ở tests/test_make_video.py.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from src.adapters.image_backend import GeminiBatchImageBackend
from src.adapters.tts_backend import GoogleChirpBackend
from src.core.db import open_db
from src.evaluation.eval_config import load_eval_config
from src.models.gateway import ModelGateway
from src.production.critic import grade_own_video
from tests.t9_helpers import (
    BP_ID,
    grade_inputs,
    guard_verdict,
    insert_run,
    install_fakes,
    l8_response,
    own_profile,
    seed_t9,
    t9_cfg,
)
from tests.test_reference_analyzer import run_cli


@pytest.fixture(autouse=True)
def _no_paid_calls(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def boom(*_a: Any, **_k: Any) -> Any:
        raise AssertionError("test CLI không được gọi API trả phí")

    monkeypatch.setattr(GoogleChirpBackend, "synthesize", boom)
    monkeypatch.setattr(GeminiBatchImageBackend, "submit_batch", boom)
    monkeypatch.setattr(GeminiBatchImageBackend, "generate_now", boom)
    monkeypatch.setattr("src.models.secrets.REPO_ROOT", tmp_path / "no_repo")  # không đọc .env thật
    monkeypatch.delenv("SVF_GOOGLE_TTS_API_KEY", raising=False)
    monkeypatch.delenv("SVF_GEMINI_API_KEY", raising=False)


def no_traceback(capsys: pytest.CaptureFixture[str]) -> str:
    cap = capsys.readouterr()
    text = cap.out + cap.err
    assert "Traceback" not in text
    return text


def make_db(tmp_path: Path, *, approved: bool = True) -> Path:
    db = tmp_path / "factory.db"
    seed_t9(tmp_path, approved=approved, db_path=db).close()
    return db


def blueprint_status(db: Path) -> str:
    row = (
        open_db(db)
        .execute("SELECT blueprint_json FROM creative_blueprints WHERE blueprint_id = ?", (BP_ID,))
        .fetchone()
    )
    return str(json.loads(row["blueprint_json"])["review_status"])


def block_gateway(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*_a: Any, **_k: Any) -> Any:
        raise AssertionError("dừng sớm: không được gọi model")

    for name in ("json", "text", "transcribe", "embed"):
        monkeypatch.setattr(ModelGateway, name, boom)


# ---------------------------------------------------------------- blueprint approve


def test_APPR_01_cli_blueprint_approve(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    db = make_db(tmp_path, approved=False)
    assert blueprint_status(db) == "pending"
    assert run_cli(["blueprint", "approve", "--blueprint-id", BP_ID, "--by", "dung", "--db", str(db)]) == 0
    no_traceback(capsys)
    assert blueprint_status(db) == "approved"


def test_APPR_01_cli_blueprint_approve_rejects_non_reviewer(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    db = make_db(tmp_path, approved=False)
    assert run_cli(["blueprint", "approve", "--blueprint-id", BP_ID, "--by", "phong", "--db", str(db)]) != 0
    no_traceback(capsys)
    assert blueprint_status(db) == "pending"


# ---------------------------------------------------------------- approval


def seed_runs(db: Path) -> None:
    conn = open_db(db)
    insert_run(conn, "V_FIRST", created_at="2026-12-10 10:00:00", label="DANG")
    conn.close()


def test_APPR_01_cli_approval_status_shows_requirement(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    db = make_db(tmp_path)
    seed_runs(db)
    assert run_cli(["approval", "status", "--variant-code", "V_FIRST", "--db", str(db)]) == 0
    out = no_traceback(capsys)
    assert "first_of_blueprint" in out


def test_APPR_01_cli_approval_approve_then_reject(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    db = make_db(tmp_path)
    seed_runs(db)
    assert run_cli(["approval", "approve", "--variant-code", "V_FIRST", "--by", "dung", "--db", str(db)]) == 0
    row = open_db(db).execute("SELECT approved_by, review_status FROM production_runs").fetchone()
    assert (row["approved_by"], row["review_status"]) == ("dung", "approved")
    assert run_cli(["approval", "reject", "--variant-code", "V_FIRST", "--by", "dung", "--db", str(db)]) == 0
    row = open_db(db).execute("SELECT approved_by, review_status FROM production_runs").fetchone()
    assert (row["approved_by"], row["review_status"]) == (None, "rejected")
    no_traceback(capsys)


def test_APPR_01_cli_approval_approve_rejects_non_reviewer(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    db = make_db(tmp_path)
    seed_runs(db)
    assert run_cli(["approval", "approve", "--variant-code", "V_FIRST", "--by", "phong", "--db", str(db)]) != 0
    no_traceback(capsys)
    assert open_db(db).execute("SELECT approved_by FROM production_runs").fetchone()[0] is None


# ---------------------------------------------------------------- production plan


def test_COST_01_cli_plan_writes_plan_and_genome_without_paid_calls(
    tmp_path: Path, fake_cfg: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    db = make_db(tmp_path)
    conn = open_db(db)
    install_fakes(fake_cfg, conn)  # ghi phản hồi giả vào tmp_path/responses
    conn.close()
    out_root = tmp_path / "runs"
    argv = ["production", "plan", "--blueprint-id", BP_ID, "--db", str(db), "--pipeline", "A"]
    code = run_cli([*argv, "--out-root", str(out_root), "--fake-responses", str(tmp_path / "responses")])
    out = no_traceback(capsys)
    assert code == 0, out
    plans = list(out_root.rglob("plan_input.json"))
    assert len(plans) == 1
    plan = json.loads(plans[0].read_text(encoding="utf-8"))
    assert plan["blueprint_ids"] == [BP_ID] and len(plan["slots"]) == 3
    assert open_db(db).execute("SELECT COUNT(*) FROM creative_genomes WHERE operation = 'seed'").fetchone()[0] == 1
    assert "đ" in out  # in chi phí ước tính (đồng)
    assert not list(out_root.rglob("final.mp4"))  # chạy khô: không render


def test_APPR_01_cli_plan_unapproved_blueprint_exits_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = make_db(tmp_path, approved=False)
    block_gateway(monkeypatch)
    code = run_cli(["production", "plan", "--blueprint-id", BP_ID, "--db", str(db), "--out-root", str(tmp_path / "r")])
    assert code == 2
    no_traceback(capsys)
    assert open_db(db).execute("SELECT COUNT(*) FROM creative_genomes").fetchone()[0] == 0


# ---------------------------------------------------------------- production make


def test_APPR_01_cli_make_unapproved_blueprint_exits_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = make_db(tmp_path, approved=False)
    block_gateway(monkeypatch)
    code = run_cli(["production", "make", "--blueprint-id", BP_ID, "--db", str(db), "--out-root", str(tmp_path / "r")])
    assert code == 2
    no_traceback(capsys)
    assert open_db(db).execute("SELECT COUNT(*) FROM production_runs").fetchone()[0] == 0


def test_COST_01_cli_make_live_without_key_or_voice_exits_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """`--live` thiếu khóa SVF_GOOGLE_TTS_API_KEY hoặc voice_id (D-043) thì dừng, không gọi model, không render."""
    db = make_db(tmp_path)
    block_gateway(monkeypatch)
    argv = ["production", "make", "--blueprint-id", BP_ID, "--db", str(db), "--out-root", str(tmp_path / "r"), "--live"]
    assert run_cli(argv) == 2
    no_traceback(capsys)
    assert not list((tmp_path / "r").rglob("final.mp4"))


# ---------------------------------------------------------------- eval score


def graded_db(tmp_path: Path, fake_cfg: dict[str, Any], *, align: float, nat: float) -> Path:
    db = tmp_path / "factory.db"
    conn = seed_t9(tmp_path, db_path=db)
    p = own_profile()
    gw, _ = install_fakes(fake_cfg, conn, l8=[l8_response(p, align=align, nat=nat)])
    inputs = grade_inputs(conn, tmp_path, genome_id="g_t9_cli", run=True)
    grade_own_video(
        conn,
        **inputs,
        profile=p,
        guard=guard_verdict(p),
        gateway=gw,
        cfg=t9_cfg(),
        eval_cfg=load_eval_config(),
    )
    conn.close()
    return db


def test_EVAL_05_cli_eval_score_prints_label_cqi_and_technical(
    tmp_path: Path, fake_cfg: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    db = graded_db(tmp_path, fake_cfg, align=8, nat=8)
    assert run_cli(["eval", "score", "--genome", "g_t9_cli", "--db", str(db)]) == 0
    out = no_traceback(capsys)
    assert "DANG" in out and "1.0" in out.replace(",", ".")  # CQI = 1,0


def test_EVAL_05_cli_eval_score_shows_sua_when_technical_below_7(
    tmp_path: Path, fake_cfg: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    db = graded_db(tmp_path, fake_cfg, align=5, nat=5)
    assert run_cli(["eval", "score", "--genome", "g_t9_cli", "--db", str(db)]) == 0
    assert "SUA" in no_traceback(capsys)


def test_EVAL_05_cli_eval_score_unknown_genome_fails_cleanly(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db = make_db(tmp_path)
    assert run_cli(["eval", "score", "--genome", "khong_co", "--db", str(db)]) != 0
    no_traceback(capsys)
