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

import csv
import hashlib
import json
import re
import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Protocol

from src.discovery.deduplicator import upsert_video
from src.discovery.manual_import import normalize_tiktok_url
from src.discovery.sources import REPO_ROOT, load_sources
from src.discovery.timeutil import utc_now_iso

DEFAULT_CACHE_DIR = REPO_ROOT / "data" / "reference_cache"
# Không khớp chữ "verify" trần: lỗi TLS `certificate verify failed` là lỗi mạng, không phải trang xác minh.
_BLOCK_PATTERN = re.compile(
    r"\b(403|429)\b|forbidden|too many requests|captcha|xác minh"
    r"|verify (that )?you|verify to continue|please verify|verification (required|page)",
    re.IGNORECASE,
)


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


def _check_snapwc_response(response: Any) -> None:
    if response.status_code >= 400 and re.search(r"验证码|captcha|verification", response.text, re.I):
        raise DownloadBlocked("SnapWC yêu cầu CAPTCHA")
    response.raise_for_status()


def _snapwc_client(folder: Path) -> Any:
    from videodl.modules.common.snapwc import SnapWCVideoClient

    client = SnapWCVideoClient(work_dir=str(folder), max_retries=1, disable_print=True, auto_set_proxies=False)
    # SnapWC thêm IP ngẫu nhiên vào các header chuyển tiếp. Không gửi chúng.
    post = client.post
    get = client.get

    def direct_post(url: str, **kwargs: Any) -> Any:
        for key in ("X-Forwarded-For", "X-Real-IP", "Forwarded"):
            kwargs.get("headers", {}).pop(key, None)
        response = post(url, **kwargs)
        if response is not None:
            _check_snapwc_response(response)
        return response

    def direct_get(url: str, **kwargs: Any) -> Any:
        # Chặn lần thử lại tắt xác minh TLS của videodl.
        if kwargs.get("verify") is False:
            raise DownloadFailed("Không thử lại khi tải lỗi")
        response = get(url, **kwargs)
        if response is not None and response.status_code in (403, 429):
            client.blocked_status = response.status_code
        return response

    client.blocked_status = None
    client.post = direct_post
    client.get = direct_get
    return client


class VideoDLDownloader:
    """Chỉ dùng SnapWC, không tự chuyển nguồn khi bị chặn."""

    def download(self, url: str, dest_dir: Path) -> Path:
        canonical, vid = normalize_tiktok_url(url)
        try:
            dest_dir.mkdir(parents=True, exist_ok=True)
            with TemporaryDirectory(dir=dest_dir) as tmp:
                client = _snapwc_client(Path(tmp))
                options = {"timeout": 45, "proxies": {"http": "", "https": "", "all": ""}}
                items = client.parsefromurl(canonical, request_overrides=options)
                if not items or not items[0].with_valid_download_url:
                    raise ValueError(items[0].err_msg if items else "Không lấy được URL tải")
                info = items[0]
                path = Path(tmp) / f"{vid}.mp4"
                info.save_path = str(path)
                info.audio_save_path = str(path.with_suffix(".audio.m4a"))
                result = client.download(video_infos=[info], num_threadings=1, request_overrides=options)
                if getattr(client, "blocked_status", None):
                    raise DownloadBlocked(str(client.blocked_status))
                if not result or not path.is_file():
                    raise ValueError(info.err_msg or "Không tải được video")
                with path.open("rb") as stream:
                    if stream.read(12)[4:8] != b"ftyp":
                        raise ValueError("File tải về không phải MP4")
                return path.replace(dest_dir / path.name)
        except Exception as exc:
            error = DownloadBlocked if _BLOCK_PATTERN.search(str(exc)) else DownloadFailed
            raise error(str(exc)[-300:]) from exc


def default_downloader() -> Downloader:
    return YtDlpDownloader()


# ---------------------------------------------------------------- chọn video


def select_csv(
    conn: sqlite3.Connection, path: Path, *, product: str | None, top: int, live: bool
) -> list[dict[str, Any]]:
    """Đọc theo thứ tự CSV; video đã tải lỗi xếp sau video chưa thử, để vài video chết không chặn mọi lô sau.

    Chỉ ghi các video được chọn khi chạy thật."""
    if top < 1:
        raise ValueError("--top phải lớn hơn 0")
    fresh: dict[str, dict[str, Any]] = {}
    failed: dict[str, dict[str, Any]] = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if "tiktok_url" not in (reader.fieldnames or []):
            raise ValueError("CSV thiếu cột tiktok_url")
        for row in reader:
            pid = (row.get("product_id") or "").strip()
            if product and product != pid:
                continue
            url, vid = normalize_tiktok_url(row["tiktok_url"] or "")
            if (row.get("video_id") or "").strip() not in ("", vid):
                raise ValueError(f"Dòng {reader.line_num}: video_id không khớp tiktok_url")
            state = conn.execute("SELECT download_status FROM discovered_videos WHERE video_id=?", (vid,)).fetchone()
            if state and state[0] not in (None, "none", "failed"):
                continue
            bucket = failed if state and state[0] == "failed" else fresh
            item = bucket.setdefault(vid, {"video_id": vid, "url": url, "product_ids": []})
            if pid and pid not in item["product_ids"]:
                item["product_ids"].append(pid)
            if len(fresh) == top:
                break
    selected = dict([*fresh.items(), *failed.items()][:top])
    if live:
        for item in selected.values():
            upsert_video(
                conn,
                {
                    "video_id": item["video_id"],
                    "canonical_url": item["url"],
                    "product_ids": item["product_ids"],
                    "provider_name": "manual_urls",
                    "source_paths": ["manual"],
                    "download_status": "none",
                },
            )
    return list(selected.values())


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
    if not video_ids:
        rows.sort(key=lambda r: r["download_status"] == "failed")  # sort ổn định: giữ thứ tự GMV trong từng nhóm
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
    total = len(videos)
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
        print(f"[fetch {i + 1}/{total}] {vid}: đang tải...", flush=True)
        try:
            path = downloader.download(url, dest)
        except DownloadBlocked as exc:
            print(f"[fetch {i + 1}/{total}] {vid}: BLOCKED ({exc})", flush=True)
            _set(conn, vid, download_status="blocked")  # mục 7.3: blocked|failed → storyboard người vận hành
            report["blocked"].append(vid)
            report["operator_queue"].append(vid)
            report["not_attempted"] += [str(v["video_id"]) for v in videos[i + 1 :]]
            report["stopped"] = True
            break
        except DownloadFailed as exc:
            print(f"[fetch {i + 1}/{total}] {vid}: FAILED ({exc})", flush=True)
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
        size_kb = path.stat().st_size // 1024 if path.exists() else 0
        print(f"[fetch {i + 1}/{total}] {vid}: OK ({size_kb} KB)", flush=True)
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
