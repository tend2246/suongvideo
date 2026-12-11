"""T7 PIPE-A-01: Pipeline A "hình trước, thoại sau" (đặc tả mục 12.1–12.6, 15.5, 16.4; mục 24 PIPE-A-01).

- fit_clip theo mục 12.4 (ngưỡng 0,85 và 1,15 đọc từ cấu hình `fitting`).
- plan/finalize/run dùng DB :memory:, footage lavfi nhỏ, FakeTTSBackend, gateway `fake` (phản hồi S1 giả).
- Clip `reference_only` không bao giờ được chọn.
"""

from __future__ import annotations

import copy
import json
import sqlite3
from pathlib import Path
from typing import Any

import pytest

from src.adapters.tts_backend import FakeTTSBackend
from src.core.schemas import EditPlan
from src.production.audio_engine import SlotAudio, VoiceResult
from src.production.pipeline_a import (
    PlanError,
    finalize_slot_timing,
    fit_clip,
    plan_pipeline_a,
    run_pipeline_a,
    validate_slot_text,
)
from tests.t7_helpers import (
    NOW,
    ROLES_3,
    edit_plan_dict,
    insert_asset,
    insert_clip,
    make_footage,
    make_gateway,
    probe_dur,
    prod_cfg,
    seed_pipeline_db,
    small_style,
    stream_of,
    write_fake,
)

FIT = {"min_ratio": 0.85, "max_speed": 1.15}


# ---------------------------------------------------------------- fit_clip (mục 12.4)


def test_PIPE_A_01_fit_clip_cut_when_clip_long_enough() -> None:
    assert fit_clip(5.0, 4.0, FIT) == {"mode": "cut", "stretch": 1.0, "use_sec": 4.0}
    assert fit_clip(4.0, 4.0, FIT)["mode"] == "cut"  # L = D


def test_PIPE_A_01_fit_clip_stretch_within_speed() -> None:
    res = fit_clip(3.6, 4.0, FIT)  # L = 0,9D, D/L = 1,111 ≤ 1,15
    assert res["mode"] == "stretch"
    assert res["stretch"] == pytest.approx(4.0 / 3.6)
    assert res["use_sec"] == pytest.approx(3.6)


def test_PIPE_A_01_fit_clip_fallback_when_speed_too_high() -> None:
    # L = 3,45 ≥ 0,85D = 3,4 nhưng D/L = 1,159 > 1,15
    assert fit_clip(3.45, 4.0, FIT)["mode"] == "fallback"


def test_PIPE_A_01_fit_clip_fallback_below_min_ratio() -> None:
    assert fit_clip(3.3, 4.0, FIT)["mode"] == "fallback"  # L < 0,85D
    assert fit_clip(1.0, 4.0, {"min_ratio": 0.85, "max_speed": 10.0})["mode"] == "fallback"


def test_PIPE_A_01_fit_clip_boundary_085() -> None:
    cfg = {"min_ratio": 0.85, "max_speed": 1.2}
    # D = 20 → 0,85D = 17,0: đúng biên thì còn được kéo (D/L = 1,176 ≤ 1,2); dưới biên là fallback
    assert fit_clip(17.0, 20.0, cfg)["mode"] == "stretch"
    assert fit_clip(16.99, 20.0, cfg)["mode"] == "fallback"


def test_PIPE_A_01_fit_clip_boundary_115() -> None:
    assert fit_clip(17.4, 20.0, FIT)["mode"] == "stretch"  # 20/17,4 = 1,149
    assert fit_clip(17.3, 20.0, FIT)["mode"] == "fallback"  # 20/17,3 = 1,156


# ---------------------------------------------------------------- validate_slot_text


CLIP = {"clip_id": "c1", "duration_sec": 4.0, "role_tags": ["demo_action", "closeup_detail"]}
SLOT = {"slot_id": 2, "role": "demo_action", "voiceover_vi": "Pin dùng được cả ngày", "claim_refs": ["c_pin"]}


def claim(**over: Any) -> dict[str, Any]:
    base = {
        "claim_id": "c_pin",
        "claim_type": "thong_so",
        "claim_value": "5000mAh",
        "verification_status": "verified",
        "expires_at": None,
    }
    base.update(over)
    return base


def check(
    slot_over: dict[str, Any] | None = None, clip_over: dict[str, Any] | None = None, **claim_over: Any
) -> list[str]:
    slot = {**SLOT, **(slot_over or {})}
    clip = {**CLIP, **(clip_over or {})}
    claims = {"c_pin": claim(**claim_over)}
    return validate_slot_text(slot, clip, claims, prod_cfg(), now=NOW)


