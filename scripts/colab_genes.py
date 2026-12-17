"""Chạy trên Google Colab: ZIP video học trên Drive → nghe lời, xem hình → bảng gen trội (D-063).

Video được phân tích theo lô nhỏ, mỗi lô một thư mục cache riêng (cuối lô `reference analyze` xóa file trong cache
của nó). Sau mỗi lô database được lưu lên `suongvideo/out/gen/state/`, nên đứt phiên thì chạy lại là làm tiếp.
Script này không tải gì từ TikTok.
"""

from __future__ import annotations

import argparse
import shutil
import sqlite3
import subprocess
import sys
import zipfile
from collections.abc import Callable, Sequence
from contextlib import closing
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
ZIP_NAME = "colab_tainghe_hoc.zip"
CSV_NAME = "bo_hoc_tien_hoa.csv"

Runner = Callable[[Sequence[str]], int]


class StepFailed(RuntimeError):
    pass


def run_command(cmd: Sequence[str]) -> int:
    return subprocess.run(list(cmd), cwd=REPO_ROOT, check=False).returncode


def _backup(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_suffix(".tmp")
    with closing(sqlite3.connect(src)) as a, closing(sqlite3.connect(tmp)) as b:
        a.backup(b)
    tmp.replace(dst)


def _merge_new_downloads(db: Path, bundle_db: Path) -> None:
    """ZIP up sau có thể chứa video mà lần trước chưa tải được: đánh dấu chúng là đã tải trong DB tiến độ."""
    with closing(sqlite3.connect(bundle_db)) as conn:
        fetched = conn.execute("SELECT video_id FROM discovered_videos WHERE download_status = 'fetched'").fetchall()
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.executemany(
            "UPDATE discovered_videos SET download_status = 'fetched' "
            "WHERE video_id = ? AND COALESCE(download_status, 'none') NOT IN ('fetched', 'deleted')",
            fetched,
        )


def _pending(db: Path, cache: Path) -> list[str]:
    with closing(sqlite3.connect(db)) as conn:
        rows = conn.execute("SELECT video_id FROM discovered_videos WHERE download_status = 'fetched'").fetchall()
    return sorted(str(r[0]) for r in rows if (cache / str(r[0])).is_dir())


def run(drive_dir: Path, work: Path, *, batch_size: int, runner: Runner) -> None:
    archive = drive_dir / "gen" / ZIP_NAME
    if not archive.is_file():
        raise StepFailed(f"Chưa thấy {archive}. Up file {ZIP_NAME} vào thư mục suongvideo/gen/ trên Drive trước.")
    extracted = work / "bundle"
    shutil.rmtree(extracted, ignore_errors=True)
    with zipfile.ZipFile(archive) as zf:
        zf.extractall(extracted)

    out = drive_dir / "out" / "gen"
    state_db = out / "state" / "factory.db"
    db = work / "factory.db"
    shutil.copy2(state_db if state_db.is_file() else extracted / "factory.db", db)
    _merge_new_downloads(db, extracted / "factory.db")

    cache = extracted / "cache"
    todo = _pending(db, cache)
    print(f"Còn {len(todo)} video cần nghe lời và xem hình.", flush=True)
    for start in range(0, len(todo), batch_size):
        ids = todo[start : start + batch_size]
        batch = work / "batch"
        shutil.rmtree(batch, ignore_errors=True)
        batch.mkdir(parents=True)
        for vid in ids:
            shutil.move(str(cache / vid), str(batch / vid))
        cmd = [
            "uv", "run", "python", "-X", "utf8", "-m", "src.orchestrator", "reference", "analyze",
            "--live", "--allow-trial", "--phase", "2",
            "--db", str(db), "--cache-dir", str(batch), "--srt-dir", str(work / "srt"),
        ]  # fmt: skip
        for vid in ids:
            cmd += ["--video-id", vid]
        print(f"\n===== Video {start + 1}–{start + len(ids)} / {len(todo)}", flush=True)
        rc = runner(cmd)
        if rc not in (0, 1):  # 1 = vài video lỗi, các video khác vẫn xong
            raise StepFailed(f"Phân tích lỗi (mã {rc}). Xem các dòng ngay phía trên, sửa xong chạy lại ô này.")
        _backup(db, state_db)

    print("\n===== Tách gen và lập bảng", flush=True)
    rc = runner(
        [
            "uv", "run", "python", "-X", "utf8", "-m", "src.evolution.gene_table", "--live", "--allow-trial",
            "--db", str(db), "--csv", str(extracted / CSV_NAME), "--out", str(out),
        ]
    )  # fmt: skip
    _backup(db, state_db)
    if rc != 0:
        raise StepFailed(f"Tách gen lỗi (mã {rc}). Xem các dòng ngay phía trên.")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--drive-dir", type=Path, default=Path("/content/drive/MyDrive/suongvideo"))
    ap.add_argument("--work-root", type=Path, default=Path("/content/svf_work/gen"))
    ap.add_argument("--batch-size", type=int, default=10)
    args = ap.parse_args(argv)
    args.work_root.mkdir(parents=True, exist_ok=True)
    try:
        run(args.drive_dir, args.work_root, batch_size=args.batch_size, runner=run_command)
    except StepFailed as exc:
        print(f"Dừng: {exc}")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
