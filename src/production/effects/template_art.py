"""Procedural, seedable ASS art in a 1080 × 1920 coordinate system."""

from __future__ import annotations

import math
import random
from collections.abc import Sequence

from .graphics import stamp
from .planner import Row

WHITE = "FFFFFF"


def poly(points: Sequence[tuple[float, float]]) -> str:
    return "m " + " ".join(f"{round(x)} {round(y)}" + (" l" if i == 0 else "") for i, (x, y) in enumerate(points))


def star(r: int, points: int, depth: float) -> str:
    # libass computes alignment relative to the drawing origin, including the baseline.
    origin = r if r >= 300 else 0
    return poly(
        [
            (
                origin + math.cos(i * math.pi / points) * r * (depth if i % 2 else 1),
                origin + math.sin(i * math.pi / points) * r * (depth if i % 2 else 1),
            )
            for i in range(points * 2)
        ]
    )


def bgr(color: str) -> str:
    return color[5:7] + color[3:5] + color[1:3]


def cut_edge(step: int, count: int, side: int) -> list[tuple[int, int]]:
    d = round(600 * ((step + 1) / count) ** 2)
    rng = random.Random(466)
    return [
        (540 + side * d + round(13 * math.sin(y * 0.009) + 5 * math.sin(y * 0.061)) + rng.randrange(-6, 7), y)
        for y in range(0, 1921, 8)
    ]


