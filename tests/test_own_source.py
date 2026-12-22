"""Clip người dùng tự quay → đoạn có nhãn → kịch bản → video Plan A (D-079). Không model thật, không mạng."""

from __future__ import annotations

import json
import subprocess
import sys
from itertools import pairwise
from pathlib import Path
from typing import Any

import pytest

cv2 = pytest.importorskip("cv2")
np = pytest.importorskip("numpy")
pytest.importorskip("scipy")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import colab_plan_a as pa  # noqa: E402

from src.adapters.tts_backend import FakeTTSBackend  # noqa: E402
from src.assets import own_label, own_normalize, own_scan  # noqa: E402
from src.assets import own_segment as seg  # noqa: E402
from src.assets.clip_retriever import retrieve_clips  # noqa: E402
from src.assets.pool_indexer import ROLE_TAXONOMY  # noqa: E402
from src.core.db import open_db  # noqa: E402
from src.models.config import ModelResult, load_models_config  # noqa: E402
from src.production import scene_script as ss  # noqa: E402
from src.production.config import load_production_config  # noqa: E402
from tests.t7_helpers import prod_cfg  # noqa: E402

CFG = load_production_config()
SEG = seg.Config.load(CFG)
TAG: dict[str, Any] = {
    "action_vi": "tay cầm hộp", "role_tags": ["closeup_detail"], "shot_type": "can", "objects": ["hộp"],
    "product_visible": True, "has_human_face": False, "has_text_overlay": False,
}  # fmt: skip
FACTS = "giá 1.709.000đ; pin 6 giờ"


def texture(seed: int = 0) -> Any:
    img = np.random.default_rng(seed).integers(0, 255, (200, 200, 3), np.uint8)
    return cv2.resize(img, (1400, 1400), interpolation=cv2.INTER_CUBIC)


def write_video(path: Path, frames: list[Any]) -> Path:
    raw = path.with_suffix(".avi")
    out = cv2.VideoWriter(str(raw), cv2.VideoWriter_fourcc(*"MJPG"), 30, (360, 640))
    for f in frames:
        out.write(f)
    out.release()
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-i", str(raw), "-pix_fmt", "yuv420p", "-c:v", "libx264", "-preset",
         "ultrafast", "-color_range", "tv", str(path)], check=True,
    )  # fmt: skip
    raw.unlink()
    return path


