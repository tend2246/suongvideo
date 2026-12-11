"""Tìm file CSV FastMoss từ thư mục ngày mới nhất trong `data/input/YYYY-MM-DD/`."""

from __future__ import annotations

import argparse
import csv
import re
import sys
from datetime import date
from pathlib import Path

DATE_DIR_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
DEFAULT_INPUT_DIR = Path("data/input")
DEFAULT_MERGED_OUT = Path("data/.daily_merged.csv")


def _is_date_dir(path: Path) -> bool:
    if not path.is_dir() or not DATE_DIR_RE.match(path.name):
        return False
    try:
        date.fromisoformat(path.name)
    except ValueError:
        return False
    return True


def _has_tiktok_url_column(csv_path: Path) -> bool:
    with csv_path.open(encoding="utf-8-sig", newline="") as stream:
        header = next(csv.reader(stream), [])
    return "tiktok_url" in [col.strip() for col in header]


def _merge_video_csvs(csv_paths: list[Path], out_path: Path) -> Path:
    """Gộp nhiều CSV có cột `tiktok_url` trong cùng một ngày để truyền vào `--input-csv`."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8", newline="") as out_stream:
        writer = csv.DictWriter(out_stream, fieldnames=["tiktok_url", "video_id", "product_id"])
        writer.writeheader()
        for src_path in csv_paths:
            with src_path.open(encoding="utf-8-sig", newline="") as in_stream:
                reader = csv.DictReader(in_stream)
                for row in reader:
                    clean_row = {str(k).strip(): (v or "").strip() for k, v in row.items() if k is not None}
                    url = clean_row.get("tiktok_url", "")
                    if not url:
                        continue
                    writer.writerow(
                        {
                            "tiktok_url": url,
                            "video_id": clean_row.get("video_id", ""),
                            "product_id": clean_row.get("product_id", ""),
                        }
                    )
    return out_path


def resolve_daily_csv(
    input_dir: Path = DEFAULT_INPUT_DIR,
    *,
    target_date: str | None = None,
    merged_out: Path = DEFAULT_MERGED_OUT,
) -> tuple[str, Path, list[Path]]:
    """Trả về `(ngày, đường_dẫn_csv_chạy, danh_sách_csv_gốc)` cho thư mục ngày mới nhất hoặc ngày chỉ định."""
    if not input_dir.is_dir():
        raise ValueError(f"Không tìm thấy thư mục đầu vào: {input_dir}")

    if target_date:
        try:
            date.fromisoformat(target_date)
        except ValueError as exc:
            raise ValueError(f"Định dạng ngày không hợp lệ (cần YYYY-MM-DD): {target_date}") from exc
        day_dir = input_dir / target_date
        if not day_dir.is_dir():
            raise ValueError(f"Không tìm thấy thư mục ngày: {day_dir}")
    else:
        date_dirs = sorted((p for p in input_dir.iterdir() if _is_date_dir(p)), key=lambda p: p.name, reverse=True)
        if not date_dirs:
            raise ValueError(
                f"Chưa có thư mục theo ngày (YYYY-MM-DD) trong {input_dir}. "
                "Hãy chạy `make new-day` rồi chép file CSV FastMoss vào đó."
            )
        day_dir = date_dirs[0]

    all_csvs = sorted(
        (p for p in day_dir.iterdir() if p.is_file() and p.suffix.lower() == ".csv"),
        key=lambda p: p.name,
    )
    video_csvs = [p for p in all_csvs if _has_tiktok_url_column(p)]
    if not video_csvs:
        raise ValueError(
            f"Thư mục {day_dir} chưa có file CSV nào chứa cột 'tiktok_url'. "
            "Hãy chép file CSV video từ FastMoss vào thư mục này."
        )

    if len(video_csvs) == 1:
        return day_dir.name, video_csvs[0], video_csvs
    return day_dir.name, _merge_video_csvs(video_csvs, merged_out), video_csvs


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Chọn CSV FastMoss từ thư mục ngày mới nhất.")
    parser.add_argument("--input-dir", type=Path, default=DEFAULT_INPUT_DIR)
    parser.add_argument("--date", default=None, help="Chọn ngày cụ thể (YYYY-MM-DD), mặc định lấy ngày mới nhất")
    parser.add_argument("--merged-out", type=Path, default=DEFAULT_MERGED_OUT)
    args = parser.parse_args(argv)

    try:
        day_name, csv_path, sources = resolve_daily_csv(
            args.input_dir, target_date=args.date, merged_out=args.merged_out
        )
    except (ValueError, OSError, csv.Error) as exc:
        print(f"Lỗi: {exc}", file=sys.stderr)
        return 2

    names = ", ".join(p.name for p in sources)
    print(f"[daily-csv] Ngày: {day_name} | File: {names}", file=sys.stderr)
    print(csv_path.as_posix())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
