"""T7 AUDIO-02: forced alignment qua ASR (S1) và đường dự phòng (mục 14.5; mục 24 AUDIO-02).

Gateway là ModelGateway với provider `fake`: phản hồi S1 giả đặt trong tmp_path (dữ liệu giả, D-034).
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

import pytest

from src.core.db import open_db
from src.production.alignment import align_slot, check_timestamps, fallback_alignment
from tests.t7_helpers import make_gateway, make_wav, prod_cfg, write_fake

TEXT = "Gắn sò lạnh vào điện thoại ngay"  # 7 từ
DUR = 3.5


def asr_words(words: list[str], step: float = 0.5) -> list[dict[str, Any]]:
    return [
        {"word": w, "start": round(i * step, 3), "end": round(i * step + step - 0.05, 3)} for i, w in enumerate(words)
    ]


@pytest.fixture
def conn() -> sqlite3.Connection:
    return open_db(":memory:")


@pytest.fixture
def audio(tmp_path: Path) -> Path:
    return make_wav(tmp_path / "slot_1.wav", DUR)


@pytest.fixture
def acfg() -> dict[str, Any]:
    cfg: dict[str, Any] = prod_cfg()["alignment"]
    return cfg


def bare(word: str) -> str:
    return word.strip(" ,.;:!?").lower()


# ---------------------------------------------------------------- khớp thành công


def test_AUDIO_02_asr_match_gives_ok(
    fake_cfg: dict[str, Any], conn: sqlite3.Connection, audio: Path, acfg: dict[str, Any]
) -> None:
    write_fake(fake_cfg, "S1", "default", [{"words": asr_words(TEXT.lower().split()), "segments": []}])
    gw, _ = make_gateway(fake_cfg, conn)
    res = align_slot(TEXT, audio, DUR, gw, acfg)
    assert res["alignment_status"] == "ok"
    assert res["reason"] is None
    words = res["words"]
    assert [bare(w["word"]) for w in words] == [bare(w) for w in TEXT.split()]
    assert words[0]["start"] == pytest.approx(0.0, abs=0.01)
    assert words[2]["start"] == pytest.approx(1.0, abs=0.01)
    assert not any(w["review"] for w in words)
    assert check_timestamps(words, DUR) == []


def test_AUDIO_02_offset_is_added(
    fake_cfg: dict[str, Any], conn: sqlite3.Connection, audio: Path, acfg: dict[str, Any]
) -> None:
    """Mốc trả về nằm trong master: cộng `offset_sec` của slot."""
    write_fake(fake_cfg, "S1", "default", [{"words": asr_words(TEXT.lower().split()), "segments": []}])
    gw, _ = make_gateway(fake_cfg, conn)
    res = align_slot(TEXT, audio, DUR, gw, acfg, offset_sec=10.0)
    assert res["alignment_status"] == "ok"
    assert res["words"][0]["start"] == pytest.approx(10.0, abs=0.01)
    assert res["words"][-1]["end"] <= 10.0 + DUR + 1e-6


def test_AUDIO_02_segments_only_still_valid(
    fake_cfg: dict[str, Any], conn: sqlite3.Connection, audio: Path, acfg: dict[str, Any]
) -> None:
    """ASR chỉ trả segments (không có words): kết quả vẫn qua kiểm mốc, nằm trong [0, thời lượng]."""
    seg = [{"start": 0.0, "end": DUR, "text": TEXT.lower()}]
    write_fake(fake_cfg, "S1", "default", [{"segments": seg}])
    gw, _ = make_gateway(fake_cfg, conn)
    res = align_slot(TEXT, audio, DUR, gw, acfg)
    assert res["alignment_status"] in {"ok", "fallback"}
    assert len(res["words"]) == len(TEXT.split())
    assert check_timestamps(res["words"], DUR) == []


def test_AUDIO_02_unmatched_word_is_interpolated_and_reviewed(
    fake_cfg: dict[str, Any], conn: sqlite3.Connection, audio: Path, acfg: dict[str, Any]
) -> None:
    heard = TEXT.lower().split()
    heard[2] = "lành"  # ASR nghe sai "lạnh"
    write_fake(fake_cfg, "S1", "default", [{"words": asr_words(heard), "segments": []}])
    gw, _ = make_gateway(fake_cfg, conn)
    res = align_slot(TEXT, audio, DUR, gw, acfg)
    assert res["alignment_status"] == "ok"  # 6/7 từ khớp ≥ min_match_ratio
    words = res["words"]
    assert [w["review"] for w in words] == [False, False, True, False, False, False, False]
    assert words[1]["end"] <= words[2]["start"] + 1e-6 <= words[3]["start"] + 1e-6  # nội suy giữa hai từ khớp
    assert check_timestamps(words, DUR) == []


def test_AUDIO_02_review_tokens_always_flagged(
    fake_cfg: dict[str, Any], conn: sqlite3.Connection, audio: Path, acfg: dict[str, Any]
) -> None:
    """Từ sinh ra từ số/đơn vị (mục 14.3) luôn review=True dù ASR khớp."""
    text = "pin năm nghìn dùng lâu"
    write_fake(fake_cfg, "S1", "default", [{"words": asr_words(text.split()), "segments": []}])
    gw, _ = make_gateway(fake_cfg, conn)
    res = align_slot(text, audio, 2.5, gw, acfg, review_tokens={"năm", "nghìn"})
    assert res["alignment_status"] == "ok"
    assert [w["review"] for w in res["words"]] == [False, True, True, False, False]


# ---------------------------------------------------------------- fallback


def assert_fallback(res: dict[str, Any], text: str, dur: float, offset: float = 0.0) -> None:
    assert res["alignment_status"] == "fallback"
    assert isinstance(res["reason"], str) and res["reason"]
    words = res["words"]
    assert len(words) == len(text.split())
    assert words[0]["start"] == pytest.approx(offset, abs=1e-6)
    assert words[-1]["end"] == pytest.approx(offset + dur, abs=1e-6)
    assert check_timestamps(words, offset + dur) == []


def test_AUDIO_02_gateway_none_falls_back(audio: Path, acfg: dict[str, Any]) -> None:
    assert_fallback(align_slot(TEXT, audio, DUR, None, acfg), TEXT, DUR)


def test_AUDIO_02_asr_exception_falls_back(audio: Path, acfg: dict[str, Any]) -> None:
    class Boom:
        def transcribe(self, *a: Any, **k: Any) -> Any:
            raise RuntimeError("asr hỏng")

    assert_fallback(align_slot(TEXT, audio, DUR, Boom(), acfg), TEXT, DUR)  # type: ignore[arg-type]


def test_AUDIO_02_missing_asr_response_falls_back(
    fake_cfg: dict[str, Any], conn: sqlite3.Connection, audio: Path, acfg: dict[str, Any]
) -> None:
    """Provider fake không có file S1 → ném lỗi → fallback, không làm hỏng pipeline."""
    gw, _ = make_gateway(fake_cfg, conn)
    assert_fallback(align_slot(TEXT, audio, DUR, gw, acfg, offset_sec=2.0), TEXT, DUR, offset=2.0)


def test_AUDIO_02_empty_asr_falls_back(
    fake_cfg: dict[str, Any], conn: sqlite3.Connection, audio: Path, acfg: dict[str, Any]
) -> None:
    write_fake(fake_cfg, "S1", "default", [{"words": [], "segments": []}])
    gw, _ = make_gateway(fake_cfg, conn)
    assert_fallback(align_slot(TEXT, audio, DUR, gw, acfg), TEXT, DUR)


def test_AUDIO_02_low_match_ratio_falls_back(
    fake_cfg: dict[str, Any], conn: sqlite3.Connection, audio: Path, acfg: dict[str, Any]
) -> None:
    write_fake(fake_cfg, "S1", "default", [{"words": asr_words(["xin", "chào", "các", "bạn", "nhé"]), "segments": []}])
    gw, _ = make_gateway(fake_cfg, conn)
    assert_fallback(align_slot(TEXT, audio, DUR, gw, acfg), TEXT, DUR)


def test_AUDIO_02_bad_timestamps_fall_back(
    fake_cfg: dict[str, Any], conn: sqlite3.Connection, audio: Path, acfg: dict[str, Any]
) -> None:
    """Mốc ASR đi lùi → check_timestamps báo lỗi → fallback (mục 24: lỗi alignment có fallback)."""
    words = asr_words(TEXT.lower().split())
    words[3]["start"], words[3]["end"] = 0.1, 0.3  # từ thứ 4 quay về đầu
    write_fake(fake_cfg, "S1", "default", [{"words": words, "segments": []}])
    gw, _ = make_gateway(fake_cfg, conn)
    assert_fallback(align_slot(TEXT, audio, DUR, gw, acfg), TEXT, DUR)


def test_AUDIO_02_asr_beyond_duration_falls_back(
    fake_cfg: dict[str, Any], conn: sqlite3.Connection, audio: Path, acfg: dict[str, Any]
) -> None:
    write_fake(fake_cfg, "S1", "default", [{"words": asr_words(TEXT.lower().split(), step=2.0), "segments": []}])
    gw, _ = make_gateway(fake_cfg, conn)
    assert_fallback(align_slot(TEXT, audio, DUR, gw, acfg), TEXT, DUR)


# ---------------------------------------------------------------- fallback_alignment, check_timestamps


def test_AUDIO_02_fallback_alignment_proportional_to_syllables() -> None:
    words = fallback_alignment("a bb ccc dddd", 2.0, offset_sec=1.0)
    assert [w["word"] for w in words] == ["a", "bb", "ccc", "dddd"]
    # mỗi từ một âm tiết → 0,5 giây/từ
    assert [round(w["start"], 3) for w in words] == [1.0, 1.5, 2.0, 2.5]
    assert words[-1]["end"] == pytest.approx(3.0)
    assert all(set(w) >= {"word", "start", "end", "review"} for w in words)
    assert not any(w["review"] for w in words)


def test_AUDIO_02_fallback_alignment_review_tokens() -> None:
    words = fallback_alignment("a bb ccc", 3.0, review_tokens={"bb"})
    assert [w["review"] for w in words] == [False, True, False]


def w(start: float, end: float) -> dict[str, Any]:
    return {"word": "x", "start": start, "end": end, "review": False}


def test_AUDIO_02_check_timestamps_clean() -> None:
    assert check_timestamps([w(0.0, 0.5), w(0.5, 1.0), w(1.0, 2.0)], 2.0) == []


def test_AUDIO_02_check_timestamps_overlap_tolerance() -> None:
    assert check_timestamps([w(0.0, 0.53), w(0.5, 1.0)], 1.0, tol=0.05) == []  # chồng 0,03 ≤ tol
    assert check_timestamps([w(0.0, 0.7), w(0.5, 1.0)], 1.0, tol=0.05) != []  # chồng 0,2 > tol


@pytest.mark.parametrize(
    "words",
    [
        [w(0.5, 0.2)],  # end < start
        [w(-0.1, 0.5)],  # start < 0
        [w(0.0, 2.5)],  # vượt thời lượng 2,0
        [w(1.0, 1.5), w(0.2, 0.4)],  # đi lùi
    ],
    ids=["end_before_start", "negative", "beyond_duration", "backwards"],
)
def test_AUDIO_02_check_timestamps_errors(words: list[dict[str, Any]]) -> None:
    errs = check_timestamps(words, 2.0)
    assert errs and all(isinstance(e, str) for e in errs)
