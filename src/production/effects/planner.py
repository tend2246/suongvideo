"""Pure frame scheduler. All ranges are half-open, positions normalized."""

from __future__ import annotations

import hashlib
import json
import re
from typing import Annotated, Any, Literal, Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.production.config import CONFIGS

CONFIG = yaml.safe_load((CONFIGS / "effects.yaml").read_text(encoding="utf8"))
CATALOG: dict[str, int] = CONFIG["duration"]
PRESETS: dict[str, list[Any]] = CONFIG["presets"]
TEMPLATES: dict[str, list[str]] = yaml.safe_load((CONFIGS / "effects_templates.yaml").read_text(encoding="utf8"))
CAMERA = set(["punch_zoom", "slow_push", "slow_pull", "bounce_zoom", "micro_shake", "micro_pan"])
ART = set(
    [
        "edge_glow",
        "light_sweep",
        "soft_border",
        "sparkle",
        "cold_ribbon",
        "speed_lines",
        "corner_brackets",
        "focus_ring",
        "pointer",
        "accent_bar",
    ]
)
JOIN = dict(wipe_left="wipeleft", slide_up="slideup", circle_open="circleopen", radial_wipe="radial", blur_join="hblur")
SOFT = {"corner_brackets", "soft_border", "accent_bar"}
LIGHT = {"light_sweep", "edge_glow", "sparkle", "cold_ribbon"}
Row = dict[str, Any]


def digest(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
    ).hexdigest()


def rect_ok(r: list[float]) -> bool:
    return len(r) == 4 and 0 <= r[0] < r[2] <= 1 and 0 <= r[1] < r[3] <= 1


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class Interval(Strict):
    start: int = Field(ge=0)
    end: int = Field(gt=0)


class Slot(Interval):
    id: int
    block: Literal["HOOK", "BODY", "CTA"]
    proof: bool = False
    motion: bool = False


class Region(Interval):
    rect: list[float]
    kind: str = "clear"


class Anchor(Strict):
    id: str = Field(min_length=1)
    frame: int = Field(ge=0)
    kind: Literal["manual", "word", "join", "drop", "sfx", "beat", "cut", "slot"]


class Request(Strict):
    anchor: str
    effect: str
    duration: int = Field(ge=2, le=120)
    params: Row

    @model_validator(mode="after")
    def valid(self) -> Self:
        p = self.params
        if self.effect not in CATALOG or set(p) - {"scale", "shift_px", "opacity", "color", "rect"}:
            raise ValueError("unknown effect or parameter")
        if not re.fullmatch("#[a-fA-F0-9]{6}", str(p.get("color", "#ffffff"))):
            raise ValueError("color")
        for key, lo, hi in [("scale", 1, 1.08), ("opacity", 0, 1), ("shift_px", 1, 4)]:
            if key in p and (type(p[key]) not in (int, float) or not lo <= p[key] <= hi):
                raise ValueError(key)
        if self.effect in ART and not rect_ok(p.get("rect", [])):
            raise ValueError("rect")
        return self


Title = Annotated[str, Field(min_length=1, max_length=24, pattern=r"^[^{}\\\x00-\x1f]+$")]


class Line(Interval):
    top: Title
    bottom: Title | None = None


class Timeline(Strict):
    version: Literal[1] = 1
    source: Literal["pipeline_a", "pipeline_b", "mp4"]
    fps: Literal[30] = 30
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    frames: int = Field(gt=0)
    captions: Literal["none", "burned", "ass", "unknown"]
    preset: str
    intensity: Literal["low", "medium", "high"] = "medium"
    seed: int = Field(ge=0, lt=2**63)
    reduced_motion: bool = False
    slots: list[Slot] = Field(min_length=1)
    protected: list[Region] = Field(default_factory=list)
    clear: list[Region] = Field(default_factory=list)
    anchors: list[Anchor] = Field(default_factory=list)
    reserved_joins: list[int] = Field(default_factory=list)
    selection: Literal["auto", "explicit"] = "auto"
    requests: list[Request] = Field(default_factory=list)
    source_hash: str = ""
    variant: int = Field(default=0, ge=0)
    light_risk: bool = False
    sfx: bool = True
    titles: bool = True
    hook: Title | None = None
    outro: Title | None = None
    lines: list[Line] = Field(default_factory=list, max_length=540)

    @model_validator(mode="after")
    def valid(self) -> Self:
        if (self.preset not in PRESETS and self.preset not in TEMPLATES) or self.frames > 30 * CONFIG["max_seconds"]:
            raise ValueError("preset or duration")
        last = 0
        for line in self.lines:
            if not last <= line.start < line.end <= self.frames:
                raise ValueError("title order or bounds")
            last = line.end
        cursor = 0
        for s in self.slots:
            if s.start != cursor or s.end <= s.start:
                raise ValueError("slot timeline")
            cursor = s.end
        if cursor != self.frames or len({s.id for s in self.slots}) != len(self.slots):
            raise ValueError("slot coverage")
        for r in self.protected + self.clear:
            if not r.start < r.end <= self.frames or not rect_ok(r.rect):
                raise ValueError("region")
        anchors = {a.id: a.frame for a in self.anchors}
        if len(anchors) != len(self.anchors) or any(n >= self.frames for n in anchors.values()):
            raise ValueError("anchors")
        if self.requests and self.selection != "explicit":
            raise ValueError("requests require explicit")
        for req in self.requests:
            if req.anchor not in anchors or anchors[req.anchor] + req.duration > self.frames:
                raise ValueError("request bounds")
        return self


