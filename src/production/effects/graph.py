"""FFmpeg graph builders. No shell fragments or external expressions in effect plans."""

from __future__ import annotations

from pathlib import Path

from src.production.filter_paths import graph_path

from .graphics import graphics
from .planner import ART, CAMERA, JOIN, Row


def template_filter(
    chains: list[str], label: str, out: str, e: Row, plan: Row, work: Path, width: int, height: int
) -> str:
    """Only sample the previous shot for the paper transition. ASS stays above the scene."""
    a, b, k = e["start"], e["end"], e["effect"]
    gate = f"enable='between(n,{a},{b - 1})'"
    if k in {"slide_card", "zoom_card"}:
        start = 0.74 if k == "slide_card" else 0.35
        u = f"clip((n/{b - 1}-.58)/.42,0,1)"
        size = f"({start}+(1-{start})*({u})*({u})*(3-2*({u})))"
        x = "(W-w)/2" + (f"+W*pow(max(0,1-t*30/{b}*3),3)" if k == "slide_card" else "")
        chains.extend(
            [
                f"[{label}]split[bg][fg]",
                f"[bg]gblur=sigma=19:{gate},eq=brightness=-0.08:{gate}[soft]",
                f"[fg]trim=end_frame={b},scale=w='2*trunc(iw*{size}/2)':h=-2:eval=frame[card]",
                f"[soft][card]overlay=x='{x}':y='(H-h)/2':eof_action=pass:repeatlast=0:{gate}[{out}]",
            ]
        )
    elif k == "paper_tear":
        path = work / "tear.ass"
        path.write_text(graphics(plan, mask=True), encoding="utf8")
        chains.extend(
            [
                f"[{label}]split[old][live]",
                f"[old]loop=loop={b - a}:size=1:start={a - 1},trim=end_frame={b},settb=1/30,setpts=N[held]",
                f"color=black:s={width}x{height}:r=30,trim=end_frame={b},format=gray,"
                f"ass=filename={graph_path(path)},lut=y='clip((val-16)*255/219,0,255)'[paper]",
                "[held][paper]alphamerge[torn]",
                f"[live]hue=s=0:enable='between(n,{a},{b - 5})'[mono]",
                f"[mono][torn]overlay=repeatlast=0:eof_action=pass:{gate}[{out}]",
            ]
        )
    elif k in {"soft_focus", "chroma_whip", "burst"}:
        blur = "gblur=sigma=4" if k != "chroma_whip" else "gblur=sigma=1:sigmaV=23"
        if k == "chroma_whip":
            blur += f":{gate},chromashift=cbh=9:crh=-9"
        chains.append(f"[{label}]{blur}:{gate}[{out}]")
    else:
        return label
    return out


def join_slots(chains: list[str], frames: list[int], plan: Row) -> str:
    transitions = {e["start"]: e for e in plan["events"] if e["effect"] in JOIN}
    total = 0
    label = ""
    for i, n in enumerate(frames):
        chains.append(f"[v{i}]tpad=stop_mode=clone:stop=2,trim=end_frame={n},settb=1/30,setpts=N[s{i}]")
        if i:
            e = transitions.get(total)
            if e:
                duration = e["end"] - e["start"]
                # xfade promotes the whole input to 4:4:4. Isolate just the overlap
                # so an adjacent proof shot never goes through chroma resampling.
                chains.extend(
                    [
                        f"[{label}]format=yuv420p,split[keep{i}][last{i}]",
                        f"[last{i}]tpad=stop_mode=clone:stop={duration}[pad{i}]",
                        f"[s{i}]format=yuv420p,split[first{i}][rest{i}]",
                        f"[keep{i}][rest{i}]concat=n=2:v=1:a=0,settb=1/30,setpts=N[clean{i}]",
                        f"[pad{i}][first{i}]xfade=transition={JOIN[e['effect']]}:duration={duration / 30:.8f}:"
                        f"offset={total / 30:.8f},format=yuv420p,settb=1/30,setpts=N[fade{i}]",
                    ]
                )
                step = f"[clean{i}][fade{i}]overlay=repeatlast=0:enable='gte(t,{total}/30)*lt(t,{total + duration}/30)'"
            else:
                step = f"[{label}][s{i}]concat=n=2:v=1:a=0"
            label = f"joint{i}"
            chains.append(step + f",format=yuv420p,settb=1/30,setpts=N[{label}]")
        else:
            label = "s0"
        total += n
    return label