def test_PIPE_A_01_validate_ok() -> None:
    assert check() == []


def test_PIPE_A_01_validate_unknown_claim_ref() -> None:
    assert check({"claim_refs": ["c_khong_co"]})


@pytest.mark.parametrize("status", ["unverified", "pending", "disputed", "rejected"])
def test_PIPE_A_01_validate_claim_not_verified(status: str) -> None:
    assert check(verification_status=status)


def test_PIPE_A_01_validate_claim_expired() -> None:
    assert check(expires_at="2026-12-01T00:00:00+00:00")  # trước NOW 11/12/2026
    assert check(expires_at="2026-12-01 00:00:00")  # dạng SQLite không múi giờ
    assert check(expires_at="2027-12-01T00:00:00+00:00") == []
    assert check(expires_at=None) == []


@pytest.mark.parametrize("claim_type", ["thong_so", "cong_dung", "ket_qua"])
def test_PIPE_A_01_validate_claim_needs_visual_proof(claim_type: str) -> None:
    """Claim thông số/công dụng/kết quả cần clip có vai trò chứng minh (mục 16.4: lời thoại khớp visual)."""
    clip = {"role_tags": ["hook_visual"]}
    assert check({"role": "hook_visual"}, clip, claim_type=claim_type)
    assert check({"role": "demo_action"}, {"role_tags": ["demo_action"]}, claim_type=claim_type) == []


def test_PIPE_A_01_validate_other_claim_type_needs_no_proof() -> None:
    assert check({"role": "hook_visual"}, {"role_tags": ["hook_visual"]}, claim_type="khac_loai") == []


def test_PIPE_A_01_validate_digits_without_claim_refs() -> None:
    assert check({"voiceover_vi": "Pin 5000mAh dùng cả ngày", "claim_refs": []})
    assert check({"voiceover_vi": "Pin dùng cả ngày", "claim_refs": []}) == []


def test_PIPE_A_01_validate_role_not_in_clip_tags() -> None:
    assert check({"role": "cta_product"})


def test_PIPE_A_01_validate_syllable_budget() -> None:
    cfg = prod_cfg()
    cfg["speech"]["syllables_per_sec"] = {"min": 3.5, "max": 5.0}
    cfg["fitting"] = dict(FIT)
    clip = {**CLIP, "duration_sec": 2.0, "role_tags": ["hook_visual"]}
    slot = {"slot_id": 1, "role": "hook_visual", "claim_refs": []}
    # ngân sách: 2,0 giây × 1,15 × 5,0 âm tiết/giây = 11,5 âm tiết
    fits = {**slot, "voiceover_vi": " ".join(["từ"] * 11)}
    too_long = {**slot, "voiceover_vi": " ".join(["từ"] * 13)}
    assert validate_slot_text(fits, clip, {}, cfg, now=NOW) == []
    assert validate_slot_text(too_long, clip, {}, cfg, now=NOW)


# ---------------------------------------------------------------- plan_pipeline_a


def plan_kwargs(plan_input: dict[str, Any], **over: Any) -> dict[str, Any]:
    return {**copy.deepcopy(plan_input), "cfg": prod_cfg(), "now": NOW, **over}


@pytest.fixture
def seeded(tmp_path: Path) -> tuple[sqlite3.Connection, dict[str, Any]]:
    return seed_pipeline_db(tmp_path)


def test_PIPE_A_01_plan_success(seeded: tuple[sqlite3.Connection, dict[str, Any]]) -> None:
    conn, plan_input = seeded
    res = plan_pipeline_a(conn, **plan_kwargs(plan_input))
    plan = EditPlan.model_validate(res["edit_plan"])  # EditPlan hợp lệ (mục 19.4)
    assert plan.pipeline_type == "real_footage" and plan.genome_id == "g_t7_run"
    assert [s.role for s in plan.slots] == ROLES_3
    assert [s.clip_ids for s in plan.slots] == [["c_hook"], ["c_demo"], ["c_cta"]]  # clip tin cậy cao nhất
    assert plan.slots[1].claim_refs == ["c_pin"] and plan.slots[1].caption_highlight == "5000mAh"

    details = res["slot_details"]
    assert [d["slot_id"] for d in details] == [1, 2, 3]
    assert details[1]["clip_id"] == "c_demo"
    assert details[1]["fallback_clip_ids"] == ["c_demo_b"]  # clip khác cùng vai trò, qua kiểm
    assert details[0]["fallback_clip_ids"] == []
    for d in details:
        assert d["alignment_status"] is None  # chưa TTS, chưa alignment (mục 12.5)
        assert {"visual_action", "voiceover_vi", "claim_refs"} <= set(d)


