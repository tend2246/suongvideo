"""Resolve local, rights-checked replacements for built-in vector overlays."""

from pathlib import Path

from src.production.config import REPO_ROOT

from .inputs import checked, media, rights
from .planner import ART, CONFIG, Row

ROOT = REPO_ROOT / "assets/effects"


def validated(name: str) -> tuple[Path, str]:
    if Path(name).name != name or Path(name).suffix.lower() not in {".mov", ".png"}:
        raise ValueError("overlay must be a local PNG or MOV file in assets/effects")
    path = checked(ROOT / name)
    h = rights(path)
    meta = media(path, False)
    streams = [s for s in meta["streams"] if s["codec_type"] == "video"]
    if len(streams) != 1 or streams[0]["width"] * streams[0]["height"] > CONFIG["overlay_max_pixels"]:
        raise ValueError("invalid overlay size or stream count")
    v = streams[0]
    if not v["pix_fmt"].startswith(("rgba", "bgra", "argb", "yuva", "gbrap", "abgr")):
        raise ValueError("overlay needs an alpha channel")
    if path.suffix.lower() == ".png":
        if v["codec_name"] != "png":
            raise ValueError("invalid PNG")
    elif "mov" not in meta["format"]["format_name"] or float(v["duration"]) > CONFIG["max_seconds"]:
        raise ValueError("invalid MOV")
    return path, h


def bind_assets(plan: Row) -> Row:
    assets: dict[str, str] = {}
    overlays = CONFIG.get("overlays", {})
    for e in plan["events"]:
        if e["effect"] not in ART or e["effect"] not in overlays:
            continue
        name = overlays[e["effect"]]
        if name not in assets:
            _, assets[name] = validated(name)
        e["params"]["asset"] = name
    if assets:
        plan["assets"] = assets
    return plan


def asset_inputs(plan: Row, first: int) -> tuple[list[str], dict[str, int]]:
    args: list[str] = []
    labels: dict[str, int] = {}
    for name, expected in plan.get("assets", {}).items():
        path, h = validated(name)
        if expected != h:
            raise ValueError("stale overlay")
        labels[name] = first + len(labels)
        if path.suffix.lower() == ".png":
            args += ["-loop", "1", "-framerate", "30"]
        args += ["-i", str(path)]
    return args, labels
