"""Batch-safe adapter from a local, verified Xưởng Dựng archive to T17's renderer."""

from __future__ import annotations

import argparse
import math
import subprocess
import wave
import zipfile
import zlib
from array import array
from pathlib import Path
from tempfile import TemporaryDirectory

from src.production.config import load_production_config
from src.production.filter_paths import graph_path
from src.production.subtitle_gen import build_ass, check_safe_zone, load_style
from src.production.video_renderer import render_video
from src.qa.post_render import run_post_render

from .cli import build, write
from .graphics import graphics
from .inputs import rights, sha
from .layer_plan import compose, coverage
from .layers import captions, extract, prepare_layers
from .planner import TEMPLATES, Row, digest
from .qa import merge_qa
from .sound import RATE, SAMPLES


def beat(path: Path) -> None:
    """Four second instrumental loop. The existing renderer ducks it under the narration."""
    audio = array("h")
    for note in (54, 57, 61, 64, 52, 56, 59, 64):
        hz = 440 * 2 ** ((note - 69) / 12)
        for i in range(RATE // 2):
            t = i / RATE
            envelope = min(1, t * 150, (0.5 - t) * 40)
            bass = math.sin(math.tau * (54 * t + 2 * (1 - math.exp(-30 * t)))) * math.exp(-12 * t)
            key = math.sin(math.tau * hz * t) + 0.2 * math.sin(math.tau * hz * 2 * t)
            audio.append(round(envelope * (11000 * bass + 7200 * key * math.exp(-6 * t))))
    with wave.open(str(path), "wb") as stream:
        stream.setparams((1, 2, RATE, 0, "NONE", "NONE"))
        stream.writeframes(audio.tobytes())


def generate_card(path: Path) -> None:
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "gradients=s=540x960:r=30:c0=0x061329:c1=0x373473:c2=0x0b1b32:n=3:seed=32:speed=0.03",
            "-frames:v",
            "42",
            "-pix_fmt",
            "yuv420p",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            str(path),
        ],
        check=True,
        timeout=90,
    )


def verify_render(work: Path, plan: Row, subtitles: Path, music: Path) -> Row:
    """Verify the compiled layers as well as the requested plan before promoting a file."""
    counts = coverage(plan)
    graph = (work / "effects_graph.txt").read_text(encoding="utf8")
    for asset in (subtitles, work / "motion.ass", work / "template_sfx.wav"):
        if graph_path(asset) not in graph:
            raise ValueError(f"coverage: unbound {asset.name}")
    if "sidechaincompress=" not in graph or "[fxmix]" not in graph or not music.stat().st_size:
        raise ValueError("coverage: audio mix")
    if (work / "motion.ass").read_text(encoding="utf8") != graphics(plan):
        raise ValueError("coverage: motion layer")
    for i, (left, right) in enumerate(zip(plan["scenes"][:-1], plan["scenes"][1:], strict=True), 2):
        count = right["start"] - left["end"]
        if f"tpad=start_mode=clone:start={count}," not in graph.split(f"[v{i}]", 1)[0].split(";")[-1]:
            raise ValueError("coverage: missing bridge frames")
    lanes = {
        "slide_card": "[card]",
        "zoom_card": "[card]",
        "paper_tear": "[torn]",
        "soft_focus": "gblur=sigma=4",
        "burst": "gblur=sigma=4",
        "chroma_whip": "chromashift=",
    }
    with wave.open(str(work / "template_sfx.wav"), "rb") as stream:
        if stream.getnframes() != plan["frames"] * SAMPLES:
            raise ValueError("coverage: audio duration")
        for e in plan["events"]:
            if e["role"] == "sfx":
                stream.setpos(e["start"] * SAMPLES)
                if not any(stream.readframes((e["end"] - e["start"]) * SAMPLES)):
                    raise ValueError("coverage: silent sound cue")
            elif e["effect"] in lanes:
                gate = f"between(n,{e['start']},{e['end'] - 1})"
                if lanes[e["effect"]] not in graph or gate not in graph:
                    raise ValueError("coverage: missing video filter")
            elif not graphics({**plan, "events": [e]}):
                raise ValueError("coverage: missing graphic")
    return counts


def insert_bridges(edit: Row, plan: Row, source: Path, target: Path) -> Row:
    """Pad each incoming shot and its voice by the same number of frames.
    Always read the untouched master so variants cannot accumulate delay.
    """
    slots = [dict(slot) for slot in edit["slot_details"]]
    scenes = plan["scenes"]
    with wave.open(str(source), "rb") as wav:
        audio = bytearray(wav.readframes(wav.getnframes()))
    # Insert backwards at the original sample positions, preserving subframe timing.
    for i in range(len(scenes) - 1, 0, -1):
        gap = scenes[i]["start"] - scenes[i - 1]["end"]
        slot = slots[i + 1]
        slot["bridge_frames"] = gap
        slot["slot_duration_sec"] += gap / 30
        pos = slot["voice_sample"] * 2
        audio[pos:pos] = bytes(gap * SAMPLES * 2)
    if len(audio) != plan["frames"] * SAMPLES * 2:
        raise ValueError("coverage: bridge timing")
    with wave.open(str(target), "wb") as wav:
        wav.setparams((1, 2, RATE, 0, "NONE", "NONE"))
        wav.writeframes(audio)
    return {**edit, "slot_details": slots}


