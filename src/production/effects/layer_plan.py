"""Mandatory composition for Xưởng Dựng. All offsets are absolute frames."""

from __future__ import annotations

from collections import Counter
from itertools import pairwise

from .layers import INTRO, OUTRO
from .planner import TEMPLATES, Row, digest
from .templates import DECOR, DURATIONS
from .templates import INTRO as OPENINGS


def coverage(plan: Row) -> Row:
    """Refuse missing, duplicated, out-of-range or unpaired events, even on replay."""

    def require(ok: bool, reason: str) -> None:
        if not ok:
            raise ValueError("coverage: " + reason)

    scenes = plan["scenes"]
    n = plan["frames"]
    require(bool(scenes) and scenes[0]["start"] == INTRO and scenes[-1]["end"] == n - OUTRO, "body")
    joins = [INTRO - 10] + [s["start"] for s in scenes[1:]] + [n - OUTRO]
    allowed = {
        "intro": OPENINGS,
        "hook": {"pop_title"},
        "outro": {"pop_title"},
        "decor": DECOR,
        "transition": set(DURATIONS) | {"caption_wipe"},
        "sfx": {"rise", "sweep", "pop", "bell", "rip"},
    }
    by_role: dict[str, list[Row]] = {key: [] for key in allowed}
    for e in plan["events"]:
        role = e["role"]
        require(role in allowed and e["effect"] in allowed[role] and 0 <= e["start"] < e["end"] <= n, role)
        by_role[role].append(e)
    for role in allowed:
        require(bool(by_role[role]), role)
    for role in ("hook", "outro"):
        require(len(by_role[role]) == 1 and bool(by_role[role][0]["params"]["top"].strip()), role)
    require(
        len(by_role["intro"]) == 1 and by_role["intro"][0]["start"] == 0 and by_role["intro"][0]["end"] <= INTRO,
        "intro",
    )
    require(
        by_role["hook"][0]["end"] == INTRO
        and by_role["outro"][0]["start"] >= n - OUTRO
        and by_role["outro"][0]["end"] == n,
        "titles",
    )
    require([e["start"] for e in by_role["transition"]] == joins, "scene joins")
    require(
        Counter(e["start"] for e in by_role["sfx"]) == Counter([0, *joins, by_role["outro"][0]["start"]]), "audio cues"
    )
    require(by_role["transition"][0]["end"] == INTRO, "intro cut")
    require(
        any(e["start"] == 0 for e in by_role["decor"]) and any(e["end"] == n for e in by_role["decor"]), "decoration"
    )
    caps = plan["captions"]
    require(bool(caps) and digest(caps) == plan["caption_digest"], "caption integrity")
    require(plan["music"] in ("project", "generated"), "music")
    for s in scenes:
        if s["spoken"]:
            require(
                any(
                    c["scene"] == s["id"]
                    and c["text"].strip()
                    and s["start"] - 1 <= c["start"] * 30 < c["end"] * 30 <= s["end"] + 1
                    for c in caps
                ),
                "scene captions",
            )
    for (left, right), event in zip(pairwise(scenes), by_role["transition"][1:-1], strict=True):
        require(left["end"] == right["start"] and event["end"] <= right["end"], "transition timing")
        if left["proof"] or right["proof"] or left["risk"] or right["risk"]:
            require(event["effect"] == "caption_wipe", "protected cut")
    return dict(
        complete=True,
        scenes=len(scenes),
        scene_joins=len(joins) - 2,
        captions=len(caps),
        music=plan["music"],
        roles={k: len(v) for k, v in by_role.items()},
    )


