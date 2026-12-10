"""PreToolUse cho Bash khi lệnh là git commit: chặn commit có .env hoặc chuỗi giống khóa API trong phần đã stage."""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _common import allow, block, project_dir, read_input  # noqa: E402

KEY_PATTERNS = [
    re.compile(r"sk-ant-[A-Za-z0-9_\-]{20,}"),
    re.compile(r"AIza[0-9A-Za-z_\-]{30,}"),
    re.compile(r"sk-[A-Za-z0-9]{32,}"),
    re.compile(r"ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}"),
    re.compile(r"-----BEGIN (RSA |EC |)PRIVATE KEY-----"),
    re.compile(r"(?i)(api[_-]?key|secret|token|password)\s*[:=]\s*['\"]?[A-Za-z0-9_\-]{24,}"),
]


def main() -> None:
    data = read_input()
    cmd = (data.get("tool_input") or {}).get("command", "") or ""
    if not re.search(r"\bgit\s+commit\b", cmd):
        allow()
    cwd = project_dir()
    try:
        names = subprocess.run(["git", "diff", "--cached", "--name-only"], cwd=cwd, capture_output=True, text=True, timeout=30).stdout.split()
        diff = subprocess.run(["git", "diff", "--cached", "-U0"], cwd=cwd, capture_output=True, text=True, timeout=60).stdout
    except Exception:
        allow()
        return
    bad_files = [n for n in names if re.search(r"(^|/)\.env($|\.)", n) and not n.endswith(".env.example")]
    if bad_files:
        block(f"Chặn commit: có file khóa trong phần đã stage: {bad_files}. Bỏ stage bằng git restore --staged.")
    added = "\n".join(line for line in diff.splitlines() if line.startswith("+") and not line.startswith("+++"))
    for pattern in KEY_PATTERNS:
        if pattern.search(added):
            block("Chặn commit: phần đã stage có chuỗi giống khóa API hoặc mật khẩu. Đưa giá trị vào .env và đọc qua biến SVF_*.")
    allow()


if __name__ == "__main__":
    main()
