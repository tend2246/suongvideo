"""T7 AUDIO-01: dựng voice master – chuẩn hóa chữ, TTS, cắt lặng, ghép, loudnorm (mục 14.4; mục 24 AUDIO-01).

TTS là FakeTTSBackend (sin theo số âm tiết); đo thời lượng/độ to bằng ffprobe/ffmpeg thật trên file nhỏ.
"""

from __future__ import annotations

import math
from pathlib import Path

import pytest

from src.adapters.tts_backend import FakeTTSBackend
from src.production.audio_engine import (
    SlotAudio,
    VoiceResult,
    build_voice,
    measure_loudness,
    normalize_loudness,
    probe_duration,
    trim_silence,
)
from tests.t7_helpers import make_padded_wav, make_wav, probe_dur, prod_cfg

SLOTS = [
    {"slot_id": 1, "voiceover_vi": "một hai ba bốn năm sáu bảy tám"},  # 8 âm tiết → 2,0 giây
    {"slot_id": 2, "voiceover_vi": "một hai ba bốn năm sáu bảy tám chín mười mười một mười hai"},  # 14 → 3,5 giây
    {"slot_id": 3, "voiceover_vi": "một hai ba bốn năm sáu"},  # 6 → 1,5 giây
]


def test_AUDIO_01_probe_duration(tmp_path: Path) -> None:
    p = make_wav(tmp_path / "a.wav", 1.5)
    assert probe_duration(p) == pytest.approx(1.5, abs=0.05)


def test_AUDIO_01_trim_silence_keeps_edge(tmp_path: Path) -> None:
    cfg = prod_cfg()["audio"]
    src = make_padded_wav(tmp_path / "pad.wav", 1.0, 1.0, 1.0)
    out = trim_silence(src, tmp_path / "trim.wav", cfg)
    # 1,0 giây sin + 2 × keep_edge_sec (0,12) = 1,24 giây
    assert probe_dur(out) == pytest.approx(1.0 + 2 * cfg["silence"]["keep_edge_sec"], abs=0.1)


def test_AUDIO_01_measure_loudness_keys_and_order(tmp_path: Path) -> None:
    loud = measure_loudness(make_wav(tmp_path / "loud.wav", 2.0, amplitude=0.5))
    quiet = measure_loudness(make_wav(tmp_path / "quiet.wav", 2.0, amplitude=0.05))
    assert {"integrated_lufs", "true_peak_db"} <= set(loud)
    assert math.isfinite(loud["integrated_lufs"]) and math.isfinite(loud["true_peak_db"])
    assert loud["integrated_lufs"] > quiet["integrated_lufs"] + 10  # 20 dB chênh biên độ


@pytest.mark.parametrize("amplitude", [0.02, 0.6])
def test_AUDIO_01_normalize_loudness_hits_target(tmp_path: Path, amplitude: float) -> None:
    """Mục 14.4: loudnorm hai lượt, sai ≤ 1 LU quanh mục tiêu, true peak ≤ trần + 0,5 dB."""
    cfg = prod_cfg()["audio"]
    src = make_wav(tmp_path / "src.wav", 3.0, amplitude=amplitude)
    out = normalize_loudness(src, tmp_path / "norm.wav", cfg)
    m = measure_loudness(out)
    assert m["integrated_lufs"] == pytest.approx(cfg["loudness"]["target_lufs"], abs=1.0)
    assert m["true_peak_db"] <= cfg["loudness"]["true_peak_db"] + 0.5


def test_AUDIO_01_build_voice_master_duration_and_offsets(tmp_path: Path) -> None:
    cfg = prod_cfg()
    gap = cfg["audio"]["gap_between_slots_sec"]
    tts = FakeTTSBackend(tmp_path / "tts", syllables_per_sec=4.0)
    out_dir = tmp_path / "voice"
    res = build_voice(SLOTS, tts, "voice-x", out_dir, cfg)

    assert isinstance(res, VoiceResult)
    assert res.master_path == out_dir / "voice_master.wav"
    assert res.master_path.is_file()
    assert [s.slot_id for s in res.slots] == [1, 2, 3]
    assert all(isinstance(s, SlotAudio) for s in res.slots)

    # thời lượng từng slot đo bằng ffprobe sau xử lý (căn cứ cuối cùng, mục 14.4)
    for s in res.slots:
        assert s.duration_sec == pytest.approx(probe_dur(s.path), abs=0.05)
    assert [s.syllables for s in res.slots] == [8, 14, 6]

    # master ≈ tổng slot + 2 khoảng nghỉ; total_duration_sec khớp file
    expected = sum(s.duration_sec for s in res.slots) + 2 * gap
    assert res.total_duration_sec == pytest.approx(expected, abs=0.15)
    assert res.total_duration_sec == pytest.approx(probe_dur(res.master_path), abs=0.05)

    # offset: slot đầu ở ~0; slot sau = offset trước + thời lượng slot trước + gap
    o1, o2, o3 = res.offsets[1], res.offsets[2], res.offsets[3]
    assert o1 == pytest.approx(0.0, abs=0.05)
    assert o2 == pytest.approx(o1 + res.slots[0].duration_sec + gap, abs=0.1)
    assert o3 == pytest.approx(o2 + res.slots[1].duration_sec + gap, abs=0.1)


def test_AUDIO_01_build_voice_loudness_within_one_lu(tmp_path: Path) -> None:
    cfg = prod_cfg()
    res = build_voice(SLOTS, FakeTTSBackend(tmp_path / "tts"), "voice-x", tmp_path / "voice", cfg)
    m = measure_loudness(res.master_path)
    assert m["integrated_lufs"] == pytest.approx(cfg["audio"]["loudness"]["target_lufs"], abs=1.0)
    assert m["true_peak_db"] <= cfg["audio"]["loudness"]["true_peak_db"] + 0.5


def test_AUDIO_01_build_voice_skips_empty_slots(tmp_path: Path) -> None:
    tts = FakeTTSBackend(tmp_path / "tts")
    slots = [
        SLOTS[0],
        {"slot_id": 2, "voiceover_vi": "   "},
        {"slot_id": 3, "voiceover_vi": ""},
        {"slot_id": 4, "voiceover_vi": SLOTS[2]["voiceover_vi"]},
    ]
    res = build_voice(slots, tts, "voice-x", tmp_path / "voice", prod_cfg())
    assert [s.slot_id for s in res.slots] == [1, 4]
    assert set(res.offsets) == {1, 4}
    assert len(tts.calls) == 2


def test_AUDIO_01_build_voice_normalizes_text_before_tts(tmp_path: Path) -> None:
    """Số và đơn vị được đọc thành chữ trước khi gửi TTS (mục 14.3); `text` giữ lời gốc."""
    tts = FakeTTSBackend(tmp_path / "tts")
    slots = [{"slot_id": 1, "voiceover_vi": "Pin 5000mAh dùng được cả ngày"}]
    res = build_voice(slots, tts, "voice-x", tmp_path / "voice", prod_cfg())
    (sent,) = tts.calls
    assert not any(ch.isdigit() for ch in sent)
    assert "năm nghìn" in sent
    slot = res.slots[0]
    assert slot.text == "Pin 5000mAh dùng được cả ngày"
    assert slot.spoken_text == sent
    assert res.chars == len(slot.spoken_text)
