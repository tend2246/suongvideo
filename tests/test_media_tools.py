"""T2b: công cụ media cho Pass 2–3 trên file tham khảo (đặc tả mục 8.1 Pass 2, Pass 3; 11.9 ảnh ≤ 1024 px,
≤ 6 ảnh mỗi lệnh, contact sheet đánh số; G31 pHash cho mục 17.6).

Video dùng ở đây là video tổng hợp dựng bằng ffmpeg lavfi (testsrc + sine) trong tmp_path,
không phải video tham khảo. Ảnh dựng bằng Pillow.
"""

from __future__ import annotations

import io
import shutil
import subprocess
import wave
from itertools import pairwise
from pathlib import Path
from typing import Any

import pytest
from PIL import Image, ImageDraw

from src.analysis.media_tools import FfmpegMediaTools, hamming, max_frames_for
from src.discovery.reference_fetcher import fetcher_cfg

HEX = set("0123456789abcdef")

needs_ffmpeg = pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None, reason="cần ffmpeg/ffprobe hệ thống"
)


@pytest.fixture
def analysis_cfg() -> dict[str, Any]:
    """Khối reference_fetcher.analysis thật trong configs/discovery_sources.yaml."""
    cfg = dict(fetcher_cfg()["analysis"])
    return cfg


@pytest.fixture
def tools(analysis_cfg: dict[str, Any]) -> FfmpegMediaTools:
    return FfmpegMediaTools(analysis_cfg)


@pytest.fixture
def synth_video(tmp_path: Path) -> Path:
    """Video tổng hợp 4 giây, 320x240, 10 fps, kèm tiếng sine 440 Hz."""
    out = tmp_path / "synth" / "synth.mp4"
    out.parent.mkdir()
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "lavfi",
        "-i",
        "testsrc=duration=4:size=320x240:rate=10",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=440:duration=4",
        "-shortest",
        "-c:v",
        "mpeg4",
        "-c:a",
        "aac",
        str(out),
    ]
    subprocess.run(cmd, check=True, capture_output=True, timeout=60)
    return out


def _stripes(path: Path, *, vertical: bool, size: int = 256, band: int = 16) -> Path:
    img = Image.new("RGB", (size, size), "black")
    d = ImageDraw.Draw(img)
    for i in range(0, size, band * 2):
        box = (i, 0, i + band - 1, size) if vertical else (0, i, size, i + band - 1)
        d.rectangle(box, fill="white")
    img.save(path)
    return path


