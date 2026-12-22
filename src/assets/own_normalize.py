"""Đưa clip điện thoại về một định dạng chung: H.264, màu SDR bt709, tối đa 30 hình/giây, đúng chiều dọc, bỏ tiếng.

iPhone quay HDR (HLG/PQ, 10 bit); dựng thẳng thì màu bạc. File gốc không bị sửa. Tên file mới là mã theo nội dung, nên
đổi tên hay chép trùng file gốc không tạo cảnh mới (D-079).
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

VIDEO_EXT = {".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi"}
MAX_SHORT_SIDE = 1080
MAX_FPS = 30
TONEMAP = "zscale=t=linear:npl=203,format=gbrpf32le,zscale=p=bt709,tonemap=mobius:desat=0,zscale=t=bt709:m=bt709:r=tv,"


@dataclass(frozen=True)
class SourceClip:
    video_id: str
    rel: Path  # đường dẫn trong thư mục người dùng gửi
    path: Path  # bản đã đổi định dạng


def list_videos(source: Path) -> list[Path]:
    return sorted(p for p in source.rglob("*") if p.is_file() and p.suffix.lower() in VIDEO_EXT)


def content_id(path: Path) -> str:
    size = path.stat().st_size
    h = hashlib.sha256(str(size).encode())
    with path.open("rb") as f:
        h.update(f.read(1 << 20))
        f.seek(max(0, size - (1 << 20)))
        h.update(f.read())
    return h.hexdigest()[:12]


def _probe(path: Path) -> dict[str, Any]:
    fields = "stream=codec_name,pix_fmt,color_transfer,width,height,avg_frame_rate:stream_side_data=rotation"
    cmd = ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", fields, "-of", "json", str(path)]
    streams = json.loads(subprocess.run(cmd, capture_output=True, text=True, check=True).stdout).get("streams") or []
    if not streams:
        raise ValueError("file không có hình")
    info: dict[str, Any] = streams[0]
    return info


def is_ready(info: dict[str, Any]) -> bool:
    num, _, den = str(info.get("avg_frame_rate") or "0/1").partition("/")
    fps = float(num) / float(den or 1) if float(den or 1) else 0.0
    return (
        info.get("codec_name") == "h264"
        and info.get("pix_fmt") == "yuv420p"
        and min(info["width"], info["height"]) <= MAX_SHORT_SIDE
        and 0 < fps <= MAX_FPS + 0.1
        and not any(d.get("rotation") for d in info.get("side_data_list") or [])
    )


def normalize(src: Path, dst: Path) -> None:
    info = _probe(src)
    dst.parent.mkdir(parents=True, exist_ok=True)
    part = dst.with_suffix(".part.mp4")
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(src), "-map", "0:v:0"]
    if is_ready(info):
        cmd += ["-c", "copy"]
    else:
        hdr = info.get("color_transfer") in ("arib-std-b67", "smpte2084")
        short = MAX_SHORT_SIDE
        size = f"scale='if(gt(iw,ih),-2,2*trunc(min({short},iw)/2))':'if(gt(iw,ih),2*trunc(min({short},ih)/2),-2)'"
        vf = f"fps={MAX_FPS},{size},{TONEMAP if hdr else ''}format=yuv420p"
        cmd += ["-vf", vf, "-c:v", "libx264", "-crf", "18", "-preset", "veryfast"]
        cmd += ["-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709"]
    subprocess.run([*cmd, str(part)], check=True)
    part.replace(dst)


def prepare(source: Path, dest: Path) -> list[SourceClip]:
    """Mỗi video một bản đã đổi định dạng trong `dest`; bản đã có thì dùng lại, file hỏng thì báo và bỏ qua."""
    out: dict[str, SourceClip] = {}
    for src in list_videos(source):
        rel = src.relative_to(source)
        vid = content_id(src)
        if vid in out:
            print(f"  {rel}: trùng nội dung với {out[vid].rel}, bỏ qua")
            continue
        dst = dest / f"{vid}.mp4"
        if not dst.is_file():
            try:
                normalize(src, dst)
            except (subprocess.CalledProcessError, ValueError) as exc:
                print(f"  {rel}: không đọc được, bỏ qua ({exc})")
                continue
        out[vid] = SourceClip(vid, rel, dst)
    return list(out.values())


__all__ = ["VIDEO_EXT", "SourceClip", "content_id", "is_ready", "list_videos", "normalize", "prepare"]
