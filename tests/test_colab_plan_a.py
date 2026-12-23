"""`scripts/colab_plan_a.py` và notebook Plan A (D-078). Giọng giả, cảnh lavfi, không GPU, không model, không mạng."""

from __future__ import annotations

import json
import shutil
import sqlite3
import subprocess
import sys
import types
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import colab_plan_a as pa  # noqa: E402
from colab_draft import StepFailed, open_workspace  # noqa: E402

from src.adapters.tts_backend import FakeTTSBackend  # noqa: E402
from src.core.db import open_db  # noqa: E402
from src.discovery.product_store import upsert_product  # noqa: E402
from tests.t7_helpers import insert_asset, insert_clip, make_footage, prod_cfg  # noqa: E402

FACTS = "giá 1.709.000đ; pin 6 giờ"
SCRIPT = {
    "script_id": "KB01",
    "status": "DANG",
    "tieu_de": "thử",
    "beats": [
        {"phan": "hook", "loi_thoai": "Ai hay quên sạc tai nghe thì xem cái này nhé"},
        {"phan": "body", "loi_thoai": "Đeo nhẹ tai, nghe rõ tiếng, pin 6 giờ dùng cả buổi sáng"},
        {"phan": "cta", "loi_thoai": "Giá 1.709.000đ, bấm vào giỏ hàng để xem thêm"},
    ],
}
CLIPS = [
    ("hook", ["hook_visual"]),
    ("demo", ["demo_action"]),
    ("near", ["closeup_detail"]),
    ("cta", ["cta_product", "closeup_detail"]),
    ("more", ["product_overview", "demo_action"]),
]


@pytest.fixture
def env(tmp_path: Path) -> tuple[Path, list[str]]:
    """Drive giả có ZIP footage, kịch bản và kho cảnh như sau phần A3, A4."""
    drive = tmp_path / "drive"
    src = tmp_path / "may_nha"
    src.mkdir()
    open_db(src / "downloads.db").close()
    (drive / "footage").mkdir(parents=True)
    shutil.make_archive(str(drive / "footage" / "footage_tainghe"), "zip", src)
    out = drive / "out" / "tainghe"
    (out / "scripts").mkdir(parents=True)
    write_scripts_file(drive, [SCRIPT])
    (out / "state").mkdir()
    conn = open_db(out / "state" / "footage.db")
    upsert_product(conn, product_id="tainghe", sku_code="tainghe", product_name="tai nghe")
    video = make_footage(tmp_path / "canh.mp4", seconds=8.0)
    for name, roles in CLIPS:
        insert_asset(conn, f"a_{name}", video, rights="licensed", product_id="tainghe")
        insert_clip(conn, f"c_{name}", f"a_{name}", video, roles=roles, end_ms=8000, product_id="tainghe")
    conn.close()
    common = ["--drive-dir", str(drive), "--work-root", str(tmp_path / "work"), "--product", "tainghe",
              "--channel", "@kenhmau", "--permission", "Zalo 16/12", "--facts", FACTS]  # fmt: skip
    return drive, common


def write_scripts_file(drive: Path, scripts: list[dict[str, Any]]) -> None:
    path = drive / "out" / "tainghe" / "scripts" / "latest.json"
    path.write_text(json.dumps({"scripts": scripts}, ensure_ascii=False), encoding="utf-8")


def plans(common: list[str]) -> list[dict[str, Any]]:
    folder = Path(common[3]) / "tainghe" / "plan_a" / "ke_hoach"
    return [json.loads(p.read_text(encoding="utf-8"))["plan_input"] for p in sorted(folder.glob("*.json"))]


def test_plan_then_render_reaches_drive(env: tuple[Path, list[str]], monkeypatch: pytest.MonkeyPatch) -> None:
    drive, common = env
    assert pa.main(["ke-hoach", *common], tts_factory=FakeTTSBackend) == 0
    plan = plans(common)[0]
    assert [s["module_block"] for s in plan["slots"]] == ["HOOK", "BODY", "CTA"]
    assert plan["slots"][0]["role"] == "hook_visual"
    assert plan["slots"][2]["role"] in pa.ROLES_FOR_BEAT["cta"]
    assert [len(s["claim_refs"]) for s in plan["slots"]] == [0, 1, 1]
    assert len({s["clip_id"] for s in plan["slots"]}) == 3

    cfg = prod_cfg()
    monkeypatch.setattr(pa, "ensure_font", lambda _cfg: None)
    ws = open_workspace(with_defaults(["dung", *common]))
    assert pa.step_render(ws, FakeTTSBackend, gateway_factory=lambda _conn: None, cfg=cfg) == 0
    videos = drive / "out" / "tainghe" / "plan_a" / "videos"
    assert len(list(videos.glob("PA_tainghe_KB01_*.mp4"))) == 1
    assert len(list(videos.glob("*_qa.json"))) == len(list(videos.glob("*_ke_hoach.json"))) == 1
    saved = sqlite3.connect(drive / "out" / "tainghe" / "state" / "footage.db")
    assert saved.execute("SELECT SUM(usage_count) FROM clips").fetchone()[0] == 3
    saved.close()


