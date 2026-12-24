"""Original vector motion graphics rendered by FFmpeg's libass filter."""

from __future__ import annotations

import math

from .planner import ART, Row


def stamp(frame: int) -> str:
    # ASS uses centiseconds. Round down so the first excluded frame never shows the overlay.
    cs = frame * 100 // 30
    return f"{cs // 360000}:{cs // 6000 % 60:02}:{cs // 100 % 60:02}.{cs % 100:02}"


def graphics(plan: Row, *, mask: bool = False) -> str:
    rows = [
        """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
ScaledBorderAndShadow: yes
[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,\
Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: FX,Arial,18,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1
[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text"""
    ]
    for e in plan["events"]:
        if "role" in e:
            from .template_art import art

            if (not mask and e["role"] != "sfx") or (mask and e["effect"] == "paper_tear"):
                rows.extend(art(e, plan["palette"], mask))
            continue
        if e["effect"] in ART and "asset" not in e["params"]:
            rows.extend(shapes(e))
    return "\n".join(rows) + "\n" if len(rows) > 1 else ""


def shapes(e: Row) -> list[str]:
    p = e["params"]
    kind = e["effect"]
    x, y, r, b = [round(a * d) for a, d in zip(p["rect"], [1080, 1920, 1080, 1920], strict=True)]
    w, h = r - x, b - y
    cx, cy = w // 2, h // 2
    color = p.get("color", "#20D9FF")
    bgr = color[5:7] + color[3:5] + color[1:3]
    ms = round((e["end"] - e["start"]) * 1000 / 30)
    lines = []

    def draw(path: str, blur: int = 0, opacity: float = 1.0, move: int = 0, white: bool = False) -> None:
        alpha = 255 - round(255 * opacity * p.get("opacity", 0.7))
        pos = rf"\move({x - move},{y},{x + move},{y})" if move else rf"\pos({x},{y})"
        fade = min(ms // 3, 165)
        style = (
            pos
            + rf"\clip({x},{y},{r},{b})\an7\p1\bord0\shad0\blur{blur}"
            + rf"\1c&H{'FFFFFF' if white else bgr}&\alpha&H{alpha:02X}&\fad({fade},{fade})"
        )
        lines.append(f"Dialogue: 0,{stamp(e['start'])},{stamp(e['end'])},FX,,0,0,0,,{{{style}}}{path}{{\\p0}}")

    def poly(points: list[tuple[float, float]]) -> str:
        return "m " + " ".join(f"{round(a)} {round(b1)}" + (" l" if i == 0 else "") for i, (a, b1) in enumerate(points))

    def rect(a: int, d: int, ww: int, hh: int) -> str:
        return poly([(a, d), (a + ww, d), (a + ww, d + hh), (a, d + hh)])

    if kind in {"corner_brackets", "soft_border", "edge_glow"}:
        size = min(100, w // 4, h // 4)
        for i, j, dx, dy in [(12, 12, 1, 1), (w - 12, 12, -1, 1), (12, h - 12, 1, -1), (w - 12, h - 12, -1, -1)]:
            length = w // 2 if kind == "soft_border" else size
            tall = h // 2 if kind == "soft_border" else size
            for path in [rect(i, j, dx * length, dy * 6), rect(i, j, dx * 6, dy * tall)]:
                if kind == "edge_glow":
                    draw(path, 18)
                    draw(path, 7)
                draw(path)
            if kind != "soft_border":
                for q in range(5):
                    draw(rect(i + dx * (size + 12 + q * 11), j, dx * 5, dy * 6), opacity=1.0 - q * 0.13)
        if kind == "edge_glow":
            for i in (0, w - 35):
                draw(rect(i, 0, 35, h), 32)
    elif kind == "light_sweep":
        for a, blur in [(90, 34), (12, 5)]:
            draw(
                poly([(cx + 125, 0), (cx + 125 + a, 0), (cx - 125 + a, h), (cx - 125, h)]),
                blur,
                move=w // 2 + 180,
                white=a == 12,
            )
    elif kind == "cold_ribbon":
        for sign in [-1, 1]:
            for z in range(9):
                pts = [
                    (k * w / 48, cy + sign * (h * 0.36 + 38 * math.sin(k * 0.16 + z * 0.09) + z * 5)) for k in range(49)
                ]
                draw(poly(pts + [(a, d + 4) for a, d in reversed(pts)]), 1, move=100)
    elif kind == "speed_lines":
        for i in range(33):
            angle = i * math.tau / 33

            def pt(rad: float, d: float) -> tuple[float, float]:
                return cx + rad * w * math.cos(d), cy + rad * h * math.sin(d)

            draw(poly([pt(0.42 + i % 5 * 0.017, angle), pt(0.71, angle - 0.009), pt(0.71, angle + 0.009)]))
    elif kind == "sparkle":
        for i in range(14):
            a = round(w * (0.08 + 0.84 * ((i * 37) % 17) / 17))
            d = round(h * (0.11 + 0.75 * (i % 2) + 0.04 * math.sin(i)))
            draw(
                poly(
                    [
                        (
                            a + math.cos(k * math.pi / 4) * (25 if k % 2 == 0 else 5),
                            d + math.sin(k * math.pi / 4) * (25 if k % 2 == 0 else 5),
                        )
                        for k in range(8)
                    ]
                ),
                1,
                move=48,
            )
    elif kind == "pointer":
        draw(
            poly(
                [
                    (25, cy - 10),
                    (109, cy - 10),
                    (109, cy - 32),
                    (161, cy),
                    (109, cy + 32),
                    (109, cy + 10),
                    (25, cy + 10),
                ]
            )
        )
    elif kind == "accent_bar":
        for k in range(3):
            draw(rect(12 + k * 16, 12, 9, min(105, h - 20)), opacity=1 - 0.25 * k)
    elif kind == "focus_ring":
        rad = min(cx, cy) - 22
        for i in range(60):
            angle = i * math.pi / 30
            pts = [
                (cx + (rad - d) * math.cos(angle + q), cy + (rad - d) * math.sin(angle + q))
                for d, q in [(0, 0), (0, 0.07), (15 if i % 5 == 0 else 5, 0.07), (15 if i % 5 == 0 else 5, 0)]
            ]
            draw(poly(pts), white=i % 5 == 0)
    return lines
