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
from src.production import facts as fx  # noqa: E402
from src.production import plan_a_log  # noqa: E402
from src.production import scene_review as sr  # noqa: E402
from src.production import scene_script as ss  # noqa: E402
from src.production.config import load_production_config  # noqa: E402
from tests.t7_helpers import prod_cfg  # noqa: E402
from tests.test_gene_recipe import TABLE  # noqa: E402

CFG = load_production_config()
SHORT = load_production_config()
SHORT["campaign"]["duration_sec"]["min"] = 2  # lời mẫu trong test chỉ vài câu
FACES = load_production_config()
FACES["own_source"]["allow_faces"] = True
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


VIEW = dict.fromkeys(("chu_in", "cong_nut", "dang_mo", "cam_day", "tay_cam"), True)


def test_two_looks_decide_the_status(pan: Path) -> None:
    looks = iter([TAG, TAG | {"role_tags": ["comparison"], "shot_type": "toan"}, TAG, TAG | {"has_human_face": True}])
    gw = FakeGateway({"OwnTag": lambda _p: next(looks)})
    differ = own_label.label(pan, a_segment(), gw, product="hộp", hint="mo hop")  # type: ignore[arg-type]
    assert own_scan.judge(a_segment(), differ, CFG) == ("review", ["hai lần nhìn ra nhãn khác nhau"])
    assert "ghi chú: mo hop" in gw.prompts[0]
    face = own_label.label(pan, a_segment(), gw, product="hộp")  # type: ignore[arg-type]
    assert own_scan.judge(a_segment(), face, CFG)[0] == "reject"
    assert own_scan.judge(a_segment(), face, FACES)[0] == "usable"


def test_scenes_with_the_owner_on_screen_follow_the_switch(tmp_path: Path, pan: Path) -> None:
    """D-085: bật thì cảnh có mặt người vào kho, tắt thì ra; không phải dán nhãn lại, việc người duyệt loại vẫn giữ."""
    clip = own_normalize.SourceClip("v", Path("a.mp4"), pan)
    gw = FakeGateway({"OwnTag": TAG | {"has_human_face": True}, "EmptyFrame": None, "OwnView": VIEW})
    out, conn = tmp_path / "nhan", open_db(tmp_path / "t.db")
    kw = {"product_id": "SP1", "product_name": "Hộp", "permission": "tự quay"}

    def run(cfg: dict[str, Any], edits: dict[str, Any]) -> tuple[int, int]:
        data = own_scan.scan_with_gateway([clip], out, cfg, gw, product="hộp")  # type: ignore[arg-type]
        own_scan.load_pool(conn, [clip], data, edits, **kw)
        pool = pa.load_role_pool(conn, "SP1", include_review=False)
        return len(ss.scenes_from(data, edits, cfg)), len(pool)

    assert run(CFG, {}) == (0, 0)
    asked = sum("has_human_face" in p for p in gw.prompts)
    scenes, pool = run(FACES, {})
    assert scenes > 0 and pool > 0 and sum("has_human_face" in p for p in gw.prompts) == asked
    ids = [s["id"] for s in own_scan.read_labels(out)["videos"]["v"]["segments"]]
    no = {i: {"status": "reject", "action_vi": "bỏ", "role_tags": []} for i in ids}
    assert run(FACES, no) == (0, 0) and run(CFG, {}) == (0, 0)
    conn.close()


def test_model_failure_is_retried_next_run_and_done_videos_are_not(tmp_path: Path, pan: Path) -> None:
    clip = own_normalize.SourceClip("v", Path("a.mp4"), pan)
    down, up = FakeGateway({}), FakeGateway({"OwnTag": TAG, "EmptyFrame": None, "OwnView": VIEW})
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
    {"so": i, "clip_id": f"N-{i}", "sec": 4.0, "words": 16, "budget": 12, "hinh": h, "vat": [], "proof": p, "roles": r}
    for i, (h, p, r) in enumerate(
        [
            ("mở hộp", False, ["unboxing"]),
            ("cầm xoay", True, ["closeup_detail"]),
            ("đặt trên bàn", False, ["cta_product"]),
        ],
        1,
    )
]


