"""So con số trong lời với thông tin đã khai, kể cả đơn vị: khai "pin 6 giờ" thì "6 ngày" vẫn là số chưa khai (4.3)."""

from __future__ import annotations

import re

NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
_WITH_UNIT = re.compile(r"(\d+(?:[.,]\d+)*)\s*(%|[^\W\d_]+)?")
_SAME = {"tiếng": "giờ", "h": "giờ", "đồng": "đ", "vnđ": "đ", "vnd": "đ", "decibel": "db", "mét": "m", "gam": "g",
         "gram": "g", "inch": "inches", "oát": "w"}  # fmt: skip
_UNITS = {"giờ", "phút", "giây", "ngày", "tuần", "tháng", "năm", "đ", "nghìn", "ngàn", "triệu", "k", "%", "db", "mah",
          "m", "cm", "mm", "g", "kg", "w", "v", "hz", "khz", "ms", "gb", "mb", "inches", "lần", "màu", "món", "chiếc",
          "cái", "bản", "chế", "mức", "người", "sao"}  # fmt: skip


def pairs(text: str) -> list[tuple[str, str]]:
    """(số, đơn vị chuẩn); chữ đứng sau số mà không phải đơn vị quen thì đơn vị rỗng."""
    out = []
    for num, word in _WITH_UNIT.findall(text.lower()):
        unit = _SAME.get(word, word)
        out.append((num, unit if unit in _UNITS else ""))
    return out


def supports(fact: str, num: str, unit: str) -> bool:
    """Thông tin có đúng số này và không khác đơn vị. Một bên không ghi đơn vị thì chỉ so số."""
    return any(n == num and (not unit or not u or u == unit) for n, u in pairs(fact))


def show(num: str, unit: str) -> str:
    return f"{num} {unit}".strip() if unit != "đ" else f"{num}đ"


__all__ = ["NUMBER", "pairs", "show", "supports"]
