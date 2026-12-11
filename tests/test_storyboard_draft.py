"""T4 – đường dự phòng của người vận hành: `storyboard draft` / `storyboard approve`
(đặc tả mục 7.3, 16.6, 21 nhóm 20; mục 24 PILOT-03, EVAL-09; D-025).

Người vận hành xem video trên TikTok, gõ hoặc nói phần mô tả (bản nói chuyển chữ bằng S1);
L2 điền mẫu templates/storyboard_template.json, chỉ trường có căn cứ, thiếu → null;
storyboard_source = operator; người vận hành duyệt.

Ghi chú người vận hành, phản hồi S1/L2: dữ liệu giả (D-025). Video: id/metadata thật từ CSV pilot.
"""

from __future__ import annotations

import copy
import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from src.core.db import open_db
from src.evaluation.eval_config import load_eval_config
from src.evaluation.feature_extractor import extract_features, storyboard_ready
from src.evaluation.storyboard_draft import approve_storyboard, draft_storyboard
from tests.j8a_fake_data import (
    L2_META_FEATURES,
    L2_OPERATOR_FEATURES,
    OPERATOR_NOTES,
    SEGMENTS_NO_TS,
    VID,
    features_rows,
    l2_response,
    seed_video,
)
from tests.test_reference_analyzer import make_gateway, run_cli, write_responses

NOW = datetime(2026, 12, 11, 2, 0, tzinfo=UTC)


@pytest.fixture
def conn() -> sqlite3.Connection:
    return open_db(":memory:")


@pytest.fixture
def eval_cfg() -> dict[str, Any]:
    return load_eval_config()


@pytest.fixture
def l2_cfg(fake_cfg: dict[str, Any]) -> dict[str, Any]:
    """Prompt L2 = None → gateway gửi JSON biến; test đọc mode/operator_notes từ prompt."""
    fake_cfg["tasks"]["L2"]["prompt"] = None
    return fake_cfg


@pytest.fixture
def sb_dir(tmp_path: Path) -> Path:
    d = tmp_path / "storyboards"
    d.mkdir()
    return d


def l2_vars(fake: Any) -> dict[str, Any]:
    calls = [c for c in fake.calls if c.task_id == "L2"]
    assert calls, "không có lệnh gọi L2"
    data = json.loads(calls[-1].prompt)
    assert isinstance(data, dict)
    return data


# ================================================================ draft


def test_storyboard_draft_from_notes(
    conn: sqlite3.Connection, l2_cfg: dict[str, Any], eval_cfg: dict[str, Any], sb_dir: Path
) -> None:
    """Mục 7.3: draft từ phần mô tả gõ tay → L2 mode operator (biến operator_notes), storyboard_source operator,
    ghi <vid>.draft.json trang_thai draft; trường thiếu căn cứ giữ null; chưa ghi video_features (chờ duyệt)."""
    seed_video(conn, VID, download_status="blocked")
    write_responses(l2_cfg, "L2", VID, [l2_response(L2_OPERATOR_FEATURES)])  # dữ liệu giả (D-025)
    gw, fake = make_gateway(l2_cfg, conn)

    draft = draft_storyboard(
        conn, gw, VID, notes_text=OPERATOR_NOTES, audio_path=None, storyboard_dir=sb_dir, cfg=eval_cfg
    )

    v = l2_vars(fake)
    assert v["mode"] == "operator"
    assert v["operator_notes"] == OPERATOR_NOTES
    assert [c.subject_ref for c in fake.calls if c.task_id == "L2"] == [VID]
    assert draft["storyboard_source"] == "operator"
    assert draft["trang_thai"] == "draft"
    assert draft["video_id"] == VID
    assert draft["nhac_mood"] is None  # ghi chú không nói nhạc → null, không đoán
    assert len(draft["storyboard"]) == 2
    on_disk = json.loads((sb_dir / f"{VID}.draft.json").read_text(encoding="utf-8"))
    assert on_disk == draft
    assert not (sb_dir / f"{VID}.approved.json").exists()
    assert features_rows(conn, VID) == []
    assert storyboard_ready(conn, VID) is False


