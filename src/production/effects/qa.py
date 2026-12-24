"""Pilot screening of decoded frames. Does not certify photosensitivity safety."""

from __future__ import annotations

import json
import subprocess
from collections import deque
from pathlib import Path

from .inputs import media
from .planner import Row


def screen(path: Path) -> list[int]:
    """Flag repeated reversals in coarse luma or red-dominance tiles over rolling seconds."""
    raw = subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-xerror",
            "-v",
            "error",
            "-i",
            str(path),
            "-an",
            "-vf",
            "fps=30,scale=9:16:flags=area,format=rgb24",
            "-f",
            "rawvideo",
            "-",
        ],
        capture_output=True,
        check=True,
        timeout=900,
    ).stdout
    history = [deque() for _ in range(288)]  # type: list[deque[int]]
    previous = [0] * 288
    last = [0] * 288
    flags: list[int] = []
    for frame, pos in enumerate(range(0, len(raw), 432)):
        hits = 0
        for i in range(144):
            at = pos + i * 3
            r, g, b = raw[at : at + 3]
            for j, v in ((i, (54 * r + 183 * g + 19 * b) // 256), (144 + i, max(0, r - max(g, b)))):
                delta = v - previous[j]
                previous[j] = v
                if frame and abs(delta) >= 32:
                    if delta * last[j] < 0:
                        history[j].append(frame)
                    last[j] = delta
                q = history[j]
                while q and q[0] <= frame - 30:
                    q.popleft()
                if len(q) >= 6:
                    hits += 1
        if hits >= 3 and (not flags or frame - flags[-1] >= 30):
            flags.append(frame)
    return flags


def merge_qa(path: Path, plan: Row, report: Row, output: Path) -> None:
    data = media(path)
    pts = [float(f["best_effort_timestamp_time"]) for f in data["frames"] if f["media_type"] == "video"]
    durations = [float(s["duration"]) for s in data["streams"]]
    good = (
        len(pts) == plan["frames"]
        and all(abs(t - i / 30) < 0.001 for i, t in enumerate(pts))
        and len(durations) == 2
        and abs(durations[0] - durations[1]) <= 1 / 30
    )
    if not good:
        report["failures"].append("fx_timing: invalid frame count, PTS or audio duration")
    report["checks"]["fx_timing"] = {
        "status": "pass" if good else "fail",
        "detail": f"{len(pts)}/{plan['frames']} frames",
    }
    flags = screen(path)
    report["effects_findings"] = [{"code": "possible_flash", "frame": f} for f in flags]
    note = "Xem lại vùng chớp sáng" if flags else "Bản thử T17 cần duyệt hình ảnh thủ công"
    report["checks"]["fx_light"] = {"status": "warn", "detail": note}
    report["warnings"].append(note)
    report["status"] = "fail" if report["failures"] or report.get("status") == "fail" else "review"
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8")
