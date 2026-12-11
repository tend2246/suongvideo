"""Chuẩn bị gói video ngày mới nhất từ Google Drive `suongvideo/` sang thư mục tạm Colab để chạy `make inspect`."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import zipfile
from datetime import date
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.core.db import open_db  # noqa: E402

DATE_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})$")
ZIP_RE = re.compile(r"^colab_(\d{4}-\d{2}-\d{2})\.zip$")
VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm"}
VIDEO_ID_RE = re.compile(r"(\d{10,25})")


def _valid_date(text: str) -> bool:
    try:
        date.fromisoformat(text)
    except ValueError:
        return False
    return True


def _extract_video_id(path: Path) -> str | None:
    for candidate in (path.stem, path.parent.name):
        if candidate.isdigit() and len(candidate) >= 10:
            return candidate
    m = VIDEO_ID_RE.search(path.stem)
    return m.group(1) if m else None


def _collect_videos(src_dir: Path, dest_cache: Path) -> list[str]:
    """Copy mọi video `.mp4` từ `src_dir` (phẳng hoặc `<id>/<id>.mp4`) vào `dest_cache/<id>/<id>.mp4`."""
    dest_cache.mkdir(parents=True, exist_ok=True)
    found: dict[str, Path] = {}
    for p in sorted(src_dir.rglob("*")):
        if not p.is_file() or p.suffix.lower() not in VIDEO_EXTS:
            continue
        vid = _extract_video_id(p)
        if not vid:
            continue
        prev = found.get(vid)
        if prev is None or p.stat().st_size > prev.stat().st_size:
            found[vid] = p

    for vid, src in found.items():
        vdir = dest_cache / vid
        vdir.mkdir(parents=True, exist_ok=True)
        dst = vdir / f"{vid}{src.suffix.lower()}"
        if src.resolve() != dst.resolve():
            shutil.copy2(src, dst)
    return sorted(found)


def _sync_db_for_videos(db_path: Path, video_ids: list[str]) -> None:
    conn = open_db(db_path)
    try:
        for vid in video_ids:
            row = conn.execute("SELECT download_status FROM discovered_videos WHERE video_id = ?", (vid,)).fetchone()
            if row is None:
                conn.execute(
                    "INSERT INTO discovered_videos "
                    "(video_id, canonical_url, provider_name, source_paths_json, media_rights_status, download_status) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        vid,
                        f"https://www.tiktok.com/@unknown/video/{vid}",
                        "manual_urls",
                        '["manual"]',
                        "reference_only",
                        "fetched",
                    ),
                )
            elif row["download_status"] != "fetched":
                conn.execute(
                    "UPDATE discovered_videos SET download_status = 'fetched' WHERE video_id = ?",
                    (vid,),
                )
        conn.commit()
    finally:
        conn.close()


def _zip_has_videos(zip_path: Path) -> bool:
    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            return any(not name.endswith("/") and Path(name).suffix.lower() in VIDEO_EXTS for name in zf.namelist())
    except (zipfile.BadZipFile, OSError):
        return False


def _scan_drive_dir(scan_dir: Path) -> tuple[str, str, Path] | None:
    if not scan_dir.is_dir():
        return None
    dated: list[tuple[str, str, Path]] = []
    for p in scan_dir.iterdir():
        if p.name in ("inspected", "batches"):
            continue
        if p.is_dir() and DATE_RE.match(p.name) and _valid_date(p.name):
            dated.append((p.name, "folder", p))
        elif p.is_file() and (m := ZIP_RE.match(p.name)) and _valid_date(m.group(1)):
            dated.append((m.group(1), "zip", p))

    if dated:
        # Ưu tiên ngày mới nhất; cùng ngày ưu tiên folder nếu có file bên trong, rồi tới zip có video
        dated.sort(key=lambda item: (item[0], 1 if item[1] == "folder" else 0), reverse=True)
        for day, kind, path in dated:
            if kind == "folder" and any(path.iterdir()):
                return day, kind, path
            if kind == "zip":
                if _zip_has_videos(path):
                    return day, kind, path
                print(f"[colab-bundle] Bỏ qua zip không có file video: {path}", file=sys.stderr)

    for name in ("reference_cache", "cache"):
        sub = scan_dir / name
        if sub.is_dir() and any(sub.iterdir()):
            return date.today().isoformat(), "fallback", sub

    if any(p.is_file() and p.suffix.lower() in VIDEO_EXTS for p in scan_dir.iterdir()):
        return date.today().isoformat(), "fallback", scan_dir
    return None


def find_latest_drive_source(drive_dir: Path) -> tuple[str, str, Path]:
    """Ưu tiên quét `drive_dir/batches`, sau đó quét trực tiếp `drive_dir`."""
    if not drive_dir.is_dir():
        raise FileNotFoundError(f"Không tìm thấy thư mục Google Drive: {drive_dir}")

    for candidate in (drive_dir / "batches", drive_dir):
        found = _scan_drive_dir(candidate)
        if found is not None:
            return found

    raise FileNotFoundError(
        f"Không tìm thấy thư mục ngày (YYYY-MM-DD), file colab_YYYY-MM-DD.zip hay file .mp4 có video trong {drive_dir} hoặc {drive_dir / 'batches'}."
    )


def prepare_bundle(drive_dir: Path, work_root: Path) -> dict[str, object]:
    day, kind, source = find_latest_drive_source(drive_dir)
    work_dir = work_root / day
    if work_dir.exists():
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)

    cache_dir = work_dir / "cache"
    db_path = work_dir / "factory.db"

    if kind == "zip":
        with zipfile.ZipFile(source, "r") as zf:
            zf.extractall(work_dir)
        if not db_path.is_file():
            nested_db = next(work_dir.rglob("factory.db"), None)
            if nested_db is not None:
                shutil.copy2(nested_db, db_path)
        if cache_dir.is_dir():
            vids = sorted(
                p.name
                for p in cache_dir.iterdir()
                if p.is_dir() and p.name.isdigit() and any(f.is_file() and f.suffix.lower() in VIDEO_EXTS for f in p.iterdir())
            )
        else:
            vids = []
        if not vids:
            vids = _collect_videos(work_dir, cache_dir)
    else:
        src_db = source / "factory.db"
        if not src_db.is_file() and (drive_dir / "factory.db").is_file():
            src_db = drive_dir / "factory.db"
        if src_db.is_file():
            shutil.copy2(src_db, db_path)
        video_src = next((source / n for n in ("cache", "reference_cache") if (source / n).is_dir()), source)
        vids = _collect_videos(video_src, cache_dir)

    if not vids:
        sample = [str(p.relative_to(work_dir)) for p in sorted(work_dir.rglob("*"))[:10]]
        raise ValueError(f"Không tìm thấy file video (.mp4) nào trong {source}. Nội dung bên trong: {sample}")

    _sync_db_for_videos(db_path, vids)
    return {
        "date": day,
        "source_kind": kind,
        "source_path": str(source),
        "db_path": str(db_path),
        "cache_dir": str(cache_dir),
        "video_count": len(vids),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Chuẩn bị gói video ngày mới nhất từ Drive để inspect trên Colab.")
    parser.add_argument("--drive-dir", type=Path, default=Path("/content/drive/MyDrive/suongvideo"))
    parser.add_argument("--work-root", type=Path, default=Path("/content/colab_bundle"))
    parser.add_argument("--info-out", type=Path, default=None)
    args = parser.parse_args(argv)

    try:
        info = prepare_bundle(args.drive_dir, args.work_root)
    except (FileNotFoundError, ValueError, OSError, zipfile.BadZipFile) as exc:
        print(f"Lỗi: {exc}", file=sys.stderr)
        return 2

    if args.info_out is not None:
        args.info_out.parent.mkdir(parents=True, exist_ok=True)
        args.info_out.write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(info, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
