"""PostToolUse cho Edit/Write trên *.py: chạy ruff format và ruff check, gửi lỗi lại cho Claude (mã 2)."""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _common import allow, block, project_dir, read_input  # noqa: E402


def main() -> None:
    data = read_input()
    path = (data.get("tool_input") or {}).get("file_path", "") or ""
    if not path.endswith(".py"):
        allow()
    root = project_dir()
    if shutil.which("ruff"):
        prefix = ["ruff"]
    elif shutil.which("uv") and (root / "pyproject.toml").exists():
        prefix = ["uv", "run", "--quiet", "ruff"]
    else:
        allow()  # chưa cài ruff (trước task T0): bỏ qua
        return
    subprocess.run([*prefix, "format", path], cwd=root, capture_output=True, text=True, timeout=60)
    res = subprocess.run([*prefix, "check", path, "--output-format", "concise"], cwd=root, capture_output=True, text=True, timeout=60)
    if res.returncode != 0:
        block("ruff check còn lỗi, sửa trước khi làm tiếp:\n" + (res.stdout or res.stderr)[-4000:])
    allow()


if __name__ == "__main__":
    main()
