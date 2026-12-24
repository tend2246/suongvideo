"""Offline MP4 preview interface. Published videos still go through the production pipeline."""

from __future__ import annotations

import argparse
import json
import secrets
import subprocess
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from src.production.config import load_production_config
from src.qa.post_render import run_post_render

from .assets import asset_inputs, bind_assets
from .gallery import gallery
from .graph import compile_effects
from .inputs import checked, evidence_path, from_mp4, rights, sha
from .planner import CATALOG, CONFIG, PRESETS, TEMPLATES, Row, Timeline, digest, plan_effects
from .qa import merge_qa, screen
from .quick import choose, prepare
from .sound import soundtrack


def add_parser(sub: Any) -> None:
    group = sub.add_parser("effects", help="T17 • MP4 và ZIP tách lớp Xưởng Dựng (bản nháp)")
    commands = group.add_subparsers(dest="action", required=True)
    guided = commands.add_parser("quick", help="Chọn MP4, ZIP Xưởng Dựng hoặc thư mục ZIP và template theo hướng dẫn")
    guided.add_argument("--input", type=Path)
    for name in ("doctor", "list", "plan", "apply", "variants", "batch"):
        p = commands.add_parser(name)
        if name in {"doctor", "list"}:
            continue
        p.add_argument("--out-dir", type=Path, required=True)
        if name == "batch":
            p.add_argument("--input-dir", type=Path, required=True)
            p.add_argument("--zip-only", action="store_true", help="Chỉ nhận dự án ZIP Xưởng Dựng")
        else:
            g = p.add_mutually_exclusive_group(required=True)
            g.add_argument("--input", type=Path)
            if name == "apply":
                g.add_argument("--plan", type=Path)
            p.add_argument("--markers", type=Path)
        p.add_argument("--preset", "--template", choices=sorted(PRESETS.keys() | TEMPLATES.keys()))
        p.add_argument("--no-sfx", action="store_true", help="Giữ âm thanh gốc, bỏ âm nhấn của template")
        p.add_argument("--no-text", action="store_true", help="Bỏ chữ template, giữ chữ có sẵn")
        p.add_argument("--seed", type=int)
        p.add_argument("--intensity", choices=["low", "medium", "high"])
        p.add_argument("--reduced-motion", action="store_true")
        if name == "variants":
            p.add_argument("--presets", "--templates")
            p.add_argument("--count", type=int)


def write(path: Path, data: Row) -> None:
    tmp = path.with_suffix(".partial.json")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf8")
    tmp.replace(path)


def build() -> str:
    return subprocess.check_output(["ffmpeg", "-version"], text=True, errors="replace", timeout=10).splitlines()[0]


def doctor() -> int:
    print(build())
    print(subprocess.check_output(["ffprobe", "-version"], text=True, errors="replace", timeout=10).splitlines()[0])
    filters = subprocess.check_output(["ffmpeg", "-hide_banner", "-filters"], text=True, timeout=10)
    missing = [
        k
        for k in [
            "ass",
            "gradients",
            "sidechaincompress",
            "zoompan",
            "rgbashift",
            "scdet",
            "overlay",
            "lut3d",
            "blend",
            "tmix",
            "xfade",
            "eq",
            "curves",
            "colorbalance",
            "vignette",
            "gblur",
            "chromashift",
            "hue",
            "alphamerge",
            "loop",
            "amovie",
            "amix",
            "alimiter",
        ]
        if f" {k} " not in filters
    ]
    if "libx264" not in subprocess.check_output(["ffmpeg", "-hide_banner", "-encoders"], text=True, timeout=10):
        missing.append("libx264")
    print(
        "Thiếu:",
        missing or "không",
        "| Đồ họa vector ASS tích hợp |",
        len(CATALOG),
        "effects |",
        len(TEMPLATES),
        "templates",
    )
    return 2 if missing else 0