@pytest.fixture(scope="module")
def pan(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """4 giây đứng yên, 3 giây máy lia phải, 4 giây đứng yên."""
    img = texture()
    xs = [100] * 120 + [100 + 6 * i for i in range(90)] + [634] * 120
    return write_video(tmp_path_factory.mktemp("v") / "pan.mp4", [img[300:940, x : x + 360] for x in xs])


class FakeGateway:
    """Trả lời theo schema như gateway thật; giữ prompt để kiểm."""

    def __init__(self, answers: dict[str, Any]) -> None:
        self.answers, self.prompts, self.config = answers, list[str](), load_models_config()

    def task(self, task_id: str) -> Any:
        return self.config.tasks[task_id]

    def json_prompt(self, task_id: str, schema: Any, prompt: str, **_: Any) -> ModelResult:
        self.prompts.append(prompt)
        answer = self.answers.get(schema.__name__)
        out = answer(prompt) if callable(answer) else answer
        return ModelResult(
            task_id=task_id, output=out, model_ref="fake", prompt_version="inline", latency_ms=0,
            status="ok" if out is not None else "failed",
        )  # fmt: skip


# ---------------------------------------------------------------- tách đoạn


def test_finds_the_pan_inside_one_take(pan: Path) -> None:
    sig = seg.read_signals(pan)
    parts = seg.camera_parts(sig, SEG)
    assert [p[2] for p in parts] == ["tĩnh", "lia phải", "tĩnh"]
    assert parts[1][0] == pytest.approx(40, abs=5) and parts[1][1] == pytest.approx(70, abs=5)
    segs = seg.segment(sig, SEG)
    assert segs[0].start == 0 and segs[-1].end == pytest.approx(sig.duration, abs=0.01)
    assert all(a.end == b.start for a, b in pairwise(segs))


def test_long_part_is_cut_where_nothing_moves() -> None:
    action = np.ones(120)
    action[48:52] = 0.0
    assert seg.split_long(0, 120, action, 10.0, SEG)[0][1] in range(48, 53)


def test_empty_stretch_is_removed_with_one_question(tmp_path: Path) -> None:
    """3 giây có vật chuyển động, 3 giây chỉ có nền, 3 giây có vật lại."""
    bg, thing = texture(1)[:640, :360] // 3, texture(2)
    frames = []
    for i in range(270):
        frame = bg.copy()
        if not 90 <= i < 180:
            x = 40 + i % 60
            frame[200:400, x : x + 200] = 255 - thing[:200, :200] // 4
        frames.append(frame)
    sig = seg.read_signals(write_video(tmp_path / "a.mp4", frames))
    asked: list[float] = []

    def is_empty(t: float) -> bool:
        asked.append(t)
        return 3 < t < 6

    segs = seg.segment_shown(sig, seg.empty_mask(sig, is_empty, SEG), SEG)
    assert sum(3 < t < 6 for t in asked) == 1
    assert all(s.end <= 3.05 or s.start >= 5.95 for s in segs) and {s.start < 3 for s in segs} == {True, False}


# ---------------------------------------------------------------- đổi định dạng


def test_prepare_converts_once_skips_duplicates_and_broken_files(
    tmp_path: Path, pan: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    src = tmp_path / "src"
    (src / "mo_hop").mkdir(parents=True)
    (src / "mo_hop" / "a.mp4").write_bytes(pan.read_bytes())
    (src / "z.mp4").write_bytes(pan.read_bytes())
    (src / "hong.mov").write_bytes(b"x")
    subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(pan), "-t", "1", "-vf", "fps=60,scale=1440:2560", "-c:v", "libx264",
         "-preset", "ultrafast", str(src / "to.mov")], check=True,
    )  # fmt: skip
    clips = own_normalize.prepare(src, tmp_path / "out")
    assert [c.rel.as_posix() for c in clips] == ["mo_hop/a.mp4", "to.mov"]
    out = capsys.readouterr().out
    assert "trùng nội dung" in out and "hong.mov: không đọc được" in out
    assert all(own_normalize.is_ready(own_normalize._probe(c.path)) for c in clips)
    before = clips[1].path.stat().st_mtime_ns
    own_normalize.prepare(src, tmp_path / "out")
    assert clips[1].path.stat().st_mtime_ns == before


# ---------------------------------------------------------------- nhãn, kho cảnh


def a_segment(**kw: Any) -> dict[str, Any]:
    base = {"id": "v-01", "start": 0.0, "end": 3.0, "camera": "tĩnh"}
    return base | {"metrics": {"sharp": 300.0, "bright": 120.0, "shake": 0.2}} | kw


def test_roles_match_the_project() -> None:
    assert set(own_label.ROLES) <= set(ROLE_TAXONOMY)
    assert own_label.OwnTag.model_json_schema()["properties"]["role_tags"]["items"]["enum"] == list(own_label.ROLES)


def test_two_looks_decide_the_status(pan: Path) -> None:
    looks = iter([TAG, TAG | {"role_tags": ["comparison"], "shot_type": "toan"}, TAG, TAG | {"has_human_face": True}])
    gw = FakeGateway({"OwnTag": lambda _p: next(looks)})
    differ = own_label.label(pan, a_segment(), gw, product="hộp", hint="mo hop")  # type: ignore[arg-type]
    assert own_scan.judge(a_segment(), differ, CFG) == ("review", ["hai lần nhìn ra nhãn khác nhau"])
    assert "ghi chú: mo hop" in gw.prompts[0]
    face = own_label.label(pan, a_segment(), gw, product="hộp")  # type: ignore[arg-type]
    assert own_scan.judge(a_segment(), face, CFG)[0] == "reject"