def script(*lines: tuple[int, str]) -> dict[str, Any]:
    return {"tieu_de": "thử", "beats": [{"canh": c, "loi_thoai": t} for c, t in lines]}


GENES = {
    "mo_dau": "khoe_san_pham",
    "van_de": "gia",
    "kieu_demo": "mo_hop",
    "cau_truc": "liet_ke_tinh_nang",
    "do_dai": "duoi_30s",
}
ORDER = {"tieu_de": "thử", "canh": [{"canh": n, "y": "ý"} for n in (1, 2, 3)]}


def said(*texts: str) -> dict[str, Any]:
    return {"cau": [{"so": i, "loi_thoai": x} for i, x in enumerate(texts, 1)]}


GOOD = said("Trong hộp có gì nhỉ?", "Pin 6 giờ, cầm gọn tay.", "Giá 1.709.000đ, xem giỏ hàng nhé.")


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ((2, "Pin 8 giờ luôn"), "số 8"),
        ((2, "Pin dùng tám giờ luôn"), "tám giờ"),
        ((2, "Có chống ồn nữa nha"), "chống ồn"),
        ((2, "Loa tốt nhất luôn"), "từ cấm"),
        ((2, "Pin dùng 6 ngày liền"), "số 6 ngày"),
        ((2, "Có tận 6 màu nhé"), "số 6 màu"),
        ((2, "Mình dùng cả tháng rồi"), "tự nhận đã dùng"),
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


def test_number_in_the_product_name_is_not_a_spec() -> None:
    line = {"canh": 1, "loi_thoai": "JBL 510 màu xanh đây"}
    by_no = {s["so"]: s for s in SCENES}
    assert ss.check_line(line, by_no, "giá 900.000đ", CFG, "tai nghe JBL 510") == []
    assert pa.refs_for("JBL 510 đây", {"c1": "giá 900.000đ"}, "tai nghe JBL 510") == ([], [])


def test_units_are_compared_with_their_synonyms() -> None:
    assert fx.supports("pin 6 giờ", "6", "giờ") and not fx.supports("pin 6 giờ", "6", "ngày")
    assert fx.pairs("6 tiếng, 1.709.000 đồng, 6 lắm") == [("6", "giờ"), ("1.709.000", "đ"), ("6", "")]
    assert pa.refs_for("Pin 6 ngày", {"c1": "pin 6 giờ"}) == ([], ["6 ngày"])


# ---------------------------------------------------------------- kiểm theo nghĩa và chấm điểm (D-081)


def verdicts(*kinds: str) -> dict[str, Any]:
    return {"cau": [{"so": i, "ly_do": "lý do", "loai": k} for i, k in enumerate(kinds, 1)]}


def grades(tech: float = 8, hook: int = 2, weak: tuple[int, ...] = ()) -> dict[str, Any]:
    answers = {"A-1.1": hook > 0, "A-1.2": hook > 1, "C-1.1": True, "C-1.2": False, "C-7.1": True}
    return {"tra_loi": answers, "visual_audio_alignment": tech, "naturalness_pacing": tech, "weak_slots": list(weak)}


FINE = verdicts("cau_dan", "thay_tren_hinh", "cau_dan")


def judge(prompt: str) -> dict[str, Any]:
    """L10 giả: cho qua mọi câu, trừ câu có chữ "bass"."""
    lines = [x for x in prompt.splitlines() if "— hình:" in x]
    return verdicts(*["khong_co_can_cu" if "bass" in x else "thay_tren_hinh" for x in lines])