def render(source: Path, folder: Path, package: Row) -> Row:
    start = time.monotonic()
    t = Timeline.model_validate(package["timeline"])
    plan = package["plan"]
    if rights(source) != t.source_hash or bind_assets(plan_effects(t)) != plan:
        raise ValueError("plan_stale")
    temp = folder / "preview.partial.mp4"
    cfg = load_production_config()
    r = cfg["render"]
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        chains = [
            f"[0:v]fps=30,scale={t.width}:{t.height}:flags=lanczos,setsar=1,format=yuv420p,settb=1/30,setpts=N[base]"
        ]
        extra, labels = asset_inputs(plan, 1)
        label = compile_effects(chains, "base", plan, t.width, t.height, work, labels)
        audio = soundtrack(chains, "0:a:0", plan, work)
        graph = work / "filters.txt"
        graph.write_text(";".join(chains), encoding="utf8")
        try:
            proc = subprocess.run(
                [
                    "ffmpeg",
                    "-nostdin",
                    "-v",
                    "error",
                    "-xerror",
                    "-i",
                    str(source),
                    *extra,
                    "-filter_complex_threads",
                    "3",
                    "-filter_complex_script",
                    str(graph),
                    "-map",
                    f"[{label}]",
                    "-map",
                    "0:a:0" if audio == "0:a:0" else f"[{audio}]",
                    "-c:v",
                    "libx264",
                    "-preset",
                    str(r["preset"]),
                    "-crf",
                    str(r["crf"]),
                    "-pix_fmt",
                    "yuv420p",
                    "-c:a",
                    "aac",
                    "-ac",
                    "2",
                    "-b:a",
                    str(r["audio_bitrate"]),
                    "-movflags",
                    "+faststart",
                    str(temp),
                ],
                capture_output=True,
                timeout=CONFIG["timeout"],
                check=False,
            )
            if proc.returncode:
                raise ValueError(proc.stderr.decode(errors="replace")[-800:])
            manifest = dict(
                source_sha256=t.source_hash,
                plan_sha256=digest(package),
                seed=t.seed,
                preset=t.preset,
                ffmpeg=package["ffmpeg"],
                events=len(plan["events"]),
                skipped=len(plan["skipped"]),
                seconds=round(time.monotonic() - start, 3),
                bytes=temp.stat().st_size,
            )
            cfg["post_render"]["required_manifest_keys"] = ["source_sha256", "plan_sha256", "seed", "preset", "ffmpeg"]
            report = run_post_render(temp, cfg, manifest=manifest)
            merge_qa(temp, plan, report, folder / "qa_report.json")
            output = folder / ("failed.mp4" if report["status"] == "fail" else "preview.mp4")
            manifest.update(status=report["status"], file=output.name, sha256=sha(temp))
            write(folder / "effects_manifest.json", manifest)
            temp.replace(output)
            return manifest
        finally:
            temp.unlink(missing_ok=True)


def job(
    args: argparse.Namespace, source: Path, root: Path, presets: list[str], seed: int, summary: Row, replay: Row | None
) -> None:
    if source.suffix.lower() == ".zip":
        from .layer_job import layer_job

        layer_job(args, source, root, presets, seed, summary, replay)
        return
    markers = getattr(args, "markers", None)
    base = from_mp4(source, markers)
    base["light_risk"] = bool(screen(source))
    accepted: set[str] = set()
    for index, preset in enumerate(presets):
        variant = 0 if not replay else int(replay["timeline"]["variant"])
        intensity: Any = args.intensity or "medium"
        reduced = args.reduced_motion
        sfx = not args.no_sfx
        titles = not args.no_text
        if replay:
            intensity = replay["timeline"]["intensity"]
            reduced = replay["timeline"]["reduced_motion"]
            sfx = replay["timeline"].get("sfx", True)
            titles = replay["timeline"].get("titles", True)
        for attempt in range(8):
            t = Timeline(
                **base,
                preset=preset,
                seed=seed,
                intensity=intensity,
                reduced_motion=reduced,
                variant=variant + attempt,
                sfx=sfx,
                titles=titles,
            )
            plan = bind_assets(plan_effects(t))
            signature = digest(
                [
                    (e["effect"], e["start"], e["end"])
                    if e["effect"] in {"club", "laser", "grid", "focus"}
                    else {k: v for k, v in e.items() if k != "anchor"}
                    for e in plan["events"]
                ]
            )
            if signature not in accepted:
                break
        else:
            summary["items"].append(dict(status="review", reason="insufficient_variation", preset=preset))
            continue
        accepted.add(signature)
        folder = root
        if args.action == "variants":
            folder = root / f"{index + 1:02d}-{preset}"
        elif args.action == "batch":
            folder = root / f"{source.stem}-{base['source_hash'][:10]}"
        if folder != root:
            folder.mkdir()
        package = dict(
            version=1,
            engine="t17.2" if preset in TEMPLATES else "t17.1",
            source=str(source.resolve()),
            markers=str(markers.resolve()) if markers else None,
            ffmpeg=build(),
            policy_sha256=digest([CONFIG, TEMPLATES[preset]]) if preset in TEMPLATES else digest(CONFIG),
            timeline=t.model_dump(
                exclude=set() if preset in TEMPLATES else {"hook", "outro", "sfx", "titles", "lines"}
            ),
            plan=plan,
        )
        if replay and replay != package:
            raise ValueError("plan_stale: source, markers, build or decisions changed")
        write(folder / "effects_plan.json", package)
        result: Row = dict(source=source.name, folder=str(folder), preset=preset, events=len(plan["events"]))
        if not plan["events"]:
            result.update(status="review", reason="no_safe_events: check markers, proof and available space")
        elif args.action == "plan":
            result["status"] = "planned"
        else:
            result.update(render(source, folder, package))
        summary["items"].append(result)
        write(root / "summary.json", summary)
        print(source.name, preset, result["status"], result.get("reason", ""), folder, flush=True)


