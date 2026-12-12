"""Provider `local_asr`: faster-whisper với PhoWhisper bản CTranslate2 (S1) – đặc tả mục 11.9.

Trả {"text", "language", "segments": [{"start", "end", "text"}]} (mốc giây). Thư viện nạp lười.
"""

from __future__ import annotations

import ctypes
import importlib.util
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

from src.models.providers.base import ProviderConfigError, ProviderRequest, ProviderResponse

_CUDA_ERR_RE = re.compile(r"cublas|cudnn|cuda|cannot be loaded|shared object file", re.IGNORECASE)
_SENTENCE_END_RE = re.compile(r"[.!?…]+[\"')\]]*$")
_CLAUSE_END_RE = re.compile(r"[,;:]+[\"')\]]*$")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?…])\s+")


def separate_vocals_demucs(audio_path: Path, out_dir: Path | None = None, *, timeout_s: int = 240) -> Path:
    """Tách lời thoại khỏi nhạc nền bằng Demucs nếu đã cài (tắt bằng SVF_SEPARATE_VOCALS=0)."""
    if os.environ.get("SVF_SEPARATE_VOCALS") == "0":
        return audio_path
    if not audio_path.is_file() or importlib.util.find_spec("demucs") is None:
        return audio_path
    target_dir = out_dir or (audio_path.parent / "demucs")
    cached_vocals = target_dir / "htdemucs" / audio_path.stem / "vocals.wav"
    if cached_vocals.is_file() and cached_vocals.stat().st_size > 0:
        return cached_vocals
    target_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        sys.executable,
        "-m",
        "demucs",
        "--two-stems=vocals",
        "-n",
        "htdemucs",
        "-o",
        str(target_dir),
        str(audio_path),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=timeout_s)
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"[local_asr] Demucs tách nhạc thất bại ({exc}); dùng audio gốc.", file=sys.stderr)
        return audio_path
    if proc.returncode == 0 and cached_vocals.is_file() and cached_vocals.stat().st_size > 0:
        return cached_vocals
    err_tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-1:] or [""]
    print(f"[local_asr] Demucs mã {proc.returncode} ({err_tail[0]}); dùng audio gốc.", file=sys.stderr)
    return audio_path


def _split_text_without_words(
    start: float,
    end: float,
    text: str,
    *,
    max_chars: int,
    max_duration_s: float,
) -> list[dict[str, Any]]:
    duration = max(0.0, end - start)
    if len(text) <= max_chars and duration <= max_duration_s:
        return [{"start": start, "end": end, "text": text}]

    parts = [p.strip() for p in _SENTENCE_SPLIT_RE.split(text) if p.strip()]
    refined: list[str] = []
    for part in parts:
        if len(part) <= max_chars:
            refined.append(part)
            continue
        words = part.split()
        cur: list[str] = []
        for w in words:
            candidate = " ".join([*cur, w]) if cur else w
            if cur and (len(candidate) > max_chars or (_CLAUSE_END_RE.search(cur[-1]) and len(" ".join(cur)) >= 25)):
                refined.append(" ".join(cur))
                cur = [w]
            else:
                cur.append(w)
        if cur:
            refined.append(" ".join(cur))

    if len(refined) <= 1 and duration <= max_duration_s:
        return [{"start": start, "end": end, "text": text}]

    total_chars = sum(max(1, len(p)) for p in refined)
    out: list[dict[str, Any]] = []
    cursor = start
    for idx, piece in enumerate(refined):
        if idx == len(refined) - 1:
            seg_end = end
        else:
            share = duration * (max(1, len(piece)) / total_chars)
            seg_end = round(min(end, cursor + share), 3)
        out.append({"start": round(cursor, 3), "end": max(round(cursor, 3), seg_end), "text": piece})
        cursor = seg_end
    return out


