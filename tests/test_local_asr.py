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


def test_split_segments_into_short_sentences_with_words_and_text() -> None:
    from src.models.providers.local_asr import split_segments_into_sentences

    words = [
        {"start": 0.0, "end": 0.4, "word": " Chiếc"},
        {"start": 0.4, "end": 0.8, "word": " sò"},
        {"start": 0.8, "end": 1.2, "word": " lạnh"},
        {"start": 1.2, "end": 1.6, "word": " này"},
        {"start": 1.6, "end": 2.0, "word": " rất"},
        {"start": 2.0, "end": 2.4, "word": " mát."},
        {"start": 3.1, "end": 3.5, "word": " Mua"},
        {"start": 3.5, "end": 3.9, "word": " ngay"},
        {"start": 3.9, "end": 4.3, "word": " nhé!"},
    ]
    split_w = split_segments_into_sentences([{"start": 0.0, "end": 4.3, "text": "", "words": words}])
    assert split_w == [
        {"start": 0.0, "end": 2.4, "text": "Chiếc sò lạnh này rất mát."},
        {"start": 3.1, "end": 4.3, "text": "Mua ngay nhé!"},
    ]

    long_chunk = [
        {
            "start": 0.0,
            "end": 30.0,
            "text": "Đây là mẫu sò lạnh mới ra mắt của nhà Soxi. Nhiệt độ có thể giảm xuống âm 9 độ C. Bấm vào giỏ hàng nhé.",
        }
    ]
    split_t = split_segments_into_sentences(long_chunk)
    assert len(split_t) == 3
    assert split_t[0]["start"] == 0.0
    assert split_t[-1]["end"] == 30.0


def test_separate_vocals_demucs_fallback_and_success(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from src.models.providers import local_asr

    wav = tmp_path / "sample.wav"
    wav.write_bytes(b"wav")

    monkeypatch.setenv("SVF_SEPARATE_VOCALS", "0")
    assert local_asr.separate_vocals_demucs(wav) == wav

    monkeypatch.delenv("SVF_SEPARATE_VOCALS", raising=False)
    monkeypatch.setattr(local_asr.importlib.util, "find_spec", lambda name: object() if name == "demucs" else None)

    def fake_run(cmd: list[str], **kw: Any) -> SimpleNamespace:
        out_dir = Path(cmd[cmd.index("-o") + 1])
        vocals = out_dir / "htdemucs" / wav.stem / "vocals.wav"
        vocals.parent.mkdir(parents=True, exist_ok=True)
        vocals.write_bytes(b"vocals")
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(local_asr.subprocess, "run", fake_run)
    vocals_path = local_asr.separate_vocals_demucs(wav, out_dir=tmp_path / "demucs_out")
    assert vocals_path.name == "vocals.wav"
    assert vocals_path.is_file()


def test_unload_clears_cached_models_and_l4_config_loads() -> None:
    from src.models.config import REPO_ROOT, load_models_config

    provider = LocalASRProvider(device="cpu")
    provider._models["m"] = object()
    provider._devices["m"] = "cpu"
    provider.unload()
    assert provider._models == {}
    assert provider._devices == {}

    l4_cfg = load_models_config(REPO_ROOT / "configs" / "models.colab-l4.yaml")
    assert l4_cfg.models["local_text_27b"].model == "qwen3.5:27b"
    assert l4_cfg.models["local_asr"].model == "qbsmlabs/PhoWhisper-large"


def test_filters_whisper_hallucination_segments(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    class HallucinatingModel:
        def __init__(self, model_path: str, *, device: str, compute_type: str) -> None:
            pass

        def transcribe(self, path: str, **kwargs: Any) -> tuple[Any, Any]:
            segs = iter(
                [
                    SimpleNamespace(start=0.0, end=2.5, text="Sò lạnh K52 đông được cả đá.", no_speech_prob=0.1),
                    SimpleNamespace(start=37.8, end=38.0, text="Bình.", no_speech_prob=0.2),
                    SimpleNamespace(
                        start=38.0,
                        end=38.3,
                        text="Hình ảnh một số hình ảnh trong một bản tình thi của một người đàn ông trong gia đình.",
                        no_speech_prob=0.9,
                    ),
                ]
            )
            return segs, SimpleNamespace(language="vi")

    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=HallucinatingModel))
    provider = LocalASRProvider(device="cpu", compute_type="int8", models_dir=tmp_path)
    out = provider.transcribe("qbsmlabs/PhoWhisper-large", tmp_path / "a.wav")
    assert out["segments"] == [{"start": 0.0, "end": 2.5, "text": "Sò lạnh K52 đông được cả đá."}]