def _scene(path: Path, size: tuple[int, int] = (400, 400)) -> Path:
    """Ảnh có cấu trúc trơn (nền chia nửa + hình tròn) để kiểm pHash chịu được thu nhỏ."""
    w, h = size
    img = Image.new("RGB", size, (30, 30, 30))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, w // 2, h), fill=(220, 220, 220))
    d.ellipse((w // 4, h // 4, 3 * w // 4, 3 * h // 4), fill=(120, 20, 20))
    img.save(path)
    return path


# ---------------------------------------------------------------- tính số khung hình


@pytest.mark.parametrize(
    ("duration", "expected"),
    [
        # clamp(ceil(duration / 3), 12, 20) với sec_per_frame_cap = 3, frames_min_cap = 12, frames_max_cap = 20
        (6.0, 12),  # ceil(2) = 2 → nâng lên 12
        (36.0, 12),  # ceil(12) = 12
        (37.0, 13),  # ceil(12.33) = 13
        (45.0, 15),  # ceil(15) = 15
        (120.0, 20),  # ceil(40) = 40 → hạ xuống 20
        (None, 12),  # thiếu duration → frames_min_cap
    ],
)
def test_REF_03_media_max_frames_for(analysis_cfg: dict[str, Any], duration: float | None, expected: int) -> None:
    """Mục 8.1 Pass 3: trích tối đa 12–20 frame theo duration (cấu hình analysis)."""
    assert max_frames_for(duration, analysis_cfg) == expected


def test_REF_03_media_hamming() -> None:
    """G31 (mục 17.6): khoảng Hamming giữa hai pHash hex 64 bit."""
    assert hamming("0" * 16, "0" * 16) == 0
    assert hamming("0" * 16, "0" * 15 + "f") == 4  # f = 1111
    assert hamming("0" * 16, "f" * 16) == 64


# ---------------------------------------------------------------- ffmpeg thật


@needs_ffmpeg
def test_REF_03_media_duration(tools: FfmpegMediaTools, synth_video: Path) -> None:
    """Mục 8.1 Pass 3: đọc duration bằng ffprobe."""
    d = tools.duration(synth_video)
    assert d is not None
    assert d == pytest.approx(4.0, abs=0.3)


@needs_ffmpeg
def test_REF_03_media_extract_audio_wav_16k_mono(
    tools: FfmpegMediaTools, synth_video: Path, tmp_path: Path, analysis_cfg: dict[str, Any]
) -> None:
    """Mục 8.1 Pass 2: trích audio wav mono, tần số mẫu audio_sample_rate (16000) cho S1."""
    out = tmp_path / "work" / "synth.wav"
    out.parent.mkdir()
    got = tools.extract_audio(synth_video, out)
    assert Path(got).is_file()
    with wave.open(str(got), "rb") as w:
        assert w.getnchannels() == 1
        assert w.getframerate() == analysis_cfg["audio_sample_rate"]
        assert w.getnframes() > 0


@needs_ffmpeg
def test_REF_03_media_extract_frames(tools: FfmpegMediaTools, synth_video: Path, tmp_path: Path) -> None:
    """Mục 8.1 Pass 3: khung hình đại diện ≤ max_frames, có mốc giây tăng dần, file tồn tại."""
    out_dir = tmp_path / "frames"
    out_dir.mkdir()
    frames = tools.extract_frames(synth_video, out_dir, 12)
    assert 1 <= len(frames) <= 12
    ts = [f["t"] for f in frames]
    assert all(b > a for a, b in pairwise(ts))
    assert all(0.0 <= t <= 4.5 for t in ts)
    for f in frames:
        assert Path(f["path"]).is_file()
        assert isinstance(f["scene_index"], int)


def test_REF_03_media_contact_sheets_split_and_resize(tools: FfmpegMediaTools, tmp_path: Path) -> None:
    """Mục 11.9: ≤ 6 ảnh mỗi sheet → 8 khung thành 2 contact sheet; cạnh dài mỗi sheet ≤ 1024 px."""
    frames = []
    for i in range(8):
        p = tmp_path / f"f{i:02d}.png"
        Image.new("RGB", (720, 1280), (i * 30, 100, 200 - i * 20)).save(p)
        frames.append(p)
    sheets = tools.contact_sheets(frames, 6, 1024)
    assert len(sheets) == 2
    for data in sheets:
        assert isinstance(data, bytes)
        img = Image.open(io.BytesIO(data))
        assert img.format in ("PNG", "JPEG")
        assert max(img.size) <= 1024


def test_REF_03_media_phash_format_and_distance(tools: FfmpegMediaTools, tmp_path: Path) -> None:
    """Mục 8.1 Pass 3, G31: pHash 16 ký tự hex; cùng ảnh → Hamming 0; ảnh khác hẳn → Hamming > 4."""
    black = tmp_path / "black.png"
    Image.new("RGB", (256, 256), "black").save(black)
    black_copy = tmp_path / "black_copy.png"
    shutil.copy(black, black_copy)
    vert = _stripes(tmp_path / "vert.png", vertical=True)
    horiz = _stripes(tmp_path / "horiz.png", vertical=False)

    hashes = {p.name: tools.phash(p) for p in (black, black_copy, vert, horiz)}
    for h in hashes.values():
        assert len(h) == 16
        assert set(h.lower()) <= HEX
    assert hamming(hashes["black.png"], hashes["black_copy.png"]) == 0
    assert hamming(hashes["black.png"], hashes["vert.png"]) > 4
    assert hamming(hashes["vert.png"], hashes["horiz.png"]) > 4


def test_REF_03_media_phash_robust_to_resize(
    tools: FfmpegMediaTools, tmp_path: Path, analysis_cfg: dict[str, Any]
) -> None:
    """G31 (mục 17.6 dùng ở T10): cùng khung hình thu nhỏ vẫn trong ngưỡng phash_hamming_max (4)."""
    big = _scene(tmp_path / "big.png", (400, 400))
    small = tmp_path / "small.png"
    Image.open(big).resize((300, 300)).save(small)
    assert hamming(tools.phash(big), tools.phash(small)) <= analysis_cfg["phash_hamming_max"]
