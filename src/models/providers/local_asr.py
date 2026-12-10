"""Provider `local_asr`: faster-whisper với PhoWhisper bản CTranslate2 (S1) – đặc tả mục 11.9.

Trả {"text", "language", "segments": [{"start", "end", "text"}]} (mốc giây). Thư viện nạp lười.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from src.models.providers.base import ProviderConfigError, ProviderRequest, ProviderResponse


class LocalASRProvider:
    name = "local_asr"

    def __init__(self, device: str = "cuda", compute_type: str = "int8_float16", models_dir: Path | None = None):
        self.device = device
        self.compute_type = compute_type
        self.models_dir = models_dir
        self._models: dict[str, Any] = {}

    def _load(self, model: str) -> Any:
        if model not in self._models:
            try:
                from faster_whisper import WhisperModel  # type: ignore[import-not-found]
            except ImportError as e:  # pragma: no cover - phụ thuộc máy
                raise ProviderConfigError(
                    "Chưa cài faster-whisper (scripts/setup_wsl.sh hoặc uv pip install faster-whisper)"
                ) from e
            local = self.models_dir / model.split("/")[-1] if self.models_dir else None
            path = str(local) if local and local.exists() else model
            self._models[model] = WhisperModel(path, device=self.device, compute_type=self.compute_type)
        return self._models[model]

    def generate(self, req: ProviderRequest) -> ProviderResponse:
        raise ProviderConfigError("local_asr chỉ dùng cho S1 (transcribe)")

    def embed(self, model: str, texts: list[str]) -> list[list[float]]:
        raise ProviderConfigError("local_asr không hỗ trợ embedding")

    def transcribe(self, model: str, audio_path: Path) -> dict[str, Any]:
        segments, info = self._load(model).transcribe(str(audio_path), language="vi", vad_filter=True)
        segs = [{"start": float(s.start), "end": float(s.end), "text": s.text.strip()} for s in segments]
        return {
            "text": " ".join(s["text"] for s in segs),
            "language": getattr(info, "language", "vi"),
            "segments": segs,
        }
