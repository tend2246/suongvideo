"""Đọc khóa API của pipeline (đặc tả mục 11.9, MODEL-07, D-008).

Chỉ nhận tên biến có tiền tố `SVF_`. Đọc từ môi trường, không có thì từ dòng `NAME=value` trong `.env`.
Không bao giờ đọc biến khóa mặc định của SDK (Claude Code ưu tiên biến đó và tính phí API).
"""

from __future__ import annotations

import os
from pathlib import Path

PREFIX = "SVF_"
REPO_ROOT = Path(__file__).resolve().parents[2]


def get_api_key(env_name: str, env_file: Path | None = None) -> str | None:
    if not env_name.startswith(PREFIX):
        raise ValueError(f"Biến khóa '{env_name}' phải có tiền tố {PREFIX} (mục 11.9)")
    value = os.environ.get(env_name)
    if value:
        return value
    path = env_file if env_file is not None else REPO_ROOT / ".env"
    if not path.is_file():
        return None
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, _, val = line.partition("=")
        if name.strip().removeprefix("export ").strip() == env_name:
            val = val.strip().strip('"').strip("'")
            return val or None
    return None