def test_storyboard_draft_from_audio_via_S1(
    conn: sqlite3.Connection, l2_cfg: dict[str, Any], eval_cfg: dict[str, Any], sb_dir: Path, tmp_path: Path
) -> None:
    """Mục 7.3: người vận hành nói phần mô tả; bản nói chuyển chữ bằng S1 qua Model Gateway (mục 11.9)."""
    seed_video(conn, VID, download_status="blocked")
    audio = tmp_path / "mo_ta_van_hanh.wav"
    audio.write_bytes(b"RIFF-fake-operator-voice")  # file âm thanh giả (D-025)
    spoken = "đầu video cận tay chơi game kêu nóng rồi kẹp quạt vào lưng máy"  # dữ liệu giả (D-025)
    write_responses(
        l2_cfg, "S1", "default", [{"text": spoken, "segments": [{"start": 0.0, "end": 6.0, "text": spoken}]}]
    )
    write_responses(l2_cfg, "L2", VID, [l2_response(L2_OPERATOR_FEATURES)])
    gw, fake = make_gateway(l2_cfg, conn)

    draft = draft_storyboard(conn, gw, VID, notes_text=None, audio_path=audio, storyboard_dir=sb_dir, cfg=eval_cfg)

    assert [e["task_id"] for e in gw.calls_log if e["status"] == "ok"][:1] == ["S1"]
    v = l2_vars(fake)
    assert v["mode"] == "operator"
    assert spoken in v["operator_notes"]
    assert draft["storyboard_source"] == "operator"
    assert (sb_dir / f"{VID}.draft.json").is_file()


def test_storyboard_draft_scrubs_copy_of_source_transcript(
    conn: sqlite3.Connection, l2_cfg: dict[str, Any], eval_cfg: dict[str, Any], sb_dir: Path
) -> None:
    """EVAL-09, mục 5.8: DB có lời thoại nguồn (không mốc giây) → bản nháp chép ≥ 8 âm tiết (D-036) bị đặt null."""
    seed_video(conn, VID, download_status="deleted", segments=SEGMENTS_NO_TS)
    copied = copy.deepcopy(L2_OPERATOR_FEATURES)
    copied["hook_dien_giai"] = (
        "gắn con sò lạnh này vào là mát lạnh"  # 9 âm tiết nguồn, còn 8 sau khi thay "sò lạnh"; giả
    )
    write_responses(l2_cfg, "L2", VID, [l2_response(copied)])
    gw, _ = make_gateway(l2_cfg, conn)

    draft = draft_storyboard(
        conn, gw, VID, notes_text=OPERATOR_NOTES, audio_path=None, storyboard_dir=sb_dir, cfg=eval_cfg
    )

    assert draft["hook_dien_giai"] is None
    assert "gắn con sò lạnh này vào là mát lạnh" not in (sb_dir / f"{VID}.draft.json").read_text(encoding="utf-8")


# ================================================================ approve


def write_draft(sb_dir: Path) -> dict[str, Any]:
    draft = {**copy.deepcopy(L2_OPERATOR_FEATURES), "video_id": VID, "trang_thai": "draft"}  # dữ liệu giả (D-025)
    (sb_dir / f"{VID}.draft.json").write_text(json.dumps(draft, ensure_ascii=False), encoding="utf-8")
    return draft


def test_storyboard_approve_writes_approved(sb_dir: Path) -> None:
    """Mục 7.3, 16.6: người vận hành duyệt → <vid>.approved.json, trang_thai approved, ghi người và ngày duyệt."""
    draft = write_draft(sb_dir)

    out = approve_storyboard(VID, by="Dung", storyboard_dir=sb_dir, now=NOW)

    on_disk = json.loads((sb_dir / f"{VID}.approved.json").read_text(encoding="utf-8"))
    assert on_disk == out
    assert out["trang_thai"] == "approved"
    assert out["nguoi_duyet"] == "Dung"
    assert str(out["ngay_duyet"]).startswith("2026-12-11")
    assert out["storyboard"] == draft["storyboard"]
    assert out["storyboard_source"] == "operator"


def test_storyboard_approve_requires_draft(sb_dir: Path) -> None:
    """Không có bản nháp thì không duyệt được."""
    with pytest.raises(FileNotFoundError):
        approve_storyboard(VID, by="Dung", storyboard_dir=sb_dir, now=NOW)
    assert not (sb_dir / f"{VID}.approved.json").exists()


@pytest.mark.parametrize("by", ["", "   "])
def test_storyboard_approve_requires_reviewer(sb_dir: Path, by: str) -> None:
    """Mục 16.6: người duyệt phải ghi tên."""
    write_draft(sb_dir)
    with pytest.raises(ValueError):
        approve_storyboard(VID, by=by, storyboard_dir=sb_dir, now=NOW)
    assert not (sb_dir / f"{VID}.approved.json").exists()