def test_model_failure_is_retried_next_run_and_done_videos_are_not(tmp_path: Path, pan: Path) -> None:
    clip = own_normalize.SourceClip("v", Path("a.mp4"), pan)
    down, up = FakeGateway({}), FakeGateway({"OwnTag": TAG, "EmptyFrame": None})
    out = tmp_path / "nhan"
    first = own_scan.scan_with_gateway([clip], out, CFG, down, product="hộp")  # type: ignore[arg-type]
    assert {s["status"] for s in first["videos"]["v"]["segments"]} == {"review"}
    second = own_scan.scan_with_gateway([clip], out, CFG, up, product="hộp")  # type: ignore[arg-type]
    assert all(s["tag"] for s in second["videos"]["v"]["segments"])
    n = len(up.prompts)
    own_scan.scan_with_gateway([clip], out, CFG, up, product="hộp")  # type: ignore[arg-type]
    assert len(up.prompts) == n


def test_pool_follows_edits_and_removed_sources(tmp_path: Path, pan: Path) -> None:
    clip = own_normalize.SourceClip("v", Path("a.mp4"), pan)
    segs = [a_segment(id=f"v-0{i}", tag=TAG | {"confidence": 1.0}, status="usable", why=[]) for i in (1, 2)]
    data = {"videos": {"v": {"file": "a.mp4", "width": 360, "height": 640, "segments": segs}}}
    conn = open_db(tmp_path / "t.db")
    kw = {"product_id": "SP1", "product_name": "Hộp", "permission": "tự quay"}

    def usable() -> set[str]:
        return {c["clip_id"] for c in retrieve_clips(conn, "SP1", "closeup_detail", limit=50)}

    own_scan.load_pool(conn, [clip], data, {}, **kw)
    assert usable() == {"N-v-01", "N-v-02"}
    conn.execute("UPDATE clips SET usage_count = 4")
    edits = {"v-01": {"status": "reject", "action_vi": "bỏ", "role_tags": []}}
    own_scan.load_pool(conn, [clip], data, edits, **kw)
    assert usable() == {"N-v-02"}
    assert conn.execute("SELECT COUNT(*), SUM(usage_count) FROM clips").fetchone()[:] == (2, 8)
    own_scan.load_pool(conn, [], {"videos": {}}, {}, **kw)
    assert usable() == set()
    conn.close()


def test_review_page_escapes_text(pan: Path) -> None:
    bad = a_segment(tag=TAG | {"action_vi": "</textarea><script>x</script>"}, status="usable", why=[])
    page = own_scan.review_page({"videos": {"v": {"file": "a.mp4", "segments": [bad]}}}, {"v": pan}, {})
    assert "<script>x" not in page and "data:image/jpeg;base64,/9j/" in page


# ---------------------------------------------------------------- kịch bản

SCENES = [
    {"so": i, "clip_id": f"N-{i}", "sec": 4.0, "words": 16, "budget": 12, "hinh": h, "vat": [], "proof": p}
    for i, (h, p) in enumerate([("mở hộp", False), ("cầm xoay", True), ("đặt trên bàn", False)], 1)
]


def script(*lines: tuple[int, str]) -> dict[str, Any]:
    return {"tieu_de": "thử", "beats": [{"canh": c, "loi_thoai": t} for c, t in lines]}


GOOD = script((1, "Trong hộp có gì nhỉ?"), (2, "Pin 6 giờ, cầm gọn tay."), (3, "Giá 1.709.000đ, xem giỏ hàng nhé."))


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ((2, "Pin 8 giờ luôn"), "số 8"),
        ((2, "Pin dùng tám giờ luôn"), "tám giờ"),
        ((2, "Có chống ồn nữa nha"), "chống ồn"),
        ((2, "Loa tốt nhất luôn"), "từ cấm"),
        ((9, "Cầm gọn"), "không có cảnh số 9"),
        ((1, "Cầm gọn"), "cảnh 1 bị dùng 2 lần"),
        ((2, " ".join(["gọn"] * 17)), "chỉ vừa 16 từ"),
        ((2, " "), "lời trống"),
    ],
)
def test_bad_lines_are_caught(line: tuple[int, str], expected: str) -> None:
    got = ss.check(script((1, "Trong hộp có gì nhỉ?"), line, (3, "Xem giỏ hàng nhé.")), SCENES, FACTS, CFG)
    assert any(expected in e for e in got)