def compose(
    scenes: list[Row],
    caps: list[Row],
    rebuilt: list[int],
    preset: str,
    seed: int,
    intensity: str,
    reduced: bool,
    music: bool,
    variant: int = 0,
) -> Row:
    opening, join, decor, accent, secondary, hook, outro = TEMPLATES[preset]

    def title(scene: Row, default: str) -> tuple[str, str | None]:
        words = " ".join(c["text"] for c in caps if c["scene"] == scene["id"]).upper().split()
        if len(words) < 2 or len(" ".join(words)) > 40:
            return default, None
        idx = min(range(1, len(words)), key=lambda i: abs(len(" ".join(words[:i])) - len(" ".join(words[i:]))))
        top, bottom = " ".join(words[:idx]), " ".join(words[idx:])
        return (top, bottom) if max(len(top), len(bottom)) <= 21 else (default, None)

    hook_top, hook_bottom = title(scenes[0], hook)
    end_top, end_bottom = title(scenes[-1], outro) if len(scenes) > 1 else (outro, None)
    n = scenes[-1]["end"] + OUTRO
    events: list[Row] = []
    fallback: list[Row] = []

    def add(role: str, k: str, a: int, b: int, **params: object) -> None:
        events.append(dict(role=role, effect=k, start=a, end=b, anchor=f"{role}-{a}", params=params))

    def change(effect: str, to: str, at: int, reason: str) -> str:
        fallback.append(dict(effect=effect, replacement=to, frame=at, reason=reason))
        return to

    if variant:
        opening = sorted(OPENINGS)[(sorted(OPENINGS).index(opening) + variant) % len(OPENINGS)]
        join = sorted(DURATIONS)[(sorted(DURATIONS).index(join) + variant // len(OPENINGS)) % len(DURATIONS)]
    risk = any(s["risk"] for s in scenes)
    if reduced or (risk and decor in {"thunder", "speed", "laser", "club"}):
        decor = change(decor, "focus", 0, "reduced_motion" if reduced else "source_light")
    if reduced:
        opening = change(opening, "curtains", 0, "reduced_motion")
    salt = int(digest([preset, seed, variant])[:12], 16)
    density = {"low": 0.55, "medium": 1.0, "high": 1.25}[intensity]

    def decorate(a: int, b: int, card: bool) -> None:
        add("decor", decor, a, b, rect=[0.05, 0.10, 0.95, 0.87 if card else 0.31], salt=salt + a, density=density)

    add("intro", opening, 0, INTRO - 4)
    add("sfx", "rise", 0, 19)
    decorate(0, INTRO, True)
    add("hook", "pop_title", 2, INTRO, rect=[0.075, 0.20, 0.925, 0.54], top=hook_top, bottom=hook_bottom)
    add("transition", "caption_wipe" if reduced else "gold_sweep", INTRO - 10, INTRO)
    add("sfx", "sweep", INTRO - 10, INTRO)
    used = False
    for i, s in enumerate(scenes):
        a, b = s["start"], s["end"]
        if i:
            previous = scenes[i - 1]
            reason = ""
            if previous["proof"] or s["proof"]:
                reason = "proof"
            elif reduced or previous["risk"] or s["risk"]:
                reason = "reduced_motion" if reduced else "source_light"
            effect = join if not used else "soft_focus"
            if not reason and b - a < DURATIONS[effect] + 3:
                reason = "short_scene"
            if reason:
                k = change(effect, "caption_wipe", a, reason)
                length = min(12, b - a)
            else:
                k = effect
                length = DURATIONS[k]
                used = True
            add("transition", k, a, a + length)
            add(
                "sfx",
                {"paper_tear": "rip", "burst": "pop", "gold_sweep": "bell"}.get(k, "sweep"),
                a,
                a + min(length, 17),
            )
        if not s["proof"] and not s["risk"] and b - a >= 12:
            for pos in range(a, b, 150):
                if b - pos >= 12:
                    decorate(pos, min(pos + 150, b), False)

    tail = n - OUTRO
    add("transition", "caption_wipe" if reduced else "gold_sweep", tail, tail + 13)
    add("sfx", "sweep", tail, tail + 12)
    decorate(tail, n, True)
    add("outro", "pop_title", tail + 12, n, rect=[0.06, 0.20, 0.94, 0.54], top=end_top, bottom=end_bottom, card=True)
    add("sfx", "bell", tail + 12, n - 6)
    plan = dict(
        version=3,
        frames=n,
        fps=30,
        preset=preset,
        variant=variant,
        seed=seed,
        events=events,
        scenes=scenes,
        captions=caps,
        caption_digest=digest(caps),
        rebuilt_captions=rebuilt,
        music="project" if music else "generated",
        palette=[accent, secondary],
        fallbacks=fallback,
    )
    coverage(plan)
    return plan
