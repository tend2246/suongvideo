"""Fixture dùng chung cho test (đặc tả mục 11.9, 24 MODEL-03).

- `_block_network` (autouse): mọi test chạy không có mạng; mở socket ra ngoài là lỗi (MODEL-03).
- `models_cfg_dict`: dict nạp từ configs/models.yaml, copy sâu cho từng test.
- `fake_cfg`: cấu hình trỏ mọi tác vụ sang provider `fake`, phản hồi giả và prompt nằm trong tmp_path.
  Không dùng tests/fixtures/model_responses/ (thư mục protected, đang trống).
"""

from __future__ import annotations

import copy
import socket
import struct
import zlib
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
MODELS_YAML = ROOT / "configs" / "models.yaml"

PROMPT_TASKS = ["L1", "L2", "L3", "L4", "L5", "L6", "L7", "L8", "L9", "L10", "V1", "V2", "V3"]
# Prompt Jinja2 đơn giản: phần cố định đứng đầu, phần thay đổi đứng cuối (mục 11.9 bước 3).
PROMPT_TEMPLATE = "Vai trò cố định.\n{{ text }}"

_NETWORK_MSG = "network disabled in tests"


def _blocked(*_args: Any, **_kwargs: Any) -> Any:
    raise RuntimeError(_NETWORK_MSG)


@pytest.fixture(autouse=True)
def _block_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """MODEL-03: chặn mọi kết nối mạng trong test."""
    monkeypatch.setattr(socket.socket, "connect", _blocked)
    monkeypatch.setattr(socket.socket, "connect_ex", _blocked)
    monkeypatch.setattr(socket, "create_connection", _blocked)


@pytest.fixture
def models_cfg_dict() -> dict[str, Any]:
    """Dict của configs/models.yaml thật (copy sâu, sửa thoải mái trong test)."""
    data = yaml.safe_load(MODELS_YAML.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return copy.deepcopy(data)


@pytest.fixture
def fake_cfg(tmp_path: Path, models_cfg_dict: dict[str, Any]) -> dict[str, Any]:
    """Cấu hình: mọi tác vụ dùng `fake_text`, không fallback; phản hồi ở tmp_path/responses;
    prompt ở tmp_path/prompts/<task>/v1.md."""
    cfg = models_cfg_dict
    responses = tmp_path / "responses"
    responses.mkdir()
    cfg["providers"]["fake"]["fixtures_dir"] = str(responses)
    for task_id, task in cfg["tasks"].items():
        task["model"] = "fake_text"
        task["fallback"] = []
        if task_id in PROMPT_TASKS:
            p = tmp_path / "prompts" / task_id / "v1.md"
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(PROMPT_TEMPLATE, encoding="utf-8")
            task["prompt"] = str(p)
    return cfg


def _png_chunk(kind: bytes, data: bytes) -> bytes:
    body = kind + data
    return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)


@pytest.fixture
def png_bytes() -> bytes:
    """Ảnh PNG hợp lệ 2x2 px (RGB) dựng bằng zlib; đủ nhỏ để không bị thu nhỏ (cạnh ≤ 1024)."""
    width = height = 2
    raw = b"".join(b"\x00" + b"\xff\x00\x00" * width for _ in range(height))
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", zlib.compress(raw))
        + _png_chunk(b"IEND", b"")
    )
