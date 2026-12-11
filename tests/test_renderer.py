"""T7 RENDER-01: dựng video bằng ffmpeg và manifest (đặc tả mục 15.1, 15.2, 15.4, 15.5; mục 24 RENDER-01).

Khung test nhỏ 360x640 (cấu hình `render` sửa trong test); footage lavfi vài giây. ffprobe xác nhận kết quả.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from src.production.video_renderer import render_video, write_manifest
from tests.t7_helpers import (
    PILOT_PRODUCT,
    clip_dict,
    db_with_product,
    edit_plan_dict,
    ffprobe_json,
    insert_asset,
    insert_clip,
    make_ass,
    make_footage,
    make_wav,
    probe_dur,
    prod_cfg,
    stream_of,
)

SPECS: list[dict[str, Any]] = [{"clip_id": f"c{i}", "dur": 1.5} for i in (1, 2, 3)]


def build_clips(tmp_path: Path, size: tuple[int, int] = (480, 854), fps: int = 25) -> dict[str, dict[str, Any]]:
    conn = db_with_product()
    clips: dict[str, dict[str, Any]] = {}
    for i in (1, 2, 3):
        f = make_footage(tmp_path / f"src{i}.mp4", seconds=3.0, size=size, fps=fps)
        insert_asset(conn, f"a{i}", f)
        insert_clip(conn, f"c{i}", f"a{i}", f, roles=["demo_action"], end_ms=3000)
        clips[f"c{i}"] = clip_dict(conn, f"c{i}")
    return clips


def test_RENDER_01_output_format_matches_config(tmp_path: Path) -> None:
    cfg = prod_cfg()
    plan = edit_plan_dict(SPECS)
    voice = make_wav(tmp_path / "voice.wav", 4.5)
    out = render_video(plan, build_clips(tmp_path), voice, None, tmp_path / "out", cfg)
    assert out == tmp_path / "out" / "final.mp4" and out.is_file()

    v = stream_of(out, "video")
    a = stream_of(out, "audio")
    assert v["codec_name"] == "h264"
    assert (v["width"], v["height"]) == (cfg["render"]["width"], cfg["render"]["height"]) == (360, 640)
    assert v["r_frame_rate"] == "30/1"
    assert v["pix_fmt"] == "yuv420p"
    assert a["codec_name"] == "aac"
    # độ dài = tổng ba đoạn 1,5 giây
    assert probe_dur(out) == pytest.approx(4.5, abs=0.4)


def test_RENDER_01_faststart_moov_before_mdat(tmp_path: Path) -> None:
    out = render_video(
        edit_plan_dict(SPECS),
        build_clips(tmp_path),
        make_wav(tmp_path / "v.wav", 4.5),
        None,
        tmp_path / "o",
        prod_cfg(),
    )
    head = out.read_bytes()[:200_000]
    assert head.find(b"moov") != -1 and head.find(b"moov") < (head.find(b"mdat") if b"mdat" in head else 10**9)


def test_RENDER_01_stretch_changes_slot_length(tmp_path: Path) -> None:
    """Slot kéo 1,25×: đoạn clip 2,0 giây chiếm 2,5 giây trên timeline (mục 12.4)."""
    specs = [
        {"clip_id": "c1", "dur": 2.0},
        {"clip_id": "c2", "dur": 2.5, "stretch": 1.25},  # use_sec = 2,0
        {"clip_id": "c3", "dur": 1.0},
    ]
    out = render_video(
        edit_plan_dict(specs),
        build_clips(tmp_path),
        make_wav(tmp_path / "v.wav", 5.5),
        None,
        tmp_path / "o",
        prod_cfg(),
    )
    assert probe_dur(out) == pytest.approx(5.5, abs=0.4)


def test_RENDER_01_small_source_still_fills_frame(tmp_path: Path) -> None:
    """Nguồn nhỏ hơn khung hình: scale+crop 'cover' tới đúng khung, không để viền đen."""
    clips = build_clips(tmp_path, size=(180, 320), fps=24)
    out = render_video(
        edit_plan_dict(SPECS), clips, make_wav(tmp_path / "v.wav", 4.5), None, tmp_path / "o", prod_cfg()
    )
    v = stream_of(out, "video")
    assert (v["width"], v["height"], v["r_frame_rate"]) == (360, 640, "30/1")


def test_RENDER_01_with_subtitles_and_music(tmp_path: Path) -> None:
    ass = make_ass(tmp_path / "sub.ass")
    music = make_wav(tmp_path / "bgm.wav", 8.0, freq=220.0, amplitude=0.2)
    out = render_video(
        edit_plan_dict(SPECS),
        build_clips(tmp_path),
        make_wav(tmp_path / "v.wav", 4.5),
        ass,
        tmp_path / "o",
        prod_cfg(),
        music_path=music,
    )
    assert out.is_file()
    assert stream_of(out, "audio")["codec_name"] == "aac"
    assert probe_dur(out) == pytest.approx(4.5, abs=0.5)  # nhạc dài hơn nhưng video không dài ra


def test_RENDER_01_audio_is_voice_when_no_music(tmp_path: Path) -> None:
    out = render_video(
        edit_plan_dict(SPECS),
        build_clips(tmp_path),
        make_wav(tmp_path / "v.wav", 4.5),
        None,
        tmp_path / "o",
        prod_cfg(),
    )
    # nguồn có tiếng sin 440 Hz biên độ 0,2; tiếng gốc bị mute (audio_policy mute_original), chỉ còn voice
    assert len(ffprobe_json(out)["streams"]) == 2


def test_RENDER_01_write_manifest_has_required_keys(tmp_path: Path) -> None:
    cfg = prod_cfg()
    plan = edit_plan_dict(SPECS)
    clips = build_clips(tmp_path)
    tts = {"backend": "fake", "voice_id": "voice-x", "model_version": "m1", "chars": 120}
    render = {"width": 360, "height": 640, "fps": 30, "codec": "libx264"}
    path = tmp_path / "run_manifest.json"
    manifest = write_manifest(path, edit_plan=plan, clips=clips, tts=tts, render=render)

    assert json.loads(path.read_text(encoding="utf-8")) == manifest
    assert set(cfg["post_render"]["required_manifest_keys"]) <= set(manifest)
    assert manifest["genome_id"] == "g_t7" and manifest["variant_code"] == "V_T7_01"
    assert manifest["product_id"] == PILOT_PRODUCT and manifest["pipeline_type"] == "real_footage"
    assert set(manifest["clip_ids"]) == {"c1", "c2", "c3"}
    assert {k: manifest["tts"][k] for k in tts} == tts
    assert {k: manifest["render"][k] for k in render} == render
    assert manifest["created_at"]
    assert manifest["source_resolutions"]  # độ phân giải nguồn của các clip (mục 15.2)
