"""Công cụ media cho Pass 2–3 trên file video tham khảo (mục 8.1, 11.9).

- Audio: ffmpeg → wav mono cho S1.
- Cảnh: bộ lọc scene của ffmpeg (thuật toán shot boundary tương đương PySceneDetect, mục 8.1 Pass 3),
  lấy khung đầu mỗi cảnh, tối đa `max_frames`.
- Contact sheet: ≤ `contact_sheet_max_images` ảnh/lệnh, cạnh dài ≤ `contact_sheet_max_side` px, có đánh số.
- pHash: DCT 32×32 trên ảnh xám, lấy 8×8 tần số thấp → 64 bit (16 ký tự hex).

Chỉ đọc file trong data/reference_cache/; không ghi ra thư mục asset nào.
"""

from __future__ import annotations

import io
import math
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Protocol

from PIL import Image, ImageDraw


class MediaToolError(RuntimeError):
    """ffmpeg/ffprobe lỗi hoặc không có trên máy."""


class MediaTools(Protocol):
    def duration(self, video: Path) -> float | None: ...

    def extract_audio(self, video: Path, out_wav: Path) -> Path: ...

    def extract_frames(self, video: Path, out_dir: Path, max_frames: int) -> list[dict[str, Any]]: ...

    def contact_sheets(self, frames: list[Path], max_images: int, max_side: int) -> list[bytes]: ...

    def phash(self, image: Path) -> str: ...


def max_frames_for(duration: float | None, cfg_analysis: dict[str, Any]) -> int:
    """Mục 8.1 Pass 3: tối đa 12–20 frame theo duration."""
    lo, hi = int(cfg_analysis["frames_min_cap"]), int(cfg_analysis["frames_max_cap"])
    if duration is None or duration <= 0:
        return lo
    return max(lo, min(hi, math.ceil(duration / float(cfg_analysis["sec_per_frame_cap"]))))


def hamming(a: str, b: str) -> int:
    return bin(int(a, 16) ^ int(b, 16)).count("1")


# ---------------------------------------------------------------- pHash


def _dct_1d(v: list[float]) -> list[float]:
    n = len(v)
    return [sum(v[i] * math.cos(math.pi * (i + 0.5) * k / n) for i in range(n)) for k in range(n)]


def phash_image(img: Image.Image) -> str:
    gray = img.convert("L").resize((32, 32), Image.Resampling.LANCZOS)
    px = list(gray.tobytes())  # ảnh L: 1 byte/điểm ảnh
    rows = [_dct_1d([float(p) for p in px[r * 32 : (r + 1) * 32]]) for r in range(32)]
    cols = [_dct_1d([rows[r][c] for r in range(32)]) for c in range(8)]  # chỉ cần 8 cột tần số thấp
    low = [cols[c][r] for r in range(8) for c in range(8)]
    median = sorted(low[1:])[len(low[1:]) // 2]  # bỏ thành phần DC khi lấy trung vị
    bits = 0
    for value in low:
        bits = (bits << 1) | (1 if value > median else 0)
    return f"{bits:016x}"


# ---------------------------------------------------------------- ffmpeg


def _exe(name: str) -> str:
    path = shutil.which(name)
    if not path:
        raise MediaToolError(f"không thấy {name}; cài ffmpeg")
    return path


def _run(cmd: list[str], timeout: int = 600) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=timeout, check=False)
    if proc.returncode != 0:
        raise MediaToolError(f"{Path(cmd[0]).name} mã {proc.returncode}: {proc.stderr[-500:]}")
    return proc


