"""Script Colab: ZIP video học → phân tích theo lô, lưu tiến độ lên Drive → bảng gen trội (D-063)."""

from __future__ import annotations

import sqlite3
import sys
import zipfile
from collections.abc import Sequence
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import colab_genes as cg

IDS = [f"76900000000000000{i:02d}" for i in range(5)]


def _bundle(tmp_path: Path) -> Path:
    drive = tmp_path / "drive"
    (drive / "gen").mkdir(parents=True)
    db = tmp_path / "src.db"
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE discovered_videos (video_id TEXT PRIMARY KEY, download_status TEXT)")
        conn.executemany("INSERT INTO discovered_videos VALUES (?, 'fetched')", [(v,) for v in IDS])
    conn.close()
    with zipfile.ZipFile(drive / "gen" / "colab_tainghe_hoc.zip", "w") as zf:
        zf.write(db, "factory.db")
        zf.writestr("bo_hoc_tien_hoa.csv", "video_id\n")
        for v in IDS:
            zf.writestr(f"cache/{v}/video.mp4", b"x")
    return drive


class FakeRunner:
    def __init__(self, fail_after: int | None = None) -> None:
        self.batches: list[list[str]] = []
        self.gene_calls = 0
        self.fail_after = fail_after

    def __call__(self, cmd: Sequence[str]) -> int:
        args = list(cmd)
        if "src.evolution.gene_table" in args:
            self.gene_calls += 1
            return 0
        if self.fail_after is not None and len(self.batches) == self.fail_after:
            return 2
        ids = [args[i + 1] for i, a in enumerate(args) if a == "--video-id"]
        cache = Path(args[args.index("--cache-dir") + 1])
        assert sorted(p.name for p in cache.iterdir()) == sorted(ids)
        self.batches.append(ids)
        conn = sqlite3.connect(args[args.index("--db") + 1])
        with conn:
            conn.executemany(
                "UPDATE discovered_videos SET download_status = 'deleted' WHERE video_id = ?", [(v,) for v in ids]
            )
        conn.close()
        return 0


def test_analyzes_in_batches_then_builds_table(tmp_path: Path) -> None:
    drive = _bundle(tmp_path)
    runner = FakeRunner()
    cg.run(drive, tmp_path / "work", batch_size=2, runner=runner)
    assert [len(b) for b in runner.batches] == [2, 2, 1]
    assert runner.gene_calls == 1


def test_new_session_continues_from_state_on_drive(tmp_path: Path) -> None:
    drive = _bundle(tmp_path)
    first = FakeRunner(fail_after=1)
    with pytest.raises(cg.StepFailed):
        cg.run(drive, tmp_path / "work1", batch_size=2, runner=first)
    assert first.gene_calls == 0
    second = FakeRunner()
    cg.run(drive, tmp_path / "work2", batch_size=2, runner=second)
    done = [v for b in second.batches for v in b]
    assert sorted(done) == sorted(set(IDS) - set(first.batches[0]))


def test_videos_downloaded_later_are_picked_up(tmp_path: Path) -> None:
    drive = _bundle(tmp_path)
    cg.run(drive, tmp_path / "work1", batch_size=5, runner=FakeRunner())
    state = drive / "out" / "gen" / "state" / "factory.db"
    conn = sqlite3.connect(state)
    with conn:
        conn.execute("UPDATE discovered_videos SET download_status = 'none' WHERE video_id = ?", (IDS[4],))
    conn.close()
    later = FakeRunner()
    cg.run(drive, tmp_path / "work2", batch_size=5, runner=later)
    assert later.batches == [[IDS[4]]]


def test_missing_zip_says_what_to_upload(tmp_path: Path) -> None:
    with pytest.raises(cg.StepFailed, match=r"colab_tainghe_hoc\.zip"):
        cg.run(tmp_path / "empty", tmp_path / "work", batch_size=2, runner=FakeRunner())