def write_with(
    answers: dict[str, Any], *, count: int = 1, sources: tuple[str, ...] = (), cfg: dict[str, Any] = SHORT
) -> tuple[list[dict[str, Any]], FakeGateway]:
    base = {"SceneOrder": ORDER, "SceneLines": GOOD, "LineVerdicts": judge, "ScriptScore": grades()}
    gw = FakeGateway(base | answers)
    plans = [{"script_id": f"KB0{n}", "genes": GENES} for n in range(1, count + 1)]
    return ss.write_scripts(SCENES, plans, product="hộp", facts=FACTS, cfg=cfg, gateway=gw, sources=sources), gw


def test_only_the_bad_line_is_rewritten() -> None:
    first = said("Trong hộp có gì nhỉ?", "Nghe bass sâu lắm.", "Xem giỏ hàng nhé.")
    fixed = said("KHÔNG ĐƯỢC ĐỔI", "Pin 6 giờ nhé bạn.", "KHÔNG ĐƯỢC ĐỔI")
    out, gw = write_with({"SceneLines": lambda p: fixed if "phải viết lại" in p else first})
    assert [b["loi_thoai"] for b in out[0]["beats"]] == [
        "Trong hộp có gì nhỉ?",
        "Pin 6 giờ nhé bạn.",
        "Xem giỏ hàng nhé.",
    ]
    assert out[0]["status"] == "DANG" and out[0]["genes"] == GENES
    fix = [p for p in gw.prompts if "phải viết lại" in p]
    assert len(fix) == 1 and "- Câu 2," in fix[0] and "- Câu 1," not in fix[0]
    checks = [p for p in gw.prompts if "ly_do" in p]
    assert "Trong hộp có gì nhỉ?" not in checks[1]  # câu đã đạt thì không kiểm lại


@pytest.mark.parametrize("answer", [None, verdicts("cau_dan", "thay_tren_hinh"), verdicts(*["tu_nhan_da_dung"] * 3)])
def test_unchecked_or_rejected_lines_never_pass(answer: Any) -> None:
    out, _ = write_with({"LineVerdicts": answer})
    assert out[0]["status"] == "SUA" and out[0]["loi_can_sua"]


def test_line_that_cannot_be_fixed_is_dropped_when_enough_remain() -> None:
    scenes = [SCENES[1] | {"so": i, "clip_id": f"N-{i}", "hinh": f"cảnh {i}"} for i in range(1, 8)]
    order = {"tieu_de": "t", "canh": [{"canh": n, "y": ""} for n in range(1, 7)]}
    words = ["Xem hộp này nhé.", "Đây là nắp.", "Nghe bass sâu.", "Đây là đáy.", "Đây là cạnh.", "Mời xem giỏ hàng."]
    gw = FakeGateway({"SceneOrder": order, "SceneLines": said(*words), "LineVerdicts": judge, "ScriptScore": grades()})
    recipe = {"script_id": "KB01", "genes": GENES | {"kieu_demo": "chi_noi"}}
    out = ss.write_scripts(scenes, [recipe], product="hộp", facts="", cfg=SHORT, gateway=gw)
    assert [b["loi_thoai"] for b in out[0]["beats"]] == [w for w in words if "bass" not in w]
    assert out[0]["loi_can_sua"] == [] and out[0]["beats"][-1]["phan"] == "cta"


def test_short_script_is_lengthened_or_never_ready() -> None:
    """Chạy thật 23/12/2026: lời 44 từ ra video 11 giây, bị chặn ở A7."""
    cfg = load_production_config()
    cfg["campaign"]["duration_sec"]["min"] = 5  # cần 22 từ, GOOD có 17
    longer = said(
        "Trong hộp màu xanh này có gì nhỉ bạn?",
        "Pin 6 giờ, cầm gọn trong lòng bàn tay.",
        "Giá 1.709.000đ, bấm giỏ hàng ngay nhé.",
    )
    out, gw = write_with({"SceneLines": lambda p: longer if "phải viết lại" in p else GOOD}, cfg=cfg)
    assert out[0]["status"] == "DANG" and any("video quá ngắn" in p for p in gw.prompts)
    out, _ = write_with({}, cfg=cfg)
    assert out[0]["status"] == "SUA" and any("quá ngắn" in e for e in out[0]["loi_can_sua"])