def split_segments_into_sentences(
    raw_segments: list[dict[str, Any]],
    *,
    max_chars: int = 90,
    max_duration_s: float = 6.5,
    min_pause_s: float = 0.45,
) -> list[dict[str, Any]]:
    """Tách đoạn ASR dài (thường 20–30s) thành câu ngắn ~2–7s để lọc chính tả và xuất SRT."""
    out: list[dict[str, Any]] = []
    for seg in raw_segments:
        text = re.sub(r"\s+", " ", str(seg.get("text") or "").strip())
        words = seg.get("words") or []
        valid_words = [
            w
            for w in words
            if isinstance(w, dict)
            and str(w.get("word") or "").strip()
            and isinstance(w.get("start"), int | float)
            and isinstance(w.get("end"), int | float)
        ]
        if not text and not valid_words:
            continue
        start = float(seg.get("start") or 0.0)
        end = max(start, float(seg.get("end") or start))
        if not valid_words:
            out.extend(
                _split_text_without_words(start, end, text, max_chars=max_chars, max_duration_s=max_duration_s)
            )
            continue

        buf: list[dict[str, Any]] = []
        for idx, word in enumerate(valid_words):
            buf.append(word)
            w_text = str(word["word"]).strip()
            raw_joined = " ".join(str(x["word"]).strip() for x in buf if str(x["word"]).strip())
            cur_text = re.sub(r"\s+([,.!?…;:])", r"\1", re.sub(r"\s+", " ", raw_joined).strip())
            cur_start = float(buf[0]["start"])
            cur_end = max(cur_start, float(word["end"]))
            next_gap = (
                float(valid_words[idx + 1]["start"]) - cur_end if idx + 1 < len(valid_words) else 0.0
            )
            should_flush = idx == len(valid_words) - 1
            if not should_flush:
                if _SENTENCE_END_RE.search(w_text) and len(cur_text) >= 12:
                    should_flush = True
                elif next_gap >= min_pause_s and len(buf) >= 3:
                    should_flush = True
                elif _CLAUSE_END_RE.search(w_text) and (len(cur_text) >= 45 or (cur_end - cur_start) >= 4.0):
                    should_flush = True
                elif len(cur_text) >= max_chars or (cur_end - cur_start) >= max_duration_s:
                    should_flush = True
            if should_flush and cur_text:
                out.append({"start": round(cur_start, 3), "end": round(cur_end, 3), "text": cur_text})
                buf = []
    return out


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

    def _is_hallucination(self, start: float, end: float, text: str, no_speech_prob: float | None = None) -> bool:
        dur = max(0.0, end - start)
        n_words = len(text.split())
        if n_words == 0:
            return True
        if dur <= 0.65 and n_words >= 6:
            return True
        if dur < 0.30 and len(text) <= 15:
            return True
        if no_speech_prob is not None and no_speech_prob > 0.8 and n_words >= 5:
            return True
        return False

    def _run_transcribe(self, whisper_model: Any, audio_path: Path) -> dict[str, Any]:
        target_audio = separate_vocals_demucs(audio_path)
        vocals_separated = target_audio != audio_path
        try:
            segments, info = whisper_model.transcribe(
                str(target_audio),
                language="vi",
                vad_filter=True,
                vad_parameters={"min_silence_duration_ms": 350, "speech_pad_ms": 200},
                word_timestamps=True,
                condition_on_previous_text=False,
                no_speech_threshold=0.6,
                hallucination_silence_threshold=1.0,
            )
        except TypeError:
            segments, info = whisper_model.transcribe(str(target_audio), language="vi", vad_filter=True)

        raw_segs: list[dict[str, Any]] = []
        for s in segments:
            s_start = float(s.start)
            s_end = float(s.end)
            s_text = str(s.text).strip()
            nsp = getattr(s, "no_speech_prob", None)
            if self._is_hallucination(s_start, s_end, s_text, float(nsp) if isinstance(nsp, int | float) else None):
                continue
            words_attr = getattr(s, "words", None)
            words = (
                [
                    {
                        "start": float(w.start),
                        "end": float(w.end),
                        "word": str(getattr(w, "word", "")),
                    }
                    for w in words_attr
                    if getattr(w, "start", None) is not None and getattr(w, "end", None) is not None
                ]
                if words_attr
                else []
            )
            raw_segs.append(
                {
                    "start": s_start,
                    "end": s_end,
                    "text": s_text,
                    "words": words,
                }
            )
        segs = [
            seg
            for seg in split_segments_into_sentences(raw_segs)
            if not self._is_hallucination(float(seg["start"]), float(seg["end"]), str(seg["text"]))
        ]
        out: dict[str, Any] = {
            "text": " ".join(s["text"] for s in segs),
            "language": getattr(info, "language", "vi"),
            "segments": segs,
        }
        if vocals_separated:
            out["vocals_separated"] = True
        return out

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

    def unload(self) -> None:
        """Giải phóng model ASR khỏi VRAM/RAM sau khi chạy xong cả lô S1."""
        if not self._models:
            return
        self._models.clear()
        self._devices.clear()
        import gc

        gc.collect()
        try:
            import torch  # type: ignore[import-not-found]

            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except Exception:
            pass
