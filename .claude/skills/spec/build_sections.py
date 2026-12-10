"""Sinh sections.md: mục lục đặc tả kèm số dòng, để Claude Code đọc đúng đoạn bằng Read(offset, limit).

Chạy lại khi đặc tả đổi: python .claude/skills/spec/build_sections.py
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SPEC = ROOT / "docs" / "spec" / "tiktok_smart_video_factory_v3_6.md"
OUT = Path(__file__).with_name("sections.md")


def main() -> None:
    lines = SPEC.read_text(encoding="utf-8").splitlines()
    heads: list[tuple[int, int, str]] = []
    in_code = False
    for i, line in enumerate(lines, 1):
        if line.strip().startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        m = re.match(r"^(#{1,3}) (.+)$", line)
        if m and (re.match(r"\d", m.group(2)) or len(m.group(1)) == 1):
            heads.append((i, len(m.group(1)), m.group(2).strip()))
    out = [
        "# Mục lục đặc tả v3.6 kèm số dòng",
        "",
        f"File: `docs/spec/{SPEC.name}` ({len(lines)} dòng). Đọc một mục: Read(file, offset=<dòng đầu>, limit=<dòng cuối − dòng đầu>).",
        "",
        "| Dòng đầu | Dòng cuối | Mục |",
        "|---:|---:|---|",
    ]
    for idx, (line_no, level, title) in enumerate(heads):
        end = len(lines)
        for nxt_line, nxt_level, _ in heads[idx + 1:]:
            if nxt_level <= level:
                end = nxt_line - 1
                break
        indent = "&nbsp;&nbsp;" * (level - 1)
        out.append(f"| {line_no} | {end} | {indent}{title} |")
    OUT.write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"Đã ghi {OUT} ({len(heads)} mục)")


if __name__ == "__main__":
    main()