def test_order_gets_more_scenes_when_they_are_too_short() -> None:
    scenes = [{"so": n, "hinh": f"h{n}", "roles": ["cta_product"], "sec": 3.0, "budget": 10} for n in range(1, 9)]
    assert len(ss.settle([{"canh": 1}], scenes, "chi_noi", 5, 8, need=66)) == 7


def test_lines_copied_from_a_studied_video_are_rejected() -> None:
    out, _ = write_with({}, sources=("ối giời ơi pin 6 giờ, cầm gọn tay. thích quá",))
    assert any("lời một video học" in e for e in out[0]["loi_can_sua"])


def test_scene_order_is_made_valid() -> None:
    scenes = [
        {"so": n, "hinh": h, "roles": r, "sec": 4.0}
        for n, h, r in [
            (1, "xoay", []),
            (2, "xoay", []),
            (3, "mở nắp", []),
            (4, "đáy", []),
            (5, "bàn", ["cta_product"]),
        ]
    ]
    picks = [{"canh": n, "y": ""} for n in (9, 1, 1, 2)]
    got = [o["canh"] for o in ss.settle(picks, scenes, "mo_hop", 4, 5)]
    assert len(got) == len(set(got)) >= 4 and got[-1] == 5 and 3 in got and 9 not in got
    assert ss.settle([], scenes, "chi_noi", 3, 5)  # model không trả lời thì vẫn có thứ tự mặc định
    again = [o["canh"] for o in ss.settle(picks, scenes, "mo_hop", 4, 5, avoid=[got[0]])]
    assert again[0] != got[0]


def test_best_script_comes_first_and_low_score_is_not_ready() -> None:
    seq = iter([grades(hook=0), grades(hook=2)])
    texts = iter(
        [
            GOOD,
            said("Bạn tìm hộp gọn à?", "Đây là mặt sau.", "Bấm giỏ hàng nhé."),
            said("Hộp này lạ ghê.", "Cạnh bo tròn.", "Ghé giỏ hàng nha."),
        ]
    )
    low = grades(tech=4, weak=(2, 9))
    keep = said("Hộp này lạ ghê.", "Cạnh bo tròn.", "Ghé giỏ hàng nha.")
    lines = lambda p: keep if "phải viết lại" in p else next(texts)  # noqa: E731
    out, gw = write_with({"ScriptScore": lambda _p: next(seq, low), "SceneLines": lines}, count=3)
    assert [s["script_id"] for s in out] == ["KB02", "KB01", "KB03"]
    assert [s["status"] for s in out] == ["DANG", "DANG", "SUA"]
    assert out[2]["loi_can_sua"] == [] and out[2]["diem"]["cau_yeu"] == [2]
    assert out[0]["diem"]["tieu_chi"] == {"A-1": 2, "C-1": 1}  # C-7 thiếu một câu trả lời thì để trống, không tính 0
    assert any("câu gượng" in p for p in gw.prompts)  # điểm thấp thì sửa câu yếu một lượt
    assert "chỉ để tham khảo: kỹ thuật 8.0/10" in ss.to_markdown(out) and "Công thức: khoe sản phẩm" in ss.to_markdown(
        out
    )


