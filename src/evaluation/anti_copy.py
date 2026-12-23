"""Phát hiện chép nguyên văn lời thoại nguồn trong đầu ra phân tích (mục 5.8, 7.3; EVAL-09, REF-06).

So theo chuỗi âm tiết liên tiếp sau khi hạ chữ thường và bỏ dấu câu (giữ dấu tiếng Việt).
Trước khi so, cụm được phép (tên sản phẩm, tên danh mục trong DB, `anti_copy.allow_phrases`) được thay
bằng một ký hiệu ở cả văn bản nguồn lẫn văn bản cần kiểm (D-036).
"""

from __future__ import annotations

import copy
import json
import re
import sqlite3
from collections.abc import Callable, Iterable, Sequence
from typing import Any

_WORD = re.compile(r"\w+", re.UNICODE)
# ký hiệu thay cụm được phép; không trùng âm tiết nào vì \w+ không bao giờ tách ra ký tự \x00
ALLOW_TOKEN = "\x00allow"

AllowList = Sequence[tuple[str, ...]]


def words(text: str) -> list[str]:
    return _WORD.findall(text.lower())


def compile_allow(phrases: Iterable[str]) -> list[tuple[str, ...]]:
    """Tách cụm được phép thành âm tiết; bỏ trùng/rỗng; cụm dài xét trước."""
    toks = {tuple(words(p)) for p in phrases if p}
    return sorted((t for t in toks if t), key=lambda t: (-len(t), t))


def mask(tokens: list[str], allow: AllowList) -> list[str]:
    """Thay mỗi lần xuất hiện cụm được phép (khớp dài nhất, trái sang phải) bằng một ALLOW_TOKEN."""
    if not allow:
        return tokens
    out: list[str] = []
    i = 0
    while i < len(tokens):
        for phrase in allow:
            n = len(phrase)
            if tuple(tokens[i : i + n]) == phrase:
                out.append(ALLOW_TOKEN)
                i += n
                break
        else:
            out.append(tokens[i])
            i += 1
    return out


def masked_words(text: str, allow: AllowList = ()) -> list[str]:
    return mask(words(text), allow)


def allowed_phrases(conn: sqlite3.Connection | None, config_phrases: Iterable[str] = ()) -> list[str]:
    """Cụm được phép: `anti_copy.allow_phrases` + products.product_name + tên danh mục trong category_path_json."""
    out = [str(p) for p in config_phrases if p]
    if conn is None:
        return out
    for row in conn.execute("SELECT product_name, category_path_json FROM products").fetchall():
        if row[0]:
            out.append(str(row[0]))
        out += _category_names(row[1])
    return out


def allow_from_config(conn: sqlite3.Connection | None, cfg: dict[str, Any]) -> list[tuple[str, ...]]:
    """Danh sách cụm được phép đã tách âm tiết, từ configs/evaluation.yaml (khối anti_copy) và DB."""
    return compile_allow(allowed_phrases(conn, (cfg.get("anti_copy") or {}).get("allow_phrases") or []))


def _category_names(raw: Any) -> list[str]:
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        return [str(raw)]
    items = data if isinstance(data, list) else [data]
    names: list[str] = []
    for it in items:
        if isinstance(it, str):
            names.append(it)
        elif isinstance(it, dict):
            names += [str(it[k]) for k in ("name", "category_name") if it.get(k)]
    return names


def ngrams(tokens: list[str], n: int) -> set[tuple[str, ...]]:
    return {tuple(tokens[i : i + n]) for i in range(len(tokens) - n + 1)} if n > 0 else set()


def source_ngrams(sources: list[str], n: int, allow: AllowList = ()) -> set[tuple[str, ...]]:
    out: set[tuple[str, ...]] = set()
    for s in sources:
        out |= ngrams(masked_words(s, allow), n)
    return out


def _show(g: tuple[str, ...]) -> str:
    return " ".join("<allow>" if t == ALLOW_TOKEN else t for t in g)


def first_overlap(text: str, src: set[tuple[str, ...]], n: int, allow: AllowList = ()) -> str | None:
    for g in ngrams(masked_words(text, allow), n):
        if g in src:
            return _show(g)
    return None


def verbatim_overlaps(text: str, sources: list[str], min_words: int, allow: AllowList = ()) -> list[str]:
    if not text or not sources:
        return []
    src = source_ngrams(sources, min_words, allow)
    return sorted({_show(g) for g in ngrams(masked_words(text, allow), min_words) if g in src})


_PLACE = re.compile(r"^(\w+)\[(\d+)\]\.(\w+)$")
_TOP_FIELDS = ["hook_dien_giai", "nhac_mood"]
_LIST_FIELDS = [
    ("storyboard", "hanh_dong"),
    ("storyboard", "chu_tren_man_hinh"),
    ("kich_ban_dien_giai", "y_chinh"),
    ("claims", "tom_luoc"),
]


def scrub_features(
    features: dict[str, Any], sources: list[str], min_words: int, allow: AllowList = ()
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Trường mô tả chép ≥ min_words âm tiết liên tiếp của lời thoại nguồn (sau khi thay cụm được phép) → None."""
    out = copy.deepcopy(features)
    flags: list[dict[str, Any]] = []
    if not sources:
        return out, flags
    src = source_ngrams(sources, min_words, allow)

    def hit(value: Any) -> str | None:
        return first_overlap(value, src, min_words, allow) if isinstance(value, str) else None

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


def rewrite_copied(
    features: dict[str, Any],
    sources: list[str],
    min_words: int,
    allow: AllowList,
    rewriter: Callable[[list[str]], list[str]],
    *,
    rounds: int,
) -> dict[str, Any]:
    """Nhờ viết lại riêng các trường chép nguồn, trường khác giữ nguyên. Hết lượt vẫn chép thì `scrub_features` xóa.

    Dò đoạn trùng rồi chỉ sửa đoạn đó, theo BloomScrub (EMNLP 2025); dặn "đừng chép" trong prompt gần như không có
    tác dụng (CopyBench, EMNLP 2024)."""
    out = copy.deepcopy(features)
    for _ in range(rounds):
        flags = scrub_features(out, sources, min_words, allow)[1]
        if not flags:
            break
        places: list[tuple[dict[str, Any], str]] = []
        for flag in flags:
            m = _PLACE.match(flag["field"])
            places.append((out[m[1]][int(m[2])], m[3]) if m else (out, flag["field"]))
        for (holder, key), text in zip(places, rewriter([str(h[k]) for h, k in places]), strict=False):
            if text.strip():
                holder[key] = text.strip()
    return out
