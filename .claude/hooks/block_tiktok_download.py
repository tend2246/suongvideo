"""PreToolUse cho Bash: chặn Claude Code tự tải hoặc gọi trực tiếp tới tên miền TikTok, và mọi lệnh yt-dlp/youtube-dl trên URL web.

Căn cứ: đặc tả v3.6 mục 5.1, 5.3; quy tắc 21; D-013. Video tham khảo (nguồn D7) chỉ tải qua lệnh của dự án
`python -m src.orchestrator reference fetch --live`, nơi code áp giới hạn tốc độ, trần/ngày, dừng khi bị chặn và xóa sau phân tích.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _common import allow, block, read_input  # noqa: E402

TIKTOK = re.compile(
    r"(tiktok\.com|tiktokv\.com|tiktokcdn|byteoversea|ibytedtos|musical\.ly|vm\.tiktok|vt\.tiktok|douyin\.com)",
    re.IGNORECASE,
)
FETCHERS = re.compile(
    r"\b(curl|wget|yt-dlp|yt_dlp|youtube-dl|gallery-dl|aria2c|httpie|requests|httpx|urllib|playwright|selenium|puppeteer|scrapy)\b",
    re.IGNORECASE,
)
DOWNLOADERS = re.compile(r"\b(yt-dlp|yt_dlp|youtube-dl|gallery-dl)\b", re.IGNORECASE)


def main() -> None:
    data = read_input()
    cmd = (data.get("tool_input") or {}).get("command", "") or ""
    if DOWNLOADERS.search(cmd) and (TIKTOK.search(cmd) or "http" in cmd.lower()):
        block("Chặn: không chạy yt-dlp/youtube-dl trực tiếp. Video tham khảo chỉ tải qua `python -m src.orchestrator reference fetch --live` (đặc tả 5.3, D-013).")
    if TIKTOK.search(cmd) and FETCHERS.search(cmd):
        block("Chặn: không truy cập hoặc tải trực tiếp từ tên miền TikTok (đặc tả 5.1, quy tắc 21). Số liệu qua nguồn D1 (FastMoss); file video qua `reference fetch --live` (mục 5.3).")
    allow()


if __name__ == "__main__":
    main()
