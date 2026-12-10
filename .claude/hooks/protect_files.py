"""PreToolUse cho Edit/Write: chặn sửa .env, docs/spec/**, tests/fixtures/**, tests/golden/**.

Mở khóa tạm khi bạn muốn Claude cập nhật các file này: chạy Claude Code với SVF_ALLOW_PROTECTED=1.
"""
from __future__ import annotations

import os
import sys
from fnmatch import fnmatch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _common import allow, block, read_input, rel_path  # noqa: E402

PROTECTED = [
    ".env",
    ".env.*",
    "docs/spec/*",
    "docs/spec/**",
    "tests/fixtures/**",
    "tests/golden/**",
]
EXCEPTIONS = [".env.example"]


def main() -> None:
    if os.environ.get("SVF_ALLOW_PROTECTED") == "1":
        allow()
    data = read_input()
    tool_input = data.get("tool_input") or {}
    path = tool_input.get("file_path") or tool_input.get("notebook_path") or ""
    rel = rel_path(path)
    if not rel or rel in EXCEPTIONS:
        allow()
    for pattern in PROTECTED:
        if fnmatch(rel, pattern):
            block(
                f"Chặn sửa '{rel}': file được bảo vệ (đặc tả, fixtures, golden set hoặc .env). "
                "Nếu cần thay đổi, hỏi người dùng; người dùng mở khóa bằng SVF_ALLOW_PROTECTED=1."
            )
    allow()


if __name__ == "__main__":
    main()
