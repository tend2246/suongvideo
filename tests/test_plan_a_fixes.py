"""Các lỗi Pipeline A tìm thấy khi rà lại 22/12/2026 (D-077): đường dẫn ASS trên Windows, slot không lời, clip dự phòng
trùng, xoay vòng clip, clip chờ duyệt, font bắt buộc, cách đọc số và tô màu phụ đề.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path
from typing import Any

import pytest

from src.adapters.tts_backend import FakeTTSBackend
from src.assets.clip_retriever import retrieve_clips
from src.production import cli, make_cli
from src.production.approval import approve_run, ready_for_queue, stored_review_reasons
from src.production.audio_engine import build_voice, probe_duration
from src.production.config import font_problem
from src.production.pipeline_a import PlanError, finalize_slot_timing, plan_pipeline_a
from src.production.subtitle_gen import build_ass
from src.production.text_normalizer import normalize_text
from src.production.video_renderer import _esc_filter_path, render_video
from tests.t7_helpers import (
    NOW,
    PILOT_PRODUCT,
    default_style,
    edit_plan_dict,
    insert_asset,
    insert_clip,
    make_ass,
    make_footage,
    make_wav,
    probe_dur,
    prod_cfg,
    seed_pipeline_db,
)
from tests.t9_helpers import insert_run, install_fakes, seed_t9, team_cfg
from tests.test_make_video import GOOD_L8
from tests.test_make_video import run as run_make
from tests.test_pipeline_a import clip_row, make_voice, run_e2e

# ---------------------------------------------------------------- 1. đường dẫn trong filtergraph


def test_RENDER_01_filter_path_escapes_option_and_graph_levels() -> None:
    assert _esc_filter_path(Path("C:/a b/s.ass")) == r"C\\:/a b/s.ass"
    assert _esc_filter_path(Path("/tmp/a,b[1];c/s.ass")) == r"/tmp/a\,b\[1\]\;c/s.ass"


def test_RENDER_01_subtitle_path_with_special_characters(tmp_path: Path) -> None:
    folder = tmp_path / "it's a,b [1];c"
    folder.mkdir()
    footage = make_footage(tmp_path / "src.mp4")
    clips = {"c1": {**clip_row("c1", 3.0), "file_path": str(footage)}}
    out = render_video(
        edit_plan_dict([{"clip_id": "c1", "dur": 1.0}] * 3),
        clips,
        make_wav(tmp_path / "v.wav", 3.0),
        make_ass(folder / "sub.ass"),
        tmp_path / "o",
        prod_cfg(),
    )
    assert out.is_file()


# ---------------------------------------------------------------- 2. slot không lời


def test_AUDIO_01_silent_slot_keeps_its_time_in_the_voice_master(tmp_path: Path) -> None:
    slots = [
        {"slot_id": 1, "voiceover_vi": "một hai ba bốn"},
        {"slot_id": 2, "voiceover_vi": "", "silence_sec": 2.0},
        {"slot_id": 3, "voiceover_vi": "năm sáu bảy tám"},
    ]
    v = build_voice(slots, FakeTTSBackend(tmp_path / "tts"), "voice-x", tmp_path / "out", prod_cfg())
    assert [s.slot_id for s in v.slots] == [1, 3]
    assert v.silences == {2: pytest.approx(2.0, abs=0.01)}
    first = v.slots[0].duration_sec
    assert v.offsets[2] == pytest.approx(first + 0.15, abs=0.01)
    assert v.offsets[3] == pytest.approx(first + 0.15 + 2.0 + 0.15, abs=0.02)
    assert probe_duration(v.master_path) == pytest.approx(v.offsets[3] + v.slots[1].duration_sec, abs=0.05)


def test_PIPE_A_01_picture_and_voice_stay_in_sync_after_a_silent_slot(tmp_path: Path) -> None:
    conn, plan_input = seed_pipeline_db(tmp_path)
    plan_input["slots"][1].update({"voiceover_vi": "", "claim_refs": [], "target_duration_sec": 1.0})
    res = run_e2e(tmp_path, conn, plan_input, None)
    assert res["status"] in {"complete", "needs_review"}, res
    run_dir = Path(res["run_dir"])
    details = json.loads((run_dir / "edit_plan.json").read_text(encoding="utf-8"))["slot_details"]
    words = json.loads((run_dir / "word_timestamps.json").read_text(encoding="utf-8"))
    picture_start = details[0]["slot_duration_sec"] + details[1]["slot_duration_sec"]
    voice_start = next(w for w in words if w["slot_id"] == 3)["words"][0]["start"]
    assert voice_start == pytest.approx(picture_start, abs=0.05)
    assert probe_dur(run_dir / "final.mp4") == pytest.approx(probe_dur(run_dir / "voice_master.wav"), abs=0.2)


# ---------------------------------------------------------------- 3. hai slot tranh một clip


def _plan(fallbacks: dict[int, list[str]]) -> dict[str, Any]:
    plan = edit_plan_dict(
        [{"clip_id": f"p{i}", "fallbacks": fallbacks.get(i, [])} for i in (1, 2, 3)], finalized=False
    )
    return {"edit_plan": {k: v for k, v in plan.items() if k != "slot_details"}, "slot_details": plan["slot_details"]}


def _clips(**lengths: float) -> dict[str, dict[str, Any]]:
    return {cid: clip_row(cid, sec) for cid, sec in lengths.items()}


def test_PIPE_A_01_two_short_slots_get_different_fallback_clips() -> None:
    out = finalize_slot_timing(
        _plan({1: ["f", "g"], 2: ["f", "g"]}),
        make_voice({1: 3.0, 2: 3.0, 3: 2.0}),
        _clips(p1=1.0, p2=1.0, p3=4.0, f=5.0, g=5.0),
        prod_cfg(),
    )
    assert [d["clip_id"] for d in out["slot_details"]] == ["f", "g", "p3"]


def test_PIPE_A_01_earlier_slot_gives_up_a_clip_the_later_slot_needs() -> None:
    out = finalize_slot_timing(
        _plan({1: ["f", "g"], 2: ["f"]}),
        make_voice({1: 3.0, 2: 3.0, 3: 2.0}),
        _clips(p1=1.0, p2=1.0, p3=4.0, f=5.0, g=5.0),
        prod_cfg(),
    )
    assert [d["clip_id"] for d in out["slot_details"]] == ["g", "f", "p3"]


def test_PIPE_A_01_error_when_only_one_fallback_for_two_slots() -> None:
    with pytest.raises(PlanError) as ei:
        finalize_slot_timing(
            _plan({1: ["f"], 2: ["f"]}),
            make_voice({1: 3.0, 2: 3.0, 3: 2.0}),
            _clips(p1=1.0, p2=1.0, p3=4.0, f=5.0),
            prod_cfg(),
        )
    assert len(ei.value.problems) == 1 and "slot 2" in ei.value.problems[0]


def test_PIPE_A_01_plan_reassigns_clip_when_a_later_slot_has_no_other(tmp_path: Path) -> None:
    conn, plan_input = seed_pipeline_db(tmp_path)
    f = make_footage(tmp_path / "x.mp4", seconds=4.0)
    insert_asset(conn, "a_x", f)
    # c_both là lựa chọn đầu của slot 1 (hook) nhưng là clip duy nhất của slot 3 (cta)
    insert_clip(conn, "c_both", "a_x", f, roles=["hook_visual", "cta_product"], end_ms=4000, confidence=0.999)
    conn.execute("UPDATE clips SET is_active = 0 WHERE clip_id = 'c_cta'")
    conn.commit()
    res = plan_pipeline_a(conn, **plan_input, cfg=prod_cfg(), now=NOW)
    assert [d["clip_id"] for d in res["slot_details"]] == ["c_hook", "c_demo", "c_both"]


# ---------------------------------------------------------------- 4. xoay vòng clip


def _usage(conn: sqlite3.Connection) -> dict[str, int]:
    return {r["clip_id"]: r["usage_count"] for r in conn.execute("SELECT clip_id, usage_count FROM clips")}


def test_PIPE_A_01_render_counts_clip_usage_once_per_video(tmp_path: Path) -> None:
    conn, plan_input = seed_pipeline_db(tmp_path)
    before = _usage(conn)
    res = run_e2e(tmp_path, conn, plan_input, None)
    used = set(json.loads((Path(res["run_dir"]) / "run_manifest.json").read_text(encoding="utf-8"))["clip_ids"])
    assert _usage(conn) == {c: n + (c in used) for c, n in before.items()}
    assert conn.execute("SELECT last_used_at FROM clips WHERE clip_id = 'c_hook'").fetchone()[0]
    run_e2e(tmp_path, conn, plan_input, None)  # vòng sửa dựng lại cùng genome
    after = _usage(conn)
    assert after["c_hook"] == before["c_hook"] + 1 and after["c_cta"] == before["c_cta"] + 1


def test_PIPE_A_01_blocked_run_does_not_count_usage(tmp_path: Path) -> None:
    conn, plan_input = seed_pipeline_db(tmp_path)
    before = _usage(conn)
    assert run_e2e(tmp_path, conn, plan_input, None, label="HUY")["status"] == "blocked"
    assert _usage(conn) == before


def test_retrieve_clips_prefers_less_used_over_higher_confidence(tmp_path: Path) -> None:
    conn, _ = seed_pipeline_db(tmp_path)
    ids = [c["clip_id"] for c in retrieve_clips(conn, PILOT_PRODUCT, "demo_action")]
    assert ids[0] == "c_demo"
    conn.execute("UPDATE clips SET usage_count = 1 WHERE clip_id = 'c_demo'")
    assert retrieve_clips(conn, PILOT_PRODUCT, "demo_action")[0]["clip_id"] == "c_demo_b"


# ---------------------------------------------------------------- 5. clip chờ duyệt


@pytest.mark.parametrize("status", ["review", "usable"])
def test_APPR_01_review_clip_requires_human_approval(status: str, fake_cfg: dict[str, Any], tmp_path: Path) -> None:
    conn = seed_t9(tmp_path)
    insert_run(conn, "V_PRIOR", created_at="2026-12-10 10:00:00", label="DANG", approved_by="dung")
    conn.execute("UPDATE clips SET review_status = ?", (status,))
    conn.commit()
    gw, _ = install_fakes(fake_cfg, conn, l8=[GOOD_L8])
    res, _ = run_make(conn, gw, tmp_path)
    needs = status == "review"
    assert res.status == "DANG" and res.approval_required is needs
    assert any("chờ duyệt" in w for w in res.warnings) is needs
    assert ("clip_review" in stored_review_reasons(conn, "V_T9_MK")) is needs
    assert ready_for_queue(conn, "V_T9_MK", t4="thuong", team_cfg=team_cfg(0)) is not needs
    approve_run(conn, "V_T9_MK", "dung", team_cfg())
    assert ready_for_queue(conn, "V_T9_MK", t4="thuong", team_cfg=team_cfg(0)) is True


# ---------------------------------------------------------------- 6. font bắt buộc khi chạy thật (D-042)


def test_font_problem_names_the_missing_file(tmp_path: Path) -> None:
    cfg = {"fonts": {"dir": str(tmp_path), "default_font_file": "X.ttf"}}
    assert "X.ttf" in (font_problem(cfg) or "")
    (tmp_path / "X.ttf").write_bytes(b"font")
    assert font_problem(cfg) is None


def test_live_run_stops_without_the_subtitle_font(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Đã có giọng và khóa (giả) mà thiếu font: `render --live` và `make --live` dừng trước khi gọi TTS."""
    persona = {"voice_id": "giong-gia"}
    monkeypatch.setattr("src.models.secrets.get_api_key", lambda _name: "khoa-gia")
    for module in (cli, make_cli):
        monkeypatch.setattr(module, "font_problem", lambda _cfg: "thiếu font phụ đề X.ttf")
    monkeypatch.setattr(cli, "load_persona", lambda: persona)
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps({"slots": []}), encoding="utf-8")
    args = argparse.Namespace(
        production_cmd="render", plan_file=str(plan), db=str(tmp_path / "x.db"), out_root=str(tmp_path), live=True,
        allow_trial=False, include_review=False,
    )  # fmt: skip
    assert cli.run(args) == 2
    assert "X.ttf" in capsys.readouterr().out
    assert make_cli._tts(args, tmp_path, persona) is None
    assert "X.ttf" in capsys.readouterr().out


