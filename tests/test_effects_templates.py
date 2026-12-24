from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from src.production.effects import planner
from src.production.effects.graph import compile_effects
from tests.test_effects_cli import hashes, invoke, sign


def timeline(name: str = "aero_review", **kwargs: object) -> planner.Timeline:
    data = dict(
        source="mp4",
        captions="none",
        preset=name,
        frames=300,
        seed=42,
        width=180,
        height=320,
        slots=[
            dict(id=1, start=0, end=90, block="HOOK"),
            dict(id=2, start=90, end=165, block="BODY"),
            dict(id=3, start=165, end=210, block="BODY", proof=True),
            dict(id=4, start=210, end=300, block="CTA"),
        ],
        clear=[dict(start=0, end=300, rect=[0, 0, 1, 1])],
    )
    return planner.Timeline.model_validate({**data, **kwargs})


def test_templates_are_not_recolored_clones() -> None:
    catalog = getattr(planner, "TEMPLATES", {})
    assert len(catalog) >= 24
    plans = [planner.plan_effects(timeline(k)) for k in catalog]
    patterns = {tuple(e["effect"] for e in p["events"]) for p in plans}
    assert len(patterns) == len(plans)
    for p in plans:
        assert all(e["end"] <= 165 or e["start"] >= 210 for e in p["events"])
        assert {"intro", "transition", "decor", "outro", "sfx"} <= {e["role"] for e in p["events"]}
        assert p == planner.plan_effects(timeline(p["preset"]))


def test_template_guards_and_options() -> None:
    assert "aero_review" in getattr(planner, "TEMPLATES", {})
    p = planner.plan_effects(timeline())
    assert any(e["effect"] == "paper_tear" and e["start"] == 90 for e in p["events"])
    assert not planner.plan_effects(timeline(clear=[]))["events"]
    assert not planner.plan_effects(timeline(captions="unknown"))["events"]
    for opt in ({"captions": "burned"}, {"reduced_motion": True}):
        safe = planner.plan_effects(timeline(**opt))["events"]
        assert not any(e["role"] in {"intro", "transition", "outro", "sfx"} for e in safe)
    limited = planner.plan_effects(timeline(reserved_joins=[90], sfx=False, titles=False))["events"]
    assert all(e["role"] not in {"sfx", "outro"} for e in limited)
    assert not any(e["role"] == "transition" and e["start"] == 90 for e in limited)
    with pytest.raises(ValueError):
        timeline(hook=r"{\pos(1,2)}hidden")


def test_hand_cut_beats_nearby_scene_detector() -> None:
    t = timeline(anchors=[dict(id="chapter", frame=88, kind="cut")])
    assert [e["start"] for e in planner.plan_effects(t)["events"] if e["role"] == "transition"] == [88]
    t.reserved_joins = [90]
    assert not [e for e in planner.plan_effects(t)["events"] if e["role"] == "transition"]


def test_cue_sound_and_distinct_variants() -> None:
    anchors = [dict(id="color", kind="sfx", frame=54), dict(id="locked", kind="sfx", frame=162)]
    first = planner.plan_effects(timeline("minimal_white", anchors=anchors))
    other = planner.plan_effects(timeline("minimal_white", anchors=anchors, variant=1))

    def opening(plan: planner.Row) -> str:
        return str(next(e["effect"] for e in plan["events"] if e["role"] == "intro"))

    assert opening(first) != opening(other)
    sounds = [e["start"] for e in first["events"] if e["role"] == "sfx"]
    assert 54 in sounds and 162 not in sounds
    assert not [e for e in planner.plan_effects(timeline(anchors=anchors, sfx=False))["events"] if e["role"] == "sfx"]