def with_defaults(argv: list[str]) -> Any:
    return pa.build_parser().parse_args(argv)


def test_number_without_a_declared_fact_stops_that_script(
    env: tuple[Path, list[str]], capsys: pytest.CaptureFixture[str]
) -> None:
    drive, common = env
    bad = {**SCRIPT, "script_id": "KB02", "beats": [{"phan": "hook", "loi_thoai": "Pin tận 40 giờ luôn nhé"}]}
    write_scripts_file(drive, [SCRIPT, bad])
    assert pa.main(["ke-hoach", *common, "--kb", "KB01,KB02"], tts_factory=FakeTTSBackend) == 0
    out = capsys.readouterr().out
    assert "KB02: KHÔNG" in out and "có số 40" in out and "1/2" in out
    assert len(plans(common)) == 1


def test_facts_removed_later_no_longer_count(env: tuple[Path, list[str]]) -> None:
    _, common = env
    assert pa.main(["ke-hoach", *common], tts_factory=FakeTTSBackend) == 0
    assert pa.main(["ke-hoach", *common[:-1], "giá 1.709.000đ"], tts_factory=FakeTTSBackend) == 1
    conn = open_db(Path(common[3]) / "tainghe" / "footage.db")
    rows = dict(conn.execute("SELECT claim_value, verification_status FROM product_claims").fetchall())
    conn.close()
    assert rows == {"giá 1.709.000đ": "verified", "pin 6 giờ": "revoked"}


def test_two_scripts_spread_over_different_clips(env: tuple[Path, list[str]]) -> None:
    drive, common = env
    one = [{"phan": "body", "loi_thoai": "Đeo nhẹ tai và nghe rất rõ tiếng"}]
    write_scripts_file(drive, [{**SCRIPT, "script_id": f"KB0{i}", "beats": one} for i in (1, 2)])
    assert pa.main(["ke-hoach", *common, "--videos", "2"], tts_factory=FakeTTSBackend) == 0
    a, b = (p["slots"][0]["clip_id"] for p in plans(common))
    assert a != b


def test_long_line_is_split_to_fit_the_clips() -> None:
    text = "Tai nghe này đeo rất nhẹ và êm. Nghe nhạc hay gọi điện đều rõ tiếng, giá 1.709.000đ thôi"
    assert pa.split_text(text) == (
        "Tai nghe này đeo rất nhẹ và êm.",
        "Nghe nhạc hay gọi điện đều rõ tiếng, giá 1.709.000đ thôi",
    )
    assert pa.split_text("ngắn thế này thôi") is None


def test_split_lines_become_slots(env: tuple[Path, list[str]]) -> None:
    drive, common = env
    conn = open_db(drive / "out" / "tainghe" / "state" / "footage.db")
    conn.execute("UPDATE clips SET end_ms = 3000, duration_sec = 3.0")
    conn.commit()
    conn.close()
    text = "Tai nghe này đeo rất nhẹ và êm tai. Nghe nhạc hay gọi điện đều rất rõ tiếng nhé"
    write_scripts_file(drive, [{**SCRIPT, "beats": [{"phan": "body", "loi_thoai": text}]}])
    assert pa.main(["ke-hoach", *common], tts_factory=FakeTTSBackend) == 0
    slots = plans(common)[0]["slots"]
    assert len(slots) >= 2 and " ".join(s["voiceover_vi"] for s in slots) == text


def test_font_is_downloaded_once_and_failure_is_clear(tmp_path: Path) -> None:
    cfg = {"fonts": {"dir": str(tmp_path / "fonts"), "default_font_file": "X.ttf"}}

    def fail(_url: str, _dst: Path) -> None:
        raise OSError("mất mạng")

    with pytest.raises(StepFailed, match="font"):
        pa.ensure_font(cfg, fail)
    calls: list[str] = []

    def fetch(url: str, dst: Path) -> None:
        calls.append(url)
        dst.write_bytes(b"font")

    pa.ensure_font(cfg, fetch)
    pa.ensure_font(cfg, fetch)
    assert len(calls) == 1 and (tmp_path / "fonts" / "X.ttf").is_file()


