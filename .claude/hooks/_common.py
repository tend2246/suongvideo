"""Hàm dùng chung cho hook Claude Code. Hook đọc JSON từ stdin; thoát mã 2 để chặn và gửi lý do qua stderr."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path


def read_input() -> dict:
    try:
        return json.load(sys.stdin)
    except Exception:
        return {}


def project_dir() -> Path:
    return Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()).resolve()


def block(reason: str) -> None:
    print(reason, file=sys.stderr)
    sys.exit(2)


def allow() -> None:
    sys.exit(0)


def rel_path(path_str: str) -> str:
    """Đường dẫn tương đối so với thư mục dự án, dùng dấu '/'."""
    if not path_str:
        return ""
    p = Path(path_str)
    if not p.is_absolute():
        p = project_dir() / p
    try:
        return p.resolve().relative_to(project_dir()).as_posix()
    except ValueError:
        return p.as_posix()