def overlap(a: list[float], b: list[float]) -> bool:
    return a[0] < b[2] and a[2] > b[0] and a[1] < b[3] and a[3] > b[1]


def choices(t: Timeline) -> list[Request]:
    if t.selection == "explicit":
        return t.requests
    color, pool, join = PRESETS[t.preset]
    if t.reduced_motion:
        pool = sorted(SOFT)
    offset = int(digest([t.seed, t.source_hash, t.preset, t.variant])[:16], 16) % len(pool)
    result = []
    count = 0
    for a in sorted(t.anchors, key=lambda x: (x.frame, x.id)):
        is_join = a.kind == "join"
        name = join if is_join else pool[(count + offset) % len(pool)]
        if not is_join:
            count += 1
        if t.source == "mp4" and t.captions != "none" and name not in ART:
            name = "corner_brackets"
        params: Row = {}
        if name in ART:
            area = next((r.rect for r in t.clear if r.start <= a.frame < r.end), [0.1, 0.19, 0.90, 0.65])
            params = dict(rect=area, color=color, opacity=0.21 if name in LIGHT else 0.76)
        if name in CAMERA:
            params["scale"] = min(
                CONFIG["limits"][t.intensity][2], 1.075 if name not in {"slow_push", "slow_pull"} else 1.05
            )
        if name == "rgb_split":
            params["shift_px"] = 4
        result.append(Request(anchor=a.id, effect=name, duration=CATALOG[name], params=params))
    return result


def plan_effects(t: Timeline) -> Row:
    if t.preset in TEMPLATES:
        from .templates import schedule

        return schedule(t)
    budget, gap, zoom, joins = CONFIG["limits"][t.intensity]
    events: list[Row] = []
    skipped: list[Row] = []
    anchors = {a.id: a for a in t.anchors}
    priority = ["manual", "word", "sfx", "drop", "join", "beat", "cut", "slot"]

    def order(req: Request) -> tuple[int, int, str]:
        a = anchors[req.anchor]
        return priority.index(a.kind), a.frame, a.id

    def reject(req: Request, start: int, end: int, s: Slot) -> str:
        k = req.effect
        is_join = k in JOIN
        if s.proof or any(r.kind == "proof" and start < r.end and r.start < end for r in t.protected):
            return "proof_locked"
        if is_join:
            if start in t.reserved_joins:
                return "join_reserved"
            if t.source == "mp4" or not start or start != s.start:
                return "unsupported_source"
            if any(x.end == start and x.proof for x in t.slots):
                return "proof_locked"
        if t.reduced_motion and k not in SOFT:
            return "reduced_motion"
        if k in CAMERA and (s.motion or req.params.get("scale", 1) > zoom):
            return "already_moving"
        if k in LIGHT and (t.light_risk or t.intensity == "low" or req.params.get("opacity", 1) > 0.22):
            return "unsafe_flash"
        if t.source == "mp4" and (t.captions == "unknown" or not t.clear):
            return "regions_unknown"
        if k in ART:
            rect = req.params["rect"]
            if t.source == "mp4" and not any(
                r.start <= start
                and end <= r.end
                and r.rect[0] <= rect[0]
                and r.rect[1] <= rect[1]
                and r.rect[2] >= rect[2]
                and r.rect[3] >= rect[3]
                for r in t.clear
            ):
                return "regions_unknown"
            if any(r.start < end and r.end > start and overlap(rect, r.rect) for r in t.protected):
                return "caption_overlap"
        elif t.captions == "burned" or any(
            r.start < end and start < r.end and r.kind != "captions" for r in t.protected
        ):
            return "caption_overlap"
        if end > s.end or end - start < min(5, req.duration):
            return "too_short"
        same = []
        for e in events:
            other = e["effect"] in JOIN
            pad = 3 if other or is_join else 0
            if start < e["end"] + pad and end + pad > e["start"]:
                return "collision"
            if other == is_join:
                same.append(e["start"])
                if not is_join and abs(e["start"] - start) < gap:
                    return "budget"
            if k in LIGHT and e["effect"] in LIGHT and abs(e["start"] - start) < 300:
                return "unsafe_flash"
        same.append(start)
        same.sort()
        limit = joins if is_join else budget
        if any(b - a < 300 for a, b in zip(same, same[limit:], strict=False)):
            return "budget"
        return ""

    for req in sorted(choices(t), key=order):
        start = anchors[req.anchor].frame
        slot = next(s for s in t.slots if s.start <= start < s.end)
        end = start + req.duration
        if t.selection == "auto":
            end = min(end, slot.end)
        base = dict(anchor=req.anchor, effect=req.effect)
        reason = reject(req, start, end, slot)
        if reason:
            skipped.append(dict(**base, reason=reason))
        else:
            events.append(dict(**base, start=start, end=end, params=req.params))
    return dict(
        version=1,
        frames=t.frames,
        fps=t.fps,
        seed=t.seed,
        preset=t.preset,
        events=sorted(events, key=lambda e: e["start"]),
        skipped=sorted(skipped, key=lambda e: anchors[e["anchor"]].frame),
    )