def test_portal_center_and_tear_mix(tmp_path: Path) -> None:
    import random

    from src.production.effects.sound import cue

    chains: list[str] = []
    plan = planner.plan_effects(timeline("frost_lab"))
    plan["events"] = [e for e in plan["events"] if e["role"] == "intro"]
    output = compile_effects(chains, "0:v", plan, 180, 320, tmp_path)
    raw = subprocess.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=black:s=180x320:d=1:r=30",
            "-filter_complex",
            ";".join(chains),
            "-map",
            f"[{output}]",
            "-pix_fmt",
            "gray",
            "-f",
            "rawvideo",
            "-",
        ]
    )
    img = raw[6 * 180 * 320 : 7 * 180 * 320]
    pixels = [(j % 180, j // 180) for j, v in enumerate(img) if v > 40]
    assert pixels
    assert abs(sum(x for x, _ in pixels) / len(pixels) - 90) < 5
    assert abs(sum(y for _, y in pixels) / len(pixels) - 160) < 5
    rip = cue("rip", 33600, random.Random(22))
    assert 300 < (sum(x * x for x in rip) / len(rip)) ** 0.5 < 2000


def test_mp4_template_apply_and_replay(tmp_path: Path) -> None:
    source = tmp_path / "nguồn.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=s=180x320:r=30:d=5",
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=48000:cl=stereo:d=5",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            str(source),
        ],
        check=True,
        timeout=30,
    )
    sign(source)
    source.with_suffix(".markers.json").write_text(
        json.dumps(
            dict(
                captions="none",
                clear=[dict(start_sec=0, end_sec=5, rect=[0, 0, 1, 1])],
                anchors=[dict(id="chapter", kind="cut", time_sec=2)],
                hook="ĐỐ ANH EM",
                outro="XANH HAY TÍM?",
                lines=[dict(start_sec=2.1, end_sec=2.9, top="ĐẾM", bottom="CÙNG MÌNH")],
            )
        )
    )
    assert "aero_review" in getattr(planner, "TEMPLATES", {})
    out = tmp_path / "preview"
    assert invoke("apply", "--input", source, "--template", "aero_review", "--out-dir", out) == 3
    plan = json.loads((out / "effects_plan.json").read_bytes())
    ev = plan["plan"]["events"]
    assert any(e["effect"] == "paper_tear" and e["start"] == 60 for e in ev)
    assert any(e["params"].get("top") == "ĐẾM" for e in ev)
    assert json.loads((out / "qa_report.json").read_bytes())["checks"]["fx_timing"]["status"] == "pass"

    def audible(file: Path) -> bool:
        raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(file), "-vn", "-f", "s16le", "-"])
        return any(raw)

    assert audible(out / "preview.mp4")
    assert invoke("apply", "--plan", out / "effects_plan.json", "--out-dir", tmp_path / "again") == 3
    quiet = tmp_path / "quiet"
    assert (
        invoke("apply", "--input", source, "--template", "aero_review", "--no-sfx", "--no-text", "--out-dir", quiet)
        == 1
    )
    # A deliberately silent source without SFX must still trip the existing silence gate.
    assert json.loads((quiet / "qa_report.json").read_bytes())["checks"]["silence"]["status"] == "fail"
    assert not audible(quiet / "failed.mp4")
    assert all(
        e["role"] not in {"caption", "outro", "sfx"}
        for e in json.loads((quiet / "effects_plan.json").read_bytes())["plan"]["events"]
    )


def test_template_render_protects_frames(tmp_path: Path) -> None:
    assert "aero_review" in getattr(planner, "TEMPLATES", {})
    args = ["-f", "lavfi", "-i", "testsrc2=s=180x320:r=30:d=10"]
    ref = hashes(args, ["[0:v]null[ref]"], "ref")
    for name in planner.TEMPLATES:
        plan = planner.plan_effects(timeline(name))
        chains: list[str] = []
        label = compile_effects(chains, "0:v", plan, 180, 320, tmp_path)
        actual = hashes(args, chains, label)
        assert len(actual) == 300 and actual[165:210] == ref[165:210], name
        assert actual[10] != ref[10] and actual[94] != ref[94] and actual[275] != ref[275], name


def test_variant_gallery_is_local(tmp_path: Path) -> None:
    from src.production.effects import cli

    assert hasattr(cli, "gallery")
    folder = tmp_path / "01-aero_review"
    folder.mkdir()
    (folder / "preview.mp4").write_bytes(b"file")
    cli.gallery(
        tmp_path,
        {
            "items": [
                dict(preset="aero_review", status="review", folder=str(folder), file="preview.mp4"),
                dict(preset="storm", status="fail", folder=str(tmp_path / "fail"), file="failed.mp4"),
            ]
        },
    )
    h = (tmp_path / "index.html").read_text(encoding="utf8")
    assert "01-aero_review/preview.mp4" in h and "failed.mp4" not in h and "https://" not in h
    assert "aero_review" in h and "--template" in h


def test_quick_start_requires_declarations(tmp_path: Path) -> None:
    from src.production.effects import cli

    assert hasattr(cli, "prepare")
    f = tmp_path / "demo.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=s=180x320:r=30:d=2",
            "-f",
            "lavfi",
            "-i",
            "sine=duration=2",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            str(f),
        ],
        check=True,
        timeout=30,
    )
    with pytest.raises(ValueError):
        cli.prepare(f, lambda q: "")
    assert not list(tmp_path.glob("*.json"))
    answers = iter(["owned", "AERO 3D", "none", "0,0,1,1", "0.5-1", "", ""])
    cli.prepare(f, lambda q: next(answers))
    first = cli.from_mp4(f)
    assert first["captions"] == "none" and first["protected"][0].start == 15
    cli.prepare(f, lambda q: pytest.fail("already prepared"))
    assert first == cli.from_mp4(f)
    assert len(list(tmp_path.glob("*.json"))) == 2
