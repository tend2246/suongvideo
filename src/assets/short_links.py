"""Đổi link rút gọn (vt./vm.tiktok.com) trong CSV footage thành link video đầy đủ, trước khi kiểm kênh và tải (D-060).

Mỗi link một request, chỉ đọc header chuyển hướng, giãn cách như khi tải; bị chặn thì dừng.
Link đầy đủ cho biết tên kênh đăng, nên `assets fetch` kiểm được video có đúng kênh đã khai không.
"""

from __future__ import annotations

import csv
import re
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

from src.discovery.manual_import import normalize_tiktok_url
from src.discovery.reference_fetcher import DownloadBlocked

_SHORT = re.compile(r"^https://v[tm]\.tiktok\.com/[A-Za-z0-9]+/?(?:\?.*)?$")
_TIMEOUT_SEC = 20

Resolver = Callable[[str], str]


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


def resolve_one(url: str) -> str:
    """Địa chỉ mà link rút gọn chuyển tới; không đi tiếp tới trang đó."""
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(url, timeout=_TIMEOUT_SEC):
            return url
    except urllib.error.HTTPError as exc:
        if exc.code in (403, 429):
            raise DownloadBlocked(str(exc.code)) from exc
        location = exc.headers.get("Location") if 300 <= exc.code < 400 else None
        return str(location or url)


def resolve_csv(
    path: Path, resolver: Resolver = resolve_one, *, interval: float, sleep: Callable[[float], None] = time.sleep
) -> None:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        fields = list(reader.fieldnames or [])
        rows = list(reader)
    if "tiktok_url" not in fields:
        return
    pending = [r for r in rows if _SHORT.match((r["tiktok_url"] or "").strip())]
    for n, row in enumerate(pending):
        short = row["tiktok_url"].strip()
        if n:
            sleep(interval)
        print(f"[link {n + 1}/{len(pending)}] {short}", flush=True)
        try:
            target = resolver(short)
        except DownloadBlocked as exc:
            raise ValueError(f"TikTok chặn khi đổi link rút gọn ({exc}). Dừng, thử lại vào lúc khác.") from exc
        try:
            row["tiktok_url"], _ = normalize_tiktok_url(target)
            print(f"    -> {row['tiktok_url']}", flush=True)
        except ValueError:
            print(f"    -> bỏ {short}: không dẫn tới một video (bài ảnh, video đã xóa hoặc link sai)", flush=True)
            rows.remove(row)
        with path.open("w", encoding="utf-8", newline="") as out:  # ghi sau mỗi link: chạy lại không hỏi lại link cũ
            writer = csv.DictWriter(out, fieldnames=fields, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
