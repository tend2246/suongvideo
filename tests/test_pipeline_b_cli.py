"""T8: CLI `character register|approve` và `pipeline-b plan|run` (đặc tả mục 21; quy tắc "mặc định --dry-run").

Mặc định không gọi API trả phí: autouse fixture làm nổ mọi đường gọi GeminiBatchImageBackend, GoogleChirpBackend và
ModelGateway. `--live` thiếu cấu hình thì dừng, exit 2, không traceback.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest
import yaml

from src.adapters.image_backend import GeminiBatchImageBackend
from src.adapters.tts_backend import GoogleChirpBackend
from src.core.db import open_db
from src.models.gateway import ModelGateway
from tests.t7_helpers import PILOT_PRODUCT, PLAN_SLOTS, db_with_product, insert_claim
from tests.t8_helpers import CHARACTER_ID, bible_dict, insert_product_image, make_png, make_shots
from tests.test_reference_analyzer import run_cli


@pytest.fixture(autouse=True)
def _no_paid_calls(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def boom(*_a: Any, **_k: Any) -> Any:
        raise AssertionError("chế độ mặc định/dừng sớm không được gọi API trả phí")

    for name in ("json", "text", "transcribe", "embed"):
        monkeypatch.setattr(ModelGateway, name, boom)
    monkeypatch.setattr(GoogleChirpBackend, "synthesize", boom)
    monkeypatch.setattr(GeminiBatchImageBackend, "submit_batch", boom)
    monkeypatch.setattr(GeminiBatchImageBackend, "generate_now", boom)
    # không đọc .env thật của repo khi tìm khóa SVF_*
    monkeypatch.setattr("src.models.secrets.REPO_ROOT", tmp_path / "no_repo")
    monkeypatch.delenv("SVF_GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("SVF_GOOGLE_TTS_API_KEY", raising=False)


def no_traceback(capsys: pytest.CaptureFixture[str]) -> str:
    cap = capsys.readouterr()
    text = cap.out + cap.err
    assert "Traceback" not in text
    return text


def write_json(path: Path, data: Any) -> Path:
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


def plan_dict() -> dict[str, Any]:
    return {
        "genome_id": "g_t8_cli",
        "variant_code": "V_T8_CLI",
        "product_id": PILOT_PRODUCT,
        "blueprint_ids": ["bp_t8"],
        "title_internal": "so lanh cli",
        "music_mood": "upbeat",
        "slots": PLAN_SLOTS,
    }


def make_db(tmp_path: Path, *, register: bool = True, approve: bool = True) -> tuple[Path, Path]:
    """factory.db có sản phẩm, claim, 2 ảnh sản phẩm; nếu `register` thì đăng ký (và duyệt) nhân vật qua CLI."""
    db = tmp_path / "factory.db"
    conn = db_with_product(db)
    insert_claim(conn, "c_pin", status="verified")
    for i in range(2):
        insert_product_image(conn, f"img_prod_{i}", make_png(tmp_path / "product" / f"p{i}.png"))
    conn.close()
    base = tmp_path / "character"
    bible = tmp_path / "bible.yaml"
    bible.write_text(yaml.safe_dump(bible_dict(base), allow_unicode=True), encoding="utf-8")
    if register:
        assert run_cli(["character", "register", "--bible", str(bible), "--db", str(db), "--base-dir", str(base)]) == 0
    if register and approve:
        assert run_cli(["character", "approve", "--character-id", CHARACTER_ID, "--by", "Dũng", "--db", str(db)]) == 0
    return db, bible


# ---------------------------------------------------------------- character


def test_CLI_B_01_character_register_and_approve(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    db, _ = make_db(tmp_path, register=True, approve=False)
    conn = open_db(db)
    row = conn.execute("SELECT * FROM characters").fetchone()
    assert row["character_id"] == CHARACTER_ID
    assert run_cli(["character", "approve", "--character-id", CHARACTER_ID, "--by", "Dũng", "--db", str(db)]) == 0
    got = json.loads(open_db(db).execute("SELECT character_bible_json FROM characters").fetchone()[0])
    assert got["approved_by"] == "Dũng"
    no_traceback(capsys)


def test_CLI_B_01_character_register_rejects_missing_reference(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db, bible = make_db(tmp_path, register=False)
    code = run_cli(["character", "register", "--bible", str(bible), "--db", str(db), "--base-dir", str(tmp_path / "x")])
    assert code != 0
    no_traceback(capsys)
    assert open_db(db).execute("SELECT COUNT(*) FROM characters").fetchone()[0] == 0


def test_CLI_B_01_character_approve_unknown_id_fails_cleanly(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db, _ = make_db(tmp_path, register=False)
    assert run_cli(["character", "approve", "--character-id", "khong_co", "--by", "Dũng", "--db", str(db)]) != 0
    no_traceback(capsys)


# ---------------------------------------------------------------- pipeline-b plan


def test_COST_01_cli_plan_prints_estimate_without_backend(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    db, _ = make_db(tmp_path)
    plan = write_json(tmp_path / "plan.json", plan_dict())
    shots = write_json(tmp_path / "shots.json", make_shots(3))
    argv = ["pipeline-b", "plan", "--plan-file", str(plan), "--shots-file", str(shots), "--character-id", CHARACTER_ID]
    assert run_cli([*argv, "--db", str(db)]) == 0
    out = no_traceback(capsys)
    assert re.search(r"3[.,]?589", out)  # 3 ảnh = 3.589đ (xem tests/test_cost_b.py)
    assert open_db(db).execute("SELECT COUNT(*) FROM media_assets WHERE asset_type = 'ai_image'").fetchone()[0] == 0


def test_COST_01_cli_plan_exit_2_when_cancelled(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    db, _ = make_db(tmp_path)
    plan = write_json(tmp_path / "plan.json", plan_dict())
    shots = write_json(
        tmp_path / "shots.json",
        make_shots(3) + [{**s, "shot_id": f"x{i}"} for i, s in enumerate(make_shots(3))] + [make_shots(1)[0]],
    )
    argv = ["pipeline-b", "plan", "--plan-file", str(plan), "--shots-file", str(shots), "--character-id", CHARACTER_ID]
    assert run_cli([*argv, "--db", str(db)]) == 2  # 7 ảnh mới = 8.375đ > 5.000đ, không có thư viện, không footage
    out = no_traceback(capsys)
    assert "cost_cap" in out


# ---------------------------------------------------------------- pipeline-b run


def test_PIPE_B_01_cli_run_default_uses_fakes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # video giả rất ngắn: bỏ ràng buộc thời lượng campaign 15–60 giây của D-045 để kiểm đường chạy
    from src.production import pipeline_b_cli
    from src.production.config import load_production_config

    cfg = load_production_config()
    cfg["campaign"]["duration_sec"] = {"min": None, "max": None}
    monkeypatch.setattr(pipeline_b_cli, "load_production_config", lambda *a, **k: cfg)
    db, _ = make_db(tmp_path)
    plan = write_json(tmp_path / "plan.json", plan_dict())
    shots = write_json(tmp_path / "shots.json", make_shots(3))
    out_root = tmp_path / "runs"
    argv = ["pipeline-b", "run", "--plan-file", str(plan), "--shots-file", str(shots), "--character-id", CHARACTER_ID]
    code = run_cli([*argv, "--db", str(db), "--out-root", str(out_root)])
    out = no_traceback(capsys)
    assert code == 0, out
    # không có gateway nên V2 chưa qualified → ảnh phải duyệt (mục 11.10 điểm 5)
    assert "needs_review" in out
    assert (out_root / "g_t8_cli" / "run_manifest.json").is_file()
    manifest = json.loads((out_root / "g_t8_cli" / "run_manifest.json").read_text(encoding="utf-8"))
    assert manifest["aigc_label_required"] is True


def test_PIPE_B_01_cli_run_live_without_yes_cost_stops(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SVF_GEMINI_API_KEY", "khoa-gia")
    db, _ = make_db(tmp_path)
    plan = write_json(tmp_path / "plan.json", plan_dict())
    shots = write_json(tmp_path / "shots.json", make_shots(3))
    argv = ["pipeline-b", "run", "--plan-file", str(plan), "--shots-file", str(shots), "--character-id", CHARACTER_ID]
    assert run_cli([*argv, "--db", str(db), "--out-root", str(tmp_path / "runs"), "--live"]) == 2
    out = no_traceback(capsys)
    assert "--yes-cost" in out


def test_PIPE_B_01_cli_run_live_without_api_key_stops(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    db, _ = make_db(tmp_path)
    plan = write_json(tmp_path / "plan.json", plan_dict())
    shots = write_json(tmp_path / "shots.json", make_shots(3))
    argv = ["pipeline-b", "run", "--plan-file", str(plan), "--shots-file", str(shots), "--character-id", CHARACTER_ID]
    code = run_cli([*argv, "--db", str(db), "--out-root", str(tmp_path / "runs"), "--live", "--yes-cost"])
    assert code == 2
    assert "SVF_GEMINI_API_KEY" in no_traceback(capsys)


def test_PIPE_B_01_cli_run_live_without_voice_id_stops(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """configs/personas/default.yaml để voice_id null đến khi nghe thử (D-029, Q-004)."""
    monkeypatch.setenv("SVF_GEMINI_API_KEY", "khoa-gia")
    monkeypatch.setenv("SVF_GOOGLE_TTS_API_KEY", "khoa-gia-tts")
    db, _ = make_db(tmp_path)
    plan = write_json(tmp_path / "plan.json", plan_dict())
    shots = write_json(tmp_path / "shots.json", make_shots(3))
    argv = ["pipeline-b", "run", "--plan-file", str(plan), "--shots-file", str(shots), "--character-id", CHARACTER_ID]
    code = run_cli([*argv, "--db", str(db), "--out-root", str(tmp_path / "runs"), "--live", "--yes-cost"])
    assert code == 2
    assert "voice_id" in no_traceback(capsys)


def test_PIPE_B_02_cli_run_unapproved_character_fails_cleanly(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db, _ = make_db(tmp_path, register=True, approve=False)
    plan = write_json(tmp_path / "plan.json", plan_dict())
    shots = write_json(tmp_path / "shots.json", make_shots(3))
    argv = ["pipeline-b", "run", "--plan-file", str(plan), "--shots-file", str(shots), "--character-id", CHARACTER_ID]
    code = run_cli([*argv, "--db", str(db), "--out-root", str(tmp_path / "runs")])
    assert code != 0
    no_traceback(capsys)
    assert not (tmp_path / "runs" / "g_t8_cli" / "final.mp4").exists()
