"""T7 QA-01 / RENDER-01: QA sau render – định dạng, khung đen, câm, clipping, đứng hình, safe zone, manifest
(đặc tả mục 16.5; mục 24 QA-01: phát hiện lỗi trước khi đánh dấu complete).

Video thử sinh bằng ffmpeg lavfi 360x640, 4 giây; ngưỡng đọc từ configs/production.yaml (khung sửa thành 360x640).
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

import pytest

from src.production.subtitle_gen import build_ass
from src.qa.post_render import probe_video, run_post_render, update_run_status
from tests.t7_helpers import (
    PILOT_PRODUCT,
    db_with_product,
    default_style,
    make_video,
    prod_cfg,
)


def full_manifest(cfg: dict[str, Any]) -> dict[str, Any]:
    return {k: f"giá trị {k}" for k in cfg["post_render"]["required_manifest_keys"]}


@pytest.fixture
def cfg() -> dict[str, Any]:
    return prod_cfg()


@pytest.fixture
def clean(tmp_path: Path) -> Path:
    return make_video(tmp_path / "clean.mp4")


def status_of(report: dict[str, Any], name: str) -> str:
    return str(report["checks"][name]["status"])


def test_QA_01_probe_video(clean: Path) -> None:
    info = probe_video(clean)
    assert (info["width"], info["height"]) == (360, 640)
    assert info["fps"] == pytest.approx(30.0)
    assert (info["vcodec"], info["pix_fmt"], info["acodec"]) == ("h264", "yuv420p", "aac")
    assert info["has_audio"] is True
    assert info["duration"] == pytest.approx(4.0, abs=0.2)


def test_QA_01_clean_video_passes(clean: Path, cfg: dict[str, Any]) -> None:
    rep = run_post_render(clean, cfg, manifest=full_manifest(cfg))
    assert rep["status"] == "pass", rep
    assert rep["failures"] == []
    for name in ["format", "black", "silence", "clipping", "freeze", "manifest"]:
        assert status_of(rep, name) == "pass", (name, rep["checks"][name])
    assert rep["anti_copy"] == "pending"  # kiểm chống chép chạy ở T10 (mục 17.6)


def test_QA_01_black_frames_fail(tmp_path: Path, cfg: dict[str, Any]) -> None:
    bad = make_video(tmp_path / "black.mp4", black=(1.0, 2.5))  # 1,5 giây đen > 0,5
    rep = run_post_render(bad, cfg, manifest=full_manifest(cfg))
    assert rep["status"] == "fail" and status_of(rep, "black") == "fail"
    assert rep["failures"]


def test_QA_01_silent_audio_fails(tmp_path: Path, cfg: dict[str, Any]) -> None:
    bad = make_video(tmp_path / "mute.mp4", amplitude=0.0)  # 4 giây câm > 1,5
    rep = run_post_render(bad, cfg, manifest=full_manifest(cfg))
    assert rep["status"] == "fail" and status_of(rep, "silence") == "fail"


def test_QA_01_clipping_fails(tmp_path: Path, cfg: dict[str, Any]) -> None:
    bad = make_video(tmp_path / "loud.mp4", amplitude=1.0)
    rep = run_post_render(bad, cfg, manifest=full_manifest(cfg))
    assert rep["status"] == "fail" and status_of(rep, "clipping") == "fail"


def test_QA_01_freeze_is_review_when_severity_warn(tmp_path: Path, cfg: dict[str, Any]) -> None:
    still = make_video(tmp_path / "still.mp4", static=True)  # hình đứng yên 4 giây > 2
    assert cfg["post_render"]["freeze"]["severity"] == "warn"
    rep = run_post_render(still, cfg, manifest=full_manifest(cfg))
    assert rep["status"] == "review", rep
    assert status_of(rep, "freeze") != "pass" and rep["warnings"]
    assert rep["failures"] == []


def test_QA_01_freeze_fails_when_severity_fail(tmp_path: Path, cfg: dict[str, Any]) -> None:
    cfg["post_render"]["freeze"]["severity"] = "fail"
    still = make_video(tmp_path / "still.mp4", static=True)
    rep = run_post_render(still, cfg, manifest=full_manifest(cfg))
    assert rep["status"] == "fail" and status_of(rep, "freeze") == "fail"


def test_QA_01_black_severity_warn_gives_review(tmp_path: Path, cfg: dict[str, Any]) -> None:
    cfg["post_render"]["black"]["severity"] = "warn"
    bad = make_video(tmp_path / "black.mp4", black=(1.0, 2.5))
    assert run_post_render(bad, cfg, manifest=full_manifest(cfg))["status"] == "review"


def test_QA_01_missing_manifest_key_fails(clean: Path, cfg: dict[str, Any]) -> None:
    manifest = full_manifest(cfg)
    del manifest["tts"]
    rep = run_post_render(clean, cfg, manifest=manifest)
    assert rep["status"] == "fail" and status_of(rep, "manifest") == "fail"


@pytest.mark.parametrize(
    ("kwargs", "label"),
    [({"size": (320, 568)}, "resolution"), ({"fps": 25}, "fps")],
    ids=["wrong_resolution", "wrong_fps"],
)
def test_QA_01_wrong_format_fails(tmp_path: Path, cfg: dict[str, Any], kwargs: dict[str, Any], label: str) -> None:
    bad = make_video(tmp_path / f"{label}.mp4", **kwargs)
    rep = run_post_render(bad, cfg, manifest=full_manifest(cfg))
    assert rep["status"] == "fail" and status_of(rep, "format") == "fail"


def test_QA_01_video_without_audio_track_fails(tmp_path: Path, cfg: dict[str, Any]) -> None:
    bad = make_video(tmp_path / "noaudio.mp4", audio=False)
    rep = run_post_render(bad, cfg, manifest=full_manifest(cfg))
    assert rep["status"] == "fail"


def test_QA_01_subtitle_safe_zone(clean: Path, cfg: dict[str, Any]) -> None:
    style = default_style()
    cues = [{"start": 0.0, "end": 2.0, "text": "Máy mát hẳn", "highlight": None}]
    ok = run_post_render(clean, cfg, manifest=full_manifest(cfg), ass_text=build_ass(cues, style), style=style)
    assert ok["status"] == "pass", ok

    bad_style = {**style, "margin_v": 80}  # thấp hơn safe_zone.bottom
    bad = run_post_render(clean, cfg, manifest=full_manifest(cfg), ass_text=build_ass(cues, bad_style), style=bad_style)
    assert bad["status"] == "fail"
    assert any("subtitle" in k or "safe" in k for k, v in bad["checks"].items() if v["status"] == "fail")


def test_QA_01_writes_report_file(clean: Path, cfg: dict[str, Any], tmp_path: Path) -> None:
    out = tmp_path / "qa_report.json"
    rep = run_post_render(clean, cfg, manifest=full_manifest(cfg), out_path=out)
    assert json.loads(out.read_text(encoding="utf-8"))["status"] == rep["status"]


# ---------------------------------------------------------------- update_run_status


@pytest.fixture
def runs_db() -> sqlite3.Connection:
    conn = db_with_product()
    conn.execute(
        "INSERT INTO creative_genomes (genome_id, product_id, pipeline_type, generation, genes_json, operation, "
        "status) "
        "VALUES ('g1', ?, 'real_footage', 0, '{}', 'seed', 'new')",
        (PILOT_PRODUCT,),
    )
    conn.execute(
        "INSERT INTO production_runs (run_id, genome_id, variant_code, product_id) VALUES ('r1', 'g1', 'V01', ?)",
        (PILOT_PRODUCT,),
    )
    conn.commit()
    return conn


def row(conn: sqlite3.Connection) -> sqlite3.Row:
    return conn.execute("SELECT qa_status, render_status FROM production_runs WHERE variant_code = 'V01'").fetchone()


def test_QA_01_update_run_status_pass_marks_complete(runs_db: sqlite3.Connection) -> None:
    assert update_run_status(runs_db, "V01", {"status": "pass"}) is True
    r = row(runs_db)
    assert (r["qa_status"], r["render_status"]) == ("pass", "complete")


@pytest.mark.parametrize("status", ["fail", "review"])
def test_QA_01_update_run_status_not_pass_is_never_complete(runs_db: sqlite3.Connection, status: str) -> None:
    """Mục 24 QA-01: chỉ QA đạt mới đánh dấu complete."""
    assert update_run_status(runs_db, "V01", {"status": status}) is True
    r = row(runs_db)
    assert r["qa_status"] == status and r["render_status"] != "complete"


def test_QA_01_update_run_status_unknown_variant(runs_db: sqlite3.Connection) -> None:
    assert update_run_status(runs_db, "V99", {"status": "pass"}) is False
