"""Forced alignment trên audio đã sinh (đặc tả mục 14.5; AUDIO-02).

Chạy tác vụ S1 (ASR) qua Model Gateway, khớp từ của lời với từ ASR, kiểm mốc thời gian. Không có ASR, ASR lỗi,
khớp thấp hoặc mốc sai thì dùng đường dự phòng: chia thời lượng theo âm tiết (`alignment_status = fallback`).
Từ sinh ra từ số/đơn vị/thương hiệu và từ ASR không nhận được đều gắn `review = True`.
"""

from __future__ import annotations

import difflib
from collections.abc import Collection
from pathlib import Path
from typing import Any

from src.models.gateway import ModelGateway

Word = dict[str, Any]


def _bare(word: str) -> str:
    return word.strip(" \t\n,.;:!?…\"'()[]").lower()


def check_timestamps(words: list[Word], duration_sec: float, tol: float = 0.05) -> list[str]:
    errors: list[str] = []
    prev_start = -1.0
    prev_end = 0.0
    for i, w in enumerate(words):
        s, e = float(w["start"]), float(w["end"])
        if e < s:
            errors.append(f"từ {i}: end {e} < start {s}")
        if s < -1e-9:
            errors.append(f"từ {i}: start {s} < 0")
        if e > duration_sec + tol:
            errors.append(f"từ {i}: end {e} vượt thời lượng {duration_sec}")
        if s < prev_start - 1e-9:
            errors.append(f"từ {i}: mốc đi lùi ({s} < {prev_start})")
        elif i > 0 and s < prev_end - tol:
            errors.append(f"từ {i}: chồng lấn {prev_end - s:.3f} giây")
        prev_start = max(prev_start, s)
        prev_end = max(prev_end, e)
    return errors


def fallback_alignment(
    text: str, duration_sec: float, offset_sec: float = 0.0, review_tokens: Collection[str] = ()
) -> list[Word]:
    """Chia đều theo âm tiết (mỗi từ một âm tiết)."""
    tokens = text.split()
    if not tokens:
        return []
    step = duration_sec / len(tokens)
    marks = {_bare(t) for t in review_tokens}
    return [
        {
            "word": tok,
            "start": offset_sec + i * step,
            "end": offset_sec + (i + 1) * step if i < len(tokens) - 1 else offset_sec + duration_sec,
            "review": _bare(tok) in marks,
        }
        for i, tok in enumerate(tokens)
    ]


def _asr_words(result: Any) -> list[Word]:
    """Từ ASR có mốc: ưu tiên `words`; không có thì chia segment theo từ (đều theo số từ)."""
    if not isinstance(result, dict):
        return []
    words = result.get("words")
    if isinstance(words, list) and words:
        return [
            {"word": str(w.get("word", "")), "start": float(w["start"]), "end": float(w["end"])}
            for w in words
            if isinstance(w, dict) and "start" in w and "end" in w
        ]
    out: list[Word] = []
    for seg in result.get("segments") or []:
        toks = str(seg.get("text", "")).split()
        if not toks:
            continue
        s, e = float(seg["start"]), float(seg["end"])
        step = (e - s) / len(toks)
        out += [{"word": t, "start": s + i * step, "end": s + (i + 1) * step} for i, t in enumerate(toks)]
    return out


def _match(script: list[str], heard: list[Word]) -> dict[int, Word]:
    sm = difflib.SequenceMatcher(a=[_bare(t) for t in script], b=[_bare(w["word"]) for w in heard], autojunk=False)
    matched: dict[int, Word] = {}
    for block in sm.get_matching_blocks():
        for k in range(block.size):
            matched[block.a + k] = heard[block.b + k]
    return matched


def _interpolate(script: list[str], matched: dict[int, Word], duration_sec: float) -> list[Word]:
    n = len(script)
    out: list[Word | None] = [None] * n
    for i, w in matched.items():
        out[i] = {"word": script[i], "start": w["start"], "end": w["end"], "review": False}
    i = 0
    while i < n:
        if out[i] is not None:
            i += 1
            continue
        j = i
        while j < n and out[j] is None:
            j += 1
        prev, nxt = (out[i - 1] if i > 0 else None), (out[j] if j < n else None)
        left = prev["end"] if prev is not None else 0.0
        right = nxt["start"] if nxt is not None else duration_sec
        right = max(right, left)
        step = (right - left) / (j - i)
        for k in range(i, j):
            out[k] = {
                "word": script[k],
                "start": left + (k - i) * step,
                "end": left + (k - i + 1) * step,
                "review": True,
            }
        i = j
    return [w for w in out if w is not None]


def align_slot(
    text: str,
    audio_path: Path,
    duration_sec: float,
    gateway: ModelGateway | None,
    cfg_alignment: dict[str, Any],
    *,
    offset_sec: float = 0.0,
    subject_ref: str | None = None,
    review_tokens: Collection[str] = (),
) -> dict[str, Any]:
    marks = {_bare(t) for t in review_tokens}

    def fallback(reason: str) -> dict[str, Any]:
        return {
            "alignment_status": "fallback",
            "reason": reason,
            "words": fallback_alignment(text, duration_sec, offset_sec, review_tokens),
        }

    script = text.split()
    if not script:
        return fallback("lời rỗng")
    if gateway is None:
        return fallback("không có gateway ASR")
    try:
        result = gateway.transcribe(audio_path, "S1", subject_ref)
    except Exception as exc:
        return fallback(f"ASR lỗi: {type(exc).__name__}: {exc}")
    heard = _asr_words(result)
    if not heard:
        return fallback("ASR không trả từ nào")
    matched = _match(script, heard)
    ratio = len(matched) / len(script)
    if ratio < float(cfg_alignment["min_match_ratio"]):
        return fallback(f"tỉ lệ khớp {ratio:.2f} thấp hơn {cfg_alignment['min_match_ratio']}")
    words = _interpolate(script, matched, duration_sec)
    tol = float(cfg_alignment["timestamp_tolerance_sec"])
    problems = check_timestamps(words, duration_sec, tol)
    if problems:
        return fallback("mốc ASR sai: " + "; ".join(problems[:3]))
    for w in words:
        if _bare(w["word"]) in marks:
            w["review"] = True
        w["start"] = max(0.0, min(float(w["start"]), duration_sec)) + offset_sec
        w["end"] = max(0.0, min(float(w["end"]), duration_sec)) + offset_sec
    return {"alignment_status": "ok", "reason": None, "words": words}
