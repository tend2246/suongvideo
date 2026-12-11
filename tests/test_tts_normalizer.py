"""T7 AUDIO-01: chuẩn hóa chữ cho TTS tiếng Việt và adapter TTS (đặc tả mục 14.1, 14.3; mục 24 AUDIO-01).

Không gọi mạng: GoogleChirpBackend dùng transport giả; FakeTTSBackend sinh sin bằng ffmpeg.
"""

from __future__ import annotations

import base64
import hashlib
from pathlib import Path
from typing import Any

import pytest

from src.adapters.tts_backend import (
    CachedTTS,
    FakeTTSBackend,
    GoogleChirpBackend,
    TTSConfigError,
    estimate_tts_cost_vnd,
)
from src.production.text_normalizer import (
    load_lexicon,
    normalize_text,
    normalize_with_marks,
    number_to_vi,
    split_sentences,
    syllable_count,
)
from tests.t7_helpers import make_wav, probe_dur


def squash(text: str) -> str:
    return " ".join(text.lower().split())


# ---------------------------------------------------------------- số tiếng Việt


@pytest.mark.parametrize(
    ("n", "expected"),
    [
        (0, "không"),
        (10, "mười"),
        (15, "mười lăm"),
        (21, "hai mươi mốt"),
        (25, "hai mươi lăm"),
        (100, "một trăm"),
        (105, "một trăm linh năm"),
        (110, "một trăm mười"),
        (1000, "một nghìn"),
        (5000, "năm nghìn"),
    ],
)
def test_AUDIO_01_number_to_vi(n: int, expected: str) -> None:
    """Mục 14.3: đọc số nguyên đúng quy tắc tiếng Việt (mười lăm, mốt, lăm, linh, nghìn)."""
    assert squash(number_to_vi(n)) == expected


# ---------------------------------------------------------------- chuẩn hóa chữ


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("K52", "ca năm hai"),
        ("5000mAh", "năm nghìn mi li am pe giờ"),
        ("3,5", "ba phẩy năm"),
        ("20%", "hai mươi phần trăm"),
        ("-5°C", "âm năm độ xê"),
        ("âm 5°C", "âm năm độ xê"),
        ("25W", "hai mươi lăm oát"),
        ("10 giây", "mười giây"),
    ],
)
def test_AUDIO_01_normalize_numbers_units_brands(text: str, expected: str) -> None:
    """Mục 14.3: số, thập phân, âm, %, đơn vị, thương hiệu theo configs/tts_lexicon.yaml."""
    assert squash(normalize_text(text)) == expected


def test_AUDIO_01_normalize_model_series() -> None:
    """K50/K51/K52 đọc đủ ba mã theo thứ tự, không còn chữ số và dấu gạch chéo."""
    out = squash(normalize_text("Dòng K50/K51/K52 mới"))
    i50, i51, i52 = out.find("ca năm mươi"), out.find("ca năm mốt"), out.find("ca năm hai")
    assert 0 <= i50 < i51 < i52
    assert not any(ch.isdigit() for ch in out)
    assert "/" not in out


def test_AUDIO_01_normalize_sentence_with_number() -> None:
    out = squash(normalize_text("Pin 5000mAh dùng được cả ngày"))
    assert out == "pin năm nghìn mi li am pe giờ dùng được cả ngày"


def test_AUDIO_01_plain_vietnamese_unchanged() -> None:
    """Chữ thường tiếng Việt không có số/đơn vị được giữ nguyên."""
    assert squash(normalize_text("máy mát hẳn khi chơi game")) == "máy mát hẳn khi chơi game"


def test_AUDIO_01_custom_lexicon_is_used() -> None:
    lex = {"brands": {"ZZ9": "dê dê chín"}, "units": {}}
    assert squash(normalize_text("ZZ9", lex)) == "dê dê chín"


def test_AUDIO_01_load_lexicon_has_brands_and_units() -> None:
    lex = load_lexicon()
    assert lex["brands"]["K52"] == "ca năm hai"
    assert lex["units"]["mAh"] == "mi li am pe giờ"