def art(e: Row, palette: list[str], mask: bool = False) -> list[str]:
    a, b = e["start"], e["end"]
    k, p = e["effect"], e["params"]
    c, d = map(bgr, palette)
    ms = (b - a) * 1000 // 30
    fade = min(ms // 4, 190)
    rows = []

    def add(tags: str, path: str, z: int = 1, start: int = a, end: int = b) -> None:
        rows.append(f"Dialogue: {z},{stamp(start)},{stamp(end)},FX,,0,0,0,,{{{tags}}}{path}")

    def shape(path: str, pos: str, color: str = c, alpha: int = 40, blur: int = 0, extra: str = "", z: int = 1) -> None:
        add(rf"\p1\bord0\shad0\1c&H{color}&\alpha&H{alpha:02X}&\blur{blur}\fad({fade},{fade})" + pos + extra, path, z)

    if k == "paper_tear":
        for j in range(b - a):
            for side in (-1, 1):
                edge = cut_edge(j, b - a, side)
                if mask:
                    pts = [*edge, (540 + side * 550, 1920), (540 + side * 550, 0)]
                else:
                    pts = edge + [(x + side * (8 + y % 7), y) for x, y in reversed(edge)]
                add(r"\an7\pos(0,0)\p1\bord0\shad0\1c&HFFFFFF&", poly(pts), 0, a + j, a + j + 1)
        return rows
    if k == "rgb_ring":
        # Concentric RGB trails expand through the cut, leaving the subject visible.
        for i, col in enumerate(("FFEA36", "A848FF", "64F9FF")):
            shape(
                star(340, 48, 1),
                r"\an5\pos(540,875)",
                col,
                64,
                5,
                rf"\1a&HFF&\bord15\3c&H{col}&\fscx{54 + i * 15}\fscy{54 + i * 15}"
                rf"\t(0,{ms},\fscx{430 + i * 15}\fscy{430 + i * 15})",
            )
        return rows
    if k == "speed_rays":
        for side in (-1, 1):
            for i in range(13):
                y = 110 + 135 * i
                x = 540 + side * 540
                length = 105 + (i * 73) % 185
                tip = (x - side * length, y + (945 - y) * length / 550)
                shape(
                    poly([(x, y - 9), tip, (x, y + 9)]),
                    rf"\an7\move({side * 95},0,0,0)",
                    WHITE if i % 3 else c,
                    64,
                    2,
                )
        return rows
    if k == "amber_edge":
        for side in (-1, 1):
            x = 540 + 540 * side
            for offset, width, blur, alpha in [(0, 120, 80, 117), (95, 14, 10, 70)]:
                edge = x - offset * side
                shape(
                    poly(
                        [
                            (edge, 0),
                            (edge - width * side, 0),
                            (edge - side * (width + 45), 1920),
                            (edge - side * 45, 1920),
                        ]
                    ),
                    r"\an7\pos(0,0)",
                    "429CFF",
                    alpha,
                    blur,
                )
        return rows
    if k == "caption_wipe":
        # A graphic cut on the caption track, leaving the demonstration itself untouched.
        for j, col in enumerate([c, WHITE, d]):
            x0 = 74 - j * 62
            x1 = 720 - j * 62
            shape(
                poly([(0, 0), (210, 0), (195, 12), (-15, 12)]),
                rf"\clip(80,1502,1000,1540)\move({x0},1514,{x1},1514)",
                col,
                12,
                1,
            )
        return rows
    if e["role"] == "transition":
        if k in {"diagonal", "gift_wrap", "gold_sweep"}:
            for i in range(2 if k == "gift_wrap" else 1):
                for delta, w, col in [(0, 132, c), (-92, 24, WHITE), (112, 45, d)]:
                    x = -520 + delta
                    if i:
                        x = 1080 - x
                    shape(
                        poly([(0, 0), (w, 0), (w + 420, 1920), (420, 1920)]),
                        rf"\move({x},0,{1080 - x},0)",
                        col,
                        110 if k == "gold_sweep" else 20,
                        35 if k == "gold_sweep" else 2,
                    )
        if k in {"burst", "iris_wipe"}:
            shape(
                star(340, 18 if k == "burst" else 48, 0.54 if k == "burst" else 1),
                r"\an5\pos(540,860)",
                c,
                50,
                4,
                rf"\1a&HFF&\bord22\3c&H{c}&\fscx35\fscy35\t(0,{ms},\fscx410\fscy410)",
            )
        return rows
    if e["role"] == "intro":
        if k in {"slide_card", "zoom_card"}:
            return rows
        # The matte retracts over the live source. Each frame uses an inverse vector clip.
        for j in range(b - a):
            u = 1 - (1 - (j + 1) / (b - a)) ** 3
            if k in {"iris", "portal", "diamond"}:
                ring = poly(
                    [
                        (540 + 1180 * u * math.cos(i * math.tau / 64), 960 + 1180 * u * math.sin(i * math.tau / 64))
                        for i in range(0, 64, 16 if k == "diamond" else 1)
                    ]
                )
                clip = rf"\iclip({ring})"
            elif k == "curtains":
                clip = rf"\iclip({round(540 - 540 * u)},0,{round(540 + 540 * u)},1920)"
            elif k == "shutters":
                clip = (
                    "\\iclip("
                    + " ".join(
                        poly([(0, y), (1080, y), (1080, y + 240 * u), (0, y + 240 * u)]) for y in range(0, 1920, 240)
                    )
                    + ")"
                )
            else:
                clip = rf"\iclip(0,0,1080,{round(u * 1920)})"
            add(
                r"\pos(0,0)\p1\bord0\1c&H1C1009&" + rf"\alpha&H{round(26 + 229 * u**3):02X}&" + clip,
                "m 0 0 l 1080 0 1080 1920 0 1920",
                0,
                a + j,
                a + j + 1,
            )
            if k == "scan":
                y = round(u * 1920)
                add(rf"\pos(0,{y})\p1\bord0\blur7\1c&H{c}&", "m 0 0 l 1080 0 1080 12 0 12", 1, a + j, a + j + 1)
        if k == "portal":
            for i, col in enumerate([c, d, WHITE]):
                shape(
                    star(360, 48, 1),
                    r"\an5\pos(540,960)",
                    col,
                    60,
                    5,
                    rf"\1a&HFF&\bord{14 - i * 4}\3c&H{col}&\fscx2\fscy2\t(0,{ms // 2 + i * 85},\fscx365\fscy365)",
                )
        return rows
    if "rect" not in p:
        return rows
    x, y, r, h = [round(n * size) for n, size in zip(p["rect"], [1080, 1920, 1080, 1920], strict=True)]
    clip = rf"\clip({x},{y},{r},{h})"
    if k == "pop_title":
        if e["role"] == "hook" or p.get("card"):
            shape(poly([(0, 0), (560, 0), (540, 12), (-20, 12)]), r"\move(120,1080,270,1080,0,300)", c, 14, 1)
            shape(poly([(0, 0), (140, 0), (130, 8), (-10, 8)]), r"\move(770,743,470,743,0,300)", d, 16, 1)
        texts = [p["top"]] + ([p["bottom"]] if p.get("bottom") else [])
        for j, text in enumerate(texts):
            col = WHITE if j == 0 and len(texts) > 1 else (d if e["role"] == "outro" else c)
            size = min(104, (r - x) * 145 // (100 * max(1, len(text))), (h - y) // 4)
            baseline = max(y + 80 + 88 * (len(texts) - 1), min(h - 80, 1440))
            if e["role"] == "hook" or p.get("card"):
                baseline = 1004 if len(texts) > 1 else 933
            pos = rf"\an5\pos({(x + r) // 2},{baseline - 88 * (len(texts) - j - 1)})"
            base = clip + pos + rf"\fnSegoe UI Black\b1\fs{size}\1c&H{col}&\fad(20,45)\q2"
            base += r"\fscx72\fscy89\t(0,80,\fscx91\fscy106)\t(80,174,\fscx85\fscy100)"
            add(base + rf"\bord12\blur24\3c&H{col}&\alpha&H66&", text, 4)
            add(base + r"\bord4\blur1\3c&H110D06&\shad2", text, 5)
        return rows
    rng = random.Random(p["salt"])
    ri = rng.randint
    density = p["density"]
    if k in {"snow_hud", "hud", "grid"}:
        for i in range(4):
            yy = y + round((h - y) * [0.04, 0.25, 0.69, 0.88][i])
            if k == "grid":
                shape("m 0 0 l 1080 0 1080 3 0 3", clip + rf"\move(0,{yy},0,{yy + 100})", c, 135)
            else:
                digits = " ".join(str(ri(10000, 99999)) for _ in range(8))
                add(
                    clip
                    + rf"\move({x - 40},{yy},{x - 408},{yy})\fnConsolas\b1\fs{ri(42, 74)}\bord0"
                    + rf"\1c&H{'55DAFF' if k == 'snow_hud' else c}&\alpha&HC4&\fad({fade},{fade})",
                    digits,
                )
    if k in {"grid", "focus", "hud"}:
        for i in (-1, 1):
            for j in (-1, 1):
                xx, yy = (x + 20 if i > 0 else r - 20), (y + 20 if j > 0 else h - 20)
                shape(
                    poly([(0, 0), (i * 98, 0), (i * 98, j * 5), (i * 5, j * 5), (i * 5, j * 83), (0, j * 83)]),
                    clip + rf"\pos({xx},{yy})",
                    c,
                    65,
                )
        return rows
    if k in {"club", "laser"}:
        for i in range(8):
            xx = x + (r - x) * (i % 4) // 3
            yy = y if i < 4 else h
            w = 68 if k == "club" else 9
            shape(
                poly([(0, 0), (w, 0), (w * 3, (h - y) * (-1 if i >= 4 else 1)), (0, (h - y) * (-1 if i >= 4 else 1))]),
                clip + rf"\pos({xx},{yy})",
                d if i % 2 else c,
                191 if k == "club" else 143,
                46 if k == "club" else 6,
                rf"\frz{-32 + i * 6}\t(0,{ms // 2},\frz{42 - i * 8})\t({ms // 2},{ms},\frz{-32 + i * 6})",
            )
        return rows
    if k in {"christmas", "lantern"}:
        for i in range(9):
            xx = x + (r - x) * (i + 1) // 10
            yy = y + 48 + round(63 * math.sin(i * 0.85) ** 2)
            col = c if i % 2 else d
            shape("m 0 0 l 3 0 3 135 0 135", clip + rf"\pos({xx},{yy - 135})", "75CFFF", 65)
            pos = clip + rf"\an5\pos({xx},{yy})"
            shape(star(35, 16, 1), pos, col, 100, 18)
            if k == "lantern":
                shape("m -24 -26 b -46 -18 -46 18 -24 26 l 24 26 b 46 18 46 -18 24 -26", pos, "3137EB", 18, 1)
                shape(
                    "m -22 -29 l 22 -29 22 -23 -22 -23 m -22 24 l 22 24 22 30 -22 30 m -3 30 l 3 30 3 62 -3 62",
                    clip + rf"\pos({xx},{yy})",
                    "42DAFF",
                    10,
                )
            else:
                shape(star(17, 14, 1), pos, col, 18, 1)
    if k == "thunder":
        for i in range(2):
            xx = x + (r - x) * (1 if not i else 8) // 10
            path = poly([(0, 0), (-48, 120), (-18, 118), (-95, 286), (25, 86), (-10, 88), (18, 0)])
            shape(path, clip + rf"\pos({xx},{y})", d, 88, 5, rf"\t(0,{ms // 2},\alpha&HFB&)")
    figures = {
        "hearts": "m 0 24 b -56 -10 -15 -37 0 -15 b 15 -37 56 -10 0 24",
        "leaves": "m 0 26 b -39 -9 -14 -23 19 -32 b 26 -6 11 17 0 26",
        "bats": "m 0 -4 l -9 -14 -11 -5 -46 -22 -38 8 -26 3 -10 14 0 20 10 14 26 3 38 8 46 -22 11 -5 9 -14",
        "confetti": "m 0 0 l 12 0 12 31 0 31",
        "pixels": "m 0 0 l 22 0 22 22 0 22",
        "blossoms": star(25, 5, 0.47),
        "stars": star(26, 4, 0.20),
        "rain": "m 0 0 l 3 0 -19 79 -22 79",
        "thunder": "m 0 0 l 4 0 -19 96 -22 96",
        "sparks": "m 0 0 l 4 0 7 30 1 18",
        "bokeh": star(58, 16, 1),
        "bubbles": star(35, 16, 1),
        "speed": "m 0 0 l 12 0 6 240",
    }
    count = 85 if k in {"rain", "thunder", "sparks"} else 34
    for i in range(round(count * density)):
        xx = ri(x, r)
        yy = ri(y - 330, h)
        scale = ri(34, 105)
        size = scale
        col = rng.choice([c, d, WHITE])
        dx = ri(-108, 108)
        dy = ri(325, 1090)
        alpha = ri(36, 133)
        blur = ri(0, 3)
        path = figures.get(k, "")
        ext = ""
        if k in {"rain", "thunder"}:
            dx, dy = -370, 1540
        elif k in {"bubbles", "sparks", "bokeh"}:
            yy += 320
            dy = -dy
            if k == "bokeh":
                blur = 19
                alpha = 176
            if k == "bubbles":
                ext = rf"\1a&HFF&\bord3\3c&H{col}&"
        elif k == "speed":
            xx = rng.choice([ri(x, x + (r - x) // 5), ri(r - (r - x) // 5, r)])
            dy = -1400
            yy += 500
            alpha = 116
        elif k == "bats":
            dx = 580
            dy = -320
            col = "32162B"
        elif not path:
            col = WHITE if i % 3 else "FFD564"
            path = star(35, 6, 0.19)
            size = ri(66, 115)
            if k == "lantern":
                col = rng.choice([c, d])
                path = star(19, 4, 0.24)
            if i % 2:
                size = ri(11, 25)
                path = star(26, 10, 1)
        if k not in {"rain", "thunder", "speed", "bats"}:
            ext += rf"\frz{ri(0, 90)}\t(0,{ms},\frz{ri(110, 270)})"
        shape(
            path,
            clip + rf"\an5\move({xx},{yy},{xx + dx},{yy + dy})",
            col,
            alpha,
            blur,
            ext + rf"\fscx{size}\fscy{size}",
        )
    return rows