def test_spec_needs_a_scene_that_can_prove_it_but_price_does_not() -> None:
    wrong = ss.check(script((1, "Pin 6 giờ đó"), (2, "Cầm gọn"), (3, "Giá 1.709.000đ nhé")), SCENES, FACTS, CFG)
    assert len(wrong) == 1 and "thông số 6" in wrong[0]


def test_errors_go_back_to_the_model_and_unfixed_scripts_are_marked() -> None:
    bad = script((1, "Trong hộp có gì?"), (2, "Chống nước nhé"), (3, "Xem giỏ hàng"))
    answers = iter([bad, GOOD])
    gw = FakeGateway({"SceneScript": lambda _p: next(answers, bad)})
    write = ss.gateway_writer(gw)  # type: ignore[arg-type]
    out = ss.write_scripts(SCENES, product="hộp", facts=FACTS, cfg=CFG, write=write)
    assert "chống nước" in gw.prompts[1] and "chống nước" not in gw.prompts[0]
    assert out[0]["status"] == "DANG" and [b["clip_id"] for b in out[0]["beats"]] == ["N-1", "N-2", "N-3"]
    assert out[1]["status"] == "SUA" and "chống nước" in ss.to_markdown(out)


def test_too_few_scenes_stops() -> None:
    with pytest.raises(ss.SceneScriptError, match="ít nhất 3"):
        ss.write_scripts(SCENES[:2], product="x", facts="", cfg=CFG, write=lambda _v: GOOD)


# ---------------------------------------------------------------- cả luồng trên Drive giả


def test_own_clips_become_a_video(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    drive = tmp_path / "drive"
    source = drive / "source" / "hop" / "can_canh"
    source.mkdir(parents=True)
    for i in range(3):
        img = texture(i + 5)
        frames = [img[300:940, 100 + 2 * (n % 60) : 460 + 2 * (n % 60)] for n in range(150)]
        write_video(source / f"{i}.mp4", frames)
    lines = script((1, "Trong hộp này có gì nhỉ?"), (2, "Cầm gọn trong tay."), (3, "Bạn xem giỏ hàng nhé."))
    gw = FakeGateway({"OwnTag": TAG, "EmptyFrame": None, "SceneScript": lines})
    common = ["--drive-dir", str(drive), "--work-root", str(tmp_path / "w"), "--product", "hop"]

    def run(step: str) -> int:
        return pa.main([step, *common], tts_factory=FakeTTSBackend, gateway_factory=lambda _c: gw)

    assert run("nap-canh") == 0
    cfg = prod_cfg()
    cfg["own_source"]["script"]["min_beats"] = 3
    monkeypatch.setattr(pa, "load_production_config", lambda: cfg)
    assert run("kich-ban") == 0
    scripts = json.loads((drive / "out" / "hop" / "scripts" / "latest.json").read_text(encoding="utf-8"))["scripts"]
    assert run("ke-hoach") == 0
    plan = json.loads((tmp_path / "w" / "hop" / "plan_a" / "ke_hoach" / "KB01.json").read_text(encoding="utf-8"))
    want = [b["clip_id"] for b in scripts[0]["beats"]]
    assert [s["clip_id"] for s in plan["plan_input"]["slots"]] == want
    monkeypatch.setattr(pa, "ensure_font", lambda _cfg: None)
    ws = pa.restore_workspace(pa.build_parser().parse_args(["dung", *common]), "tu_quay")
    assert pa.step_render(ws, FakeTTSBackend, gateway_factory=lambda _c: None, cfg=cfg) == 0
    assert len(list((drive / "out" / "hop" / "plan_a" / "videos").glob("*.mp4"))) == 1