def test_PIPE_A_01_plan_error_when_no_clip_for_role(seeded: tuple[sqlite3.Connection, dict[str, Any]]) -> None:
    conn, plan_input = seeded
    plan_input["slots"][0]["role"] = "unboxing"  # không có clip nào gắn vai trò này
    with pytest.raises(PlanError) as ei:
        plan_pipeline_a(conn, **plan_kwargs(plan_input))
    assert ei.value.problems and any("1" in p for p in ei.value.problems)  # nêu slot_id


def test_PIPE_A_01_plan_error_when_claim_unverified(seeded: tuple[sqlite3.Connection, dict[str, Any]]) -> None:
    conn, plan_input = seeded
    conn.execute("UPDATE product_claims SET verification_status = 'disputed'")
    conn.commit()
    with pytest.raises(PlanError) as ei:
        plan_pipeline_a(conn, **plan_kwargs(plan_input))
    assert any("2" in p for p in ei.value.problems)


def test_PIPE_A_01_plan_error_lists_every_failing_slot(seeded: tuple[sqlite3.Connection, dict[str, Any]]) -> None:
    conn, plan_input = seeded
    plan_input["slots"][0]["role"] = "unboxing"
    plan_input["slots"][2]["role"] = "transition"
    with pytest.raises(PlanError) as ei:
        plan_pipeline_a(conn, **plan_kwargs(plan_input))
    text = " ".join(ei.value.problems)
    assert "1" in text and "3" in text and len(ei.value.problems) >= 2


def test_PIPE_A_01_plan_review_clips_only_with_include_review(tmp_path: Path) -> None:
    conn, plan_input = seed_pipeline_db(tmp_path)
    conn.execute("UPDATE clips SET review_status = 'review' WHERE clip_id = 'c_hook'")
    conn.commit()
    with pytest.raises(PlanError):
        plan_pipeline_a(conn, **plan_kwargs(plan_input))
    res = plan_pipeline_a(conn, **plan_kwargs(plan_input, include_review=True))
    assert res["slot_details"][0]["clip_id"] == "c_hook"


def test_PIPE_A_01_plan_never_picks_reference_only_clip(tmp_path: Path) -> None:
    """REF-04 áp vào Pipeline A: clip từ asset reference_only không được chọn, kể cả làm dự phòng."""
    conn, plan_input = seed_pipeline_db(tmp_path)
    f = make_footage(tmp_path / "footage" / "ref.mp4")
    insert_asset(conn, "a_ref", f, rights="reference_only")
    insert_clip(conn, "c_ref", "a_ref", f, roles=["demo_action", "hook_visual"], confidence=0.999)
    res = plan_pipeline_a(conn, **plan_kwargs(plan_input))
    chosen = [d["clip_id"] for d in res["slot_details"]]
    fallbacks = [c for d in res["slot_details"] for c in d["fallback_clip_ids"]]
    assert "c_ref" not in chosen and "c_ref" not in fallbacks
    assert "c_ref" not in json.dumps(res["edit_plan"])


def test_PIPE_A_01_plan_error_when_only_reference_only_clip(tmp_path: Path) -> None:
    conn, plan_input = seed_pipeline_db(tmp_path)
    conn.execute("UPDATE media_assets SET rights_status = 'reference_only' WHERE asset_id = 'a_cta'")
    conn.commit()
    with pytest.raises(PlanError) as ei:
        plan_pipeline_a(conn, **plan_kwargs(plan_input))
    assert any("3" in p for p in ei.value.problems)


# ---------------------------------------------------------------- finalize_slot_timing


def make_voice(durations: dict[int, float]) -> VoiceResult:
    slots = [
        SlotAudio(
            slot_id=sid,
            text=f"lời {sid}",
            spoken_text=f"lời {sid}",
            path=Path(f"slot_{sid}.wav"),
            duration_sec=d,
            syllables=2,
        )
        for sid, d in durations.items()
    ]
    offsets, t = {}, 0.0
    for s in slots:
        offsets[s.slot_id] = t
        t += s.duration_sec + 0.15
    return VoiceResult(
        slots=slots, master_path=Path("voice_master.wav"), total_duration_sec=t, offsets=offsets, chars=10
    )


