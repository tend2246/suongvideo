"""Local media checks and adapters to the shared planner."""

from __future__ import annotations

import hashlib
import json
import math
import re
import subprocess
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from itertools import pairwise
from pathlib import Path
from typing import Literal

from pydantic import Field

from src.core.schemas import PRODUCTION_RIGHTS

from .planner import CONFIG, Anchor, Line, Region, Row, Slot, Strict, Timeline, Title


def sha(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def checked(path: Path) -> Path:
    resolved = path.resolve(strict=True)
    if (
        any(
            "reference_cache" in [x.lower() for x in p.parts] or str(p).startswith(("//", "\\\\"))
            for p in (path, resolved)
        )
        or path.is_symlink()
        or resolved != path.absolute()
        or not resolved.is_file()
    ):
        raise ValueError("rights_denied: local production files only")
    return resolved


def evidence_path(path: Path) -> Path:
    if path.suffix.lower() == ".zip":
        return path.with_suffix(".zip.rights.json")
    return path.with_suffix(".rights.json")


def rights(path: Path) -> str:
    p = checked(path)
    data = json.loads(checked(evidence_path(p)).read_text(encoding="utf-8-sig"))
    if (
        not isinstance(data, dict)
        or data.get("rights_status") not in PRODUCTION_RIGHTS
        or not isinstance(data.get("evidence_ref"), str)
        or not data["evidence_ref"].strip()
    ):
        raise ValueError("rights_denied: evidence")
    expires = data.get("expires_at")
    if expires is not None:
        dt = datetime.fromisoformat(str(expires))
        if not dt.tzinfo or dt <= datetime.now(UTC):
            raise ValueError("rights_denied: expired")
    if sha(p) != data.get("sha256"):
        raise ValueError("rights_denied: sha256")
    return str(data["sha256"])


def media(path: Path, frames: bool = True) -> Row:
    args = ["ffprobe", "-v", "error", "-protocol_whitelist", "file", "-show_streams", "-show_format"]
    if frames:
        args += ["-show_frames", "-show_entries", "frame=best_effort_timestamp_time,media_type:stream:format"]
    return dict(
        json.loads(
            subprocess.run(
                [*args, "-of", "json", str(path)],
                text=True,
                encoding="utf8",
                capture_output=True,
                timeout=180,
                check=True,
            ).stdout
        )
    )


def inspect_video(path: Path) -> int:
    if path.suffix.lower() != ".mp4":
        raise ValueError("MP4 only")
    data = media(path, False)
    streams = data["streams"]
    if len(streams) != 2 or sorted(s["codec_type"] for s in streams) != ["audio", "video"]:
        raise ValueError("expected one video and one audio stream")
    v = next(s for s in streams if s["codec_type"] == "video")
    fps = {"30/1": 30, "60/1": 60}.get(v["r_frame_rate"])
    if (
        not fps
        or v["width"] * 16 != v["height"] * 9
        or v["height"] % 2
        or v["width"] % 2
        or v.get("sample_aspect_ratio") != "1:1"
        or v.get("color_transfer") in {"smpte2084", "arib-std-b67"}
        or any(s.get("rotation", 0) for s in v.get("side_data_list", []))
    ):
        raise ValueError("expected upright SDR 9:16 CFR 30/60 with square pixels")
    if (
        float(data["format"]["duration"]) > CONFIG["max_seconds"]
        or any(abs(float(s.get("start_time", 0))) > 1 / 30 for s in streams)
        or abs(float(streams[0]["duration"]) - float(streams[1]["duration"])) > 1 / 30
    ):
        raise ValueError("duration or AV offset")
    pts = [float(f["best_effort_timestamp_time"]) for f in media(path)["frames"] if f["media_type"] == "video"]
    if not pts or any(abs(t - i / fps) > 0.001 for i, t in enumerate(pts)):
        raise ValueError("VFR or invalid timestamps")
    return math.ceil(len(pts) * 30 / fps)


class Mark(Strict):
    id: str
    kind: Literal["manual", "beat", "drop", "sfx", "word", "cut"]
    time_sec: float = Field(ge=0)


class Box(Strict):
    start_sec: float = Field(ge=0)
    end_sec: float = Field(gt=0)
    rect: list[float]
    kind: str = "clear"


class Subtitle(Strict):
    start_sec: float = Field(ge=0)
    end_sec: float = Field(gt=0)
    top: Title
    bottom: Title | None = None


class Markers(Strict):
    version: Literal[1] = 1
    captions: Literal["none", "burned", "unknown"] = "unknown"
    anchors: list[Mark] = Field(default_factory=list)
    protected: list[Box] = Field(default_factory=list)
    clear: list[Box] = Field(default_factory=list)
    hook: Title | None = None
    outro: Title | None = None
    lines: list[Subtitle] = Field(default_factory=list, max_length=540)


def frame(sec: float | Decimal) -> int:
    return int((Decimal(str(sec)) * 30).to_integral_value(rounding=ROUND_HALF_UP))


def find_cuts(path: Path, n: int) -> list[int]:
    p = subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-hide_banner",
            "-nostats",
            "-i",
            str(path),
            "-vf",
            f"fps=30,scale=180:320,scdet=threshold={CONFIG['scene_threshold']}",
            "-an",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        errors="replace",
        timeout=300,
        check=True,
    )
    cuts = [0]
    for _score, ts in sorted(
        re.findall(r"lavfi.scd.score: ([\d.]+), lavfi.scd.time: ([\d.]+)", p.stderr), key=lambda pair: -float(pair[0])
    ):
        pos = frame(float(ts))
        if pos < n and all(abs(x - pos) >= CONFIG["min_scene_frames"] for x in cuts):
            cuts.append(pos)
    return sorted(cuts)


