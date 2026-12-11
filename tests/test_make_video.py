"""T9 `make_video`: từ blueprint đã duyệt đến video có nhãn DANG/SUA/HUY (đặc tả mục 11.4, 7.10, 22.13, 16.6).

Mã test: PIPE-A-01 (đường chạy Pipeline A), EVAL-05 (vòng SUA tối đa 2 lần rồi HUY), COST-01 (trần chi phí
chặn trước khi render và gọi TTS), APPR-01 (video cần duyệt), LLM-02 (guard chặn), REF-06 (không lọt lời nguồn).
Dùng provider `fake` (phản hồi TUẦN TỰ theo từng tác vụ), FakeTTSBackend, FakeImageBackend, media lavfi trong tmp_path.
Hồ sơ đánh giá thu gọn bốn cổng G-3, G-5, G-6, G-7 (xem `own_profile`).
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

import pytest

from src.evaluation.eval_config import load_eval_config
from src.production.make_video import MakeResult, make_video
from tests.j8a_fake_data import SEGMENTS, VID, seed_video
from tests.t7_helpers import NOW, small_style
from tests.t8_helpers import cost_cfg
from tests.t9_helpers import (
    BODY_TXT,
    BP_ID,
    HOOK_TXT,
    REPAIR_TXT,
    CountingTTS,
    calls_of,
    insert_run,
    install_fakes,
    l8_response,
    own_profile,
    persona,
    seed_t9,
    t9_cfg,
    team_cfg,
)

PROFILE = own_profile()
GOOD_L8 = l8_response(PROFILE, align=8, nat=8)
BAD_L8 = l8_response(PROFILE, align=5, nat=5, weak=[2])  # kỹ thuật 5,0 < 7 → SUA
L10_BLOCK = {"violations": [{"gate": "G-6", "slot_id": 3, "detail": "hứa quà may rủi"}], "review_required": False}


def run(
    conn: sqlite3.Connection, gateway: Any, tmp_path: Path, tts: CountingTTS | None = None, **over: Any
) -> tuple[MakeResult, CountingTTS]:
    tts = tts or CountingTTS(tmp_path / "tts")
    kwargs: dict[str, Any] = {
        "blueprint_id": BP_ID,
        "pipeline": "A",
        "gateway": gateway,
        "tts": tts,
        "voice_id": "voice-test",
        "out_root": tmp_path / "runs",
        "cfg": t9_cfg(),
        "cfg_b": None,
        "styles": small_style(),
        "cost_cfg": cost_cfg(),
        "eval_cfg": load_eval_config(),
        "team_cfg": team_cfg(0),
        "profile": PROFILE,
        "persona": persona(),
        "genome_id": "g_t9_mk",
        "variant_code": "V_T9_MK",
        "now": NOW,
    }
    kwargs.update(over)
    return make_video(conn, **kwargs), tts


@pytest.fixture
def conn(tmp_path: Path) -> sqlite3.Connection:
    return seed_t9(tmp_path)


def prod_row(conn: sqlite3.Connection, variant: str = "V_T9_MK") -> sqlite3.Row:
    return conn.execute("SELECT * FROM production_runs WHERE variant_code = ?", (variant,)).fetchone()


# ---------------------------------------------------------------- đường chạy đủ


def test_PIPE_A_01_make_video_happy_path_is_dang(
    conn: sqlite3.Connection, fake_cfg: dict[str, Any], tmp_path: Path
) -> None:
    gw, fake = install_fakes(fake_cfg, conn, l8=[GOOD_L8])
    res, tts = run(conn, gw, tmp_path)
    assert isinstance(res, MakeResult)
    assert res.status == "DANG" and res.label == "DANG" and res.reason is None
    assert res.rounds == 0 and res.grade is not None and res.grade.label.label == "DANG"
    assert res.run_dir is not None and (res.run_dir / "final.mp4").is_file()
    # mỗi tác vụ gọi đúng một lần; không sửa slot
    assert [len(calls_of(fake, t)) for t in ("L6", "L7", "L10", "L8")] == [1, 1, 1, 1]
    assert calls_of(fake, "L9") == []
    assert len(tts.calls) == 3  # một lần cho mỗi slot
    # genome và production_runs
    g = conn.execute("SELECT * FROM creative_genomes WHERE genome_id = 'g_t9_mk'").fetchone()
    assert g["operation"] == "seed" and json.loads(g["seed_blueprint_ids_json"]) == [BP_ID]
    row = prod_row(conn)
    assert row["pre_publish_label"] == "DANG" and row["repair_rounds"] == 0
    assert row["genome_id"] == "g_t9_mk" and row["product_id"] == "1737346155651237176"
    assert row["cqi"] == pytest.approx(1.0) and row["technical_score"] == pytest.approx(8.0)
    assert row["critic_score"] is not None and row["render_status"] and row["qa_status"]


def test_PIPE_A_01_make_video_edit_plan_has_written_text(
    conn: sqlite3.Connection, fake_cfg: dict[str, Any], tmp_path: Path
) -> None:
    gw, _ = install_fakes(fake_cfg, conn, l8=[GOOD_L8])
    res, _ = run(conn, gw, tmp_path)
    assert res.run_dir is not None
    plan = json.loads((res.run_dir / "edit_plan.json").read_text(encoding="utf-8"))
    assert [s["voiceover_vi"] for s in plan["slots"]][:2] == [HOOK_TXT, BODY_TXT]
    assert plan["blueprint_ids"] == [BP_ID] and plan["slots"][1]["claim_refs"] == ["c_pin"]


def test_REF_06_make_video_with_source_transcript_in_db_does_not_leak(
    conn: sqlite3.Connection, fake_cfg: dict[str, Any], tmp_path: Path
) -> None:
    """Có lời thoại nguồn trong discovered_videos: gateway source_guard ném SourceTextLeak nếu L6, L7, L9 chứa nó."""
    seed_video(conn, VID, download_status="deleted", segments=SEGMENTS)
    gw, _ = install_fakes(fake_cfg, conn, l8=[BAD_L8, GOOD_L8])
    res, _ = run(conn, gw, tmp_path)
    assert res.status == "DANG" and res.rounds == 1


# ---------------------------------------------------------------- chặn trước khi tốn tiền


def test_APPR_01_unapproved_blueprint_is_blocked_without_any_model_call(
    tmp_path: Path, fake_cfg: dict[str, Any]
) -> None:
    conn = seed_t9(tmp_path, approved=False)
    gw, fake = install_fakes(fake_cfg, conn)
    res, tts = run(conn, gw, tmp_path)
    assert res.status == "blocked" and res.reason == "blueprint_not_approved"
    assert fake.calls == [] and tts.calls == []
    assert conn.execute("SELECT COUNT(*) FROM production_runs").fetchone()[0] == 0


def test_LLM_02_guard_violation_blocks_before_render_and_tts(
    conn: sqlite3.Connection, fake_cfg: dict[str, Any], tmp_path: Path
) -> None:
    gw, fake = install_fakes(fake_cfg, conn, l10=[L10_BLOCK])
    res, tts = run(conn, gw, tmp_path)
    assert res.status == "blocked"
    assert tts.calls == [] and calls_of(fake, "L8") == []
    assert not list((tmp_path / "runs").rglob("final.mp4"))


def test_COST_01_cost_cap_cancels_before_render_and_tts(
    conn: sqlite3.Connection, fake_cfg: dict[str, Any], tmp_path: Path
) -> None:
    """Hết hạn mức TTS miễn phí và trần = 0 → chi phí ước tính > trần → HUY cost_cap, không render, không TTS."""
    cfg = cost_cfg()
    cfg["tts"]["google_chirp3_hd"]["free_chars_per_month"] = 0
    cfg["cost_cap_vnd_per_video"] = 0
    gw, fake = install_fakes(fake_cfg, conn, l8=[GOOD_L8])
    res, tts = run(conn, gw, tmp_path, cost_cfg=cfg)
    assert res.status == "cancelled" and res.label == "HUY" and res.reason == "cost_cap"
    assert res.cost is not None and res.cost.action == "cancel"
    assert tts.calls == [] and calls_of(fake, "L8") == []
    assert not list((tmp_path / "runs").rglob("final.mp4"))


# ---------------------------------------------------------------- vòng sửa (EVAL-05)


def test_EVAL_05_one_repair_round_then_dang(conn: sqlite3.Connection, fake_cfg: dict[str, Any], tmp_path: Path) -> None:
    """Lần chấm 1: kỹ thuật 5,0 < 7, slot 2 yếu → SUA; L9 sửa slot 2; render lại; lần chấm 2 đạt → DANG."""
    gw, fake = install_fakes(fake_cfg, conn, l8=[BAD_L8, GOOD_L8])
    res, tts = run(conn, gw, tmp_path)
    assert res.status == "DANG" and res.rounds == 1 and res.label == "DANG"
    assert len(calls_of(fake, "L8")) == 2 and len(calls_of(fake, "L9")) == 1
    assert json.loads(calls_of(fake, "L9")[0].prompt)  # L9 gọi bằng biến của đúng slot lỗi
    assert res.run_dir is not None
    plan = json.loads((res.run_dir / "edit_plan.json").read_text(encoding="utf-8"))
    assert plan["slots"][1]["voiceover_vi"] == REPAIR_TXT  # slot 2 đã được sửa
    assert plan["slots"][0]["voiceover_vi"] == HOOK_TXT  # slot không lỗi giữ nguyên
    row = prod_row(conn)
    assert row["pre_publish_label"] == "DANG" and row["repair_rounds"] == 1
    assert len(tts.calls) >= 3


def test_EVAL_05_two_failed_repair_rounds_become_huy(
    conn: sqlite3.Connection, fake_cfg: dict[str, Any], tmp_path: Path
) -> None:
    gw, fake = install_fakes(fake_cfg, conn, l8=[BAD_L8])  # luôn chấm thấp
    res, _ = run(conn, gw, tmp_path)
    assert res.status == "HUY" and res.label == "HUY" and res.reason == "sua_after_2_rounds"
    assert res.rounds == 2
    assert len(calls_of(fake, "L8")) == 3  # chấm lần đầu + sau mỗi vòng sửa
    assert len(calls_of(fake, "L9")) == 2  # mỗi vòng sửa slot 2
    row = prod_row(conn)
    assert row["pre_publish_label"] == "HUY" and row["repair_rounds"] == 2


def test_EVAL_05_repair_rounds_limit_comes_from_config(
    conn: sqlite3.Connection, fake_cfg: dict[str, Any], tmp_path: Path
) -> None:
    cfg = t9_cfg()
    cfg["repair"]["max_rounds"] = 1
    gw, fake = install_fakes(fake_cfg, conn, l8=[BAD_L8])
    res, _ = run(conn, gw, tmp_path, cfg=cfg)
    assert res.rounds == 1 and res.label == "HUY"
    assert len(calls_of(fake, "L9")) == 1


def test_EVAL_05_repair_only_calls_l9_for_flagged_slots(
    conn: sqlite3.Connection, fake_cfg: dict[str, Any], tmp_path: Path
) -> None:
    gw, fake = install_fakes(fake_cfg, conn, l8=[BAD_L8, GOOD_L8])
    run(conn, gw, tmp_path)
    prompts = [c.prompt for c in calls_of(fake, "L9")]
    assert len(prompts) == 1
    assert '"slot_id": 2' in prompts[0]
    assert '"slot_id": 1' not in prompts[0] and '"slot_id": 3' not in prompts[0]


# ---------------------------------------------------------------- duyệt theo mẫu (APPR-01)


def test_APPR_01_first_video_of_blueprint_requires_approval(
    conn: sqlite3.Connection, fake_cfg: dict[str, Any], tmp_path: Path
) -> None:
    gw, _ = install_fakes(fake_cfg, conn, l8=[GOOD_L8])
    res, _ = run(conn, gw, tmp_path)
    assert res.status == "DANG" and res.approval_required is True


def test_APPR_01_later_video_with_zero_sampling_needs_no_approval(
    conn: sqlite3.Connection, fake_cfg: dict[str, Any], tmp_path: Path
) -> None:
    insert_run(conn, "V_PRIOR", created_at="2026-12-10 10:00:00", label="DANG", approved_by="dung")
    gw, _ = install_fakes(fake_cfg, conn, l8=[GOOD_L8])
    res, _ = run(conn, gw, tmp_path, team_cfg=team_cfg(0))
    assert res.status == "DANG" and res.approval_required is False


def test_APPR_01_g7_suspect_from_l8_requires_approval(
    conn: sqlite3.Connection, fake_cfg: dict[str, Any], tmp_path: Path
) -> None:
    insert_run(conn, "V_PRIOR", created_at="2026-12-10 10:00:00", label="DANG", approved_by="dung")
    suspect = l8_response(PROFILE, align=8, nat=8, g7_suspect=True)
    gw, _ = install_fakes(fake_cfg, conn, l8=[suspect])
    res, _ = run(conn, gw, tmp_path, team_cfg=team_cfg(0))
    assert res.approval_required is True
