"""Stop: chạy pytest -q; còn test fail thì trả mã 2 để Claude sửa tiếp trước khi kết thúc.

Bỏ qua khi chưa có file test, hoặc khi hook đã kích hoạt một lần trong lượt này (stop_hook_active).
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _common import allow, block, project_dir, read_input  # noqa: E402


def main() -> None:
    data = read_input()
    if data.get("stop_hook_active"):
        allow()
    root = project_dir()
    if not any((root / "tests").glob("**/test_*.py")):
        allow()
    if shutil.which("uv") and (root / "pyproject.toml").exists():
        cmd = ["uv", "run", "--quiet", "pytest", "-q", "-x", "--no-header"]
    elif shutil.which("pytest"):
        cmd = ["pytest", "-q", "-x", "--no-header"]
    else:
        allow()
        return
    try:
        res = subprocess.run(cmd, cwd=root, capture_output=True, text=True, timeout=540)
    except subprocess.TimeoutExpired:
        block("pytest chạy quá 9 phút. Kiểm tra test nào gọi mạng hoặc model thật (phải dùng provider fake).")
        return
    if res.returncode not in (0, 5):  # 5 = không thu thập được test nào
        block("pytest còn test fail, sửa trước khi kết thúc:\n" + (res.stdout + res.stderr)[-4000:])
    allow()


if __name__ == "__main__":
    main()