@pytest.mark.parametrize(
    ("text", "where", "opening", "expected"),
    [
        ("Bên trong trống rỗng", {}, "khoe_san_pham", "tả video"),
        ("Hộp này gọn lắm.", {"first": True}, "cau_hoi", "câu đầu phải"),
        ("Hộp này gọn lắm.", {"first": True}, "neu_gia", "câu đầu phải"),
        ("Chữ in rõ ràng.", {"last": True}, "khoe_san_pham", "giỏ hàng"),
        ("Giá có 1.709.000đ thôi.", {"first": True}, "neu_gia", ""),
        ("Bạn bấm giỏ hàng nhé.", {"last": True}, "cau_hoi", ""),
    ],
)
def test_line_must_do_its_job(text: str, where: dict[str, bool], opening: str, expected: str) -> None:
    got = ss.shape_errors(text, **({"first": False, "last": False} | where), opening=opening, cfg=CFG)  # type: ignore[arg-type]
    assert len(got) == bool(expected) and all(expected in e for e in got)


def test_twin_scripts_are_flagged() -> None:
    same = said("Bạn xem hộp này nhé.", "Đây là mặt sau.", "Bấm giỏ hàng nha.")
    out, _ = write_with({"SceneLines": same}, count=2)
    assert [s["status"] for s in out] == ["DANG", "SUA"] and "gần giống KB01" in out[1]["loi_can_sua"][0]


def test_existing_scripts_are_checked_once_until_something_changes() -> None:
    lines = zip(("N-1", "N-2", "N-3"), ("Trong hộp có gì?", "Pin 6 giờ nhé.", "Xem giỏ hàng nhé."), strict=True)
    old = {"script_id": "KB01", "status": "DANG", "tieu_de": "cũ", "loi_can_sua": [],
           "beats": [{"phan": "body", "clip_id": c, "loi_thoai": t} for c, t in lines]}  # fmt: skip
    cfg = load_production_config()
    cfg["own_source"]["script"]["min_beats"] = 3
    gw = FakeGateway({"LineVerdicts": FINE, "ScriptScore": grades()})

    def again(facts: str) -> list[dict[str, Any]] | None:
        return ss.review_existing([old], SCENES, product="hộp", facts=facts, cfg=cfg, gateway=lambda: gw)

    assert again(FACTS) is not None and old["status"] == "DANG"
    calls = len(gw.prompts)
    assert again(FACTS) is None and len(gw.prompts) == calls
    assert again("giá 1.709.000đ") is not None and old["status"] == "SUA"
    assert any("số 6 giờ" in str(e) for e in old["loi_can_sua"])


def test_script_must_name_the_product_early() -> None:
    """KB02 dựng thật 23/12/2026: chín câu không câu nào nói “tai nghe”, người xem không biết đang bán gì (D-085)."""
    said_ = ["Bạn đoán xem đây là gì?", "Mình xoay cho bạn nhìn.", "Mặt trước chữ trắng.", "Tai nghe này gọn."]
    why = ss.unnamed(said_, "tai nghe hổ vằn", CFG)
    assert why is not None and "tai nghe" in why
    assert ss.unnamed([*said_[:2], "Tai Nghe này gọn."], "tai nghe hổ vằn", CFG) is None
    assert ss.unnamed(said_, "hopsac", CFG) is None  # chưa điền tên, chỉ có mã thư mục: không bắt đọc mã


def test_missing_name_is_repaired_or_never_ready() -> None:
    first = said("Trong này có gì nhỉ?", "Pin 6 giờ nhé bạn.", "Xem giỏ hàng nhé.")
    fixed = said("Trong hộp này có gì nhỉ?", "Hộp có pin 6 giờ nhé.", "KHÔNG ĐƯỢC ĐỔI")
    out, gw = write_with({"SceneLines": lambda p: fixed if "phải viết lại" in p else first})
    assert out[0]["status"] == "DANG" and "hộp" in " ".join(b["loi_thoai"].lower() for b in out[0]["beats"][:3])
    assert "“hộp”" in next(p for p in gw.prompts if "Viết lời đọc" in p)
    out, _ = write_with({"SceneLines": first})
    assert out[0]["status"] == "SUA" and any("chưa gọi tên" in e for e in out[0]["loi_can_sua"])