def render_layers(
    folder: Path, source: Path, pkg: Row, work: Path, edit: Row, clips: Row, cfg: Row, music: Path
) -> Row:
    plan = pkg["plan"]
    coverage(plan)
    if rights(source) != pkg["timeline"]["source_hash"]:
        raise ValueError("plan_stale")
    style = load_style()
    ass = build_ass(plan["captions"], style)
    if ass.count("\nDialogue:") != len(plan["captions"]) or check_safe_zone(ass, style):
        raise ValueError("coverage: captions missing or outside safe zone")
    subtitles = work / "captions.ass"
    subtitles.write_text(ass, encoding="utf8")
    job = work / f"render-{folder.name}"
    voice = work / "voice_with_bridges.wav"
    padded = insert_bridges(edit, plan, work / "voice.wav", voice)
    out = render_video(padded, clips, voice, subtitles, job, cfg, music_path=music, effects=plan)
    counts = verify_render(job, plan, subtitles, music)
    manifest: Row = dict(
        source_sha256=pkg["timeline"]["source_hash"],
        plan_sha256=digest(pkg),
        seed=plan["seed"],
        preset=plan["preset"],
        ffmpeg=pkg["ffmpeg"],
        events=len(plan["events"]),
        coverage=counts,
    )
    cfg = {**cfg, "post_render": {**cfg["post_render"], "required_manifest_keys": list(manifest)}}
    report = run_post_render(out, cfg, manifest=manifest, ass_text=ass, style=style)
    report["checks"]["fx_coverage"] = dict(status="pass", detail=counts)
    merge_qa(out, plan, report, folder / "qa_report.json")
    if report["status"] == "fail":
        raise ValueError("render QA: " + ", ".join(report["failures"]))
    manifest["light_review_seconds"] = [round(item["frame"] / 30, 2) for item in report["effects_findings"]]
    manifest["rebuilt_captions"] = plan["rebuilt_captions"]
    manifest.update(status="review", file="preview.mp4", sha256=sha(out), bytes=out.stat().st_size)
    (folder / "captions.ass").write_text(ass, encoding="utf8")
    write(folder / "effects_manifest.json", manifest)
    out.replace(folder / "preview.mp4")
    return manifest


def layer_job(
    args: argparse.Namespace, source: Path, root: Path, presets: list[str], seed: int, summary: Row, replay: Row | None
) -> None:
    if args.no_sfx or args.no_text or getattr(args, "markers", None):
        raise ValueError("mandatory ZIP effects: use project captions and sound, no marker overrides")
    if not replay and not args.preset and not getattr(args, "presets", None):
        presets = ["aero_review"] * len(presets)
    if any(name not in TEMPLATES for name in presets):
        raise ValueError("ZIP requires a full template, use --template aero_review or effects list")
    source_hash = rights(source)
    cfg = load_production_config()
    if cfg["render"]["fps"] != 30 or cfg["render"]["width"] * 16 != cfg["render"]["height"] * 9:
        raise ValueError("T17 ZIP requires 9:16 at 30 fps")
    folder = root
    if args.action == "batch":
        folder = root / f"{source.stem[:60]}-zip-{source_hash[:10]}"
        folder.mkdir()
    with TemporaryDirectory(dir=root) as tmp:
        work = Path(tmp)
        try:
            p = extract(source, work)
            caps, rebuilt = captions(p)
            scenes, edit, clips = prepare_layers(p, work, cfg)
        except (wave.Error, zipfile.BadZipFile, zlib.error, EOFError, OverflowError) as exc:
            raise ValueError(f"archive: {exc}") from exc
        music = work / p.nhac.file if p.nhac else work / "beat.wav"
        if args.action != "plan":
            generate_card(work / "card.mp4")
            if not p.nhac:
                beat(music)
        for i, name in enumerate(presets):
            timeline = (
                replay["timeline"]
                if replay
                else dict(
                    source_hash=source_hash,
                    seed=seed,
                    preset=name,
                    variant=presets[:i].count(name),
                    reduced_motion=args.reduced_motion,
                    intensity=args.intensity or "medium",
                )
            )
            if args.action == "variants":
                folder = root / f"{i + 1:02d}-{name}"
                folder.mkdir()
            plan = compose(
                scenes,
                caps,
                rebuilt,
                name,
                seed,
                timeline["intensity"],
                timeline["reduced_motion"],
                bool(p.nhac),
                timeline["variant"],
            )
            package = dict(
                version=1,
                engine="t17.layers.1",
                source=str(source.resolve()),
                markers=None,
                ffmpeg=build(),
                timeline=timeline,
                plan=plan,
                policy_sha256=digest([cfg, load_style(), TEMPLATES[name]]),
            )
            if replay and (replay != package or timeline["source_hash"] != source_hash):
                raise ValueError("plan_stale")
            write(folder / "effects_plan.json", package)
            result: Row = dict(
                source=source.name, folder=str(folder), preset=name, status="planned", coverage=coverage(plan)
            )
            if args.action != "plan":
                result.update(render_layers(folder, source, package, work, edit, clips, cfg, music))
            summary["items"].append(result)
            write(root / "summary.json", summary)
            print(source.name, name, result["status"], folder, flush=True)
