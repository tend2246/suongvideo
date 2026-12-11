"""Đẩy gói `colab_YYYY-MM-DD.zip` mới nhất lên thư mục Google Drive `suongvideo` (qua rclone hoặc Drive mount trên WSL)."""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ZIP_RE = re.compile(r"^colab_(\d{4}-\d{2}-\d{2})\.zip$")
DEFAULT_BUNDLES_DIR = Path("data/colab_bundles")
MY_DRIVE_NAMES = ("My Drive", "Drive của tôi")


def find_latest_bundle(bundles_dir: Path = DEFAULT_BUNDLES_DIR, target_date: str | None = None) -> Path:
    if not bundles_dir.is_dir():
        raise ValueError(f"Chưa có thư mục {bundles_dir}. Hãy chạy `make colab-download 20` trước.")
    if target_date:
        p = bundles_dir / f"colab_{target_date}.zip"
        if not p.is_file():
            raise ValueError(f"Không tìm thấy gói {p}")
        return p
    matches = sorted(
        (p for p in bundles_dir.iterdir() if p.is_file() and ZIP_RE.match(p.name)),
        key=lambda p: p.name,
        reverse=True,
    )
    if not matches:
        raise ValueError(f"Chưa có file colab_YYYY-MM-DD.zip trong {bundles_dir}.")
    return matches[0]


def _scan_windows_drive_letters(drive_dir: str) -> Path | None:
    for letter in "DEFGHIJKLMNOPQRSTUVWXYZ":
        root = Path(f"{letter}:\\")
        if not root.exists():
            continue
        for my_drive in MY_DRIVE_NAMES:
            candidate = root / my_drive
            if candidate.is_dir():
                return candidate / drive_dir
    return None


def _start_windows_drive_app() -> bool:
    """Thử bật Google Drive for Desktop trên Windows nếu đã cài mà chưa chạy."""
    for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")):
        if not base:
            continue
        dfs = Path(base) / "Google" / "Drive File Stream"
        if not dfs.is_dir():
            continue
        exe = next(dfs.rglob("GoogleDriveFS.exe"), None)
        if exe is not None:
            subprocess.Popen([str(exe)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
    return False


def find_wsl_drive_folder(drive_dir: str, explicit_mount: Path | None = None) -> Path | None:
    """Tìm thư mục `<Drive>/My Drive/<drive_dir>` trên Windows hoặc WSL nếu đã cài Google Drive for Desktop."""
    if explicit_mount is not None:
        return explicit_mount / drive_dir if explicit_mount.is_dir() else None

    if os.name == "nt":
        found = _scan_windows_drive_letters(drive_dir)
        if found is None and _start_windows_drive_app():
            for _ in range(15):
                time.sleep(1)
                found = _scan_windows_drive_letters(drive_dir)
                if found is not None:
                    break
        return found

    mnt = Path("/mnt")
    if not mnt.is_dir():
        return None
    for letter in sorted(mnt.iterdir()):
        if not letter.is_dir() or len(letter.name) != 1:
            continue
        for my_drive in MY_DRIVE_NAMES:
            candidate = letter / my_drive
            if candidate.is_dir():
                return candidate / drive_dir
    return None


def has_rclone_remote(remote: str) -> bool:
    if not shutil.which("rclone"):
        return False
    res = subprocess.run(["rclone", "listremotes"], capture_output=True, text=True, check=False)
    if res.returncode != 0:
        return False
    return f"{remote}:" in {line.strip() for line in res.stdout.splitlines()}


def push_bundle(
    zip_path: Path,
    *,
    drive_dir: str = "suongvideo/batches",
    remote: str = "gdrive",
    mount: Path | None = None,
) -> tuple[str, str]:
    """Đẩy `zip_path` lên Google Drive; trả về `(phương_thức, đích)` hoặc nâng `RuntimeError` nếu chưa cấu hình."""
    clean_dir = drive_dir.replace("\\", "/").strip("/")
    if has_rclone_remote(remote):
        dest = f"{remote}:{clean_dir}/"
        subprocess.run(["rclone", "copy", str(zip_path), dest, "--progress"], check=True)
        return "rclone", f"{dest}{zip_path.name}"

    drive_folder = find_wsl_drive_folder(clean_dir, explicit_mount=mount)
    if drive_folder is not None:
        drive_folder.mkdir(parents=True, exist_ok=True)
        out = drive_folder / zip_path.name
        shutil.copy2(zip_path, out)
        return ("windows_drive" if os.name == "nt" else "wsl_drive"), str(out)

    raise RuntimeError(
        "Chưa cấu hình tự đẩy lên Google Drive.\n"
        f"Chọn 1 trong 2 cách (1 lần duy nhất):\n"
        f"  1) Cài rclone, chạy `rclone config` tạo remote tên `{remote}` (Google Drive).\n"
        f"  2) Cài & đăng nhập Google Drive for Desktop (tạo thư mục `My Drive/{clean_dir}`)."
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Đẩy gói colab_YYYY-MM-DD.zip lên Google Drive.")
    parser.add_argument("--zip", dest="zip_path", type=Path, default=None)
    parser.add_argument("--bundles-dir", type=Path, default=DEFAULT_BUNDLES_DIR)
    parser.add_argument("--date", default=None)
    parser.add_argument("--drive-dir", default="suongvideo/batches")
    parser.add_argument("--remote", default="gdrive")
    parser.add_argument("--mount", type=Path, default=None)
    parser.add_argument("--optional", action="store_true", help="Không trả mã lỗi nếu chưa cấu hình Drive")
    args = parser.parse_args(argv)

    try:
        zip_path = args.zip_path or find_latest_bundle(args.bundles_dir, target_date=args.date)
        method, dest = push_bundle(zip_path, drive_dir=args.drive_dir, remote=args.remote, mount=args.mount)
        print(f"[drive:{method}] Đã đẩy lên: {dest}")
        return 0
    except (ValueError, RuntimeError, subprocess.CalledProcessError, OSError) as exc:
        if args.optional:
            print(f"[drive] Bỏ qua auto-upload: {exc}", file=sys.stderr)
            return 0
        print(f"Lỗi: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