def test_AUDIO_01_normalize_with_marks_returns_generated_words() -> None:
    """Từ sinh ra từ số/đơn vị/thương hiệu được đánh dấu để alignment gắn cờ review (mục 14.5)."""
    spoken, marks = normalize_with_marks("Pin 5000mAh của K52")
    assert "năm nghìn" in spoken
    assert {"năm", "nghìn", "mi", "li", "am", "pe", "giờ", "ca", "hai"} <= marks
    assert "pin" not in marks
    assert "của" not in marks


def test_AUDIO_01_normalize_with_marks_plain_text_has_no_marks() -> None:
    spoken, marks = normalize_with_marks("máy mát hẳn")
    assert squash(spoken) == "máy mát hẳn"
    assert marks == set()


# ---------------------------------------------------------------- âm tiết, câu


def test_AUDIO_01_syllable_count() -> None:
    assert syllable_count("Gắn sò lạnh, máy mát hẳn.") == 6
    assert syllable_count("") == 0
    assert syllable_count("một - hai ... ba !") == 3  # token chỉ gồm dấu câu không tính


def test_AUDIO_01_split_sentences() -> None:
    parts = split_sentences("Một câu. Hai câu! Ba câu?\nBốn câu…  \n\n")
    assert [p.strip(" .!?…") for p in parts] == ["Một câu", "Hai câu", "Ba câu", "Bốn câu"]
    assert split_sentences("") == []


# ---------------------------------------------------------------- FakeTTSBackend


def test_AUDIO_01_fake_tts_duration_proportional_to_syllables(tmp_path: Path) -> None:
    tts = FakeTTSBackend(tmp_path / "tts", syllables_per_sec=4.0)
    p4 = Path(tts.synthesize("một hai ba bốn", "voice-x"))
    p8 = Path(tts.synthesize("một hai ba bốn năm sáu bảy tám", "voice-x"))
    assert probe_dur(p4) == pytest.approx(1.0, abs=0.15)
    assert probe_dur(p8) == pytest.approx(2.0, abs=0.15)
    assert tts.calls == ["một hai ba bốn", "một hai ba bốn năm sáu bảy tám"]


# ---------------------------------------------------------------- CachedTTS


def test_AUDIO_01_cached_tts_hit_and_miss(tmp_path: Path) -> None:
    backend = FakeTTSBackend(tmp_path / "tts")
    cached = CachedTTS(backend, tmp_path / "cache", model_version="m1")
    text = "gắn sò lạnh vào máy"
    first = Path(cached.synthesize(text, "voice-x"))
    second = Path(cached.synthesize(text, "voice-x"))
    assert first.is_file() and second.is_file()
    assert backend.calls == [text]  # lần hai không gọi backend
    assert (cached.hits, cached.misses) == (1, 1)
    assert cached.chars_synthesized == len(text)
    assert probe_dur(second) == pytest.approx(probe_dur(first), abs=0.01)


def test_AUDIO_01_cached_tts_key_is_sha256(tmp_path: Path) -> None:
    """Khóa cache = sha256(text|voice_id|model_version) (mục 14.1)."""
    cached = CachedTTS(FakeTTSBackend(tmp_path / "tts"), tmp_path / "cache", model_version="m1")
    cached.synthesize("xin chào", "voice-x")
    key = hashlib.sha256("xin chào|voice-x|m1".encode()).hexdigest()
    assert any(key in p.name for p in (tmp_path / "cache").rglob("*"))


def test_AUDIO_01_cached_tts_voice_or_model_change_calls_backend_again(tmp_path: Path) -> None:
    backend = FakeTTSBackend(tmp_path / "tts")
    cache_dir = tmp_path / "cache"
    c1 = CachedTTS(backend, cache_dir, model_version="m1")
    c1.synthesize("xin chào", "voice-a")
    c1.synthesize("xin chào", "voice-b")  # đổi voice_id
    assert len(backend.calls) == 2
    c2 = CachedTTS(backend, cache_dir, model_version="m2")  # đổi model_version, cùng thư mục cache
    c2.synthesize("xin chào", "voice-a")
    assert len(backend.calls) == 3
    c3 = CachedTTS(backend, cache_dir, model_version="m1")  # cache cũ còn dùng được
    c3.synthesize("xin chào", "voice-a")
    assert len(backend.calls) == 3
    assert c3.hits == 1


