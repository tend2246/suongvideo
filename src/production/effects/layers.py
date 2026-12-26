"""Read only the layers exported by Xưởng Dựng. Never execute or extract a supplied path."""

from __future__ import annotations

import json
import math
import re
import shutil
import stat
import subprocess
import wave
import zipfile
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from src.production.subtitle_gen import build_cues, load_style

from .inputs import frame, media
from .planner import CONFIG, Row
from .qa import screen
from .sound import RATE, SAMPLES

INTRO = 36
OUTRO = 42
Member = re.compile(r"du_an\.json|ban_ghep\.mp4|lop/(?:canh_\d{2,3}\.mp4|giong_\d{2,3}\.wav|nhac\.(?:wav|mp3|m4a))")
Seconds = Annotated[float, Field(ge=0, le=360)]
Unit = Annotated[float, Field(ge=0, le=1)]


class Record(BaseModel):
    model_config = ConfigDict(strict=True, allow_inf_nan=False)


class Image(Record):
    file: str
    loai: Literal["video"]
    vao: Seconds = 0
    toc_do: float = Field(default=1, gt=0, le=10)
    vua: Literal["phu"] = "phu"
    tam: list[Unit] = Field(default_factory=lambda: [0.5, 0.5], min_length=2, max_length=2)


class Voice(Record):
    file: str
    dai: Seconds


class Music(Record):
    file: str
    am_luong: Unit = 0.15


class Scene(Record):
    so: int
    bat_dau: Seconds
    dai: Seconds
    vai_tro: str = ""
    loi: str = ""
    hinh: Image
    giong: Voice | None = None
    claim_refs: list[str] = Field(default_factory=list)
    proof: bool = False


class Caption(Record):
    bat_dau: Seconds
    ket_thuc: Seconds
    chu: str
    nhan_manh: str | None = None


class Project(Record):
    dinh_dang: Literal["xuong-dung/1"]
    plan: Literal["A"]
    khung: dict[str, int]
    thoi_luong: Seconds
    canh: list[Scene] = Field(min_length=1, max_length=100)
    phu_de: list[Caption] = Field(default_factory=list, max_length=1200)
    nhac: Music | None = None
    can_nhan_ai: bool = False
    chu_nhan_ai: str | None = None


def extract(source: Path, work: Path) -> Project:
    try:
        with zipfile.ZipFile(source) as z:
            items = z.infolist()
            if (
                len(items) > 205
                or sum(i.file_size for i in items) > 4 * 1024**3
                or len(set(z.namelist())) != len(items)
            ):
                raise ValueError("archive: duplicate or oversized")
            for item in items:
                name = item.filename
                if (
                    (name != "lop/" and not Member.fullmatch(name))
                    or item.orig_filename != name
                    or stat.S_ISLNK(item.external_attr >> 16)
                    or item.flag_bits & 1
                ):
                    raise ValueError(f"archive: unexpected member {name}")
            if z.getinfo("du_an.json").file_size > 2_000_000:
                raise ValueError("archive: manifest size")
            project = Project.model_validate_json(z.read("du_an.json"))
            if (
                project.khung != {"rong": 1080, "cao": 1920, "fps": 30}
                or not 0 < project.thoi_luong <= CONFIG["max_seconds"]
            ):
                raise ValueError("archive: expected 1080x1920, 30 fps, body up to 180 s")
            if project.can_nhan_ai or project.chu_nhan_ai:
                raise ValueError("archive: AI disclosure requires the dedicated character pipeline")
            expected = set()
            for i, s in enumerate(project.canh, 1):
                v, a = f"lop/canh_{i:02}.mp4", f"lop/giong_{i:02}.wav"
                if s.so != i or s.hinh.file != v or (s.giong and s.giong.file != a):
                    raise ValueError(f"archive: invalid layer path {i}")
                expected.add(v)
                if s.giong:
                    expected.add(a)
            if project.nhac:
                if not re.fullmatch(r"lop/nhac\.(wav|mp3|m4a)", project.nhac.file):
                    raise ValueError("archive: music path")
                expected.add(project.nhac.file)
            if set(z.namelist()) - {"lop/", "ban_ghep.mp4", "du_an.json"} != expected:
                raise ValueError("archive: missing or undeclared layer")
            (work / "lop").mkdir()
            for name in sorted(expected):
                with z.open(name) as src, (work / name).open("xb") as dst:
                    shutil.copyfileobj(src, dst)
            return project
    except (zipfile.BadZipFile, KeyError, NotImplementedError, EOFError) as exc:
        raise ValueError(f"archive: {exc}") from exc


def clean(text: str) -> str:
    value = " ".join(text.split())
    if re.search(r"[{}\\\x00-\x1f]", value):
        raise ValueError("invalid ASS text")
    return value


def captions(p: Project) -> tuple[list[Row], list[int]]:
    """Recover any missing or partial transcript from the scene's own narration."""
    style = load_style()
    result: list[Row] = []
    rebuilt = []
    for s in p.canh:
        start = s.bat_dau
        end = start + s.dai
        text = clean(s.loi)
        cues = [c for c in p.phu_de if start <= (c.bat_dau + c.ket_thuc) / 2 < end]
        valid = bool(cues)
        prev = start
        lines: list[Row] = []
        for c in cues:
            a, b = max(start, c.bat_dau), min(end, c.ket_thuc)
            line = clean(c.chu)
            if not line or a < prev or b - a < 0.1 or c.bat_dau < start - 0.02 or c.ket_thuc > end + 0.02:
                valid = False
            prev = b
            lines.append(dict(start=a, end=b, text=line, highlight=c.nhan_manh))
        if text and (not valid or " ".join(x["text"] for x in lines) != text):
            lines = build_cues([dict(text=text, words=[dict(start=start, end=end)])], style)
            rebuilt.append(s.so)
        elif not valid and (s.giong or cues):
            raise ValueError(f"captions: missing transcript for scene {s.so}")
        for line_data in lines:
            if line_data["end"] - line_data["start"] < 0.1:
                raise ValueError(f"captions: scene {s.so} too short")
            # Keep original cue times, add a word accent when no emphasis was provided.
            phrase = line_data["text"]
            hl = line_data["highlight"]
            line_data.update(
                scene=s.so,
                start=round(INTRO / 30 + line_data["start"], 3),
                end=round(INTRO / 30 + line_data["end"], 3),
                highlight=hl if hl and hl in phrase else phrase.split()[-1],
            )
            result.append(line_data)
    if not result:
        raise ValueError("captions: empty project")
    return result, rebuilt


