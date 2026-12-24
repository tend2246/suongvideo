"""Synthesize the template's short cues locally. No samples, TTS or online calls."""

from __future__ import annotations

import math
import random
import wave
from array import array
from pathlib import Path

from src.production.filter_paths import graph_path

from .planner import Row

RATE = 48000
SAMPLES = RATE // 30


def cue(kind: str, count: int, rng: random.Random) -> array[int]:
    samples = array("h")
    slow = fast = crackle = 0.0
    for i in range(count):
        t = i / RATE
        u = i / count
        white = rng.uniform(-1, 1)
        fast += (white - fast) * 0.47
        slow += (white - slow) * 0.12
        if kind == "rip":
            crackle = rng.uniform(0.5, 1.0) if rng.random() < 0.005 else crackle * 0.993
            drag = 0.58 + 0.42 * math.cos(38 * u + 3 * u * u)
            x = (fast - slow + 0.08 * white) * (0.11 + crackle) * drag * 0.41
        elif kind in {"bell", "pop"}:
            freq = 988 if kind == "bell" else 660
            x = 0.066 * (math.sin(math.tau * freq * t) + 0.4 * math.sin(math.tau * freq * 1.5 * t)) * math.exp(-7 * t)
        else:
            pitch = 177 + u * (168 if kind == "rise" else -54)
            x = ((fast - slow) * 0.19 + 0.024 * math.sin(math.tau * t * pitch)) * math.sin(math.pi * u) ** 2
        samples.append(round(x * 32767 * min(1, t * 180, (1 - u) * 9)))
    return samples


def soundtrack(chains: list[str], source: str, plan: Row, work: Path) -> str:
    cues = [e for e in plan["events"] if e.get("role") == "sfx"]
    if not cues:
        return source
    data = array("h", [0]) * (plan["frames"] * SAMPLES)
    rng = random.Random(plan["seed"])
    for e in cues:
        first = e["start"] * SAMPLES
        samples = cue(e["effect"], (e["end"] - e["start"]) * SAMPLES, rng)
        for i, x in enumerate(samples, first):
            data[i] = max(-32767, min(32767, data[i] + x))
    path = work / "template_sfx.wav"
    with wave.open(str(path), "wb") as stream:
        stream.setparams((1, 2, RATE, 0, "NONE", ""))
        stream.writeframes(data.tobytes())
    chains.append(f"amovie=filename={graph_path(path)},aformat=channel_layouts=stereo[fxsounds]")
    chains.append(
        f"[{source}][fxsounds]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.93:level=0:latency=1[fxmix]"
    )
    return "fxmix"
