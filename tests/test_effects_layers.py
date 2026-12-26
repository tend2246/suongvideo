"""End-to-end checks for Xưởng Dựng ZIPs. All media are generated locally."""

import argparse
import json
import subprocess
import zipfile
from pathlib import Path

import pytest

from src.production.effects import cli
from src.production.effects.inputs import sha


def invoke(*args: str | Path) -> int:
    parser = argparse.ArgumentParser()
    cli.add_parser(parser.add_subparsers())
    return cli.run(parser.parse_args(["effects", *map(str, args)]))


@pytest.fixture
def bundle(tmp_path: Path) -> Path:
    folder = tmp_path / "in"
    folder.mkdir()
    v, a = tmp_path / "scene.mp4", tmp_path / "voice.wav"
    for spec, path in [("testsrc2=s=180x320:r=30:d=1", v), ("sine=frequency=440:sample_rate=48000:duration=1", a)]:
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", spec, str(path)], check=True, timeout=30)
    scenes = [
        dict(
            so=i + 1,
            bat_dau=i,
            dai=1,
            vai_tro="closeup_detail",
            loi=line,
            hinh=dict(file=f"lop/canh_{i + 1:02}.mp4", loai="video", tam=[0.5, 0.5], vao=0, toc_do=1, vua="phu"),
            giong=dict(file=f"lop/giong_{i + 1:02}.wav", dai=1),
        )
        for i, line in enumerate(["Đây là hộp gì?", "Cùng xem nhé!"])
    ]
    data = dict(
        dinh_dang="xuong-dung/1",
        ma="demo",
        plan="A",
        khung=dict(rong=1080, cao=1920, fps=30),
        thoi_luong=2,
        canh=scenes,
        phu_de=[dict(bat_dau=0, ket_thuc=0.9, chu=scenes[0]["loi"])],
    )
    p = folder / "sample.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("du_an.json", json.dumps(data))
        for s in scenes:
            z.write(v, s["hinh"]["file"])
            z.write(a, s["giong"]["file"])
    sign(p)
    return p


def sign(p: Path) -> None:
    p.with_suffix(".zip.rights.json" if p.suffix == ".zip" else ".rights.json").write_text(
        json.dumps(dict(rights_status="owned", evidence_ref="generated", sha256=sha(p)))
    )


def test_layer_batch_requires_all_even_when_all_proof(bundle: Path, tmp_path: Path) -> None:
    bad = bundle.with_name("bad.zip")
    with zipfile.ZipFile(bad, "w") as z:
        z.writestr("../escape.txt", "unexpected")
    sign(bad)
    out = tmp_path / "batch"
    assert invoke("batch", "--input-dir", bundle.parent, "--out-dir", out, "--reduced-motion") == 1
    fail, item = json.loads((out / "summary.json").read_text(encoding="utf8"))["items"]
    assert fail["status"] == "fail" and "archive" in fail["reason"]
    assert not list(tmp_path.rglob("escape.txt"))
    assert item["status"] == "review" and item["coverage"]["complete"]
    p = Path(item["folder"])
    plan = json.loads((p / "effects_plan.json").read_bytes())["plan"]
    assert {"intro", "transition", "decor", "sfx", "outro", "hook"} <= {e["role"] for e in plan["events"]}
    assert len(plan["captions"]) == 2 and plan["captions"][1]["text"] == "Cùng xem nhé!"
    assert item["coverage"]["scene_joins"] == 1
    assert "light_review_seconds" in item
    totals = json.loads((out / "summary.json").read_bytes())["zip_totals"]
    assert totals == {"inputs": 2, "complete_for_review": 1, "failed": 1}
    assert not (out / "index.html").exists()
    assert (p / "preview.mp4").is_file()
    assert json.loads((p / "qa_report.json").read_bytes())["checks"]["fx_coverage"]["status"] == "pass"


def test_zip_does_not_silently_drop_sound_or_text(bundle: Path, tmp_path: Path) -> None:
    for opt in ("--no-text", "--no-sfx"):
        out = tmp_path / opt
        assert invoke("apply", "--input", bundle, "--out-dir", out, opt) == 1
        assert "mandatory" in (out / "summary.json").read_text(encoding="utf8")
        assert not list(out.glob("*.mp4"))


