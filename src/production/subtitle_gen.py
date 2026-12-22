"""Phụ đề ASS (đặc tả mục 15.3, 16.5).

Chữ hiển thị là lời gốc (giữ chữ số); thời gian lấy từ mốc từ đã chuẩn hóa/align, chia theo tỉ lệ âm tiết.
ASS là chế độ mặc định; style và safe zone đọc từ `configs/subtitle_styles.yaml`.
"""

from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any

import yaml

from src.production.text_normalizer import syllable_count

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_STYLES_PATH = REPO_ROOT / "configs" / "subtitle_styles.yaml"
CHAR_WIDTH_FACTOR = 0.55  # độ rộng ước tính của một ký tự = font_size × 0,55


def load_style(path: Path = DEFAULT_STYLES_PATH, preset: str | None = None) -> dict[str, Any]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    name = preset or data.get("default_preset", "default")
    presets = data["presets"]
    if name not in presets:
        raise KeyError(f"Không có preset phụ đề '{name}'")
    style: dict[str, Any] = dict(presets[name])
    return style


def split_phrases(text: str, max_words: int) -> list[str]:
    """Ngắt theo dấu câu trước, rồi chia đoạn dài hơn `max_words` thành các cụm gần đều."""
    chunks = [c.strip() for c in re.split(r"(?<=[,;:.!?…])\s+", text.strip()) if c.strip()]
    out: list[str] = []
    for chunk in chunks:
        words = chunk.split()
        if len(words) <= max_words:
            out.append(chunk)
            continue
        parts = math.ceil(len(words) / max_words)
        base, extra = divmod(len(words), parts)
        i = 0
        for p in range(parts):
            size = base + (1 if p < extra else 0)
            out.append(" ".join(words[i : i + size]))
            i += size
    return out


def build_cues(slots: list[dict[str, Any]], style: dict[str, Any]) -> list[dict[str, Any]]:
    max_words = int(style["max_words_per_cue"])
    cues: list[dict[str, Any]] = []
    for slot in slots:
        words = slot.get("words") or []
        phrases = split_phrases(str(slot.get("text") or ""), max_words)
        if not words or not phrases:
            continue
        start, end = float(words[0]["start"]), float(words[-1]["end"])
        weights = [max(syllable_count(p), 1) for p in phrases]
        total = sum(weights)
        highlight = slot.get("highlight")
        cursor = start
        done = 0
        for phrase, weight in zip(phrases, weights, strict=True):
            done += weight
            nxt = end if done == total else start + (end - start) * done / total
            hl = highlight if highlight and highlight.lower() in phrase.lower() else None
            cues.append({"start": cursor, "end": nxt, "text": phrase, "highlight": hl})
            cursor = nxt
    return cues


def _ts(seconds: float) -> str:
    cs = round(max(seconds, 0.0) * 100)
    h, rem = divmod(cs, 360000)
    m, rem = divmod(rem, 6000)
    s, c = divmod(rem, 100)
    return f"{h}:{m:02d}:{s:02d}.{c:02d}"


def _wrap(text: str, max_chars: int) -> str:
    if len(text) <= max_chars or " " not in text:
        return text
    words = text.split()
    best = min(range(1, len(words)), key=lambda i: abs(len(" ".join(words[:i])) - len(" ".join(words[i:]))))
    return " ".join(words[:best]) + r"\N" + " ".join(words[best:])


def build_ass(cues: list[dict[str, Any]], style: dict[str, Any], width: int = 1080, height: int = 1920) -> str:
    head = (
        "[Script Info]\nScriptType: v4.00+\n"
        f"PlayResX: {width}\nPlayResY: {height}\nWrapStyle: 2\nScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, "
        "MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Default,{style['font_name']},{style['font_size']},{style['primary_colour']},"
        f"{style['primary_colour']},{style['outline_colour']},&H00000000,1,0,0,0,100,100,0,0,1,"
        f"{style['outline']},{style['shadow']},{style['alignment']},{style['margin_l']},{style['margin_r']},"
        f"{style['margin_v']},1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    max_chars = int(style.get("max_chars_per_line", 22))
    lines: list[str] = []
    coloured = "{\\c" + style["highlight_colour"] + "}"
    for cue in cues:
        text = _wrap(str(cue["text"]), max_chars)
        hl = cue.get("highlight")
        if hl and hl.strip():
            # không phân biệt hoa thường; cụm có thể bị _wrap ngắt dòng bằng \\N ở giữa
            pattern = r"(?:\s+|\\N)".join(re.escape(w) for w in hl.split())
            text = re.sub(pattern, lambda m: coloured + m.group() + "{\\r}", text, count=1, flags=re.IGNORECASE)
        lines.append(f"Dialogue: 0,{_ts(cue['start'])},{_ts(cue['end'])},Default,,0,0,0,,{text}")
    return head + "\n".join(lines) + ("\n" if lines else "")


def check_safe_zone(ass_text: str, style: dict[str, Any], width: int = 1080, height: int = 1920) -> list[str]:
    """Lỗi khi lề nhỏ hơn safe zone hoặc một dòng ước tính rộng hơn vùng chữ (mục 15.3)."""
    zone = style["safe_zone"]
    lines = ass_text.splitlines()
    # ASS tự co theo khung video: kiểm trên khung thiết kế PlayRes của chính file (mặc định tham số)
    mx = re.search(r"^PlayResX:\s*(\d+)", ass_text, re.M)
    width = int(mx.group(1)) if mx else width
    problems: list[str] = []
    fmt = next((ln for ln in lines if ln.startswith("Format:") and "Fontname" in ln), None)
    sty = next((ln for ln in lines if ln.startswith("Style:")), None)
    if fmt is None or sty is None:
        return ["Không có dòng Style trong file ASS"]
    keys = [k.strip() for k in fmt.removeprefix("Format:").split(",")]
    vals = [v.strip() for v in sty.removeprefix("Style:").split(",")]
    st = dict(zip(keys, vals, strict=False))
    ml, mr, mv = int(st["MarginL"]), int(st["MarginR"]), int(st["MarginV"])
    size = float(st["Fontsize"])
    if mv < zone["bottom"]:
        problems.append(f"MarginV {mv} nhỏ hơn safe zone dưới {zone['bottom']}")
    if ml < zone["left"]:
        problems.append(f"MarginL {ml} nhỏ hơn safe zone trái {zone['left']}")
    if mr < zone["right"]:
        problems.append(f"MarginR {mr} nhỏ hơn safe zone phải {zone['right']}")
    usable = width - ml - mr
    for ln in lines:
        if not ln.startswith("Dialogue:"):
            continue
        text = ln.split(",", 9)[9]
        text = re.sub(r"\{[^}]*\}", "", text)
        longest = max((len(part) for part in text.split(r"\N")), default=0)
        if longest * size * CHAR_WIDTH_FACTOR > usable:
            problems.append(f"Dòng phụ đề {longest} ký tự rộng hơn vùng chữ {usable}px: {text[:40]}")
    return problems
