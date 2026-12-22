"""Chuẩn hóa chữ cho TTS tiếng Việt (đặc tả mục 14.3; AUDIO-01).

Số, số thập phân, số âm, phần trăm, đơn vị, thương hiệu/model đọc thành chữ theo `configs/tts_lexicon.yaml`.
Không đổi ý nghĩa claim hay đơn vị: chỉ viết lại cách đọc.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_LEXICON_PATH = REPO_ROOT / "configs" / "tts_lexicon.yaml"

Lexicon = dict[str, dict[str, str]]

_DIGITS = ["không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín"]
_SCALES = ["", "nghìn", "triệu", "tỷ", "nghìn tỷ"]


def load_lexicon(path: Path = DEFAULT_LEXICON_PATH) -> Lexicon:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return {
        "brands": {str(k): str(v) for k, v in (data.get("brands") or {}).items()},
        "units": {str(k): str(v) for k, v in (data.get("units") or {}).items()},
    }


def _group_to_vi(n: int, *, full: bool) -> str:
    """Đọc một nhóm 0..999; `full` = có nhóm đứng trước nên phải đọc cả 'không trăm'."""
    hundreds, rest = divmod(n, 100)
    tens, ones = divmod(rest, 10)
    parts: list[str] = []
    if hundreds or full:
        parts.append(f"{_DIGITS[hundreds]} trăm")
    if tens == 0:
        if ones:
            parts.append(("linh " if (hundreds or full) else "") + _DIGITS[ones])
    else:
        parts.append("mười" if tens == 1 else f"{_DIGITS[tens]} mươi")
        if ones:
            if ones == 1 and tens > 1:
                parts.append("mốt")
            elif ones == 5:
                parts.append("lăm")
            else:
                parts.append(_DIGITS[ones])
    return " ".join(parts)


def number_to_vi(n: int) -> str:
    """Đọc số nguyên không âm bằng chữ tiếng Việt (mười lăm, hai mươi mốt, một trăm linh năm, nghìn...)."""
    if n < 0:
        return "âm " + number_to_vi(-n)
    if n == 0:
        return "không"
    groups: list[int] = []
    while n:
        n, g = divmod(n, 1000)
        groups.append(g)
    if len(groups) > len(_SCALES):
        return " ".join(_DIGITS[int(c)] for c in str(sum(g * 1000**i for i, g in enumerate(groups))))
    parts: list[str] = []
    for i in range(len(groups) - 1, -1, -1):
        g = groups[i]
        if g == 0:
            continue
        text = _group_to_vi(g, full=i < len(groups) - 1)
        parts.append(f"{text} {_SCALES[i]}".strip())
    return " ".join(parts)


def _read_number(raw: str) -> str:
    """Đọc chuỗi số: '5000', '3,5', '1.000', '0,05'."""
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", raw):
        return number_to_vi(int(raw.replace(".", "")))
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+,\d+", raw):  # '2.500,5': chấm ngăn nghìn, phẩy thập phân
        raw = raw.replace(".", "")
    m = re.fullmatch(r"(\d+)[.,](\d+)", raw)
    if m:
        frac = m.group(2)
        frac_text = " ".join(_DIGITS[int(c)] for c in frac) if frac.startswith("0") else number_to_vi(int(frac))
        return f"{number_to_vi(int(m.group(1)))} phẩy {frac_text}"
    return number_to_vi(int(raw))


_NUM = re.compile(
    r"(?P<neg>(?<![\w])[-−–](?=\d))?"
    r"(?P<num>\d+(?:\.\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?)"
    r"(?:\s?(?P<unit>°C|℃|%|₫|[^\W\d_]+))?"
)


def normalize_with_marks(text: str, lexicon: Lexicon | None = None) -> tuple[str, set[str]]:
    """Trả (văn bản đọc, tập từ sinh ra từ số/đơn vị/thương hiệu) để alignment gắn cờ review (mục 14.5)."""
    lex = lexicon if lexicon is not None else load_lexicon()
    marks: set[str] = set()

    def mark(spoken: str) -> str:
        marks.update(spoken.split())
        return spoken

    def brand_reader(brand: str) -> Callable[[re.Match[str]], str]:
        return lambda _m: mark(lex["brands"][brand])

    out = text
    for brand in sorted(lex.get("brands", {}), key=len, reverse=True):
        out = re.sub(rf"(?<![\w]){re.escape(brand)}(?![\w])", brand_reader(brand), out)

    # chữ dính liền trước số (IPX5, USB3): tách ra, đọc phần chữ theo từ điển nếu có
    def prefix(m: re.Match[str]) -> str:
        word = m.group()
        return (mark(lex["brands"][word]) if word in lex.get("brands", {}) else word) + " "

    out = re.sub(r"(?<![\w])[^\W\d_]+(?=\d)", prefix, out)

    units = lex.get("units", {})
    # khoảng giữa hai số (10-20 giờ, 5W - 10W) đọc là "đến"
    unit_names = "|".join(re.escape(u) for u in sorted(units, key=len, reverse=True))
    out = re.sub(rf"(\d(?:\s?(?:{unit_names}))?)\s?[-−–]\s?(?=\d)", r"\1 đến ", out)

    def number(m: re.Match[str]) -> str:
        spoken = _read_number(m.group("num"))
        if m.group("neg"):
            spoken = "âm " + spoken
        unit = m.group("unit")
        tail = ""
        if unit is not None:
            if unit in units:
                tail = " " + units[unit]
            else:
                # không phải đơn vị trong từ điển: giữ nguyên chữ đi sau số
                return mark(spoken) + " " + unit
        return mark(spoken + tail)

    out = _NUM.sub(number, out)
    out = re.sub(r"[/\\|_*#\"“”()\[\]{}<>~^]", " ", out)
    out = re.sub(r"\s+", " ", out).strip()
    return out, marks


def normalize_text(text: str, lexicon: Lexicon | None = None) -> str:
    return normalize_with_marks(text, lexicon)[0]


def syllable_count(text: str) -> int:
    """Số âm tiết tiếng Việt ≈ số từ tách theo khoảng trắng; token chỉ gồm dấu câu không tính (mục 11.5)."""
    return sum(1 for tok in text.split() if any(ch.isalnum() for ch in tok))


def split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?…])\s+|\n+", text)
    return [p.strip() for p in parts if p and p.strip()]


def config_dict(obj: Any) -> dict[str, Any]:
    """Tiện ích kiểu: ép về dict (dùng chung cho cấu hình yaml)."""
    return obj if isinstance(obj, dict) else {}
