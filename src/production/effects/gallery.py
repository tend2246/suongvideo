"""Static, local comparison page for completed variants."""

import json
from pathlib import Path

from jinja2 import Environment

from .planner import PRESETS, TEMPLATES, Row


def gallery(root: Path, summary: Row) -> None:
    cards = []
    for item in summary["items"]:
        if item.get("file") != "preview.mp4" or item["status"] == "fail":
            continue
        folder = Path(item["folder"])
        if not (folder / "preview.mp4").is_file():
            continue
        name = item["preset"]
        if name in TEMPLATES:
            intro, join, decor, color, _, hook, _ = TEMPLATES[name]
        else:
            color, pool, join = PRESETS[name]
            intro, decor, hook = "preset", pool[0], name
        if item.get("coverage", {}).get("complete"):
            events = json.loads((folder / "effects_plan.json").read_bytes())["plan"]["events"]
            grouped: dict[str, list[str]] = {}
            for e in events:
                grouped.setdefault(e["role"], []).append(e["effect"])
                if e["role"] == "hook":
                    hook = " ".join(x for x in (e["params"]["top"], e["params"].get("bottom")) if x)
            intro, decor = grouped["intro"][0], grouped["decor"][0]
            join = " + ".join(dict.fromkeys(grouped["transition"]))
        cards.append(
            dict(
                name=name,
                folder=folder.relative_to(root).as_posix(),
                intro=intro,
                join=join,
                decor=decor,
                color=color,
                hook=hook,
            )
        )
    if not cards:
        return
    html = Path(__file__).with_name("gallery.html").read_text(encoding="utf8")
    page = Environment(autoescape=True).from_string(html).render(cards=cards)
    (root / "index.html").write_text(page, encoding="utf8")