def clip_row(clip_id: str, length: float) -> dict[str, Any]:
    return {
        "clip_id": clip_id,
        "file_path": f"{clip_id}.mp4",
        "start_ms": 0,
        "end_ms": int(length * 1000),
        "duration_sec": length,
        "role_tags": ["hook_visual"],
    }


def unfinished_plan(fallbacks: list[str] | None = None) -> dict[str, Any]:
    specs = [
        {"clip_id": "p1", "fallbacks": fallbacks or []},
        {"clip_id": "p2"},
        {"clip_id": "p3"},
    ]
    plan = edit_plan_dict(specs, finalized=False)
    return {"edit_plan": {k: v for k, v in plan.items() if k != "slot_details"}, "slot_details": plan["slot_details"]}


def test_PIPE_A_01_finalize_cut_stretch_and_durations() -> None:
    plan = unfinished_plan()
    voice = make_voice({1: 3.0, 2: 3.0, 3: 2.0})
    clips = {"p1": clip_row("p1", 4.0), "p2": clip_row("p2", 2.8), "p3": clip_row("p3", 2.0)}
    out = finalize_slot_timing(plan, voice, clips, prod_cfg())
    d1, d2, d3 = out["slot_details"]
    assert d1["audio_duration_sec"] == pytest.approx(3.0)
    assert d1["fit"]["mode"] == "cut" and d1["clip_end_sec"] - d1["clip_start_sec"] == pytest.approx(3.0)
    # L = 2,8, D = 3,0 → kéo 3,0/2,8 = 1,071 ≤ 1,15
    assert d2["fit"]["mode"] == "stretch" and d2["fit"]["stretch"] == pytest.approx(3.0 / 2.8)
    assert d2["clip_end_sec"] - d2["clip_start_sec"] == pytest.approx(2.8)
    assert d3["fit"]["mode"] == "cut" and d3["clip_end_sec"] - d3["clip_start_sec"] == pytest.approx(2.0)
    assert d1["clip_start_sec"] >= 0.0


def test_PIPE_A_01_finalize_switches_to_fallback_clip() -> None:
    plan = unfinished_plan(fallbacks=["p1_short", "p1_good"])
    voice = make_voice({1: 3.0, 2: 3.0, 3: 2.0})
    clips = {
        "p1": clip_row("p1", 1.5),  # quá ngắn: fallback
        "p1_short": clip_row("p1_short", 2.0),  # vẫn quá ngắn
        "p1_good": clip_row("p1_good", 4.0),
        "p2": clip_row("p2", 4.0),
        "p3": clip_row("p3", 4.0),
    }
    out = finalize_slot_timing(plan, voice, clips, prod_cfg())
    d1 = out["slot_details"][0]
    assert d1["clip_id"] == "p1_good" and d1["fit"]["mode"] == "cut"
    assert (
        "p1_good" in out["edit_plan"]["slots"][0]["clip_ids"]
    )  # edit plan khớp slot_details để rights guard kiểm đúng clip
    assert "p1" not in out["edit_plan"]["slots"][0]["clip_ids"]


def test_PIPE_A_01_finalize_plan_error_when_no_clip_fits() -> None:
    plan = unfinished_plan(fallbacks=["p1_short"])
    voice = make_voice({1: 3.0, 2: 3.0, 3: 2.0})
    clips = {
        "p1": clip_row("p1", 1.5),
        "p1_short": clip_row("p1_short", 2.0),
        "p2": clip_row("p2", 4.0),
        "p3": clip_row("p3", 4.0),
    }
    with pytest.raises(PlanError) as ei:
        finalize_slot_timing(plan, voice, clips, prod_cfg())
    assert any("1" in p for p in ei.value.problems)


# ---------------------------------------------------------------- run_pipeline_a end-to-end


def run_e2e(
    tmp_path: Path, conn: sqlite3.Connection, plan_input: dict[str, Any], gateway: Any, **over: Any
) -> dict[str, Any]:
    kwargs: dict[str, Any] = {
        "plan_input": plan_input,
        "out_root": tmp_path / "runs",
        "tts": FakeTTSBackend(tmp_path / "tts"),
        "voice_id": "voice-test",
        "gateway": gateway,
        "cfg": prod_cfg(),
        "styles": small_style(),
        "now": NOW,
    }
    kwargs.update(over)
    return run_pipeline_a(conn, **kwargs)