def test_old_scripts_are_rechecked_for_the_name() -> None:
    lines = zip(("N-1", "N-2", "N-3"), ("Trong này có gì?", "Pin 6 giờ nhé.", "Xem giỏ hàng nhé."), strict=True)
    old = {"script_id": "KB01", "status": "DANG", "tieu_de": "cũ", "loi_can_sua": [], "da_kiem": "128a2c050910537b",
           "beats": [{"phan": "body", "clip_id": c, "loi_thoai": t} for c, t in lines]}  # fmt: skip
    gw = FakeGateway({"LineVerdicts": FINE, "ScriptScore": grades()})
    ss.review_existing([old], SCENES, product="hộp", facts=FACTS, cfg=SHORT, gateway=lambda: gw)
    assert old["status"] == "SUA" and any("chưa gọi tên" in str(e) for e in old["loi_can_sua"])


def test_scoring_failure_keeps_the_video(tmp_path: Path, capsys: pytest.CaptureFixture[str], pan: Path) -> None:
    slots = [{"slot_id": 1, "role": "closeup_detail", "voiceover_vi": "Cầm gọn trong tay."}]
    plan = {"genome_id": "g", "slots": slots}

    class Watcher:
        def __init__(self, answer: Any) -> None:
            self.answer = answer

        def json(self, _task: str, _schema: Any, variables: dict[str, Any], **kw: Any) -> ModelResult:
            assert kw["images"] and variables["slots"] == slots
            if self.answer is None:
                raise RuntimeError("mất kết nối")
            return ModelResult(task_id="L8", status="ok", output=self.answer, model_ref="x", latency_ms=1)

    target = tmp_path / "diem.json"
    pa.show_score(Watcher(None), pan, plan, CFG, target)
    assert "Chưa chấm được điểm video" in capsys.readouterr().out and not target.exists()
    seen = {"criteria": {}, "visual_audio_alignment": 5, "naturalness_pacing": 5, "weak_slots": [1]}
    pa.show_score(Watcher(seen), pan, plan, CFG, target)
    out = capsys.readouterr().out
    assert "dưới mức đạt" in out and "Nên xem lại câu 1: Cầm gọn" in out
    assert json.loads(target.read_text(encoding="utf-8"))["ky_thuat"] == 5.0


def test_scores_on_a_zero_to_one_scale_are_read_correctly() -> None:
    assert sr._on_ten(0.75, 0.8) == (7.5, 8.0)
    assert sr._on_ten(1, 1) == (1, 1) and sr._on_ten(0.5, 6) == (0.5, 6)


def test_ranking_never_lets_a_score_cover_an_error() -> None:
    bad = {"loi_can_sua": ["x"], "diem": {"dat": True, "cqi": 1.0, "ky_thuat": 10}}
    low = {"loi_can_sua": [], "diem": {"dat": False, "cqi": 0.1, "ky_thuat": 3}}
    assert sorted([bad, low], key=sr.rank) == [low, bad]


def test_too_few_scenes_stops() -> None:
    with pytest.raises(ss.SceneScriptError, match="ít nhất 3"):
        ss.write_scripts(SCENES[:2], [], product="x", facts="", cfg=CFG, gateway=None)


# ---------------------------------------------------------------- cả luồng trên Drive giả