def test_zip_plan_never_drops_roles(bundle: Path, tmp_path: Path) -> None:
    out = tmp_path / "plan"
    assert invoke("plan", "--input", bundle, "--template", "club_neon", "--out-dir", out) == 0
    from src.production.effects.layer_plan import coverage

    pkg = json.loads((out / "effects_plan.json").read_bytes())
    plan = pkg["plan"]
    for role in ("intro", "transition", "decor", "outro", "hook", "sfx"):
        with pytest.raises(ValueError, match="coverage"):
            coverage({**plan, "events": [e for e in plan["events"] if e["role"] != role]})
    with pytest.raises(ValueError, match="coverage"):
        coverage({**plan, "captions": plan["captions"][:1]})
    pkg["plan"]["events"].pop()
    (out / "effects_plan.json").write_text(json.dumps(pkg))
    assert invoke("apply", "--plan", out / "effects_plan.json", "--out-dir", tmp_path / "replay") == 1
    assert "plan_stale" in (tmp_path / "replay/summary.json").read_text(encoding="utf8")


def test_all_templates_cover_even_short_and_locked_timeline():
    from src.production.effects.graphics import graphics
    from src.production.effects.layer_plan import compose, coverage
    from src.production.effects.layers import INTRO
    from src.production.effects.planner import TEMPLATES

    scenes = [
        dict(
            id=i + 1,
            start=INTRO + 6 * i,
            end=INTRO + 6 * (i + 1),
            spoken=True,
            proof=(i == 0),
            risk=[1] if i == 1 else [],
        )
        for i in range(4)
    ]
    cues = [dict(scene=s["id"], start=s["start"] / 30, end=s["end"] / 30, text="Xem nhé") for s in scenes]
    for name in TEMPLATES:
        for size in (1, 4):
            plan = compose(scenes[:size], cues[:size], [], name, 42, "medium", False, False)
            count = coverage(plan)
            assert count["roles"]["transition"] == size + 1  # intro -> body -> outro
            assert count["roles"]["sfx"] == size + 3
            assert graphics(plan)
            transitions = [e for e in plan["events"] if e["role"] == "transition"]
            assert transitions[0]["end"] == INTRO
            assert all(e["effect"] in {"speed_rays", "amber_edge"} for e in transitions[1:-1])
            with pytest.raises(ValueError, match="coverage"):
                coverage({**plan, "events": [e for e in plan["events"] if e != transitions[0]]})


def test_quick_zip_does_not_reuse_same_named_mp4_rights(bundle: Path) -> None:
    from src.production.effects.quick import prepare

    bundle.with_suffix(".zip.rights.json").unlink()
    same = bundle.with_suffix(".mp4")
    same.write_bytes(b"other source")
    sign(same)
    old = same.with_suffix(".rights.json").read_bytes()
    answers = iter(["owned", "generated fixture"])
    prepare(bundle, lambda _: next(answers))
    assert bundle.with_suffix(".zip.rights.json").exists()
    assert same.with_suffix(".rights.json").read_bytes() == old


def test_missing_voice_transcript_and_gap_block_release(bundle: Path, tmp_path: Path) -> None:
    for case in ("missing", "gap", "no_voice"):
        path = bundle.with_name(case + ".zip")
        with zipfile.ZipFile(bundle) as src, zipfile.ZipFile(path, "w") as z:
            d = json.loads(src.read("du_an.json"))
            if case == "missing":
                d["canh"][1]["loi"] = ""
            if case == "gap":
                d["canh"][1]["bat_dau"] = 1.2
            z.writestr("du_an.json", json.dumps(d))
            for entry in src.namelist():
                if entry != "du_an.json" and not (case == "no_voice" and entry.endswith("02.wav")):
                    z.writestr(entry, src.read(entry))
        sign(path)
        dest = tmp_path / case
        assert invoke("apply", "--input", path, "--out-dir", dest) == 1
        assert not list(dest.rglob("*.mp4"))


def test_declared_but_silent_music_cannot_pass_as_a_music_track(bundle: Path, tmp_path: Path) -> None:
    import wave

    silent = tmp_path / "silent.wav"
    with wave.open(str(silent), "wb") as stream:
        stream.setparams((1, 2, 48000, 0, "NONE", "NONE"))
        stream.writeframes(bytes(96000))
    path = bundle.with_name("silent.zip")
    with zipfile.ZipFile(bundle) as src, zipfile.ZipFile(path, "w") as z:
        d = json.loads(src.read("du_an.json"))
        d["nhac"] = dict(file="lop/nhac.wav", am_luong=0.2)
        z.writestr("du_an.json", json.dumps(d))
        z.write(silent, "lop/nhac.wav")
        for entry in src.namelist():
            if entry != "du_an.json":
                z.writestr(entry, src.read(entry))
    sign(path)
    out = tmp_path / "music"
    assert invoke("plan", "--input", path, "--out-dir", out) == 1
    assert "silent music" in (out / "summary.json").read_text(encoding="utf8")


def test_zip_untrusted_or_malformed_input_is_not_a_video(tmp_path: Path) -> None:
    p = tmp_path / "bad.zip"
    p.write_bytes(b"zip")
    out = tmp_path / "bad"
    assert invoke("apply", "--input", p, "--out-dir", out) == 1
    assert not list(out.rglob("*.mp4"))
    sign(p)
    assert invoke("plan", "--input", p, "--out-dir", tmp_path / "bad2") == 1


