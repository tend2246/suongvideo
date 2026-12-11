"""Clip chuyển động từ ảnh tĩnh bằng FFmpeg zoompan (đặc tả mục 13.6) và đăng ký vào bảng `clips`.

`motion_id` là gene `B_MOTION`; cấu hình các kiểu chuyển động ở configs/pipeline_b.yaml (khối `motion`).
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import subprocess
from pathlib import Path
from typing import Any


def _zoompan(kind: str, zoom_end: float, frames: int) -> str:
    n = max(frames, 1)
    center_x, center_y = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    if kind == "zoom_in":
        return f"z='1+({zoom_end}-1)*on/{n}':x='{center_x}':y='{center_y}'"
    if kind == "zoom_out":
        return f"z='{zoom_end}-({zoom_end}-1)*on/{n}':x='{center_x}':y='{center_y}'"
    if kind == "pan_left":
        return f"z='{zoom_end}':x='(iw-iw/zoom)*(1-on/{n})':y='{center_y}'"
    if kind == "pan_right":
        return f"z='{zoom_end}':x='(iw-iw/zoom)*on/{n}':y='{center_y}'"
    raise KeyError(f"kiểu chuyển động không hỗ trợ: {kind}")


def render_motion_clip(image: Path, out: Path, *, motion_id: str, duration_sec: float, cfg: dict[str, Any]) -> Path:
    motion = cfg["motions"][motion_id]  # KeyError nếu motion_id ngoài cấu hình
    kind = str(motion["kind"])
    zoom_end = float(motion.get("zoom_end", 1.1))
    width, height, fps = int(cfg["width"]), int(cfg["height"]), int(cfg["fps"])
    frames = max(1, round(duration_sec * fps))
    zp = _zoompan(kind, zoom_end, frames)
    vf = (
        f"scale={width * 2}:{height * 2}:force_original_aspect_ratio=increase,crop={width * 2}:{height * 2},"
        f"zoompan={zp}:d={frames}:s={width}x{height}:fps={fps},format=yuv420p"
    )
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-v", "error", "-i", str(image), "-vf", vf, "-frames:v", str(frames),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-an", str(out),
    ]  # fmt: skip
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        out.unlink(missing_ok=True)
        raise RuntimeError(f"ffmpeg zoompan lỗi: {proc.stderr.strip()[-300:]}")
    return out


def register_motion_clip(
    conn: sqlite3.Connection,
    *,
    asset_id: str,
    product_id: str,
    clip_path: Path,
    role_tags: list[str],
    duration_sec: float,
    action_vi: str,
    review_status: str,
    width: int | None = None,
    height: int | None = None,
    fps: float | None = None,
) -> str:
    n = conn.execute("SELECT COUNT(*) FROM clips WHERE asset_id = ?", (asset_id,)).fetchone()[0]
    seed = f"{asset_id}|{clip_path}|{n}|{action_vi}"
    clip_id = "C-" + hashlib.sha1(seed.encode("utf-8")).hexdigest()[:12]
    conn.execute(
        "INSERT INTO clips (clip_id, asset_id, product_id, file_path, start_ms, end_ms, duration_sec, width, height, "
        "fps, action_vi, shot_type, role_tags_json, objects_json, tag_confidence, review_status, is_active, "
        "audio_policy) VALUES (?, ?, ?, ?, 0, ?, ?, ?, ?, ?, ?, 'trung', ?, ?, 1.0, ?, 1, 'mute_original')",
        (
            clip_id,
            asset_id,
            product_id,
            str(clip_path),
            round(duration_sec * 1000),
            duration_sec,
            width,
            height,
            fps,
            action_vi,
            json.dumps(role_tags, ensure_ascii=False),
            json.dumps([], ensure_ascii=False),
            review_status,
        ),
    )
    conn.commit()
    return clip_id
