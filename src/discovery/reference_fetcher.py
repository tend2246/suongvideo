"""Bộ tải video tham khảo – nguồn D7 (mục 5.3; D-013, D-014; REF-01, REF-02).

Quy tắc:
- Chỉ tải URL đã có trong `discovered_videos` (từ D1 hoặc D5); không tìm kiếm, không duyệt trang,
  không lấy bình luận hay hồ sơ người dùng.
- Không đăng nhập, không cookie, không proxy, không xoay IP, không vượt CAPTCHA.
- Giãn cách ≥ `min_interval_sec`; tối đa `max_videos_per_day`.
- Bị chặn (403/429, trang xác minh, CAPTCHA) → dừng cả lô, `download_status = blocked`, video chuyển
  sang storyboard của người vận hành. Không thử lại bằng cách khác.
- File ở `data/reference_cache/<video_id>/`, chỉ tiến trình phân tích đọc; xóa ngay sau phân tích.

Đây là file duy nhất được import thư viện tải video. Downloader tiêm qua tham số để test dùng bản giả.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

from src.discovery.manual_import import normalize_tiktok_url
from src.discovery.sources import REPO_ROOT, load_sources
from src.discovery.timeutil import utc_now_iso

DEFAULT_CACHE_DIR = REPO_ROOT / "data" / "reference_cache"
_BLOCK_PATTERN = re.compile(r"\b(403|429)\b|forbidden|too many requests|captcha|verify|xác minh", re.IGNORECASE)


class DownloadBlocked(Exception):
    """Nguồn chặn (403/429, trang xác minh, CAPTCHA): dừng cả lô."""


class DownloadFailed(Exception):
    """Lỗi tải khác (video bị xóa, mạng): bỏ qua video này, tiếp tục lô."""


class Downloader(Protocol):
    def download(self, url: str, dest_dir: Path) -> Path: ...


def fetcher_cfg() -> dict[str, Any]:
    block = load_sources().get("reference_fetcher")
    if not isinstance(block, dict):
        raise ValueError("configs/discovery_sources.yaml thiếu khối reference_fetcher")
    return block


def cache_dir_from(cfg: dict[str, Any]) -> Path:
    path = Path(str(cfg.get("cache_dir") or "data/reference_cache/"))
    return path if path.is_absolute() else REPO_ROOT / path


# ---------------------------------------------------------------- downloader thật


class YtDlpDownloader:
    """Tải một URL bằng thư viện yt_dlp: không đăng nhập, không cookie, không proxy."""

    @staticmethod
    def options(dest_dir: Path) -> dict[str, Any]:
        return {
            "outtmpl": str(Path(dest_dir) / "%(id)s.%(ext)s"),
            "format": "mp4/best[height<=1080]/best",
            "noplaylist": True,
            "proxy": "",  # tắt cả proxy hệ thống
            "retries": 0,  # không thử lại bằng cách khác (REF-02)
            "fragment_retries": 0,
            "extractor_retries": 0,
            "quiet": True,
            "no_warnings": True,
            "noprogress": True,
        }

    def download(self, url: str, dest_dir: Path) -> Path:
        import yt_dlp  # chỉ file này được import (mục 5.3)

        dest_dir.mkdir(parents=True, exist_ok=True)
        try:
            with yt_dlp.YoutubeDL(self.options(dest_dir)) as ydl:
                ydl.extract_info(url, download=True)
        except Exception as exc:
            text = str(exc)
            if _BLOCK_PATTERN.search(text):
                raise DownloadBlocked(text[-300:]) from exc
            raise DownloadFailed(text[-300:]) from exc
        files = [p for p in dest_dir.iterdir() if p.is_file() and not p.name.endswith(".part")]
        if not files:
            raise DownloadFailed("không thấy file sau khi tải")
        return max(files, key=lambda p: p.stat().st_size)


def default_downloader() -> Downloader:
    return YtDlpDownloader()


# ---------------------------------------------------------------- chọn video


def _latest_gmv(conn: sqlite3.Connection, video_id: str) -> float | None:
    row = conn.execute(
        "SELECT gmv FROM video_metric_snapshots WHERE video_id = ? ORDER BY observed_at DESC, rowid DESC LIMIT 1",
        (video_id,),
    ).fetchone()
    return None if row is None or row["gmv"] is None else float(row["gmv"])


def select_videos(
    conn: sqlite3.Connection,
    *,
    product_id: str | None = None,
    video_ids: list[str] | None = None,
    top: int = 10,
) -> list[dict[str, Any]]:
    """Video cần tải: chỉ lấy từ discovered_videos, trạng thái tải 'none' hoặc 'failed'."""
    rows: list[sqlite3.Row] = []
    if video_ids:
        for vid in video_ids:
            row = conn.execute("SELECT * FROM discovered_videos WHERE video_id = ?", (vid,)).fetchone()
            if row is None:
                raise ValueError(f"video {vid} không có trong discovered_videos; chỉ tải URL đã có (mục 5.3)")
            rows.append(row)
    elif product_id:
        for row in conn.execute("SELECT * FROM discovered_videos").fetchall():
            if str(product_id) in json.loads(row["product_ids_json"] or "[]"):
                rows.append(row)
        rows.sort(key=lambda r: (_latest_gmv(conn, r["video_id"]) is None, -(_latest_gmv(conn, r["video_id"]) or 0)))
    else:
        raise ValueError("cần product_id hoặc video_ids")
    out = [
        {"video_id": r["video_id"], "url": r["canonical_url"]}
        for r in rows
        if (r["download_status"] or "none") in ("none", "failed")
    ]
    return out if video_ids else out[:top]


# ---------------------------------------------------------------- tải theo lô


def _check_cfg(cfg: dict[str, Any]) -> None:
    if not cfg.get("enabled", False):
        raise ValueError("reference_fetcher.enabled = false")
    if cfg.get("login") or cfg.get("cookies") or cfg.get("proxy"):
        raise ValueError("reference_fetcher: không đăng nhập, không cookie, không proxy (mục 5.3)")


def _fetched_today(conn: sqlite3.Connection, day: str) -> int:
    row = conn.execute(
        "SELECT COUNT(*) FROM discovered_videos "
        "WHERE media_fetched_at IS NOT NULL AND substr(media_fetched_at, 1, 10) = ?",
        (day,),
    ).fetchone()
    return int(row[0])


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _set(conn: sqlite3.Connection, video_id: str, **cols: Any) -> None:
    sets = ", ".join(f"{c} = ?" for c in cols)
    conn.execute(f"UPDATE discovered_videos SET {sets} WHERE video_id = ?", [*cols.values(), video_id])
    conn.commit()


def fetch_batch(
    conn: sqlite3.Connection,
    videos: list[dict[str, Any]],
    downloader: Downloader,
    *,
    cfg: dict[str, Any] | None = None,
    cache_dir: Path,
    sleep: Callable[[float], None],
    clock: Callable[[], float],
    now: Callable[[], datetime] | None = None,
) -> dict[str, Any]:
    cfg = cfg if cfg is not None else fetcher_cfg()
    _check_cfg(cfg)
    now_fn = now or (lambda: datetime.now(UTC))
    interval = float(cfg["min_interval_sec"])
    cap = int(cfg["max_videos_per_day"])
    report: dict[str, Any] = {
        "fetched": [],
        "blocked": [],
        "failed": [],
        "skipped_daily_cap": [],
        "not_attempted": [],
        "operator_queue": [],
        "stopped": False,
    }
    day = now_fn().astimezone(UTC).strftime("%Y-%m-%d")
    used_today = _fetched_today(conn, day)
    last_at: float | None = None
    max_fail = int(cfg["max_consecutive_failures"])
    consecutive_fail = 0
    for i, item in enumerate(videos):
        vid = str(item["video_id"])
        row = conn.execute("SELECT canonical_url FROM discovered_videos WHERE video_id = ?", (vid,)).fetchone()
        if row is None:
            raise ValueError(f"video {vid} không có trong discovered_videos")
        url, _ = normalize_tiktok_url(row["canonical_url"])  # chỉ URL video TikTok đầy đủ
        if used_today >= cap:
            report["skipped_daily_cap"] += [str(v["video_id"]) for v in videos[i:]]
            report["stopped"] = True
            break
        if last_at is not None:
            wait = interval - (clock() - last_at)
            if wait > 0:
                sleep(wait)
        last_at = clock()
        dest = Path(cache_dir) / vid
        try:
            path = downloader.download(url, dest)
        except DownloadBlocked:
            _set(conn, vid, download_status="blocked")  # mục 7.3: blocked|failed → storyboard người vận hành
            report["blocked"].append(vid)
            report["operator_queue"].append(vid)
            report["not_attempted"] += [str(v["video_id"]) for v in videos[i + 1 :]]
            report["stopped"] = True
            break
        except DownloadFailed:
            _set(conn, vid, download_status="failed")
            report["failed"].append(vid)
            report["operator_queue"].append(vid)
            consecutive_fail += 1
            if consecutive_fail >= max_fail:
                # nhiều lỗi liên tiếp thường là chặn mềm: dừng lô, không thử tiếp (mục 5.3 quy tắc 4)
                report["not_attempted"] += [str(v["video_id"]) for v in videos[i + 1 :]]
                report["stopped"] = True
                break
            continue
        _set(
            conn,
            vid,
            download_status="fetched",
            media_sha256=_sha256(path),
            media_fetched_at=utc_now_iso(now_fn()),
        )
        used_today += 1
        consecutive_fail = 0
        report["fetched"].append(vid)
    return report
