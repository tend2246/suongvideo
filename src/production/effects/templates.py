"""Frame-locked template tracks. The MP4 and pipeline paths consume the same plan."""

from __future__ import annotations

from itertools import pairwise

from .planner import TEMPLATES, Row, Timeline, digest, overlap

DURATIONS = {
    "paper_tear": 22,
    "soft_focus": 12,
    "gold_sweep": 17,
    "chroma_whip": 8,
    "diagonal": 16,
    "iris_wipe": 19,
    "gift_wrap": 19,
    "burst": 13,
}
INTRO = {"slide_card", "zoom_card", "portal", "iris", "diamond", "curtains", "shutters", "scan"}
DECOR = {
    "snow_hud",
    "snow",
    "christmas",
    "lantern",
    "blossoms",
    "confetti",
    "club",
    "laser",
    "thunder",
    "rain",
    "sparks",
    "hud",
    "pixels",
    "speed",
    "focus",
    "grid",
    "bokeh",
    "hearts",
    "bubbles",
    "bats",
    "leaves",
    "stars",
}


def schedule(t: Timeline) -> Row:
    if t.selection != "auto":
        raise ValueError("templates use automatic selection")
    intro, transition, decor, accent, secondary, hook, outro = TEMPLATES[t.preset]
    if intro not in INTRO or transition not in DURATIONS or decor not in DECOR:
        raise ValueError("invalid template")
    if t.variant:
        openings = sorted(INTRO)
        joins_pool = sorted(DURATIONS)
        intro = openings[(openings.index(intro) + t.variant) % len(openings)]
        transition = joins_pool[(joins_pool.index(transition) + t.variant // len(openings)) % len(joins_pool)]
    events: list[Row] = []
    skipped: list[Row] = []
    n = t.frames
    mp4 = t.source == "mp4"
    risk = t.reduced_motion or t.light_risk
    density = {"low": 0.52, "medium": 1.0, "high": 1.4}[t.intensity]
    salt = int(digest([t.seed, t.source_hash, t.preset, t.variant])[:12], 16)
    if t.reduced_motion or (t.light_risk and decor in {"thunder", "club", "laser", "speed"}):
        decor = "focus"

    def safe(a: int, b: int, rect: list[float] | None = None) -> bool:
        if a < 0 or b > n or a >= b:
            return False
        if any(s.proof and a < s.end and b > s.start for s in t.slots):
            return False
        if any(
            r.start < b
            and r.end > a
            and (
                r.kind == "proof"
                or ((mp4 or r.kind != "captions" or rect is not None) and (rect is None or overlap(rect, r.rect)))
            )
            for r in t.protected
        ):
            return False
        if not mp4:
            return True
        if t.captions == "unknown" or not t.clear:
            return False
        if rect is None:
            return t.captions == "none"
        return any(
            r.start <= a
            and r.end >= b
            and r.rect[0] <= rect[0]
            and r.rect[1] <= rect[1]
            and r.rect[2] >= rect[2]
            and r.rect[3] >= rect[3]
            for r in t.clear
        )

    def emit(role: str, k: str, a: int, b: int, **params: object) -> None:
        events.append(dict(role=role, effect=k, start=a, end=b, anchor=f"{role}-{a}", params=params))

    def sound(k: str, a: int, b: int) -> None:
        if t.sfx and not t.reduced_motion and b - a >= 4:
            emit("sfx", k, a, min(a + 21, b))

    def omit(k: str, a: int, reason: str) -> None:
        skipped.append(dict(anchor=f"{a}", effect=k, reason=reason))

    # Full-frame effects precede captions. Never re-open a reserved or protected join.
    length = min(42, n // 3, t.slots[0].end)
    reserved = set(t.reserved_joins)
    if (
        not risk
        and length >= 12
        and safe(0, length)
        and not t.slots[0].motion
        and not any(0 <= j < length for j in reserved)
    ):
        emit("intro", intro, 0, length)
        sound("rise", 0, length)
    else:
        omit(intro, 0, "motion_or_protection")
    floor = max(length, 24)
    gap = {"low": 270, "medium": 150, "high": 90}[t.intensity]
    explicit = {x.frame for x in t.anchors if x.kind == "cut" and not x.id.startswith("cut-")}
    candidates = sorted(explicit) + [s.start for s in t.slots[1:] if s.start not in explicit]
    # A single continuous shot may still have a deliberate chapter change.
    if mp4 and n >= 96 and not candidates:
        manual = [x.frame for x in t.anchors if x.kind in {"manual", "drop"} and floor <= x.frame < n - 30]
        candidates = [min(manual, key=lambda p: abs(p - n * 0.36)) if manual else max(floor, round(n * 0.36))]
    joins: list[int] = []
    for a in candidates:
        k = transition if not joins else ("soft_focus" if transition != "soft_focus" else "diagonal")
        b = a + DURATIONS[k]
        # A scene detector can peak just after the edit. Only a user cut can coalesce this jitter.
        tolerance = 3 if mp4 and a in explicit else 0
        if a < floor or b > n - 12 or any(abs(j - a) < gap for j in joins):
            omit(k, a, "spacing")
        elif (
            risk
            or not safe(a - 1, b)
            or any(a <= j < b for j in reserved)
            or any(a + tolerance < s.start < b for s in t.slots)
        ):
            omit(k, a, "reserved_or_protected")
        else:
            emit("transition", k, a, b)
            sound({"paper_tear": "rip", "burst": "pop", "gold_sweep": "bell"}.get(k, "sweep"), a, b)
            joins.append(a)
    # Split the particle layer at proof edges, including partial-frame exclusions.
    points = {0, n}
    for region in [*t.clear, *t.protected, *t.slots]:
        points.update([region.start, region.end])
    for left, right in pairwise(sorted(points)):
        rects = [r.rect for r in t.clear if r.start <= left and r.end >= right] if mp4 else [[0.06, 0.09, 0.94, 0.65]]
        for rect in rects:
            if safe(left, right, rect):
                for a in range(left, right, 150):
                    b = min(a + 150, right)
                    if b - a >= 6:
                        emit("decor", decor, a, b, rect=rect, salt=salt + a, density=density)
                break
        else:
            omit(decor, left, "no_safe_region")
    # Explicit subtitle cues take precedence over the canned opening and question.
    if mp4 and t.titles and not t.reduced_motion and t.captions == "none":
        titles = [(x.start, x.end, x.top, x.bottom, "caption") for x in t.lines]
        for a, b, text, role in [
            (0, min(52, n // 3), t.hook or hook, "caption"),
            (n - min(68, n // 3), n, t.outro or outro, "outro"),
        ]:
            if not any(x.start < b and x.end > a for x in t.lines):
                titles.append((a, b, text, None, role))
        for a, b, top, bottom, role in titles:
            for rect in [r.rect for r in t.clear]:
                if rect[2] - rect[0] >= 0.56 and rect[3] - rect[1] >= 0.15 and safe(a, b, rect):
                    emit(role, "pop_title", a, b, rect=rect, top=top, bottom=bottom)
                    if role == "outro":
                        sound("bell", a, b)
                    break
            else:
                omit("pop_title", a, "no_safe_region")
    if mp4 and t.sfx and not t.reduced_motion:
        for anchor in t.anchors:
            if anchor.kind != "sfx":
                continue
            a = anchor.frame
            b = min(n, a + 16)
            if safe(a, b) and not any(e["role"] == "sfx" and e["start"] < b and a < e["end"] for e in events):
                sound("bell", a, b)
            else:
                omit("bell", a, "reserved_or_protected")
    events.sort(key=lambda e: e["start"])
    return dict(
        version=2,
        frames=n,
        fps=30,
        seed=t.seed,
        preset=t.preset,
        events=events,
        skipped=skipped,
        palette=[accent, secondary],
        variant=t.variant,
    )
