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


_ONES = ["", "một", "hai", "ba", "(?:bốn|tư)", "(?:năm|lăm)", "sáu", "bảy", "tám", "chín"]
_THOUSANDS = re.compile(r"\d{1,3}(?:[.,]\d{3})+")


def _under_thousand(n: int) -> str:
    hundreds, tens, ones = n // 100, n // 10 % 10, n % 10
    out = [f"{_ONES[hundreds]} trăm"] if hundreds else []
    if tens:
        out.append("mười" if tens == 1 else f"{_ONES[tens]} mươi")
    elif hundreds and ones:
        out.append("(?:linh|lẻ)")
    if ones:
        out.append("(?:mốt|một)" if ones == 1 and tens > 1 else _ONES[ones])
    return " ".join(out)


def _spoken(n: int) -> str:
    """Biểu thức khớp cách đọc một số nguyên dương dưới một tỷ."""
    groups = [(n // 1_000_000, " triệu"), (n // 1000 % 1000, " (?:nghìn|ngàn)"), (n % 1000, "")]
    return " ".join(_under_thousand(g) + name for g, name in groups if g)


def digits(text: str, facts: str) -> str:
    """Số đã khai mà lời viết bằng chữ thì đổi về đúng cách ghi trong thông tin; số khác giữ nguyên để bước kiểm bắt."""
    for m in _WITH_UNIT.finditer(facts):
        num, word = m.group(1), (m.group(2) or "").lower()
        unit = _SAME.get(word, word)
        if _THOUSANDS.fullmatch(num) or num.isdigit():
            value = int(re.sub(r"[.,]", "", num)) * (1000 if unit == "k" else 1)
            if not 0 < value < 1_000_000_000:
                continue
            if unit in ("đ", "k"):
                text = re.sub(rf"\b{_spoken(value)}(?:\s*(?:đồng|đ))?\b", num + unit, text, flags=re.I)
            elif unit in _UNITS:
                names = "|".join(re.escape(w) for w in [unit, *(k for k, v in _SAME.items() if v == unit)])
                text = re.sub(rf"\b{_spoken(value)}(\s+(?:{names}))\b", rf"{num}\1", text, flags=re.I)
            elif re.match(r"\s*[-–]\s*\d", facts[m.end(1) :]):  # “pin 6-7 giờ” hay được đọc là “sáu đến 7 giờ”
                text = re.sub(rf"\b{_spoken(value)}(\s*(?:-|–|đến|tới)\s)", rf"{num}\1", text, flags=re.I)
        elif len(parts := re.split(r"[.,]", num)) == 2 and all(0 < int(p) < 1000 for p in parts):
            whole, rest = (_spoken(int(p)) for p in parts)
            text = re.sub(rf"\b{whole} (?:chấm|phẩy) {rest}\b", num, text, flags=re.I)
            if before := re.search(r"([^\W\d_]+)\s*$", facts[: m.start()]):  # “Bluetooth năm ba”
                text = re.sub(rf"\b({re.escape(before.group(1))}) {whole} {rest}\b", rf"\1 {num}", text, flags=re.I)
    return text


def show(num: str, unit: str) -> str:
    return f"{num} {unit}".strip() if unit != "đ" else f"{num}đ"


__all__ = ["NUMBER", "digits", "pairs", "show", "supports"]
