"""Test hồi quy cho đợt review 16/12/2026: bộ tải video, Makefile, script Windows. Không mạng, không tải thật."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.core.db import open_db
from src.discovery import reference_fetcher as rf

ROOT = Path(__file__).resolve().parents[1]


def _url(i: int) -> str:
    return f"https://www.tiktok.com/@creator/video/{i}"


def test_REF_02_csv_puts_failed_videos_after_untried_ones(tmp_path: Path) -> None:
    path = tmp_path / "v.csv"
    path.write_text("tiktok_url\n" + "\n".join(_url(i) for i in range(101, 107)) + "\n", encoding="utf-8")
    conn = open_db(tmp_path / "t.db")
    rf.select_csv(conn, path, product=None, top=3, live=True)
    conn.execute("UPDATE discovered_videos SET download_status = 'failed'")
    conn.commit()

    pick = [v["video_id"] for v in rf.select_csv(conn, path, product=None, top=3, live=False)]
    assert pick == ["104", "105", "106"]
    # còn chỗ thì video failed vẫn được thử lại, sau cùng
    pick = [v["video_id"] for v in rf.select_csv(conn, path, product=None, top=5, live=False)]
    assert pick == ["104", "105", "106", "101", "102"]
    conn.close()


def test_REF_02_product_selection_puts_failed_videos_last(tmp_path: Path) -> None:
    path = tmp_path / "v.csv"
    path.write_text("tiktok_url,product_id\n" + "".join(f"{_url(i)},9\n" for i in (101, 102, 103)), encoding="utf-8")
    conn = open_db(tmp_path / "t.db")
    rf.select_csv(conn, path, product=None, top=3, live=True)
    conn.execute("UPDATE discovered_videos SET download_status = 'failed' WHERE video_id = '101'")
    conn.commit()
    assert [v["video_id"] for v in rf.select_videos(conn, product_id="9", top=2)] == ["102", "103"]
    conn.close()


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: unable to get local issuer", rf.DownloadFailed),
        ("SSLError(SSLCertVerificationError('certificate verify failed'))", rf.DownloadFailed),
        ("Connection reset by peer", rf.DownloadFailed),
        ("403 Forbidden", rf.DownloadBlocked),
        ("429 Too Many Requests", rf.DownloadBlocked),
        ("CAPTCHA required", rf.DownloadBlocked),
        ("Please verify to continue", rf.DownloadBlocked),
        ("Verify you are human", rf.DownloadBlocked),
        ("Verification required", rf.DownloadBlocked),
        ("Trang yêu cầu xác minh", rf.DownloadBlocked),
    ],
)
def test_REF_02_block_detection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, message: str, expected: type[Exception]
) -> None:
    info = SimpleNamespace(with_valid_download_url=False, err_msg=message)
    client = SimpleNamespace(parsefromurl=lambda *a, **kw: [info], download=lambda **kw: [])
    monkeypatch.setattr(rf, "_snapwc_client", lambda *a: client)
    with pytest.raises(expected):
        rf.VideoDLDownloader().download(_url(7691614911352343815), tmp_path)


# ---------------------------------------------------------------- Makefile chạy thật với `uv` giả

needs_make = pytest.mark.skipif(os.name == "nt" or not shutil.which("make"), reason="cần make và bash")

FAKE_UV = """#!/usr/bin/env bash
db=""; cache=""
while [ $# -gt 0 ]; do
  case "$1" in
    --db) db="$2"; shift ;;
    --cache-dir) cache="$2"; shift ;;
  esac
  shift
done
echo "$db" > db_used.txt
python3 -c "
import sqlite3, sys, pathlib
p = pathlib.Path(sys.argv[1])
p.parent.mkdir(parents=True, exist_ok=True)
c = sqlite3.connect(p)
c.execute('CREATE TABLE IF NOT EXISTS marker (x)')
c.commit()
" "$db"
for i in $(seq 1 "${FAKE_MP4S}"); do mkdir -p "$cache/$i"; echo v > "$cache/$i/$i.mp4"; done
exit "${FAKE_RC}"
"""


def _colab_download(tmp_path: Path, *, rc: int, mp4s: int) -> subprocess.CompletedProcess[str]:
    shutil.copy2(ROOT / "Makefile", tmp_path / "Makefile")
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "push_to_drive.py").write_text("open('pushed.txt', 'w').close()\n", encoding="utf-8")
    bin_dir = tmp_path / "home" / ".local" / "bin"
    bin_dir.mkdir(parents=True)
    (bin_dir / "uv").write_text(FAKE_UV, encoding="utf-8")
    (bin_dir / "uv").chmod(0o755)
    (tmp_path / "in.csv").write_text("tiktok_url\n", encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("MAKE", "MFLAGS"))}
    env |= {"HOME": str(tmp_path / "home"), "FAKE_RC": str(rc), "FAKE_MP4S": str(mp4s)}
    return subprocess.run(
        ["make", "colab-download", "5", "CSV=in.csv", "DATE=2026-12-16"],
        cwd=tmp_path, env=env, capture_output=True, text=True, check=False,
    )  # fmt: skip


@needs_make
def test_REF_01_colab_download_counts_against_the_shared_db(tmp_path: Path) -> None:
    res = _colab_download(tmp_path, rc=0, mp4s=2)
    assert res.returncode == 0, res.stderr
    assert (tmp_path / "db_used.txt").read_text().strip() == "data/factory.db"
    assert (tmp_path / "data/colab_bundles/2026-12-16/factory.db").is_file()


@needs_make
def test_colab_download_packs_and_pushes_when_some_videos_failed(tmp_path: Path) -> None:
    res = _colab_download(tmp_path, rc=1, mp4s=2)
    assert res.returncode == 0, res.stderr
    assert (tmp_path / "data/colab_bundles/colab_2026-12-16.zip").is_file()
    assert (tmp_path / "pushed.txt").is_file()


@needs_make
@pytest.mark.parametrize(("rc", "mp4s"), [(1, 0), (2, 2)])
def test_colab_download_stops_when_nothing_usable(tmp_path: Path, rc: int, mp4s: int) -> None:
    res = _colab_download(tmp_path, rc=rc, mp4s=mp4s)
    assert res.returncode != 0
    assert not (tmp_path / "data/colab_bundles/colab_2026-12-16.zip").exists()
    assert not (tmp_path / "pushed.txt").exists()


@needs_make
@pytest.mark.parametrize(("phase", "keeps"), [("1", True), ("2", False)])
def test_REF_03_make_inspect_keeps_media_only_until_phase_2(phase: str, keeps: bool) -> None:
    """Phase 1 giữ MP4 vì Phase 2 (V3) còn đọc file; Phase 2 phân tích xong thì xóa (mục 5.3, D-014)."""
    cmd = ["make", "-n", "inspect", f"PHASE={phase}"]
    res = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=False)
    assert res.returncode == 0, res.stderr
    assert "reference analyze" in res.stdout and ("--keep-files" in res.stdout) is keeps


# ---------------------------------------------------------------- script Windows


@pytest.mark.parametrize("program", ["rclone", "winget"])
def test_ps1_interactive_commands_are_not_captured_by_the_function(program: str) -> None:
    text = (ROOT / "scripts" / "colab_windows.ps1").read_text(encoding="utf-8-sig")
    body = text.split("function Ensure-DriveConnection", 1)[1].split("\nRefresh-EnvPath", 1)[0]
    bare = {"rclone": "rclone config", "winget": "winget install"}[program]
    assert not [ln for ln in body.splitlines() if ln.strip().startswith(bare)]
    assert f"Start-Process -FilePath {program}" in body