def prepare_layers(p: Project, work: Path, cfg: Row) -> tuple[list[Row], Row, Row]:
    scenes: list[Row] = []
    details: list[Row] = []
    clips: Row = {}
    audio = bytearray((frame(p.thoi_luong) + INTRO + OUTRO) * SAMPLES * 2)
    cursor = 0.0
    for i, s in enumerate(p.canh):
        h = s.hinh
        stop = p.canh[i + 1].bat_dau if i + 1 < len(p.canh) else p.thoi_luong
        first, last = frame(s.bat_dau), frame(stop)
        if (
            (not i and s.bat_dau != 0)
            or abs(s.bat_dau - cursor) > 0.002
            or abs(s.bat_dau + s.dai - stop) > 0.002
            or last - first < 6
        ):
            raise ValueError(f"timeline gap, overlap or scene shorter than 6 frames: {s.so}")
        cursor = stop
        video = work / h.file
        with video.open("rb") as f:
            if f.read(12)[4:8] != b"ftyp":
                raise ValueError(f"invalid MP4: scene {s.so}")
        streams = media(video, False)["streams"]
        v = streams[0]
        end = h.vao + s.dai * h.toc_do
        if (
            len(streams) != 1
            or v["codec_type"] != "video"
            or v["width"] * v["height"] > CONFIG["overlay_max_pixels"]
            or v["r_frame_rate"] != "30/1"
            or float(v["duration"]) + 0.04 < end
            or float(v["duration"]) > 360
        ):
            raise ValueError(f"invalid or truncated scene {s.so}")
        flags = screen(video)
        proof = bool(s.proof or s.claim_refs or s.vai_tro in cfg["validator"]["proof_roles"] or not s.vai_tro)
        scenes.append(
            dict(
                id=s.so,
                start=first + INTRO,
                end=last + INTRO,
                proof=proof,
                risk=flags,
                spoken=bool(s.giong or clean(s.loi)),
            )
        )
        clips[h.file] = dict(file_path=video, focus_region_json=json.dumps([*h.tam, 0, 0]))
        details.append(
            dict(
                clip_id=h.file,
                voice_sample=INTRO * SAMPLES + round(s.bat_dau * RATE),
                clip_start_sec=h.vao,
                clip_end_sec=end,
                fit=dict(stretch=1 / h.toc_do),
                slot_duration_sec=(last - first) / 30,
            )
        )
        if not s.giong:
            if clean(s.loi):
                raise ValueError(f"missing voice: scene {s.so}")
            continue
        with wave.open(str(work / s.giong.file), "rb") as wav:
            if (
                wav.getparams()[:3] != (1, 2, RATE)
                or abs(wav.getnframes() / RATE - s.giong.dai) > 0.002
                or abs(s.giong.dai - s.dai) > 0.002
            ):
                raise ValueError(f"invalid voice: scene {s.so}")
            samples = wav.readframes(wav.getnframes())
            if len(samples) != 2 * wav.getnframes() or not any(samples):
                raise ValueError(f"empty or truncated voice: scene {s.so}")
            offset = (INTRO * SAMPLES + round(s.bat_dau * RATE)) * 2
            audio[offset : offset + len(samples)] = samples
    if not any(audio):
        raise ValueError("no narration")
    with wave.open(str(work / "voice.wav"), "wb") as out:
        out.setparams((1, 2, RATE, 0, "NONE", "NONE"))
        out.writeframes(audio)
    if p.nhac:
        music_info = media(work / p.nhac.file, False)
        if not {"wav", "mp3", "m4a"}.intersection(music_info["format"]["format_name"].split(",")):
            raise ValueError("invalid music container")
        music = music_info["streams"]
        if (
            p.nhac.am_luong <= 0
            or len(music) != 1
            or music[0]["codec_type"] != "audio"
            or not math.isfinite(float(music[0]["duration"]))
            or float(music[0]["duration"]) <= 0
        ):
            raise ValueError("invalid music")
        pcm = subprocess.check_output(
            [
                "ffmpeg",
                "-v",
                "error",
                "-nostdin",
                "-xerror",
                "-protocol_whitelist",
                "file",
                "-i",
                str(work / p.nhac.file),
                "-t",
                str(p.thoi_luong + (INTRO + OUTRO) / 30),
                "-af",
                f"volume={p.nhac.am_luong}",
                "-ac",
                "1",
                "-ar",
                "16000",
                "-f",
                "s16le",
                "-",
            ],
            timeout=180,
        )
        if not any(pcm):
            raise ValueError("silent music: replace the track or export without music for the generated loop")
        cfg["audio"]["bgm_volume"] = p.nhac.am_luong
    clips["card"] = dict(file_path=work / "card.mp4")
    for idx, count in [(0, INTRO), (len(details) + 1, OUTRO)]:
        details.insert(
            idx, dict(clip_id="card", clip_start_sec=0, clip_end_sec=count / 30, slot_duration_sec=count / 30)
        )
    return scenes, dict(slot_details=details), clips
