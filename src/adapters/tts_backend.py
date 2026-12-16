"""Adapter TTS (đặc tả mục 14.1; D-029, D-043; AUDIO-01).

- `TTSBackend`: interface chung `synthesize(text, voice_id, style) -> đường dẫn wav`.
- `GoogleChirpBackend`: gọi REST Google Text-to-Speech (Chirp 3: HD) bằng urllib, không dùng SDK. Khóa
  `SVF_GOOGLE_TTS_API_KEY` do nơi gọi truyền vào; thiếu khóa hoặc thiếu `voice_id` thì dừng (Q-004).
- `FakeTTSBackend`: sinh wav sin bằng ffmpeg, dùng trong test và chạy khô.
- `CachedTTS`: cache audio theo sha256(text|voice_id|model_version) (mục 22.2).
Tạo âm thanh thật tốn tiền: chỉ nơi gọi có `--live` và đã qua cost guard mới dựng `GoogleChirpBackend`.
"""

from __future__ import annotations

import base64
import hashlib
import json
import shutil
import subprocess
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol

from src.production.text_normalizer import syllable_count

GOOGLE_TTS_URL = "https://texttospeech.googleapis.com/v1/text:synthesize"
Transport = Callable[[str, dict[str, Any], str], dict[str, Any]]


class TTSConfigError(RuntimeError):
    """Thiếu khóa API hoặc giọng; không gọi dịch vụ."""


class TTSBackend(Protocol):
    def synthesize(self, text: str, voice_id: str, style: str | None = None) -> str: ...


def _digest(*parts: str) -> str:
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


class FakeTTSBackend:
    """Wav mono sin dài `syllable_count(text)/syllables_per_sec` giây (ffmpeg)."""

    def __init__(self, out_dir: Path, syllables_per_sec: float = 4.0, sample_rate: int = 24000) -> None:
        self.out_dir = Path(out_dir)
        self.syllables_per_sec = syllables_per_sec
        self.sample_rate = sample_rate
        self.calls: list[str] = []

    def synthesize(self, text: str, voice_id: str, style: str | None = None) -> str:
        self.calls.append(text)
        self.out_dir.mkdir(parents=True, exist_ok=True)
        seconds = max(syllable_count(text) / self.syllables_per_sec, 0.1)
        path = self.out_dir / f"fake_{len(self.calls):04d}_{_digest(text, voice_id)[:10]}.wav"
        expr = f"aevalsrc=0.3*sin(2*PI*220*t):d={seconds:.3f}:s={self.sample_rate}"
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", expr, "-ac", "1", "-c:a", "pcm_s16le", str(path)],
            check=True,
            capture_output=True,
        )
        return str(path)


def _rest_transport(url: str, payload: dict[str, Any], api_key: str) -> dict[str, Any]:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "X-Goog-Api-Key": api_key},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        data: dict[str, Any] = json.loads(resp.read().decode("utf-8"))
    return data


class GoogleChirpBackend:
    def __init__(
        self,
        out_dir: Path,
        *,
        api_key: str | None,
        language_code: str = "vi-VN",
        sample_rate: int = 24000,
        transport: Transport | None = None,
    ) -> None:
        self.out_dir = Path(out_dir)
        self.api_key = api_key
        self.language_code = language_code
        self.sample_rate = sample_rate
        self.transport: Transport = transport or _rest_transport

    def synthesize(self, text: str, voice_id: str, style: str | None = None) -> str:
        if not self.api_key:
            raise TTSConfigError("Thiếu khóa SVF_GOOGLE_TTS_API_KEY trong .env (D-043)")
        if not voice_id:
            raise TTSConfigError("Chưa chọn giọng (voice_id null trong configs/personas/); xem Q-004")
        payload: dict[str, Any] = {
            "input": {"text": text},
            "voice": {"languageCode": self.language_code, "name": voice_id},
            "audioConfig": {"audioEncoding": "LINEAR16", "sampleRateHertz": self.sample_rate},
        }
        resp = self.transport(GOOGLE_TTS_URL, payload, self.api_key)
        audio = resp.get("audioContent")
        if not audio:
            raise RuntimeError("Google TTS không trả audioContent")
        self.out_dir.mkdir(parents=True, exist_ok=True)
        path = self.out_dir / f"chirp_{_digest(text, voice_id, style or '')[:16]}.wav"
        path.write_bytes(base64.b64decode(audio))
        return str(path)


def _load_vieneu() -> Any:
    from vieneu import Vieneu  # type: ignore[import-not-found]  # gói tùy chọn, cài lúc chạy bằng `uv run --with vieneu` (D-061)

    return Vieneu(backend="onnx")  # có GPU thì mặc định là PyTorch, cần thêm torch + transformers


class VieNeuBackend:
    """VieNeu-TTS chạy local, miễn phí (D-061). `voice_id` là tên giọng có sẵn, ví dụ "Hải Đăng"."""

    def __init__(self, out_dir: Path, *, factory: Callable[[], Any] = _load_vieneu) -> None:
        self.out_dir = Path(out_dir)
        self.factory = factory
        self._model: Any = None

    def synthesize(self, text: str, voice_id: str, style: str | None = None) -> str:
        if self._model is None:
            self._model = self.factory()
        self.out_dir.mkdir(parents=True, exist_ok=True)
        path = self.out_dir / f"vieneu_{_digest(text, voice_id)[:16]}.wav"
        self._model.save(self._model.infer(text, voice=voice_id), str(path))
        return str(path)


class CachedTTS:
    def __init__(self, backend: TTSBackend, cache_dir: Path, model_version: str) -> None:
        self.backend = backend
        self.cache_dir = Path(cache_dir)
        self.model_version = model_version
        self.hits = 0
        self.misses = 0
        self.chars_synthesized = 0

    def synthesize(self, text: str, voice_id: str, style: str | None = None) -> str:
        key = _digest(text, voice_id, self.model_version)
        cached = self.cache_dir / f"{key}.wav"
        if cached.is_file():
            self.hits += 1
            return str(cached)
        src = self.backend.synthesize(text, voice_id, style)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, cached)
        self.misses += 1
        self.chars_synthesized += len(text)
        return str(cached)


def estimate_tts_cost_vnd(chars: int, cfg_cost: dict[str, Any], used_chars_this_month: int = 0) -> float:
    """Chi phí TTS ước tính (mục 22.13): trong hạn mức miễn phí = 0; phần vượt tính theo đơn giá config."""
    tts = cfg_cost["tts"]["google_chirp3_hd"]
    free = float(tts["free_chars_per_month"])
    total = used_chars_this_month + chars
    billable = max(0.0, total - max(float(used_chars_this_month), free))
    usd = billable / 1_000_000 * float(tts["usd_per_million_chars"])
    return usd * float(cfg_cost["fx"]["factor_vnd_per_usd"])