def from_mp4(path: Path, markers: Path | None = None) -> Row:
    h = rights(path)
    n = inspect_video(path)
    mfile = markers or path.with_suffix(".markers.json")
    m = Markers.model_validate_json(checked(mfile).read_bytes()) if markers or mfile.exists() else Markers()
    boundaries = [*find_cuts(path, n), n]

    def regions(items: list[Box], *, protected: bool) -> list[Region]:
        # Include partial frames in exclusions, never in a declared clear area.
        left, right = (math.floor, math.ceil) if protected else (math.ceil, math.floor)
        result = []
        for x in items:
            start = left(Decimal(str(x.start_sec)) * 30)
            end = right(Decimal(str(x.end_sec)) * 30)
            if end == n + 1 and abs(x.end_sec - n / 30) < 1e-6:
                end = n
            result.append(Region(start=start, end=end, rect=x.rect, kind=x.kind))
        return result

    anchors = [Anchor(id=i.id, kind=i.kind, frame=frame(i.time_sec)) for i in m.anchors]
    if not anchors:
        for i, j in pairwise(boundaries):
            anchors.extend(Anchor(id=f"cut-{p}", kind="cut", frame=p) for p in range(i, j, 60))
    slots = [Slot(id=i + 1, start=a, end=b, block="BODY") for i, (a, b) in enumerate(pairwise(boundaries))]
    return dict(
        source="mp4",
        frames=n,
        source_hash=h,
        captions=m.captions,
        hook=m.hook,
        outro=m.outro,
        lines=[Line(start=frame(x.start_sec), end=frame(x.end_sec), top=x.top, bottom=x.bottom) for x in m.lines],
        protected=regions(m.protected, protected=True),
        clear=regions(m.clear, protected=False),
        slots=slots,
        anchors=anchors,
        width=1080,
        height=1920,
    )


def from_pipeline(plan: Row, words: list[Row], cfg: Row) -> Timeline:
    opt = cfg["effects"]
    metadata = {s["slot_id"]: s for s in plan["slots"]}
    slots = []
    anchors = []
    total = Decimal(0)
    motion = plan.get("pipeline_type") == "ai_character"
    for i, d in enumerate(plan["slot_details"]):
        sid = d["slot_id"]
        meta = metadata[sid]
        start = frame(total)
        total += Decimal(str(d.get("slot_duration_sec") or d["audio_duration_sec"]))
        end = frame(total)
        proof = bool(meta.get("claim_refs") or d.get("claim_refs") or meta["role"] in cfg["validator"]["proof_roles"])
        slots.append(
            Slot(
                id=sid,
                block=meta["module_block"],
                start=start,
                end=end,
                proof=proof,
                motion=motion or d.get("motion", False),
            )
        )
        if i:
            anchors.append(Anchor(id=f"join-{sid}", frame=start, kind="join"))
        if end - start > 10:
            anchors.append(Anchor(id=f"slot-{sid}", frame=start + 10, kind="slot"))
        key = (meta.get("caption_highlight") or "").casefold().split()
        row = next((w for w in words if w["slot_id"] == sid), None)
        if key and row and row["alignment_status"] == "ok":
            ws = row["words"]
            parts = [ws[j : j + len(key)] for j in range(len(ws))]
            matches = [part for part in parts if [str(x["word"]).strip(",.!?").casefold() for x in part] == key]
            if len(matches) == 1 and not any(x.get("review") for x in matches[0]):
                pos = frame(matches[0][0]["start"])
                if start <= pos < end:
                    anchors.append(Anchor(id=f"word-{sid}", frame=pos, kind="word"))
    anchors.extend(Anchor.model_validate(item) for item in opt.get("anchors", []))
    r = cfg["render"]
    return Timeline(
        source="pipeline_b" if motion else "pipeline_a",
        fps=r["fps"],
        width=r["width"],
        height=r["height"],
        frames=frame(total),
        slots=slots,
        anchors=anchors,
        captions="ass",
        sfx=opt.get("sfx", False),
        titles=False,
        protected=[Region(start=0, end=frame(total), rect=[0.0, 0.68, 1.0, 1.0], kind="captions")],
        reserved_joins=opt.get("reserved_joins", []),
        preset=opt["preset"],
        seed=opt["seed"],
        intensity=opt.get("intensity", "medium"),
        reduced_motion=opt.get("reduced_motion", False),
    )
