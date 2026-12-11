"""T7: phụ đề ASS – ngắt cụm, cue, file .ass, safe zone (đặc tả mục 15.3, 16.5).

Hợp đồng: cue thời gian chia theo tỉ lệ âm tiết trong khoảng của từ; cue không chồng lấn;
chữ hiển thị là lời gốc (giữ chữ số), mốc lấy từ từ đã chuẩn hóa.
"""

from __future__ import annotations

import re
from itertools import pairwise
from typing import Any

import pytest

from src.production.subtitle_gen import build_ass, build_cues, check_safe_zone, load_style, split_phrases
from tests.t7_helpers import default_style


def strip_punct(s: str) -> str:
    return s.strip(" ,;:.!?")


def timed_words(n: int, start: float = 0.0, step: float = 0.5) -> list[dict[str, Any]]:
    return [{"word": f"w{i}", "start": start + i * step, "end": start + (i + 1) * step} for i in range(n)]


# ---------------------------------------------------------------- split_phrases


def test_split_phrases_breaks_at_punctuation() -> None:
    out = split_phrases("Gắn sò lạnh, máy mát hẳn. Dùng thử ngay", 5)
    assert [strip_punct(p) for p in out] == ["Gắn sò lạnh", "máy mát hẳn", "Dùng thử ngay"]


def test_split_phrases_splits_long_run_evenly() -> None:
    text = " ".join(f"từ{i}" for i in range(12))
    out = split_phrases(text, 5)
    sizes = [len(p.split()) for p in out]
    assert len(out) == 3  # ceil(12/5)
    assert max(sizes) <= 5 and max(sizes) - min(sizes) <= 1
    assert " ".join(out).split() == text.split()


def test_split_phrases_short_text_is_one_phrase() -> None:
    assert [strip_punct(p) for p in split_phrases("mát hẳn ngay", 5)] == ["mát hẳn ngay"]


# ---------------------------------------------------------------- build_cues


def test_build_cues_proportional_and_non_overlapping() -> None:
    style = default_style()
    text = " ".join(f"từ{i}" for i in range(10))  # 10 từ, tối đa 5 từ/cue → 2 cue
    cues = build_cues([{"text": text, "words": timed_words(10, step=0.5), "highlight": None}], style)
    assert len(cues) == 2
    # 5 + 5 âm tiết trong khoảng 0–5 giây → ranh giới ở 2,5 giây
    assert cues[0]["start"] == pytest.approx(0.0, abs=0.05)
    assert cues[0]["end"] == pytest.approx(2.5, abs=0.05)
    assert cues[1]["start"] == pytest.approx(2.5, abs=0.05)
    assert cues[1]["end"] == pytest.approx(5.0, abs=0.05)


def test_build_cues_keep_original_digits_and_highlight() -> None:
    style = default_style()
    text = "Pin 5000mAh dùng được rất lâu mới phải sạc lại"
    words = timed_words(len(text.split()) + 4)  # lời nói dài hơn chữ vì số được đọc thành từ
    slots = [
        {"text": text, "words": words, "highlight": "5000mAh"},
        {"text": "Bấm vào giỏ hàng nhé", "words": timed_words(5, start=10.0), "highlight": None},
    ]
    cues = build_cues(slots, style)
    joined = " ".join(c["text"] for c in cues)
    assert "5000mAh" in joined
    hl = [c for c in cues if c["highlight"]]
    assert len(hl) == 1 and hl[0]["highlight"] == "5000mAh" and "5000mAh" in hl[0]["text"]
    assert all(len(c["text"].split()) <= style["max_words_per_cue"] for c in cues)
    for a, b in pairwise(cues):
        assert a["start"] < a["end"]
        assert a["end"] <= b["start"] + 1e-6  # không chồng lấn, kể cả giữa hai slot
    assert cues[0]["start"] == pytest.approx(words[0]["start"], abs=0.05)
    assert cues[-1]["end"] == pytest.approx(12.5, abs=0.05)  # 5 từ × 0,5 giây từ giây 10


