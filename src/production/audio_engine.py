"""Audio engine dùng chung (đặc tả mục 14.3–14.4; AUDIO-01).

Lời → chuẩn hóa chữ → TTS → cắt lặng đầu/cuối (giữ nghỉ tự nhiên) → ghép có khoảng nghỉ → loudnorm hai lượt →
`voice_master.wav`. Thời lượng đo bằng ffprobe sau xử lý là căn cứ cuối cùng (mục 11.5).
"""

from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from src.adapters.tts_backend import TTSBackend
from src.production.text_normalizer import Lexicon, normalize_text, syllable_count


class AudioError(RuntimeError):
    pass


def _run(cmd: list[str], timeout: int = 600) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=timeout, check=False)
    if proc.returncode != 0:
        raise AudioError(f"{cmd[0]} mã {proc.returncode}: {proc.stderr[-500:]}")
    return proc


def probe_duration(path: Path) -> float:
    out = _run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)], timeout=60
    ).stdout
    try:
        return float(out.strip())
    except ValueError as exc:
        raise AudioError(f"Không đo được thời lượng {path}") from exc


def trim_silence(src: Path, dst: Path, cfg_audio: dict[str, Any]) -> Path:
    """Cắt lặng đầu và cuối, giữ `keep_edge_sec` mỗi đầu; không đụng khoảng nghỉ giữa câu (đảo chiều để cắt đuôi)."""
    sil = cfg_audio["silence"]
    one_side = (
        f"silenceremove=start_periods=1:start_threshold={sil['threshold_db']}dB:start_silence={sil['keep_edge_sec']}"
    )
    dst.parent.mkdir(parents=True, exist_ok=True)
    _run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-af", f"{one_side},areverse,{one_side},areverse", str(dst)])
    return dst


def _loudnorm_pass1(src: Path, cfg_audio: dict[str, Any]) -> dict[str, Any]:
    ln = cfg_audio["loudness"]
    flt = f"loudnorm=I={ln['target_lufs']}:TP={ln['true_peak_db']}:LRA={ln['lra']}:print_format=json"
    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", str(src), "-af", flt, "-f", "null", "-"],
        capture_output=True,
        text=True,
        errors="replace",
        timeout=600,
        check=False,
    )
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", proc.stderr, re.S)
    if proc.returncode != 0 or not m:
        raise AudioError(f"loudnorm lượt 1 lỗi: {proc.stderr[-400:]}")
    data: dict[str, Any] = json.loads(m.group(0))
    return data


def measure_loudness(path: Path) -> dict[str, float]:
    # loudnorm lượt 1 chỉ đo; mục tiêu không ảnh hưởng số đo đầu vào
    data = _loudnorm_pass1(path, {"loudness": {"target_lufs": -14.0, "true_peak_db": -1.5, "lra": 11.0}})
    return {"integrated_lufs": float(data["input_i"]), "true_peak_db": float(data["input_tp"])}


def normalize_loudness(src: Path, dst: Path, cfg_audio: dict[str, Any]) -> Path:
    ln = cfg_audio["loudness"]
    m = _loudnorm_pass1(src, cfg_audio)
    flt = (
        f"loudnorm=I={ln['target_lufs']}:TP={ln['true_peak_db']}:LRA={ln['lra']}"
        f":measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}"
        f":measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true"
    )
    dst.parent.mkdir(parents=True, exist_ok=True)
    rate = str(int(cfg_audio["voice_sample_rate"]))
    _run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-af", flt, "-ar", rate, "-ac", "1", str(dst)])
    return dst


@dataclass
class SlotAudio:
    slot_id: int
    text: str
    spoken_text: str
    path: Path
    duration_sec: float
    syllables: int


@dataclass
class VoiceResult:
    slots: list[SlotAudio]
    master_path: Path
    total_duration_sec: float
    offsets: dict[int, float] = field(default_factory=dict)
    chars: int = 0
    silences: dict[int, float] = field(default_factory=dict)  # slot không lời → giây lặng đã chèn


def _concat(paths: list[Path], gap_sec: float, dst: Path, rate: int) -> Path:
    cmd = ["ffmpeg", "-y", "-v", "error"]
    for p in paths:
        cmd += ["-i", str(p)]
    n = len(paths)
    fmt = f"aresample={rate},aformat=sample_fmts=s16:channel_layouts=mono"
    chains: list[str] = []
    labels: list[str] = []
    for i in range(n):
        chains.append(f"[{i}:a]{fmt}[a{i}]")
        labels.append(f"[a{i}]")
        if i < n - 1 and gap_sec > 0:
            chains.append(f"aevalsrc=0:d={gap_sec}:s={rate}[g{i}]")
            labels.append(f"[g{i}]")
    graph = ";".join(chains) + f";{''.join(labels)}concat=n={len(labels)}:v=0:a=1[out]"
    cmd += ["-filter_complex", graph, "-map", "[out]", "-c:a", "pcm_s16le", str(dst)]
    _run(cmd)
    return dst


def _silence(dst: Path, seconds: float, rate: int) -> Path:
    src = f"aevalsrc=0:d={seconds:.3f}:s={rate}"
    _run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", src, "-ac", "1", "-c:a", "pcm_s16le", str(dst)])
    return dst


def build_voice(
    slots: list[dict[str, Any]],
    tts: TTSBackend,
    voice_id: str,
    out_dir: Path,
    cfg: dict[str, Any],
    lexicon: Lexicon | None = None,
) -> VoiceResult:
    """Slot không có lời bị bỏ qua, trừ khi có `silence_sec`: chèn đoạn lặng để các slot sau không lệch hình."""
    cfg_audio = cfg["audio"]
    out_dir = Path(out_dir)
    work = out_dir / "slots"
    work.mkdir(parents=True, exist_ok=True)
    rate = int(cfg_audio["voice_sample_rate"])
    results: list[SlotAudio] = []
    silences: dict[int, float] = {}
    timeline: list[tuple[int, Path, float]] = []
    for slot in slots:
        text = str(slot.get("voiceover_vi") or "").strip()
        sid = int(slot["slot_id"])
        if not text:
            silence = float(slot.get("silence_sec") or 0.0)
            if silence > 0:
                quiet = _silence(work / f"slot_{sid:02d}.wav", silence, rate)
                silences[sid] = probe_duration(quiet)
                timeline.append((sid, quiet, silences[sid]))
            continue
        spoken = normalize_text(text, lexicon)
        raw = Path(tts.synthesize(spoken, voice_id))
        trimmed = trim_silence(raw, work / f"slot_{sid:02d}.wav", cfg_audio)
        results.append(
            SlotAudio(
                slot_id=sid,
                text=text,
                spoken_text=spoken,
                path=trimmed,
                duration_sec=probe_duration(trimmed),
                syllables=syllable_count(spoken),
            )
        )
        timeline.append((sid, trimmed, results[-1].duration_sec))
    master = out_dir / "voice_master.wav"
    if not results:
        raise AudioError("Không có slot nào có lời để dựng voice master")
    gap = float(cfg_audio["gap_between_slots_sec"])
    joined = _concat([path for _, path, _ in timeline], gap, work / "joined.wav", rate)
    normalize_loudness(joined, master, cfg_audio)
    offsets: dict[int, float] = {}
    cursor = 0.0
    for sid, _, duration in timeline:
        offsets[sid] = cursor
        cursor += duration + gap
    return VoiceResult(
        slots=results,
        master_path=master,
        total_duration_sec=probe_duration(master),
        offsets=offsets,
        chars=sum(len(r.spoken_text) for r in results),
        silences=silences,
    )
