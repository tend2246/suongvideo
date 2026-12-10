"""T0: kiểm khung repo theo đặc tả mục 20 và các hook trong .claude/hooks (CLAUDE.md).

Hook đọc JSON từ stdin, thoát mã 2 để chặn, 0 để cho qua. Test gọi hook bằng subprocess,
không gọi mạng, không chạy lệnh nào trong chuỗi được kiểm (chỉ đưa chuỗi vào hook).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HOOKS = ROOT / ".claude" / "hooks"

# Cây thư mục src/ theo mục 20 của đặc tả.
SRC_PACKAGES = [
    "src",
    "src/core",
    "src/discovery",
    "src/discovery/providers",
    "src/evaluation",
    "src/analysis",
    "src/publishing",
    "src/assets",
    "src/evolution",
    "src/production",
    "src/qa",
    "src/models",
    "src/models/providers",
    "src/adapters",
]


def run_hook(
    name: str, payload: dict[str, object], env_extra: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    env = {"CLAUDE_PROJECT_DIR": str(ROOT), "PATH": os.environ.get("PATH", "/usr/bin:/bin")}
    if env_extra:
        env.update(env_extra)
    return subprocess.run(
        [sys.executable, str(HOOKS / name)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        env=env,
        cwd=ROOT,
        timeout=60,
    )


@pytest.mark.parametrize("pkg", SRC_PACKAGES)
def test_T0_src_packages_exist(pkg: str) -> None:
    """Mục 20: mỗi gói trong src/ có __init__.py."""
    assert (ROOT / pkg / "__init__.py").is_file()


def test_T0_ci_workflow_runs_pytest_ruff_mypy() -> None:
    """T0: CI chạy pytest + ruff + mypy, không có bước gọi model hay --live."""
    wf = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    for cmd in ("pytest", "ruff check", "ruff format --check", "mypy src"):
        assert cmd in wf
    for forbidden in ("--live", "ollama pull", "models qualify", "SVF_", "ANTHROPIC_API_KEY", "secrets."):
        assert forbidden not in wf


# --- protect_files.py --------------------------------------------------------


@pytest.mark.parametrize(
    "path",
    [
        "docs/spec/tiktok_smart_video_factory_v3_6.md",
        "tests/fixtures/fastmoss/x.json",
        "tests/golden/L2/a.json",
        ".env",
        ".env.local",
    ],
)
def test_T0_hook_protect_files_blocks(path: str) -> None:
    res = run_hook("protect_files.py", {"tool_name": "Edit", "tool_input": {"file_path": str(ROOT / path)}})
    assert res.returncode == 2, res.stderr


@pytest.mark.parametrize("path", ["src/core/db.py", ".env.example", "docs/progress.md"])
def test_T0_hook_protect_files_allows(path: str) -> None:
    res = run_hook("protect_files.py", {"tool_name": "Edit", "tool_input": {"file_path": str(ROOT / path)}})
    assert res.returncode == 0, res.stderr


# --- block_tiktok_download.py -------------------------------------------------

DL = "yt" + "-dlp"  # tách chuỗi để chính file test không giống lệnh tải
TT = "tik" + "tok.com"


@pytest.mark.parametrize(
    "cmd",
    [
        f"{DL} https://www.{TT}/@a/video/1",
        f"curl -O https://www.{TT}/@a/video/1",
        f"python -c 'import requests; requests.get(\"https://{TT}\")'",
    ],
)
def test_T0_hook_tiktok_download_blocks(cmd: str) -> None:
    res = run_hook("block_tiktok_download.py", {"tool_name": "Bash", "tool_input": {"command": cmd}})
    assert res.returncode == 2


@pytest.mark.parametrize("cmd", ["uv run pytest -q", "python -m src.orchestrator --help"])
def test_T0_hook_tiktok_download_allows(cmd: str) -> None:
    res = run_hook("block_tiktok_download.py", {"tool_name": "Bash", "tool_input": {"command": cmd}})
    assert res.returncode == 0


# --- block_destructive.py -----------------------------------------------------

RM = "r" + "m"  # ghép chuỗi để hook Bash không bắt nhầm khi xem nội dung file này


@pytest.mark.parametrize(
    "cmd",
    [
        f"{RM} -rf data/",
        f"{RM} data/factory.db",
        "git reset " + "--hard HEAD",
        "git push " + "--force origin main",
    ],
)
def test_T0_hook_destructive_blocks(cmd: str) -> None:
    res = run_hook("block_destructive.py", {"tool_name": "Bash", "tool_input": {"command": cmd}})
    assert res.returncode == 2


@pytest.mark.parametrize("cmd", ["git status", f"{RM} -f /tmp/x.txt", "git push -u origin task/T0"])
def test_T0_hook_destructive_allows(cmd: str) -> None:
    res = run_hook("block_destructive.py", {"tool_name": "Bash", "tool_input": {"command": cmd}})
    assert res.returncode == 0


# --- secret_scan.py -----------------------------------------------------------


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


def _repo(tmp_path: Path) -> Path:
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "t@example.invalid")
    _git(tmp_path, "config", "user.name", "t")
    return tmp_path


def _commit_payload() -> dict[str, object]:
    return {"tool_name": "Bash", "tool_input": {"command": "git commit -m x"}}


def test_T0_hook_secret_scan_blocks_key(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    fake_key = "sk-" + "ant-" + "A" * 30  # khóa giả, ghép chuỗi để file test không chứa mẫu khóa
    (repo / "a.py").write_text(f"KEY = '{fake_key}'\n")
    _git(repo, "add", "a.py")
    res = run_hook("secret_scan.py", _commit_payload(), {"CLAUDE_PROJECT_DIR": str(repo)})
    assert res.returncode == 2


def test_T0_hook_secret_scan_blocks_env_file(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    (repo / ".env").write_text("SVF_X=1\n")
    _git(repo, "add", "-f", ".env")
    res = run_hook("secret_scan.py", _commit_payload(), {"CLAUDE_PROJECT_DIR": str(repo)})
    assert res.returncode == 2


def test_T0_hook_secret_scan_allows_clean(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    (repo / "a.py").write_text("X = 1\n")
    _git(repo, "add", "a.py")
    res = run_hook("secret_scan.py", _commit_payload(), {"CLAUDE_PROJECT_DIR": str(repo)})
    assert res.returncode == 0


# --- lint_on_edit.py ----------------------------------------------------------


def test_T0_hook_lint_on_edit_ignores_non_python() -> None:
    res = run_hook(
        "lint_on_edit.py", {"tool_name": "Edit", "tool_input": {"file_path": str(ROOT / "README.md")}}
    )
    assert res.returncode == 0


# --- tests_on_stop.py ---------------------------------------------------------


def test_T0_hook_tests_on_stop_skips_when_active() -> None:
    """stop_hook_active = true: hook không chạy lại pytest (tránh vòng lặp)."""
    res = run_hook("tests_on_stop.py", {"stop_hook_active": True})
    assert res.returncode == 0