class FfmpegMediaTools:
    def __init__(self, cfg_analysis: dict[str, Any]) -> None:
        self.cfg = cfg_analysis

    def duration(self, video: Path) -> float | None:
        proc = _run(
            [_exe("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
            timeout=60,
        )
        try:
            return float(proc.stdout.strip())
        except ValueError:
            return None

    def extract_audio(self, video: Path, out_wav: Path) -> Path:
        out_wav.parent.mkdir(parents=True, exist_ok=True)
        rate = str(int(self.cfg["audio_sample_rate"]))
        _run([_exe("ffmpeg"), "-y", "-v", "error", "-i", str(video), "-vn", "-ac", "1", "-ar", rate, str(out_wav)])
        return out_wav

    def _scene_times(self, video: Path) -> list[float]:
        thr = float(self.cfg["scene_threshold"])
        proc = subprocess.run(
            [
                _exe("ffmpeg"),
                "-v",
                "info",
                "-i",
                str(video),
                "-vf",
                f"select='gt(scene,{thr})',showinfo",
                "-an",
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=600,
            check=False,
        )
        if proc.returncode != 0:
            raise MediaToolError(f"ffmpeg scene mã {proc.returncode}: {proc.stderr[-500:]}")
        return [float(m) for m in re.findall(r"pts_time:([0-9.]+)", proc.stderr)]

    def scene_times(self, video: Path) -> list[float]:
        """Mốc đổi cảnh (giây) theo bộ lọc scene của ffmpeg; Pipeline A dùng lại cho footage có quyền (D-041)."""
        return self._scene_times(video)

    def extract_frames(self, video: Path, out_dir: Path, max_frames: int) -> list[dict[str, Any]]:
        """Khung đầu mỗi cảnh (cảnh 0 bắt đầu ở 0 s); nhiều cảnh hơn `max_frames` thì lấy đều."""
        out_dir.mkdir(parents=True, exist_ok=True)
        starts = [0.0] + [t for t in self._scene_times(video) if t > 0.05]
        picks = list(enumerate(starts))  # (chỉ số cảnh thật, giây bắt đầu)
        dur = self.duration(video)
        if len(starts) < 2 and dur and dur > 0:
            # không phát hiện đổi cảnh: một cảnh; lấy đều khung trong cảnh đó để vẫn có khung hình đại diện
            n = min(max_frames, max(1, math.ceil(dur / float(self.cfg["sec_per_frame_cap"]))))
            picks = [(0, dur * i / n) for i in range(n)]
        if len(picks) > max_frames:
            step = len(picks) / max_frames
            picks = [picks[int(i * step)] for i in range(max_frames)]
        frames: list[dict[str, Any]] = []
        for idx, (scene_index, t) in enumerate(picks):
            path = out_dir / f"frame_{idx:03d}.jpg"
            _run(
                [
                    _exe("ffmpeg"),
                    "-y",
                    "-v",
                    "error",
                    "-ss",
                    f"{t:.3f}",
                    "-i",
                    str(video),
                    "-frames:v",
                    "1",
                    "-q:v",
                    "3",
                    str(path),
                ],
                timeout=120,
            )
            if path.is_file():
                frames.append({"path": path, "t": round(t, 3), "scene_index": scene_index, "n_scenes": len(starts)})
        return frames

    def contact_sheets(self, frames: list[Path], max_images: int, max_side: int) -> list[bytes]:
        sheets: list[bytes] = []
        for start in range(0, len(frames), max_images):
            group = frames[start : start + max_images]
            images = [Image.open(p).convert("RGB") for p in group]
            cols = min(3, len(images))
            rows = math.ceil(len(images) / cols)
            cell_w = max_side // cols
            cell_h = max_side // max(rows, 1)
            sheet = Image.new("RGB", (cell_w * cols, cell_h * rows), "black")
            draw = ImageDraw.Draw(sheet)
            for i, im in enumerate(images):
                im.thumbnail((cell_w, cell_h))
                x, y = (i % cols) * cell_w, (i // cols) * cell_h
                sheet.paste(im, (x, y))
                draw.rectangle([x, y, x + 28, y + 20], fill="black")
                draw.text((x + 4, y + 4), str(start + i + 1), fill="white")
            sheet.thumbnail((max_side, max_side))
            buf = io.BytesIO()
            sheet.save(buf, format="JPEG", quality=85)
            sheets.append(buf.getvalue())
        return sheets

    def phash(self, image: Path) -> str:
        with Image.open(image) as im:
            return phash_image(im)
