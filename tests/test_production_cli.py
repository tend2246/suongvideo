"""T7: CLI `assets index` và `production render` – mặc định không gọi model/API trả phí; `--live` báo lỗi rõ khi thiếu
cấu hình (đặc tả mục 21; quy tắc "mặc định --dry-run", D-029, Q-004).

Không gọi mạng: conftest chặn socket; thêm monkeypatch làm nổ mọi đường gọi ModelGateway/GoogleChirpBackend.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from src.adapters.tts_backend import GoogleChirpBackend
from src.core.db import open_db
from src.models.gateway import ModelGateway
from tests.t7_helpers import PILOT_PRODUCT, db_with_product, make_footage, seed_pipeline_db
from tests.test_reference_analyzer import run_cli

RIGHTS = {
    "source_type": "self_shot",
    "owner": "Dũng",
    "license_type": "owned",
    "permission_reference": "tự quay 11/12/2026",
    "captured_at": "2026-12-11",
    "allowed_usage": ["organic_video"],
    "rights_status": "owned",
    "shop_id": None,
}


@pytest.fixture(autouse=True)
def _no_paid_calls(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*_a: Any, **_k: Any) -> Any:
        raise AssertionError("chế độ mặc định không được gọi model/API")

    for name in ("json", "text", "transcribe", "embed"):
        monkeypatch.setattr(ModelGateway, name, boom)
    monkeypatch.setattr(GoogleChirpBackend, "synthesize", boom)


def counts(db: Path) -> dict[str, int]:
    c = open_db(db)
    out = {t: c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("clips", "model_calls")}
    c.close()
    return out


def assert_no_traceback(capsys: pytest.CaptureFixture[str]) -> str:
    cap = capsys.readouterr()
    text = cap.out + cap.err
    assert "Traceback" not in text
    return text


# ---------------------------------------------------------------- assets index


def test_assets_index_default_prints_plan_without_calling_model(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db = tmp_path / "factory.db"
    db_with_product(db).close()
    footage = make_footage(tmp_path / "raw" / "k52.mp4", seconds=2.0, size=(160, 284))
    rights = tmp_path / "rights.json"
    rights.write_text(json.dumps(RIGHTS, ensure_ascii=False), encoding="utf-8")
    argv = ["assets", "index", "--product-id", PILOT_PRODUCT, "--file", str(footage), "--rights-file", str(rights)]
    assert run_cli([*argv, "--db", str(db)]) == 0
    out = assert_no_traceback(capsys)
    assert "k52.mp4" in out
    assert counts(db) == {"clips": 0, "model_calls": 0}  # chỉ in kế hoạch, chưa tag, chưa gọi V1


def test_assets_index_refuses_reference_only_rights(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Mục 9.3: reference_only không bao giờ vào pool, CLI từ chối rõ ràng, không traceback."""
    db = tmp_path / "factory.db"
    db_with_product(db).close()
    footage = make_footage(tmp_path / "raw" / "ref.mp4", seconds=2.0, size=(160, 284))
    rights = tmp_path / "rights.json"
    rights.write_text(json.dumps({**RIGHTS, "rights_status": "reference_only"}), encoding="utf-8")
    argv = ["assets", "index", "--product-id", PILOT_PRODUCT, "--file", str(footage), "--rights-file", str(rights)]
    assert run_cli([*argv, "--db", str(db)]) != 0
    out = assert_no_traceback(capsys)
    assert "reference_only" in out
    c = open_db(db)
    assert c.execute("SELECT COUNT(*) FROM media_assets").fetchone()[0] == 0
    assert c.execute("SELECT COUNT(*) FROM clips").fetchone()[0] == 0


# ---------------------------------------------------------------- production render


def write_plan(tmp_path: Path, plan_input: dict[str, Any]) -> Path:
    p = tmp_path / "plan.json"
    p.write_text(json.dumps(plan_input, ensure_ascii=False), encoding="utf-8")
    return p


def test_production_render_live_without_voice_id_stops_with_clear_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """configs/personas/default.yaml để voice_id null đến khi nghe thử giọng (D-029, Q-004) → --live phải dừng."""
    monkeypatch.setenv("SVF_GOOGLE_TTS_API_KEY", "khoa-gia-cho-test")
    db = tmp_path / "factory.db"
    conn, plan_input = seed_pipeline_db(tmp_path, db)
    conn.close()
    code = run_cli(
        ["production", "render", "--plan-file", str(write_plan(tmp_path, plan_input)), "--db", str(db), "--live"]
    )
    assert code != 0
    out = assert_no_traceback(capsys)
    assert "voice_id" in out


def test_production_render_default_never_uses_paid_backend(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Kế hoạch không dựng được (DB không có clip) → báo lỗi rõ, không traceback, không gọi TTS/model trả phí
    (autouse fixture làm nổ mọi lần gọi GoogleChirpBackend/ModelGateway)."""
    db = tmp_path / "factory.db"
    db_with_product(db).close()
    plan_input = {
        "genome_id": "g_cli_empty",
        "variant_code": "V_CLI_EMPTY",
        "product_id": PILOT_PRODUCT,
        "blueprint_ids": ["bp"],
        "title_internal": "rong",
        "music_mood": "upbeat",
        "slots": [
            {
                "slot_id": 1,
                "module_block": "HOOK",
                "role": "hook_visual",
                "voiceover_vi": "một hai ba",
                "claim_refs": [],
            },
            {
                "slot_id": 2,
                "module_block": "BODY",
                "role": "demo_action",
                "voiceover_vi": "bốn năm sáu",
                "claim_refs": [],
            },
            {
                "slot_id": 3,
                "module_block": "CTA",
                "role": "cta_product",
                "voiceover_vi": "bảy tám chín",
                "claim_refs": [],
            },
        ],
    }
    code = run_cli(["production", "render", "--plan-file", str(write_plan(tmp_path, plan_input)), "--db", str(db)])
    assert code != 0
    assert_no_traceback(capsys)
    assert counts(db)["model_calls"] == 0


def test_normalize_plan_file_accepts_edit_plan_json() -> None:
    """`edit_plan.json` đã sinh dùng lại được làm --plan-file: bỏ `pipeline_type`..., `clip_ids[0]` thành `clip_id`."""
    from src.production.cli import normalize_plan_file

    edit_plan = {
        "genome_id": "g1", "variant_code": "V1", "product_id": "p", "blueprint_ids": ["b"], "title_internal": "t",
        "music_mood": "m", "pipeline_type": "real_footage", "aigc_status": "x", "slot_details": [],
        "slots": [{"slot_id": 1, "role": "hook_visual", "clip_ids": ["c1", "c2"]}, {"slot_id": 2, "clip_id": "c9"}],
    }  # fmt: skip
    out = normalize_plan_file(edit_plan)
    assert set(out) == {
        "genome_id",
        "variant_code",
        "product_id",
        "blueprint_ids",
        "title_internal",
        "music_mood",
        "slots",
    }
    assert [s["clip_id"] for s in out["slots"]] == ["c1", "c9"]


def test_blueprint_help_does_not_crash(capsys: pytest.CaptureFixture[str]) -> None:
    from src.orchestrator import build_parser

    with pytest.raises(SystemExit) as exc:
        build_parser().parse_args(["blueprint", "--help"])
    assert exc.value.code == 0
    assert "100%" in capsys.readouterr().out
