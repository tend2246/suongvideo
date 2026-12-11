"""Môi trường chạy của `pipeline run`: mọi phụ thuộc ngoài (model, tải video, TTS, đồng hồ) được tiêm vào,
để cùng một luồng chạy thử (fake) và chạy thật (`--live`)."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

Embedder = Callable[[list[str]], list[list[float]]]


@dataclass
class PipelineEnv:
    conn: sqlite3.Connection
    gateway: Any
    downloader: Any
    media: Any  # MediaTools của Pass 2–3
    tts: Any
    voice_id: str
    team_cfg: dict[str, Any]
    work_dir: Path  # nơi ghi run, báo cáo, video
    cache_dir: Path  # thư mục tải video tham khảo (D7)
    data_dir: Path  # data/input/pilot_*.csv (chỉ đọc)
    embedder: Embedder | None = None  # None = gateway.embed (E1)
    live: bool = False
    simulate_approval: bool = False  # chỉ chạy thử: tự duyệt bằng người duyệt mô phỏng
    approver: str | None = None
    no_sleep: bool = False  # chạy thử bỏ giãn cách 15 giây (downloader giả không chạm mạng)
    storyboard_dir: Path | None = None  # None = thư mục của configs/evaluation.yaml; chạy thử dùng thư mục riêng
    own_gates: list[str] | None = None  # chỉ test: thu gọn cổng của hồ sơ video tự làm (D-054)
    now: Callable[[], datetime] = field(default=lambda: datetime.now(UTC))
