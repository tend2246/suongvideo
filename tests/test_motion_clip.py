"""T8: clip chuyển động từ ảnh tĩnh bằng ffmpeg zoompan (đặc tả mục 13.6: pan/zoom trong FFmpeg) và đăng ký vào `clips`.

Ảnh và clip sinh trong tmp_path; khung nhỏ 360x640, 25 fps.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.production.motion_clip import register_motion_clip, render_motion_clip
from tests.t7_helpers import PILOT_PRODUCT, db_with_product, insert_asset, probe_dur, stream_of
from tests.t8_helpers import make_png, motion_cfg


@pytest.mark.parametrize("motion_id", ["zoom_in", "pan_left"])
def test_MOTION_01_renders_h264_with_exact_profile(tmp_path: Path, motion_id: str) -> None:
    img = make_png(tmp_path / "in.png", size=(720, 1280))
    out = render_motion_clip(
        img, tmp_path / f"{motion_id}.mp4", motion_id=motion_id, duration_sec=2.0, cfg=motion_cfg()
    )
    assert out.is_file() and out.suffix == ".mp4"
    v = stream_of(out, "video")
    assert v["codec_name"] == "h264"
    assert (v["width"], v["height"]) == (360, 640)
    num, den = v["r_frame_rate"].split("/")
    assert int(num) / int(den) == pytest.approx(25.0)
    assert probe_dur(out) == pytest.approx(2.0, abs=0.1)


def test_MOTION_01_duration_follows_argument(tmp_path: Path) -> None:
    img = make_png(tmp_path / "in.png", size=(720, 1280))
    out = render_motion_clip(img, tmp_path / "long.mp4", motion_id="zoom_in", duration_sec=3.5, cfg=motion_cfg())
    assert probe_dur(out) == pytest.approx(3.5, abs=0.1)


def test_MOTION_01_small_image_is_scaled_to_profile(tmp_path: Path) -> None:
    img = make_png(tmp_path / "tiny.png", size=(64, 96))
    out = render_motion_clip(img, tmp_path / "t.mp4", motion_id="pan_left", duration_sec=1.0, cfg=motion_cfg())
    v = stream_of(out, "video")
    assert (v["width"], v["height"]) == (360, 640)


def test_MOTION_01_unknown_motion_raises_key_error(tmp_path: Path) -> None:
    img = make_png(tmp_path / "in.png")
    with pytest.raises(KeyError):
        render_motion_clip(img, tmp_path / "x.mp4", motion_id="spin_360", duration_sec=1.0, cfg=motion_cfg())
    assert not (tmp_path / "x.mp4").exists()


def test_MOTION_02_register_writes_clips_row(tmp_path: Path) -> None:
    conn = db_with_product()
    img = make_png(tmp_path / "ai.png")
    insert_asset(conn, "a_img", img, rights="owned")
    clip = tmp_path / "m.mp4"
    clip.write_bytes(b"x")  # chỉ cần đường dẫn; hàm đăng ký không dựng lại video
    clip_id = register_motion_clip(
        conn,
        asset_id="a_img",
        product_id=PILOT_PRODUCT,
        clip_path=clip,
        role_tags=["hook_visual"],
        duration_sec=6.0,
        action_vi="Nhân vật cầm sò lạnh",
        review_status="review",
    )
    row = conn.execute("SELECT * FROM clips WHERE clip_id = ?", (clip_id,)).fetchone()
    assert row["asset_id"] == "a_img" and row["product_id"] == PILOT_PRODUCT
    assert row["file_path"] == str(clip)
    assert row["duration_sec"] == pytest.approx(6.0)
    assert json.loads(row["role_tags_json"]) == ["hook_visual"]
    assert row["action_vi"] == "Nhân vật cầm sò lạnh"
    assert row["review_status"] == "review"


def test_MOTION_02_register_approved_status_and_unique_ids(tmp_path: Path) -> None:
    conn = db_with_product()
    insert_asset(conn, "a_img", make_png(tmp_path / "ai.png"), rights="owned")
    clip = tmp_path / "m.mp4"
    clip.write_bytes(b"x")
    ids = {
        register_motion_clip(
            conn,
            asset_id="a_img",
            product_id=PILOT_PRODUCT,
            clip_path=clip,
            role_tags=["demo_action"],
            duration_sec=4.0,
            action_vi="Hành động",
            review_status="approved",
        )
        for _ in range(2)
    }
    assert len(ids) == 2
    rows = conn.execute("SELECT review_status FROM clips").fetchall()
    assert {r["review_status"] for r in rows} == {"approved"}
