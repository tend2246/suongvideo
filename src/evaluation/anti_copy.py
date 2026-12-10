"""Phát hiện chép nguyên văn lời thoại nguồn trong đầu ra phân tích (mục 5.8, 7.3; EVAL-09, REF-06).

So theo chuỗi từ liên tiếp sau khi hạ chữ thường và bỏ dấu câu (giữ dấu tiếng Việt).
"""

from __future__ import annotations

import copy
import re
from typing import Any

_WORD = re.compile(r"\w+", re.UNICODE)


def words(text: str) -> list[str]:
    return _WORD.findall(text.lower())


def ngrams(tokens: list[str], n: int) -> set[tuple[str, ...]]:
    return {tuple(tokens[i : i + n]) for i in range(len(tokens) - n + 1)} if n > 0 else set()


def source_ngrams(sources: list[str], n: int) -> set[tuple[str, ...]]:
    out: set[tuple[str, ...]] = set()
    for s in sources:
        out |= ngrams(words(s), n)
    return out


def verbatim_overlaps(text: str, sources: list[str], min_words: int) -> list[str]:
    if not text or not sources:
        return []
    src = source_ngrams(sources, min_words)
    return sorted({" ".join(g) for g in ngrams(words(text), min_words) if g in src})


_TOP_FIELDS = ["hook_dien_giai", "nhac_mood"]
_LIST_FIELDS = [
    ("storyboard", "hanh_dong"),
    ("storyboard", "chu_tren_man_hinh"),
    ("kich_ban_dien_giai", "y_chinh"),
    ("claims", "tom_luoc"),
]


def scrub_features(
    features: dict[str, Any], sources: list[str], min_words: int
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Trường mô tả chép ≥ min_words từ liên tiếp của lời thoại nguồn → None, kèm cờ duyệt."""
    out = copy.deepcopy(features)
    flags: list[dict[str, Any]] = []
    if not sources:
        return out, flags
    src = source_ngrams(sources, min_words)

    def hit(value: Any) -> str | None:
        if not isinstance(value, str):
            return None
        for g in ngrams(words(value), min_words):
            if g in src:
                return " ".join(g)
        return None

    for key in _TOP_FIELDS:
        g = hit(out.get(key))
        if g:
            out[key] = None
            flags.append({"field": key, "ngram": g})
    for list_key, field in _LIST_FIELDS:
        for i, item in enumerate(out.get(list_key) or []):
            if isinstance(item, dict):
                g = hit(item.get(field))
                if g:
                    item[field] = None
                    flags.append({"field": f"{list_key}[{i}].{field}", "ngram": g})
    return out, flags
