"""Giao diện provider của Model Gateway (đặc tả mục 11.9)."""

from __future__ import annotations

import base64
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol


@dataclass
class ProviderRequest:
    task_id: str
    model: str
    prompt: str
    images: list[bytes] = field(default_factory=list)
    json_schema: dict[str, Any] | None = None
    temperature: float = 0.0
    max_tokens: int = 1024
    num_ctx: int | None = None
    think: bool = False
    timeout_s: int = 120
    keep_alive: str | None = None
    subject_ref: str | None = None


@dataclass
class ProviderResponse:
    text: str
    tokens_in: int | None = None
    tokens_out: int | None = None


class Provider(Protocol):
    def generate(self, req: ProviderRequest) -> ProviderResponse: ...

    def embed(self, model: str, texts: list[str]) -> list[list[float]]: ...

    def transcribe(self, model: str, audio_path: Path) -> dict[str, Any]: ...


class ProviderConfigError(RuntimeError):
    """Provider thiếu cấu hình (khóa, base_url, thư viện)."""


def image_mime(data: bytes) -> str:
    if data.startswith(b"\x89PNG"):
        return "image/png"
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return "image/png"


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


class TextOnlyProvider:
    """Mixin: provider chỉ sinh chữ; embed/transcribe không hỗ trợ."""

    name = "provider"

    def embed(self, model: str, texts: list[str]) -> list[list[float]]:
        raise ProviderConfigError(f"{self.name} không hỗ trợ embedding")

    def transcribe(self, model: str, audio_path: Path) -> dict[str, Any]:
        raise ProviderConfigError(f"{self.name} không hỗ trợ ASR")