def test_layer_gallery_describes_actual_substitutions(tmp_path: Path) -> None:
    from src.production.effects.gallery import gallery

    folder = tmp_path / "01-test"
    folder.mkdir()
    (folder / "preview.mp4").write_bytes(b"placeholder")
    plan = {
        "events": [
            dict(role="intro", effect="curtains"),
            dict(role="decor", effect="focus"),
            dict(role="transition", effect="caption_wipe"),
            dict(role="hook", effect="pop_title", params=dict(top="Câu mở", bottom=None)),
        ]
    }
    (folder / "effects_plan.json").write_text(json.dumps(dict(plan=plan)), encoding="utf8")
    item = dict(
        file="preview.mp4", status="review", preset="club_neon", folder=str(folder), coverage={"complete": True}
    )
    gallery(tmp_path, dict(items=[item]))
    html = (tmp_path / "index.html").read_text(encoding="utf8")
    assert "caption_wipe" in html and "Câu mở" in html and "focus" in html


def test_review_transitions_all_templates():
    from src.production.effects.layer_plan import compose, coverage
    from src.production.effects.layers import INTRO
    from src.production.effects.planner import TEMPLATES

    scenes = [
        dict(
            id=i + 1,
            start=INTRO + i * 48,
            end=INTRO + (i + 1) * 48,
            spoken=True,
            proof=1 <= i <= 6,
            risk=[12] if i == 3 else [],
        )
        for i in range(9)
    ]
    cues = [dict(scene=s["id"], start=s["start"] / 30, end=s["end"] / 30, text="Chi tiết") for s in scenes]
    for name in TEMPLATES:
        for reduced in (False, True):
            plan = compose(scenes, cues, [], name, 42, "high", reduced, True)
            cuts = [e for e in plan["events"] if e["role"] == "transition"][1:-1]
            assert [e["start"] for e in cuts] == [s["end"] for s in plan["scenes"][:-1]]
            assert [e["end"] for e in cuts] == [s["start"] for s in plan["scenes"][1:]]
            for s, cue in zip(plan["scenes"], plan["captions"], strict=True):
                assert s["end"] - s["start"] == 48
                assert abs(cue["start"] * 30 - s["start"]) < 0.02
            kinds = [e["effect"] for e in cuts]
            if reduced:
                assert set(kinds) == {"amber_edge"}
            else:
                assert kinds[:7] == [
                    "rgb_ring",
                    "chroma_whip",
                    "speed_rays",
                    "amber_edge",
                    "chroma_whip",
                    "rgb_ring",
                    "paper_tear",
                ]
                assert kinds.count("paper_tear") == 1
                assert any(e["effect"] == "rip" and e["start"] == cuts[6]["start"] for e in plan["events"])
            assert "caption_wipe" not in kinds
            cuts[0]["effect"] = "caption_wipe"
            with pytest.raises(ValueError, match="review cut"):
                coverage(plan)


def test_inserted_bridges_preserve_voice_samples_and_do_not_accumulate(tmp_path: Path):
    import wave

    from src.production.effects.layer_job import insert_bridges
    from src.production.effects.sound import RATE, SAMPLES

    src, dst = tmp_path / "raw.wav", tmp_path / "padded.wav"
    source = bytes(i % 256 for i in range(3 * SAMPLES * 2))
    assert len(source) == 3 * SAMPLES * 2
    with wave.open(str(src), "wb") as w:
        w.setparams((1, 2, RATE, 0, "NONE", "NONE"))
        w.writeframes(source)
    a, b = SAMPLES + 9, 2 * SAMPLES - 7
    edit = dict(
        slot_details=[
            {},
            {},
            dict(voice_sample=a, slot_duration_sec=1 / 30),
            dict(voice_sample=b, slot_duration_sec=1 / 30),
            {},
        ]
    )
    for length in (5, 6):
        plan = dict(
            frames=3 + length + 4,
            scenes=[
                dict(start=0, end=1),
                dict(start=1 + length, end=2 + length),
                dict(start=6 + length, end=7 + length),
            ],
        )
        updated = insert_bridges(edit, plan, src, dst)
        assert updated["slot_details"][2]["bridge_frames"] == length
        assert "bridge_frames" not in edit["slot_details"][2]
        with wave.open(str(dst), "rb") as w:
            assert w.readframes(w.getnframes()) == (
                source[: 2 * a]
                + bytes(2 * length * SAMPLES)
                + source[2 * a : 2 * b]
                + bytes(8 * SAMPLES)
                + source[2 * b :]
            )