# ================================================================ PILOT-03 trọn vòng


@pytest.mark.parametrize("status", ["blocked", "failed"])
def test_PILOT_03_operator_roundtrip_unblocks_blueprint(
    conn: sqlite3.Connection,
    l2_cfg: dict[str, Any],
    eval_cfg: dict[str, Any],
    sb_dir: Path,
    status: str,
) -> None:
    """PILOT-03: không mốc giây → waiting_operator (blueprint chờ) → draft + approve → extract lần sau
    done, storyboard_source operator, không gọi L2 thêm, storyboard_ready True."""
    seed_video(conn, VID, download_status=status)
    write_responses(l2_cfg, "L2", VID, [l2_response(L2_META_FEATURES), l2_response(L2_OPERATOR_FEATURES)])
    gw, fake = make_gateway(l2_cfg, conn)

    first = extract_features(
        conn, gw, VID, sample_role="product_lookup", product_context=None, cfg=eval_cfg, storyboard_dir=sb_dir
    )
    assert first["status"] == "waiting_operator"
    assert (sb_dir / f"{VID}.task.json").is_file()
    assert storyboard_ready(conn, VID) is False

    draft_storyboard(conn, gw, VID, notes_text=OPERATOR_NOTES, audio_path=None, storyboard_dir=sb_dir, cfg=eval_cfg)
    assert l2_vars(fake)["mode"] == "operator"
    assert storyboard_ready(conn, VID) is False  # nháp chưa duyệt → vẫn chờ
    approve_storyboard(VID, by="Dung", storyboard_dir=sb_dir, now=NOW)
    n_l2 = len([c for c in fake.calls if c.task_id == "L2"])

    second = extract_features(
        conn, gw, VID, sample_role="product_lookup", product_context=None, cfg=eval_cfg, storyboard_dir=sb_dir
    )

    assert second["status"] == "done"
    assert second["features"]["storyboard_source"] == "operator"
    assert len([c for c in fake.calls if c.task_id == "L2"]) == n_l2
    rows = features_rows(conn, VID)
    assert len(rows) == 1
    stored = json.loads(rows[0]["features_json"])
    assert stored["storyboard_source"] == "operator"
    assert stored["storyboard"]
    assert storyboard_ready(conn, VID) is True


# ================================================================ CLI (mục 21 nhóm 20)


def test_storyboard_draft_cli_without_live_prints_plan(
    fake_cfg: dict[str, Any], tmp_path: Path, sb_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Mặc định không --live: `storyboard draft` chỉ in kế hoạch, không gọi model, không ghi bản nháp."""
    db_path = tmp_path / "factory.db"
    c = open_db(db_path)
    seed_video(c, VID, download_status="blocked")
    c.close()
    notes = tmp_path / "notes.txt"
    notes.write_text(OPERATOR_NOTES, encoding="utf-8")  # dữ liệu giả (D-025)

    rc = run_cli(
        [
            "storyboard",
            "draft",
            "--video-id",
            VID,
            "--notes",
            str(notes),
            "--db",
            str(db_path),
            "--storyboard-dir",
            str(sb_dir),
        ]
    )

    assert rc == 0
    assert VID in capsys.readouterr().out
    assert not (sb_dir / f"{VID}.draft.json").exists()
    c = open_db(db_path)
    assert c.execute("SELECT COUNT(*) FROM model_calls").fetchone()[0] == 0


def test_storyboard_approve_cli(sb_dir: Path) -> None:
    """`storyboard approve --video-id ID --by TEN --storyboard-dir DIR` ghi bản duyệt."""
    write_draft(sb_dir)
    rc = run_cli(["storyboard", "approve", "--video-id", VID, "--by", "Dung", "--storyboard-dir", str(sb_dir)])
    assert rc == 0
    out = json.loads((sb_dir / f"{VID}.approved.json").read_text(encoding="utf-8"))
    assert out["nguoi_duyet"] == "Dung"
    assert out["trang_thai"] == "approved"


def test_storyboard_approve_cli_without_draft_fails(sb_dir: Path) -> None:
    """Không có bản nháp → mã thoát khác 0, không ghi bản duyệt."""
    rc = run_cli(["storyboard", "approve", "--video-id", VID, "--by", "Dung", "--storyboard-dir", str(sb_dir)])
    assert rc != 0
    assert not (sb_dir / f"{VID}.approved.json").exists()
