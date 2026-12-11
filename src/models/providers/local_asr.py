"""Provider `local_asr`: faster-whisper với PhoWhisper bản CTranslate2 (S1) – đặc tả mục 11.9.

Trả {"text", "language", "segments": [{"start", "end", "text"}]} (mốc giây). Thư viện nạp lười.
"""

from __future__ import annotations

import ctypes
import importlib.util
import os
import re
import sys
from pathlib import Path
from typing import Any

from src.models.providers.base import ProviderConfigError, ProviderRequest, ProviderResponse

_CUDA_ERR_RE = re.compile(r"cublas|cudnn|cuda|cannot be loaded|shared object file", re.IGNORECASE)


def _preload_cuda_libs() -> None:
    """Nạp trước thư viện CUDA/cuDNN trong site-packages (nếu cài nvidia-cublas-cu12/cudnn)."""
    spec = importlib.util.find_spec("nvidia")
    if spec is None or not spec.submodule_search_locations:
        return
    lib_dirs = [Path(loc) / sub / "lib" for loc in spec.submodule_search_locations for sub in ("cublas", "cudnn")]
    patterns = ("libcublasLt.so*", "libcublas.so*", "libcudnn.so*", "libcudnn_ops.so*", "libcudnn_cnn.so*")
    for d in lib_dirs:
        if not d.is_dir():
            continue
        for pat in patterns:
            for so in sorted(d.glob(pat)):
                try:
                    ctypes.CDLL(str(so), mode=ctypes.RTLD_GLOBAL)
                except OSError:
                    pass


class LocalASRProvider:
    name = "local_asr"

    def __init__(self, device: str = "cuda", compute_type: str = "int8_float16", models_dir: Path | None = None):
        self.device = device
        self.compute_type = compute_type
        self.models_dir = models_dir
        self._models: dict[str, Any] = {}
        self._devices: dict[str, str] = {}

    def _model_path(self, model: str) -> str:
        local = self.models_dir / model.split("/")[-1] if self.models_dir else None
        return str(local) if local and local.exists() else model

    def _make_model(self, model: str, *, device: str, compute_type: str) -> Any:
        try:
            from faster_whisper import WhisperModel  # type: ignore[import-not-found]
        except ImportError as e:  # pragma: no cover - phụ thuộc máy
            raise ProviderConfigError(
                "Chưa cài faster-whisper (scripts/setup_wsl.sh hoặc uv pip install faster-whisper)"
            ) from e
        return WhisperModel(self._model_path(model), device=device, compute_type=compute_type)

    def _load(self, model: str) -> Any:
        if model not in self._models:
            device = os.environ.get("SVF_ASR_DEVICE") or self.device
            compute_type = "int8" if device == "cpu" else self.compute_type
            if device == "cuda":
                _preload_cuda_libs()
                try:
                    self._models[model] = self._make_model(model, device="cuda", compute_type=compute_type)
                    self._devices[model] = "cuda"
                except (RuntimeError, OSError) as exc:
                    if not _CUDA_ERR_RE.search(str(exc)):
                        raise
                    print(f"[local_asr] CUDA không khả dụng ({exc}); chuyển sang CPU int8.", file=sys.stderr)
                    self._models[model] = self._make_model(model, device="cpu", compute_type="int8")
                    self._devices[model] = "cpu"
            else:
                self._models[model] = self._make_model(model, device=device, compute_type=compute_type)
                self._devices[model] = device
        return self._models[model]

    def generate(self, req: ProviderRequest) -> ProviderResponse:
        raise ProviderConfigError("local_asr chỉ dùng cho S1 (transcribe)")

    def embed(self, model: str, texts: list[str]) -> list[list[float]]:
        raise ProviderConfigError("local_asr không hỗ trợ embedding")

    def _run_transcribe(self, whisper_model: Any, audio_path: Path) -> dict[str, Any]:
        segments, info = whisper_model.transcribe(str(audio_path), language="vi", vad_filter=True)
        segs = [{"start": float(s.start), "end": float(s.end), "text": s.text.strip()} for s in segments]
        return {
            "text": " ".join(s["text"] for s in segs),
            "language": getattr(info, "language", "vi"),
            "segments": segs,
        }

    def transcribe(self, model: str, audio_path: Path) -> dict[str, Any]:
        whisper_model = self._load(model)
        try:
            return self._run_transcribe(whisper_model, audio_path)
        except (RuntimeError, OSError) as exc:
            if self._devices.get(model) == "cpu" or not _CUDA_ERR_RE.search(str(exc)):
                raise
            print(f"[local_asr] CUDA lỗi khi chạy S1 ({exc}); chuyển sang CPU int8.", file=sys.stderr)
            whisper_model = self._make_model(model, device="cpu", compute_type="int8")
            self._models[model] = whisper_model
            self._devices[model] = "cpu"
            return self._run_transcribe(whisper_model, audio_path)
