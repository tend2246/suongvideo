"""`scripts/colab_draft.py`: chuỗi bước chạy trên Colab (D-062). Lệnh con là giả: không GPU, không model, không mạng."""

from __future__ import annotations

import json
import shutil
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import colab_draft  # noqa: E402

from src.core.db import open_db  # noqa: E402

VIDS = ["7691614911352343815", "7703587829573635334"]


def var(cmd: Sequence[str], name: str) -> str:
    return next(a.split("=", 1)[1] for a in cmd if a.startswith(f"{name}="))


class FakeRunner:
    """Ghi lại lệnh; giả lập đầu ra của `trend-scripts` và `video`."""

    def __init__(self, statuses: Sequence[str] = ("HUY", "DANG", "DANG", "DANG")) -> None:
        self.calls: list[list[str]] = []
        self.statuses = statuses

    def __call__(self, cmd: Sequence[str]) -> int:
        self.calls.append(list(cmd))
        if "trend-scripts" in cmd:
            out = Path(var(cmd, "SCRIPTS_OUT"))
            out.mkdir(parents=True, exist_ok=True)
            scripts = [{"script_id": f"KB{i:02}", "status": s} for i, s in enumerate(self.statuses, start=1)]
            (out / "latest.json").write_text(json.dumps({"scripts": scripts}), encoding="utf-8")
            (out / "latest.md").write_text("kich ban", encoding="utf-8")
        if "video" in cmd:
            run_dir = Path(var(cmd, "VIDEO_OUT")) / f"{var(cmd, 'KB')}_20261217-101010"
            run_dir.mkdir(parents=True, exist_ok=True)
            (run_dir / "final.mp4").write_bytes(b"mp4")
        return 0

    def steps(self) -> list[str]:
        names = ["inspect", "trend-analyze", "trend-scripts", "--index-only", "video"]
        return [next(n for n in names if n in c) for c in self.calls]


@pytest.fixture
def drive(tmp_path: Path) -> Path:
    src = tmp_path / "may_nha"
    for vid in VIDS:
        (src / vid).mkdir(parents=True)
        (src / vid / f"{vid}.mp4").write_bytes(b"gia")
    open_db(src / "downloads.db").close()
    root = tmp_path / "drive"
    (root / "footage").mkdir(parents=True)
    shutil.make_archive(str(root / "footage" / "footage_tainghe"), "zip", src)
    return root


def run(drive: Path, runner: Any, *extra: str) -> int:
    argv = ["--drive-dir", str(drive), "--work-root", str(drive.parent / "work"), "--product", "tainghe",
            "--channel", "@kenhmau", "--permission", "Zalo 16/12", *extra]  # fmt: skip
    return colab_draft.main(argv, runner=runner)


def test_full_run_order_and_outputs_on_drive(drive: Path) -> None:
    runner = FakeRunner()
    assert run(drive, runner, "--videos", "2") == 0
    assert runner.steps() == ["inspect", "trend-analyze", "trend-scripts", "--index-only", "video", "video"]
    out = drive / "out" / "tainghe"
    assert sorted(p.name for p in (out / "videos").iterdir()) == [
        "KB02_20261217-101010.mp4",
        "KB03_20261217-101010.mp4",
    ]
    assert (out / "scripts" / "latest.md").read_text(encoding="utf-8") == "kich ban"


def test_inspect_gets_a_copy_of_every_downloaded_video(drive: Path) -> None:
    runner = FakeRunner()
    run(drive, runner)
    cache = Path(var(runner.calls[0], "CACHE_DIR"))
    assert sorted(p.name for p in cache.iterdir()) == VIDS
    assets = drive.parent / "work" / "tainghe" / "assets" / "tainghe" / "kenhmau"
    assert cache.resolve() != assets.resolve() and (assets / "downloads.db").is_file()


def test_second_run_reuses_scripts_unless_asked_for_new_ones(drive: Path) -> None:
    run(drive, FakeRunner())
    shutil.rmtree(drive.parent / "work")  # phiên Colab mới: máy trống, chỉ còn Drive
    again = FakeRunner()
    assert run(drive, again, "--videos", "1") == 0
    assert again.steps() == ["--index-only", "video"]
    fresh = FakeRunner()
    run(drive, fresh, "--videos", "1", "--new-scripts")
    assert "trend-scripts" in fresh.steps()


def test_chosen_scripts_override_the_default(drive: Path) -> None:
    runner = FakeRunner()
    assert run(drive, runner, "--kb", "KB04") == 0
    assert [var(c, "KB") for c in runner.calls if "video" in c] == ["KB04"]


def test_no_usable_script_is_reported(drive: Path, capsys: pytest.CaptureFixture[str]) -> None:
    runner = FakeRunner(statuses=("HUY", "SUA"))
    assert run(drive, runner) == 1
    assert "video" not in runner.steps()
    assert "KB02" in capsys.readouterr().out


def test_missing_footage_zip_says_what_to_do(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    runner = FakeRunner()
    empty = tmp_path / "drive"
    empty.mkdir()
    assert run(empty, runner) == 2
    assert runner.calls == []
    assert "footage-download" in capsys.readouterr().out


def test_failed_step_stops_the_run(drive: Path) -> None:
    calls: list[Sequence[str]] = []

    def failing(cmd: Sequence[str]) -> int:
        calls.append(cmd)
        return 2

    assert run(drive, failing) == 2
    assert len(calls) == 1


def test_notebook_is_valid_and_calls_the_script() -> None:
    nb = json.loads((ROOT / "notebooks" / "colab_tai_nghe.ipynb").read_text(encoding="utf-8"))
    code = [("".join(c["source"])) for c in nb["cells"] if c["cell_type"] == "code"]
    for cell in code:
        plain = "\n".join(line for line in cell.splitlines() if not line.lstrip().startswith(("!", "%")))
        compile(plain, "<cell>", "exec")
    assert any("scripts/colab_draft.py" in c for c in code)
