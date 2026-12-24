from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

import pytest

from src.production.effects import assets, cli
from src.production.effects.graph import compile_effects, join_slots
from src.production.effects.inputs import sha


def invoke(*args: str | Path) -> int:
    parser = argparse.ArgumentParser()
    cli.add_parser(parser.add_subparsers())
    return cli.run(parser.parse_args(["effects", *map(str, args)]))


def sign(path: Path) -> None:
    path.with_suffix(".rights.json").write_text(
        json.dumps({"rights_status": "owned", "evidence_ref": "generated fixture", "sha256": sha(path)})
    )


@pytest.fixture()
def clip(tmp_path: Path) -> Path:
    path = tmp_path / "sample.mp4"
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
            str(path),
        ],
        check=True,
        timeout=30,
    )
    sign(path)
    return path


def test_plan_and_replay(clip: Path, tmp_path: Path) -> None:
    base = tmp_path / "plan"
    assert invoke("plan", "--input", clip, "--out-dir", tmp_path / "unknown") == 3
    assert not list((tmp_path / "unknown").glob("*.mp4"))
    clip.with_suffix(".markers.json").write_text(
        json.dumps({"captions": "none", "clear": [{"start_sec": 0, "end_sec": 2, "rect": [0, 0, 1, 1]}]})
    )
    assert invoke("plan", "--input", clip, "--seed", "12", "--out-dir", base) == 0
    plan = base / "effects_plan.json"
    out = tmp_path / "render"
    assert invoke("apply", "--plan", plan, "--out-dir", out) == 3
    assert (out / "preview.mp4").is_file()
    assert json.loads((out / "qa_report.json").read_bytes())["checks"]["fx_timing"]["status"] == "pass"
    assert invoke("apply", "--plan", plan, "--out-dir", out) == 2
    data = json.loads(plan.read_bytes())
    data["plan"]["events"][0]["end"] -= 1
    plan.write_text(json.dumps(data))
    assert invoke("apply", "--plan", plan, "--out-dir", tmp_path / "tampered") == 1
    assert not list((tmp_path / "tampered").glob("*.mp4"))


def test_batch_recovers_after_failure(clip: Path, tmp_path: Path) -> None:
    folder = tmp_path / "input"
    folder.mkdir()
    (folder / "a.mp4").write_bytes(b"missing rights")
    p = folder / "b.mp4"
    p.write_bytes(clip.read_bytes())
    sign(p)
    out = tmp_path / "batch"
    assert invoke("batch", "--input-dir", folder, "--out-dir", out) == 1
    items = json.loads((out / "summary.json").read_bytes())["items"]
    assert [x["status"] for x in items] == ["fail", "review"]


def hashes(args: list[str], chains: list[str], label: str) -> list[str]:
    raw = subprocess.check_output(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            *args,
            "-filter_complex",
            ";".join(chains),
            "-map",
            f"[{label}]",
            "-pix_fmt",
            "yuv420p",
            "-f",
            "framemd5",
            "-",
        ],
        text=True,
        timeout=40,
    )
    return [line.split()[-1] for line in raw.splitlines() if not line.startswith("#")]


def test_overlay_does_not_freeze(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    p = tmp_path / "spark.mov"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=red@0.8:s=72x128:r=30:d=0.5,format=argb",
            "-f",
            "lavfi",
            "-i",
            "sine=duration=0.5",
            "-c:v",
            "qtrle",
            "-c:a",
            "aac",
            str(p),
        ],
        check=True,
        timeout=30,
    )
    sign(p)
    monkeypatch.setattr(assets, "ROOT", tmp_path)
    monkeypatch.setitem(assets.CONFIG, "overlays", {"sparkle": p.name})
    plan = assets.bind_assets(
        {
            "events": [
                {"effect": "sparkle", "start": 15, "end": 45, "params": {"rect": [0.1, 0.1, 0.9, 0.9], "opacity": 0.2}}
            ]
        }
    )
    extra, labels = assets.asset_inputs(plan, 1)
    chains: list[str] = []
    label = compile_effects(chains, "0:v", plan, 180, 320, tmp_path, labels)
    rows = hashes(["-f", "lavfi", "-i", "color=blue:s=180x320:r=30:d=6", *extra], chains, label)
    assert len(rows) == 180
    assert rows[20] != rows[0]
    assert rows[:15] + rows[30:] == [rows[0]] * 165
    p.write_bytes(b"changed")
    with pytest.raises(ValueError, match="sha256"):
        assets.asset_inputs(plan, 1)


def test_ten_joins_preserve_duration() -> None:
    args = []
    chains = []
    events = []
    for i in range(11):
        args += ["-f", "lavfi", "-i", "testsrc2=s=90x160:r=30:d=3"]
        chains.append(f"[{i}:v]null[v{i}]")
        if i:
            events.append({"effect": "wipe_left", "start": i * 90, "end": i * 90 + 6})
    label = join_slots(chains, [90] * 11, {"events": events})
    assert len(hashes(args, chains, label)) == 990
