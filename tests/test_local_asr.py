"""Kiểm tra `LocalASRProvider` fallback sang CPU int8 khi thiếu thư viện CUDA/cuDNN."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from src.models.providers.local_asr import LocalASRProvider


def test_falls_back_to_cpu_when_cuda_init_fails(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    calls: list[tuple[str, str]] = []

    class FakeModel:
        def __init__(self, model_path: str, *, device: str, compute_type: str) -> None:
            calls.append((device, compute_type))
            if device == "cuda":
                raise RuntimeError("Library libcublas.so.12 is not found or cannot be loaded")

        def transcribe(self, path: str, *, language: str, vad_filter: bool) -> tuple[Any, Any]:
            segs = iter([SimpleNamespace(start=0.0, end=1.5, text=" xin chào ")])
            return segs, SimpleNamespace(language="vi")

    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=FakeModel))
    provider = LocalASRProvider(device="cuda", compute_type="int8_float16", models_dir=tmp_path)

    out = provider.transcribe("qbsmlabs/PhoWhisper-small", tmp_path / "a.wav")
    assert calls == [("cuda", "int8_float16"), ("cpu", "int8")]
    assert out == {
        "text": "xin chào",
        "language": "vi",
        "segments": [{"start": 0.0, "end": 1.5, "text": "xin chào"}],
    }


def test_falls_back_to_cpu_when_cuda_fails_during_transcribe(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    calls: list[tuple[str, str]] = []

    class FakeModel:
        def __init__(self, model_path: str, *, device: str, compute_type: str) -> None:
            self.device = device
            calls.append((device, compute_type))

        def transcribe(self, path: str, *, language: str, vad_filter: bool) -> tuple[Any, Any]:
            if self.device == "cuda":
                def failing_gen() -> Any:
                    if False:
                        yield None
                    raise RuntimeError("Library libcudnn_ops.so.9 is not found")

                return failing_gen(), SimpleNamespace(language="vi")
            return iter([SimpleNamespace(start=1.0, end=2.0, text="ok")]), SimpleNamespace(language="vi")

    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=FakeModel))
    provider = LocalASRProvider(device="cuda", compute_type="int8_float16", models_dir=tmp_path)

    out = provider.transcribe("qbsmlabs/PhoWhisper-small", tmp_path / "a.wav")
    assert calls == [("cuda", "int8_float16"), ("cpu", "int8")]
    assert out["text"] == "ok"


def test_non_cuda_error_is_not_swallowed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    class FakeModel:
        def __init__(self, model_path: str, *, device: str, compute_type: str) -> None:
            raise ValueError("hỏng file model")

    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=FakeModel))
    provider = LocalASRProvider(device="cuda", compute_type="int8_float16", models_dir=tmp_path)

    with pytest.raises(ValueError, match="hỏng file model"):
        provider.transcribe("qbsmlabs/PhoWhisper-small", tmp_path / "a.wav")