def compile_effects(
    chains: list[str],
    label: str,
    plan: Row,
    width: int,
    height: int,
    work: Path,
    asset_labels: dict[str, int] | None = None,
) -> str:
    cameras = []
    dx = []
    dy = []
    for e in plan["events"]:
        k = e["effect"]
        if k not in CAMERA:
            continue
        a, b = e["start"], e["end"]
        u = f"((in-{a})/{b - a - 1})"
        pulse = f"pow(sin(PI*{u}),2)"
        if k == "bounce_zoom":
            pulse += f"*(0.75-0.25*cos(3*PI*{u}))"
        if k in {"slow_push", "slow_pull"}:
            pulse = f"pow(sin(PI*{u}),2)" if k == "slow_push" else f"pow(sin(PI*pow({u},0.55)),2)"
        gate = f"between(in,{a},{b - 1})"
        cameras.append(f"if({gate},{e['params'].get('scale', 1.05) - 1:.6f}*{pulse},0)")
        if k in {"micro_shake", "micro_pan"}:
            freq = 6 if k == "micro_shake" else 1
            dx.append(f"if({gate},0.43*sin({freq}*PI*{u}),0)")
            if k == "micro_shake":
                dy.append(f"if({gate},0.33*cos(5*PI*{u}),0)")
    if cameras:
        z = "1+" + "+".join(cameras)
        x = "(iw-iw/zoom)*(" + "+".join(["0.5", *dx]) + ")"
        y = "(ih-ih/zoom)*(" + "+".join(["0.5", *dy]) + ")"
        chains.append(f"[{label}]zoompan=z='{z}':x='{x}':y='{y}':d=1:s={width}x{height}:fps=30[fxcam]")
        label = "fxcam"
    for i, e in enumerate(plan["events"]):
        k = e["effect"]
        a, b = e["start"], e["end"]
        enable = f"enable='between(n,{a},{b - 1})'"
        out = f"fx{i}"
        if "role" in e:
            if e["role"] in {"intro", "transition"}:
                label = template_filter(chains, label, out, e, plan, work, width, height)
            continue
        if "asset" in e["params"]:
            idx = (asset_labels or {})[e["params"]["asset"]]
            x, y, x2, y2 = e["params"]["rect"]
            w, h = int(width * (x2 - x)), int(height * (y2 - y))
            opacity = e["params"]["opacity"]
            chains.append(
                f"[{idx}:v]setpts=PTS-STARTPTS,fps=30,trim=end_frame={b - a},"
                f"scale={w}:{h}:force_original_aspect_ratio=decrease,"
                f"format=rgba,colorchannelmixer=aa={opacity},settb=1/30,setpts=N+{a}[ov{i}]"
            )
            chains.append(
                f"[{label}][ov{i}]overlay=x={int(width * x)}:y={int(height * y)}:"
                f"repeatlast=0:eof_action=pass:shortest=0:enable='gte(t,{a}/30)*lt(t,{b}/30)'[{out}]"
            )
            label = out
            continue
        if k in ART or k in JOIN or k in CAMERA:
            continue
        shift = e["params"].get("shift_px", 3)
        filters = {
            "saturation_lift": "eq=saturation=1.1",
            "cool_shadows": "colorbalance=bs=0.06:rs=-0.035:gs=0.02:pl=1",
            "warm_midtones": "colorbalance=rm=0.04:bm=-0.03:pl=1",
            "film_curve": "curves=all='0/0 0.25/0.22 0.75/0.78 1/1'",
            "soft_vignette": "vignette=angle=PI/8",
            "rgb_split": f"rgbashift=rh={shift}:bh=-{shift}",
        }
        if k == "echo_trail":
            chains.extend(
                [
                    f"[{label}]split[orig{i}][trail{i}]",
                    f"[trail{i}]tmix=frames=3:weights='1 2 6'[ghost{i}]",
                    f"[orig{i}][ghost{i}]overlay=repeatlast=0:enable='gte(t,{a}/30)*lt(t,{b}/30)'[{out}]",
                ]
            )
        elif k == "strip_glitch":
            chains.extend(
                [
                    f"[{label}]split[orig{i}][strip{i}]",
                    f"[strip{i}]crop=iw-8:trunc(ih*0.072)*2:0:trunc(ih*.19)*2[g{i}]",
                    f"[orig{i}][g{i}]overlay=x=8:y=trunc(main_h*.19)*2:enable='gte(t,{a}/30)*lt(t,{b}/30)'[{out}]",
                ]
            )
        elif k == "lut_mix":
            lut = work / "t17.cube"
            if not lut.exists():
                lut.write_text(
                    "LUT_3D_SIZE 2\n0.01 0.03 0.07\n1 0.06 0\n0.02 0.94 0.1\n1 0.94 0.1\n"
                    "0 0.1 0.92\n1 0.07 0.89\n0 0.92 1\n1 0.97 0.89\n",
                    encoding="ascii",
                )
            chains.extend(
                [
                    f"[{label}]split[lutbase{i}][lutinput{i}]",
                    f"[lutinput{i}]lut3d=file={graph_path(lut)},format=yuv420p[lut{i}]",
                    f"[lutbase{i}][lut{i}]blend=all_expr='A*0.75+B*0.25':{enable}[{out}]",
                ]
            )
        elif k in {"film_curve", "rgb_split", "cool_shadows", "warm_midtones"}:
            chains.extend(
                [
                    f"[{label}]split[orig{i}][src{i}]",
                    f"[src{i}]{filters[k]}:{enable},format=yuv420p[processed{i}]",
                    f"[orig{i}][processed{i}]overlay=enable='gte(t,{a}/30)*lt(t,{b}/30)'[{out}]",
                ]
            )
        else:
            chains.append(f"[{label}]{filters[k]}:{enable}[{out}]")
        label = out
    ass = graphics(plan)
    if ass:
        path = work / "motion.ass"
        path.write_text(ass, encoding="utf8")
        chains.append(f"[{label}]ass=filename={graph_path(path)}[fxart]")
        label = "fxart"
    return label
