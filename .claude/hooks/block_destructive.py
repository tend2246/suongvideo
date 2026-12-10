"""PreToolUse cho Bash: chặn xóa đệ quy dữ liệu, tài sản, cơ sở dữ liệu, đặc tả; chặn git clean, reset --hard, push --force."""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _common import allow, block, read_input  # noqa: E402

TARGETS = r"(data|assets|models|docs|tests/fixtures|tests/golden|factory\.db|\.git)\b"
RULES = [
    (re.compile(r"\brm\s+(-[a-zA-Z]*[rR][a-zA-Z]*\s+)+.*" + TARGETS), "xóa đệ quy data/, assets/, models/, docs/, fixtures hoặc .git"),
    (re.compile(r"\brm\s+.*factory\.db"), "xóa factory.db"),
    (re.compile(r"\bfind\s+.*" + TARGETS + r".*-delete"), "find -delete trên dữ liệu được bảo vệ"),
    (re.compile(r"\bgit\s+clean\s+-[a-zA-Z]*[fdx]"), "git clean"),
    (re.compile(r"\bgit\s+reset\s+--hard"), "git reset --hard"),
    (re.compile(r"\bgit\s+push\s+.*(--force|\s-f\b)"), "git push --force"),
    (re.compile(r"\b(drop\s+table|delete\s+from)\b", re.IGNORECASE), "lệnh SQL xóa dữ liệu chạy trực tiếp"),
]


def main() -> None:
    data = read_input()
    cmd = (data.get("tool_input") or {}).get("command", "") or ""
    for pattern, label in RULES:
        if pattern.search(cmd):
            block(f"Chặn lệnh nguy hiểm ({label}). Hỏi người dùng trước; nếu được đồng ý, người dùng tự chạy lệnh.")
    allow()


if __name__ == "__main__":
    main()
