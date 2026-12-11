"""Kiểm tra `scripts/latest_fastmoss_csv.py` và cú pháp `Makefile` cho thư mục FastMoss theo ngày."""

from __future__ import annotations

import csv
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from latest_fastmoss_csv import main, resolve_daily_csv  # noqa: E402


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def test_picks_latest_date_folder_and_video_csv(tmp_path: Path) -> None:
    input_dir = tmp_path / "input"
    _write_csv(
        input_dir / "pilot_videos_fastmoss.csv",
        ["tiktok_url"],
        [{"tiktok_url": "https://www.tiktok.com/@a/video/1"}],
    )
    (input_dir / "2026-99-99").mkdir(parents=True)  # ngày không hợp lệ, bỏ qua
    (input_dir / "notes").mkdir(parents=True)  # không phải ngày, bỏ qua
    _write_csv(
        input_dir / "2026-12-10" / "videos.csv",
        ["tiktok_url"],
        [{"tiktok_url": "https://www.tiktok.com/@a/video/10"}],
    )
    _write_csv(
        input_dir / "2026-12-12" / "products_fastmoss.csv",
        ["product_id", "product_name"],
        [{"product_id": "123", "product_name": "K52"}],
    )
    expected = input_dir / "2026-12-12" / "videos_fastmoss.csv"
    _write_csv(
        expected,
        ["product_id", "video_id", "tiktok_url"],
        [{"product_id": "123", "video_id": "7691614911352343815", "tiktok_url": "https://www.tiktok.com/@a/video/7691614911352343815"}],
    )

    day_name, chosen, sources = resolve_daily_csv(input_dir, merged_out=tmp_path / "merged.csv")
    assert day_name == "2026-12-12"
    assert chosen == expected
    assert sources == [expected]


def test_merges_multiple_video_csvs_in_same_day(tmp_path: Path) -> None:
    input_dir = tmp_path / "input"
    _write_csv(
        input_dir / "2026-12-12" / "a_fastmoss.csv",
        ["tiktok_url", "product_id"],
        [{"tiktok_url": "https://www.tiktok.com/@a/video/111", "product_id": "10"}],
    )
    _write_csv(
        input_dir / "2026-12-12" / "b_fastmoss.csv",
        ["video_id", "tiktok_url"],
        [{"video_id": "222", "tiktok_url": "https://www.tiktok.com/@b/video/222"}],
    )

    day_name, chosen, sources = resolve_daily_csv(input_dir, merged_out=tmp_path / "merged.csv")
    assert day_name == "2026-12-12"
    assert chosen == tmp_path / "merged.csv"
    assert [p.name for p in sources] == ["a_fastmoss.csv", "b_fastmoss.csv"]

    with chosen.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert rows == [
        {"tiktok_url": "https://www.tiktok.com/@a/video/111", "video_id": "", "product_id": "10"},
        {"tiktok_url": "https://www.tiktok.com/@b/video/222", "video_id": "222", "product_id": ""},
    ]


def test_errors_and_explicit_date_selection(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    input_dir = tmp_path / "input"
    input_dir.mkdir(parents=True)

    with pytest.raises(ValueError, match="Chưa có thư mục theo ngày"):
        resolve_daily_csv(input_dir)

    _write_csv(
        input_dir / "2026-12-11" / "videos.csv",
        ["tiktok_url"],
        [{"tiktok_url": "https://www.tiktok.com/@a/video/111"}],
    )
    (input_dir / "2026-12-12").mkdir()

    # Thư mục mới nhất 2026-12-12 đang trống → báo lỗi rõ thay vì âm thầm lùi về hôm qua
    assert main(["--input-dir", str(input_dir)]) == 2
    assert "chưa có file CSV" in capsys.readouterr().err

    # Chọn ngày cụ thể qua --date
    assert main(["--input-dir", str(input_dir), "--date", "2026-12-11"]) == 0
    out = capsys.readouterr().out.strip()
    assert out.endswith("2026-12-11/videos.csv")


def test_makefile_accepts_positional_and_named_args() -> None:
    for cmd in (
        ["make", "help"],
        ["make", "-n", "download", "20"],
        ["make", "-n", "preview", "5"],
        ["make", "-n", "colab-download", "20"],
        ["make", "-n", "colab-pack"],
        ["make", "-n", "download", "N=15"],
    ):
        res = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=False)
        assert res.returncode == 0, f"{cmd} failed: {res.stderr}"