def test_missing_inputs_are_reported(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    base = ["--drive-dir", str(tmp_path), "--work-root", str(tmp_path / "w"), "--product", "p", "--channel", "@k"]
    assert pa.main(["nap-canh", *base, "--permission", "x"]) == 2
    out = capsys.readouterr().out
    assert "source" in out and "footage-download" in out
    (tmp_path / "footage").mkdir()
    (tmp_path / "footage" / "footage_p.zip").write_bytes(b"")
    assert pa.main(["nap-canh", *base, "--permission", " "]) == 2
    assert "QUYEN" in capsys.readouterr().out


def test_line_keeps_the_scene_it_was_written_for(env: tuple[Path, list[str]]) -> None:
    drive, common = env
    beats = [b | {"clip_id": c} for b, c in zip(SCRIPT["beats"], ("c_more", "c_near", "c_hook"), strict=True)]
    write_scripts_file(drive, [{**SCRIPT, "beats": beats}])
    assert pa.main(["ke-hoach", *common], tts_factory=FakeTTSBackend) == 0
    assert [s["clip_id"] for s in plans(common)[0]["slots"]] == ["c_more", "c_near", "c_hook"]


def test_line_that_does_not_fit_its_scene_moves_and_says_so(
    env: tuple[Path, list[str]], capsys: pytest.CaptureFixture[str]
) -> None:
    drive, common = env
    beats = [b | {"clip_id": c} for b, c in zip(SCRIPT["beats"], ("c_near", "c_near", "mat_roi"), strict=True)]
    write_scripts_file(drive, [{**SCRIPT, "beats": beats}])
    assert pa.main(["ke-hoach", *common], tts_factory=FakeTTSBackend) == 0
    used = [s["clip_id"] for s in plans(common)[0]["slots"]]
    assert used[0] == "c_near" and len(set(used)) == 3
    assert capsys.readouterr().out.count("Đổi cảnh") == 2


# ---------------------------------------------------------------- notebook


def notebook() -> list[dict[str, Any]]:
    data = json.loads((ROOT / "notebooks" / "colab_plan_a.ipynb").read_text(encoding="utf-8"))
    return list(data["cells"])


def test_every_notebook_part_is_named() -> None:
    cells = notebook()
    heads = ["".join(c["source"]) for c in cells[1:] if c["cell_type"] == "markdown"]
    codes = ["".join(c["source"]) for c in cells if c["cell_type"] == "code"]
    assert len(heads) == len(codes) == 10
    for i, (head, body) in enumerate(zip(heads, codes, strict=True), start=1):
        assert head.startswith(f"## A{i} · ")
        assert body.startswith(f"#@title A{i} · {head.removeprefix(f'## A{i} · ')}")
        assert f"| **A{i}** |" in "".join(cells[0]["source"])


def test_notebook_runs_top_to_bottom_with_valid_commands(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Chạy lần lượt các ô với Colab giả: mỗi lệnh phải được script nhận, đúng thứ tự nhiệm vụ."""
    cmds: list[list[str]] = []

    class FakeProc:
        def __init__(self, cmd: Sequence[str], **_: Any) -> None:
            cmds.append(list(cmd))
            self.stdout: list[str] = []

        def wait(self) -> int:
            return 0

    colab = types.ModuleType("google.colab")
    colab.drive = types.SimpleNamespace(mount=lambda _p: None)  # type: ignore[attr-defined]
    colab.userdata = types.SimpleNamespace(get=lambda _k: "bi-mat")  # type: ignore[attr-defined]
    display = types.ModuleType("IPython.display")
    for name in ("HTML", "Markdown", "display"):
        setattr(display, name, lambda *_a: None)
    fakes = {"google.colab": colab, "IPython": types.ModuleType("IPython"), "IPython.display": display}
    for name, mod in fakes.items():
        monkeypatch.setitem(sys.modules, name, mod)
    monkeypatch.setattr(subprocess, "Popen", FakeProc)
    ran: list[list[str]] = []

    def fake_run(cmd: Sequence[str], **_: Any) -> Any:
        ran.append(list(cmd))
        return types.SimpleNamespace(stdout="22500\n")

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setattr("os.chdir", lambda _p: None)
    for var in ("PATH", "PYTHONUNBUFFERED", "SVF_MODELS_CONFIG"):
        monkeypatch.setenv(var, "")
    scripts = tmp_path / "out" / "hopsac" / "scripts"
    scripts.mkdir(parents=True)
    (scripts / "latest.md").write_text("kịch bản", encoding="utf-8")

    ns: dict[str, Any] = {}
    for c in notebook():
        if c["cell_type"] == "code":
            src = "".join(c["source"])
            exec(src.replace("/content/drive/MyDrive/suongvideo", tmp_path.as_posix()), ns)
    assert cmds[0] == ["bash", "scripts/setup_colab.sh"]
    assert any(c[:2] == ["git", "clone"] for c in ran)
    assert not any("bi-mat" in part for c in [*ran, *cmds] for part in c)  # token không nằm trong dòng lệnh
    steps = [pa.build_parser().parse_args(c[c.index("scripts/colab_plan_a.py") + 1 :]) for c in cmds[1:]]
    assert [s.step for s in steps] == ["nap-canh", "blueprint", "kich-ban", "ke-hoach", "dung", "duyet"]
    assert steps[1].by == "dung" and steps[1].approve == "" and not steps[2].no_blueprint
    assert "sentence-transformers" in cmds[2] and "vieneu" not in cmds[2]  # E1 để chặn chép ý (mục 17.6)
    assert steps[3].voice == "Hải Đăng" and steps[3].videos == 1