# ---------------------------------------------------------------- GoogleChirpBackend (transport giả)


class FakeTransport:
    """Thay cho REST Google TTS: ghi lại (url, payload, api_key), trả wav sin 1 giây dạng base64."""

    def __init__(self, wav: Path) -> None:
        self.wav = wav
        self.calls: list[tuple[str, dict[str, Any], str]] = []

    def __call__(self, url: str, payload: dict[str, Any], api_key: str) -> dict[str, Any]:
        self.calls.append((url, payload, api_key))
        return {"audioContent": base64.b64encode(self.wav.read_bytes()).decode("ascii")}


def test_AUDIO_01_google_backend_payload_and_audio(tmp_path: Path) -> None:
    wav = make_wav(tmp_path / "src.wav", 1.0)
    tr = FakeTransport(wav)
    backend = GoogleChirpBackend(tmp_path / "out", api_key="k-test", transport=tr)
    out = Path(backend.synthesize("Xin chào các bạn", "vi-VN-Chirp3-HD-Aoede"))
    assert out.is_file()
    assert probe_dur(out) == pytest.approx(1.0, abs=0.1)
    ((url, payload, key),) = tr.calls
    assert url.startswith("https://texttospeech.googleapis.com/")
    assert key == "k-test"
    assert payload["input"]["text"] == "Xin chào các bạn"
    assert payload["voice"]["languageCode"] == "vi-VN"
    assert payload["voice"]["name"] == "vi-VN-Chirp3-HD-Aoede"
    assert payload["audioConfig"]["audioEncoding"] == "LINEAR16"


@pytest.mark.parametrize("api_key", [None, ""])
def test_AUDIO_01_google_backend_missing_key(tmp_path: Path, api_key: str | None) -> None:
    tr = FakeTransport(make_wav(tmp_path / "src.wav", 0.5))
    with pytest.raises(TTSConfigError):
        GoogleChirpBackend(tmp_path / "out", api_key=api_key, transport=tr).synthesize("xin chào", "voice-x")
    assert tr.calls == []


@pytest.mark.parametrize("voice_id", [None, ""])
def test_AUDIO_01_google_backend_missing_voice_id(tmp_path: Path, voice_id: str | None) -> None:
    """Q-004: chưa chọn giọng (voice_id null) thì dừng, không gọi transport."""
    tr = FakeTransport(make_wav(tmp_path / "src.wav", 0.5))
    with pytest.raises(TTSConfigError):
        GoogleChirpBackend(tmp_path / "out", api_key="k", transport=tr).synthesize("xin chào", voice_id)  # type: ignore[arg-type]
    assert tr.calls == []


# ---------------------------------------------------------------- chi phí


COST_CFG = {
    "fx": {"factor_vnd_per_usd": 27000},
    "tts": {"google_chirp3_hd": {"free_chars_per_month": 1_000_000, "usd_per_million_chars": 30}},
}


def test_AUDIO_01_estimate_cost_within_free_tier_is_zero() -> None:
    assert estimate_tts_cost_vnd(450, COST_CFG) == 0
    assert estimate_tts_cost_vnd(100_000, COST_CFG, used_chars_this_month=900_000) == 0


def test_AUDIO_01_estimate_cost_over_free_tier() -> None:
    # 1.500.000 ký tự, miễn phí 1.000.000 → vượt 500.000 = 0,5 triệu × 30 USD × 27.000 = 405.000 đ
    assert estimate_tts_cost_vnd(1_500_000, COST_CFG) == pytest.approx(405_000)
    # đã dùng 900.000, thêm 200.000 → vượt 100.000 = 0,1 × 30 × 27.000 = 81.000 đ
    assert estimate_tts_cost_vnd(200_000, COST_CFG, used_chars_this_month=900_000) == pytest.approx(81_000)