def test_PIPE_A_01_run_end_to_end_complete(tmp_path: Path, fake_cfg: dict[str, Any]) -> None:
    conn, plan_input = seed_pipeline_db(tmp_path)
    write_fake(fake_cfg, "S1", "default", [{"segments": [{"start": 0.0, "end": 2.0, "text": "gắn sò lạnh"}]}])
    gw, _ = make_gateway(fake_cfg, conn)
    res = run_e2e(tmp_path, conn, plan_input, gw)

    assert res["status"] == "complete", res
    run_dir = Path(res["run_dir"])
    assert run_dir == tmp_path / "runs" / "g_t7_run"
    # gói đầu ra mục 15.5; render_intermediate.mp4 đã xóa khi QA đạt
    for name in ["edit_plan.json", "voice_master.wav", "word_timestamps.json", "subtitles.ass", "final.mp4"]:
        assert (run_dir / name).is_file(), name
    assert (run_dir / "run_manifest.json").is_file() and (run_dir / "qa_report.json").is_file()
    assert (run_dir / "logs").is_dir()
    assert not (run_dir / "render_intermediate.mp4").exists()

    assert res["preflight"]["status"] == "pass" and res["qa"]["status"] == "pass"
    qa = json.loads((run_dir / "qa_report.json").read_text(encoding="utf-8"))
    assert qa["status"] == "pass"

    v = stream_of(run_dir / "final.mp4", "video")
    assert (v["codec_name"], v["width"], v["height"], v["pix_fmt"]) == ("h264", 360, 640, "yuv420p")
    assert stream_of(run_dir / "final.mp4", "audio")["codec_name"] == "aac"
    assert probe_dur(run_dir / "final.mp4") == pytest.approx(probe_dur(run_dir / "voice_master.wav"), abs=0.6)

    plan = json.loads((run_dir / "edit_plan.json").read_text(encoding="utf-8"))
    EditPlan.model_validate({k: v for k, v in plan.items() if k != "slot_details"})
    for d in plan["slot_details"]:
        assert d["alignment_status"] in {"ok", "fallback"}
        assert d["audio_duration_sec"] > 0 and d["fit"]["mode"] in {"cut", "stretch"}
    words = json.loads((run_dir / "word_timestamps.json").read_text(encoding="utf-8"))
    assert words  # có mốc từ (ok hoặc fallback)
    manifest = json.loads((run_dir / "run_manifest.json").read_text(encoding="utf-8"))
    assert manifest["genome_id"] == "g_t7_run" and manifest["pipeline_type"] == "real_footage"
    assert set(manifest["clip_ids"]) == {"c_hook", "c_demo", "c_cta"}


def test_PIPE_A_01_run_without_asr_uses_fallback_alignment(tmp_path: Path) -> None:
    """AUDIO-02: không có gateway thì mọi slot dùng alignment dự phòng nhưng video vẫn render."""
    conn, plan_input = seed_pipeline_db(tmp_path)
    res = run_e2e(tmp_path, conn, plan_input, None)
    assert res["status"] == "complete", res
    plan = json.loads((Path(res["run_dir"]) / "edit_plan.json").read_text(encoding="utf-8"))
    assert {d["alignment_status"] for d in plan["slot_details"]} == {"fallback"}


@pytest.mark.parametrize(
    "override", [{"label": "HUY"}, {"est_cost_vnd": 6000.0, "cost_cap_vnd": 5000.0}], ids=["huy", "cost"]
)
def test_PIPE_A_01_preflight_block_means_no_final_video(tmp_path: Path, override: dict[str, Any]) -> None:
    conn, plan_input = seed_pipeline_db(tmp_path)
    res = run_e2e(tmp_path, conn, plan_input, None, **override)
    assert res["status"] == "blocked"
    assert res["preflight"]["status"] == "block" and res["preflight"]["violations"]
    run_dir = Path(res["run_dir"])
    assert not (run_dir / "final.mp4").exists()
    assert not (run_dir / "render_intermediate.mp4").exists()


def test_PIPE_A_01_run_blocks_when_clip_file_missing(tmp_path: Path) -> None:
    conn, plan_input = seed_pipeline_db(tmp_path)
    (tmp_path / "footage" / "hook.mp4").unlink()
    res = run_e2e(tmp_path, conn, plan_input, None)
    assert res["status"] == "blocked"
    assert not (Path(res["run_dir"]) / "final.mp4").exists()