def test_own_clips_become_a_video(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    drive = tmp_path / "drive"
    source = drive / "source" / "hop" / "can_canh"
    source.mkdir(parents=True)
    for i in range(3):
        img = texture(i + 5)
        frames = [img[300:940, 100 + 2 * (n % 60) : 460 + 2 * (n % 60)] for n in range(150)]
        write_video(source / f"{i}.mp4", frames)
    gen = drive / "out" / "gen"
    gen.mkdir(parents=True)
    (gen / "bang_gen_troi.md").write_text(TABLE, encoding="utf-8")
    answers = {
        "OwnTag": TAG,
        "EmptyFrame": None,
        "OwnView": VIEW,
        "SceneOrder": ORDER,
        "SceneLines": said("Trong hộp này có gì nhỉ?", "Cầm gọn trong tay.", "Bạn xem giỏ hàng nhé."),
        "LineVerdicts": judge,
        "ScriptScore": grades(tech=5),
    }
    gw = FakeGateway(answers)
    common = ["--drive-dir", str(drive), "--work-root", str(tmp_path / "w"), "--product", "hop"]

    def run(step: str) -> int:
        return pa.main([step, *common], tts_factory=FakeTTSBackend, gateway_factory=lambda _c: gw)

    assert run("nap-canh") == 0
    cfg = prod_cfg()
    cfg["own_source"]["script"]["min_beats"] = 3
    labels = json.loads((drive / "out" / "hop" / "nhan" / "nhan.json").read_text(encoding="utf-8"))
    assert all(s["view"]["dang_mo"] for v in labels["videos"].values() for s in v["segments"])
    monkeypatch.setattr(pa, "load_production_config", lambda: cfg)
    assert run("kich-ban") == 0
    scripts = json.loads((drive / "out" / "hop" / "scripts" / "latest.json").read_text(encoding="utf-8"))["scripts"]
    assert {s["status"] for s in scripts} == {"SUA"}
    assert "Chưa dùng được gen “nói giá ngay câu đầu”" in capsys.readouterr().out
    assert (
        scripts[0]["genes"]["kieu_demo"] == "mo_hop"
    )  # gen trội, làm được vì có cảnh mở nắp; điểm thấp nhưng lời không có lỗi thì vẫn dựng được
    assert run("ke-hoach") == 0
    plan = json.loads((tmp_path / "w" / "hop" / "plan_a" / "ke_hoach" / "KB01.json").read_text(encoding="utf-8"))
    want = [b["clip_id"] for b in scripts[0]["beats"]]
    assert [s["clip_id"] for s in plan["plan_input"]["slots"]] == want
    monkeypatch.setattr(pa, "ensure_font", lambda _cfg: None)
    ws = pa.restore_workspace(pa.build_parser().parse_args(["dung", *common]), "tu_quay")
    assert pa.step_render(ws, FakeTTSBackend, gateway_factory=lambda _c: None, cfg=cfg) == 0
    assert len(list((drive / "out" / "hop" / "plan_a" / "videos").glob("*.mp4"))) == 1
    rows = plan_a_log.read(drive / "out" / "hop" / "plan_a")
    assert [r["kich_ban"] for r in rows] == [scripts[0]["script_id"]] and rows[0]["gen"]["kieu_demo"] == "mo_hop"
    assert run_duyet(common, "--approve", rows[0]["kich_ban"]) == 0
    assert plan_a_log.read(drive / "out" / "hop" / "plan_a")[0]["duyet"] == "dat"
    assert run_duyet(common, "--reject", "KB99") == 2


def run_duyet(common: list[str], *more: str) -> int:
    return pa.main(["duyet", *common, *more])


# ---------------------------------------------------------------- sổ video


def test_twin_videos_need_same_words_and_same_scenes(tmp_path: Path) -> None:
    def plan(words: str, *clips: str) -> dict[str, Any]:
        return {"script_id": "KB01", "slots": [{"voiceover_vi": words, "clip_id": c} for c in clips]}

    line = "Hộp này có nắp mở ra rất gọn bạn nhé"
    assert plan_a_log.record(tmp_path, "A", plan(line, "1", "2", "3"), qa="đạt", cfg=CFG) == []
    assert plan_a_log.record(tmp_path, "B", plan(line, "7", "8", "9"), qa="đạt", cfg=CFG) == []
    assert plan_a_log.record(tmp_path, "C", plan(line, "1", "2", "3"), qa="đạt", cfg=CFG) == ["A"]
    assert plan_a_log.decide(tmp_path, "", "A.mp4", "mờ") == []
    assert plan_a_log.record(tmp_path, "C", plan(line, "1", "2", "3"), qa="đạt", cfg=CFG) == []  # A đã bỏ
    assert "đã bỏ" in plan_a_log.summary(tmp_path) and len(plan_a_log.read(tmp_path)) == 3


def test_labels_fixed_by_hand_survive_the_face_switch(tmp_path: Path, pan: Path) -> None:
    """Nhãn thật trên Drive có hai cảnh (mở nắp, cắm sạc) độ tin 0,55–0,6 được sửa tay thành dùng được."""
    by_hand = a_segment(tag=TAG | {"confidence": 0.55}, status="usable", why=[], view=VIEW)
    out = tmp_path / "nhan"
    out.mkdir()
    video = {"file": "a.mp4", "duration": 3.0, "width": 360, "height": 640, "segments": [by_hand]}
    (out / "nhan.json").write_text(json.dumps({"videos": {"v": video}}), encoding="utf-8")
    clip = own_normalize.SourceClip("v", Path("a.mp4"), pan)
    for cfg in (CFG, FACES):
        data = own_scan.scan([clip], out, cfg, label=lambda *_a: pytest.fail("không được dán nhãn lại"))
        assert data["videos"]["v"]["segments"][0]["status"] == "usable"


def test_videos_sharing_most_scenes_are_reported_even_when_the_words_differ(tmp_path: Path) -> None:
    """KB01 và KB02 chung 6/9 cảnh mà không bị báo vì lời khác nhau; TikTok coi video gần giống là nội dung rác."""

    def plan(words: str, clips: str) -> dict[str, Any]:
        return {"script_id": "KB", "slots": [{"voiceover_vi": words, "clip_id": c} for c in clips]}

    assert (
        plan_a_log.record(tmp_path, "A", plan("Hộp này lạ mắt thật sự nha bạn", "abcdefghi"), qa="đạt", cfg=CFG) == []
    )
    assert (
        plan_a_log.record(tmp_path, "B", plan("Pin dùng được cả ngày dài luôn đó", "abcdefxyz"), qa="đạt", cfg=CFG)
        == []
    )
    assert (
        plan_a_log.record(tmp_path, "C", plan("Giá mềm mà nghe gọi rõ ràng lắm", "abuvwxstq"), qa="đạt", cfg=CFG) == []
    )
    rows = {r["video"]: r for r in plan_a_log.read(tmp_path)}
    assert rows["A"]["chung_canh"] == [] and rows["C"]["chung_canh"] == []
    assert rows["B"]["chung_canh"] == [{"video": "A", "chung": 6, "tong": 9}]
    assert "chung 6/9 cảnh với A" in plan_a_log.summary(tmp_path)
    plan_a_log.decide(tmp_path, "", "A", "")
    plan_a_log.record(tmp_path, "B", plan("Pin dùng được cả ngày dài luôn đó", "abcdefxyz"), qa="đạt", cfg=CFG)
    assert plan_a_log.read(tmp_path)[-1]["chung_canh"] == []  # A đã bỏ


def test_scripts_sharing_most_scenes_are_reported_before_building(capsys: pytest.CaptureFixture[str]) -> None:
    texts = iter([GOOD, said("Bạn tìm hộp gọn à?", "Đây là mặt sau.", "Bấm giỏ hàng nhé.")])
    out, _ = write_with({"SceneLines": lambda _p: next(texts)}, count=2)
    assert out[0].get("chung_canh") == [] and out[1]["chung_canh"][0]["video"] == "KB01"
    assert out[1]["status"] == "DANG"  # chỉ báo, không chặn
    assert "chung 3/3 cảnh với KB01" in capsys.readouterr().out and "chung 3/3 cảnh" in ss.to_markdown(out)