# ---------------------------------------------------------------- 7. cách đọc


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("chống nước IPX5", "chống nước i pê ích năm"),
        ("cổng USB3", "cổng u ét bê ba"),
        ("tai nghe Pro3", "tai nghe pro ba"),
        ("giá 1.709.000đ", "giá một triệu bảy trăm linh chín nghìn đồng"),
        ("giá 99.000 ₫", "giá chín mươi chín nghìn đồng"),
        ("chỉ 99k", "chỉ chín mươi chín nghìn"),
        ("từ 10-20 giờ", "từ mười đến hai mươi giờ"),
        ("sạc 5W - 10W", "sạc năm oát đến mười oát"),
        ("chống ồn 52dB", "chống ồn năm mươi hai đề xi ben"),
        ("dùng 24/7", "dùng hai mươi bốn trên bảy"),
        ("pin 2.500,5 mAh", "pin hai nghìn năm trăm phẩy năm mi li am pe giờ"),
        ("lạnh -5°C", "lạnh âm năm độ xê"),
        ("có 1 đôi", "có một đôi"),
    ],
)
def test_AUDIO_01_reads_product_specs(text: str, expected: str) -> None:
    assert normalize_text(text).lower() == expected


# ---------------------------------------------------------------- tô màu phụ đề


@pytest.mark.parametrize(
    ("highlight", "inside"),
    [("k52", "K52"), ("K52 làm mát nhanh", r"K52 làm\Nmát nhanh")],
    ids=["khac_hoa_thuong", "qua_dong"],
)
def test_ass_highlight_survives_case_and_line_wrap(highlight: str, inside: str) -> None:
    style = default_style()
    cue = {"start": 0.0, "end": 1.0, "text": "Sò lạnh K52 làm mát nhanh cho máy", "highlight": highlight}
    assert "{\\c" + style["highlight_colour"] + "}" + inside + "{\\r}" in build_ass([cue], style)