def test_build_cues_empty_input() -> None:
    assert build_cues([], default_style()) == []


# ---------------------------------------------------------------- build_ass


def parse_style_line(ass: str) -> dict[str, str]:
    lines = ass.splitlines()
    i = lines.index("[V4+ Styles]")
    fmt = next(ln for ln in lines[i:] if ln.startswith("Format:"))
    sty = next(ln for ln in lines[i:] if ln.startswith("Style:"))
    keys = [k.strip() for k in fmt.removeprefix("Format:").split(",")]
    vals = [v.strip() for v in sty.removeprefix("Style:").split(",")]
    return dict(zip(keys, vals, strict=False))


CUES = [
    {"start": 1.5, "end": 3.25, "text": "Pin 5000mAh dùng cả ngày", "highlight": "5000mAh"},
    {"start": 3.25, "end": 5.0, "text": "Bấm vào giỏ hàng", "highlight": None},
]


def test_build_ass_structure_and_style() -> None:
    style = default_style()
    ass = build_ass(CUES, style, 1080, 1920)
    assert "[Script Info]" in ass and "[V4+ Styles]" in ass and "[Events]" in ass
    assert "PlayResX: 1080" in ass and "PlayResY: 1920" in ass
    st = parse_style_line(ass)
    assert st["Fontname"] == style["font_name"]
    assert int(st["Fontsize"]) == style["font_size"]
    assert int(st["Alignment"]) == style["alignment"]
    assert (int(st["MarginL"]), int(st["MarginR"]), int(st["MarginV"])) == (
        style["margin_l"],
        style["margin_r"],
        style["margin_v"],
    )


def test_build_ass_dialogue_times_and_highlight() -> None:
    style = default_style()
    ass = build_ass(CUES, style)
    dialogues = [ln for ln in ass.splitlines() if ln.startswith("Dialogue:")]
    assert len(dialogues) == 2
    assert re.match(r"Dialogue: \d+,0:00:01\.50,0:00:03\.25,", dialogues[0])
    assert re.match(r"Dialogue: \d+,0:00:03\.25,0:00:05\.00,", dialogues[1])
    assert "{\\c" + style["highlight_colour"] + "}5000mAh{\\r}" in dialogues[0]
    assert "{\\c" not in dialogues[1]


# ---------------------------------------------------------------- check_safe_zone


def test_check_safe_zone_default_style_is_clean() -> None:
    style = default_style()
    assert check_safe_zone(build_ass(CUES, style), style) == []


def test_check_safe_zone_ignores_override_tags_in_width() -> None:
    """Thẻ {\\c...}{\\r} không tính vào độ rộng dòng."""
    style = default_style()
    cues = [{"start": 0.0, "end": 2.0, "text": "a" * 20, "highlight": "a" * 20}]
    assert check_safe_zone(build_ass(cues, style), style) == []


@pytest.mark.parametrize(
    ("override", "field"),
    [({"margin_v": 100}, "MarginV"), ({"margin_l": 20}, "MarginL"), ({"margin_r": 20}, "MarginR")],
)
def test_check_safe_zone_flags_small_margin(override: dict[str, int], field: str) -> None:
    style = {**default_style(), **override}
    errs = check_safe_zone(build_ass(CUES, style), style)
    assert any(field in e for e in errs)


def test_check_safe_zone_flags_too_wide_line() -> None:
    style = default_style()
    cues = [{"start": 0.0, "end": 2.0, "text": "x" * 40, "highlight": None}]
    # 40 ký tự × 64 × 0,55 = 1408 > 1080 − 90 − 90
    assert check_safe_zone(build_ass(cues, style), style)


def test_load_style_default_preset_and_unknown() -> None:
    style = load_style()
    assert style == load_style(preset="default")
    assert {"font_name", "font_size", "margin_v", "safe_zone", "highlight_colour"} <= set(style)
    with pytest.raises((KeyError, ValueError)):
        load_style(preset="khong_ton_tai")