def run(args: argparse.Namespace) -> int:
    try:
        if args.action == "quick":
            source = args.input or Path(
                input("Kéo MP4, ZIP hoặc thư mục ZIP vào đây rồi nhấn Enter > ").strip().strip('"')
            )
            names = choose(input)
            if not source.is_dir():
                prepare(source, input)
            dest = Path("data/runs/t17") / (time.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(2))
            parser = argparse.ArgumentParser()
            add_parser(parser.add_subparsers())
            action = (
                ["apply", "--template", names[0]] if len(names) == 1 else ["variants", "--templates", ",".join(names)]
            )
            if source.is_dir():
                if len(names) != 1:
                    raise ValueError("Chọn một template cho cả thư mục ZIP")
                for archive in sorted(source.iterdir()):
                    if archive.suffix.lower() == ".zip" and not evidence_path(archive).exists():
                        print(archive.name)
                        prepare(archive, input)
                result = run(
                    parser.parse_args(
                        [
                            "effects",
                            "batch",
                            "--zip-only",
                            "--template",
                            names[0],
                            "--input-dir",
                            str(source),
                            "--out-dir",
                            str(dest),
                        ]
                    )
                )
                print("Mở", (dest / "summary.json").resolve())
                return result
            result = run(parser.parse_args(["effects", *action, "--input", str(source), "--out-dir", str(dest)]))
            output = dest / ("index.html" if len(names) > 1 else "preview.mp4")
            print("Mở", output.resolve() if output.exists() else (dest / "summary.json").resolve())
            return result
        if args.action == "doctor":
            return doctor()
        if args.action == "list":
            for k, v in PRESETS.items():
                print(k, *v)
            print(f"\n{len(TEMPLATES)} templates (intro / transition / decor / palette / hook / outro)")
            for k, row in TEMPLATES.items():
                print(k, *row, sep=" | ")
            return 0
        root = args.out_dir.resolve()
        replay = None
        seed = secrets.randbits(63) if args.seed is None else args.seed
        if not 0 <= seed < 2**63:
            raise ValueError("seed")
        presets = [args.preset or "clean_review"]
        if args.action == "variants":
            if args.presets and (args.count or args.preset):
                raise ValueError("choose --presets OR --preset with --count")
            count = 3 if args.count is None else args.count
            if not 1 <= count <= 20:
                raise ValueError("count 1..20")
            if args.presets == "all":
                presets = list(TEMPLATES)
            else:
                presets = [s.strip() for s in args.presets.split(",")] if args.presets else presets * count
            if len(presets) > max(20, len(TEMPLATES)) or any(s not in PRESETS and s not in TEMPLATES for s in presets):
                raise ValueError("preset")
        if args.action == "batch":
            src = args.input_dir.resolve(strict=True)
            if root.is_relative_to(src):
                raise ValueError("output inside source")
            sources = sorted(
                (
                    p
                    for p in src.iterdir()
                    if p.suffix.lower() in ({".zip"} if args.zip_only else {".mp4", ".zip"}) and p.is_file()
                ),
                key=lambda p: p.name.casefold(),
            )
            if not sources:
                raise ValueError("no files")
        elif getattr(args, "plan", None):
            if (
                args.preset
                or args.seed is not None
                or args.intensity
                or args.markers
                or args.reduced_motion
                or args.no_sfx
                or args.no_text
            ):
                raise ValueError("no overrides on replay")
            replay = json.loads(checked(args.plan).read_text(encoding="utf8"))
            sources = [Path(replay["source"])]
            args.markers = Path(replay["markers"]) if replay["markers"] else None
            seed = replay["timeline"]["seed"]
            presets = [replay["timeline"]["preset"]]
        else:
            sources = [args.input]
        root.mkdir(parents=True, exist_ok=False)
        summary: Row = {"seed": seed, "items": []}
        zip_total = sum(src.suffix.lower() == ".zip" for src in sources)
        if args.action == "batch" and zip_total:
            summary["zip_totals"] = dict(inputs=zip_total, complete_for_review=0, failed=0)
        for source in sources:
            try:
                job(args, source, root, presets, seed, summary, replay)
            except (
                ValueError,
                OSError,
                RuntimeError,
                subprocess.SubprocessError,
                KeyError,
                TypeError,
                EOFError,
                IndexError,
            ) as exc:
                print(source.name, str(exc))
                summary["items"].append(dict(source=source.name, status="fail", reason=str(exc)[:800]))
            if args.action == "batch" and source.suffix.lower() == ".zip":
                item = summary["items"][-1]
                ok = (
                    item.get("file") == "preview.mp4"
                    and item.get("coverage", {}).get("complete") is True
                    and item["status"] == "review"
                )
                summary["zip_totals"]["complete_for_review" if ok else "failed"] += 1
            write(root / "summary.json", summary)
        if args.action == "variants":
            gallery(root, summary)
        statuses = {x["status"] for x in summary["items"]}
        return 1 if "fail" in statuses else 3 if "review" in statuses else 0
    except KeyboardInterrupt:
        return 130
    except (OSError, ValueError, KeyError, TypeError, EOFError, subprocess.SubprocessError) as exc:
        print("T17:", exc)
        return 2
