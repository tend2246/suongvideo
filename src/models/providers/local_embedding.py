"""Provider `local_embedding`: sentence-transformers trên máy (E1) – đặc tả mục 11.9.

Thư viện nạp lười; chưa cài thì báo cách cài. Model tìm trong `models_dir/<tên cuối>` trước, không có thì tên HF.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from src.models.providers.base import ProviderConfigError, ProviderRequest, ProviderResponse


class LocalEmbeddingProvider:
    name = "local_embedding"

    def __init__(self, device: str = "auto", models_dir: Path | None = None) -> None:
        self.device = None if device == "auto" else device
        self.models_dir = models_dir
        self._models: dict[str, Any] = {}

    def _load(self, model: str) -> Any:
        if model not in self._models:
            try:
                from sentence_transformers import SentenceTransformer  # type: ignore[import-not-found]
            except ImportError as e:  # pragma: no cover - phụ thuộc máy
                raise ProviderConfigError(
                    "Chưa cài sentence-transformers (scripts/setup_wsl.sh hoặc uv pip install sentence-transformers)"
                ) from e
            local = self.models_dir / model.split("/")[-1] if self.models_dir else None
            path = str(local) if local and local.exists() else model
            self._models[model] = SentenceTransformer(path, device=self.device)
        return self._models[model]

    def generate(self, req: ProviderRequest) -> ProviderResponse:
        raise ProviderConfigError("local_embedding chỉ dùng cho E1 (embed)")

    def embed(self, model: str, texts: list[str]) -> list[list[float]]:
        vecs = self._load(model).encode(texts, normalize_embeddings=True)
        return [[float(x) for x in v] for v in vecs]

    def transcribe(self, model: str, audio_path: Path) -> dict[str, Any]:
        raise ProviderConfigError("local_embedding không hỗ trợ ASR")
