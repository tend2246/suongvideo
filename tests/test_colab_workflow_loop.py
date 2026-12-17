"""Vòng tiến hóa trên Colab: kịch bản → video → nhập kết quả → gen mới → thế hệ sau (D-065). Model và render giả."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import colab_workflow as wf


def _args(tmp_path: Path, **kw: Any) -> argparse.Namespace:
    base = {
        "drive_dir": tmp_path / "drive",
        "work_root": tmp_path / "work",
        "product": "tainghe",
        "product_name": "Tai nghe Pro 3",
        "facts": "Chống ồn 52dB",
        "channel": "@kenh",
        "permission": "đồng ý qua Zalo",
        "voice": "Hải Đăng",
        "results": "",
        "new_generation": False,
        "approve": "",
    }
    return argparse.Namespace(**{**base, **kw})


class Fakes:
    """Thay model viết lời và lệnh dựng video."""

    def __init__(self, drive: Path, fail_render_after: int | None = None) -> None:
        self.drive = drive
        self.written: list[list[str]] = []
        self.rendered: list[str] = []
        self.discovered: list[int] = []
        self.fail_render_after = fail_render_after

    def writer(self, genomes: list[dict[str, Any]], product: str, facts: str, out: Path) -> None:
        self.written.append([x["script_id"] for x in genomes])
        scripts = [{**x, "status": "HUY" if x["script_id"].endswith("10") else "DANG"} for x in genomes]
        out.mkdir(parents=True, exist_ok=True)
        (out / "latest.json").write_text(json.dumps({"scripts": scripts}), encoding="utf-8")
        (out / "latest.md").write_text("kịch bản", encoding="utf-8")

    def runner(self, cmd: Sequence[str]) -> int:
        args = list(cmd)
        if "src.evolution.gene_discovery" in args:
            self.discovered.append(int(args[args.index("--generation") + 1]))
            return 0
        videos = self.drive / "out" / "tainghe" / "videos"
        videos.mkdir(parents=True, exist_ok=True)
        for sid in args[args.index("--kb") + 1].split(","):
            if self.fail_render_after is not None and len(self.rendered) == self.fail_render_after:
                return 2
            self.rendered.append(sid)
            (videos / f"{sid}_20261217-120000.mp4").write_bytes(b"mp4")
        return 0


def _go(tmp_path: Path, fakes: Fakes, **kw: Any) -> None:
    wf.run(_args(tmp_path, **kw), writer=fakes.writer, runner=fakes.runner)


RESULTS = "G1V01 12000 40; G1V02 9000 18; G1V03 5000 2"


def test_first_run_writes_ten_scripts_and_renders_the_usable_ones(tmp_path: Path) -> None:
    f = Fakes(tmp_path / "drive")
    _go(tmp_path, f)
    assert f.written == [[f"G1V{i:02d}" for i in range(1, 11)]]
    assert f.rendered == [f"G1V{i:02d}" for i in range(1, 10)]


def test_running_again_does_nothing_new(tmp_path: Path) -> None:
    _go(tmp_path, Fakes(tmp_path / "drive"))
    again = Fakes(tmp_path / "drive")
    _go(tmp_path, again, facts="")
    assert again.written == [] and again.rendered == [] and again.discovered == []


def test_interrupted_render_continues_where_it_stopped(tmp_path: Path) -> None:
    first = Fakes(tmp_path / "drive", fail_render_after=4)
    with pytest.raises(wf.StepFailed):
        _go(tmp_path, first)
    second = Fakes(tmp_path / "drive")
    _go(tmp_path, second)
    assert second.written == []
    assert second.rendered == [f"G1V{i:02d}" for i in range(5, 10)]


def test_product_facts_are_required_before_writing(tmp_path: Path) -> None:
    f = Fakes(tmp_path / "drive")
    with pytest.raises(wf.StepFailed, match="THONG_TIN"):
        _go(tmp_path, f, facts="")
    assert f.written == []


def test_results_are_saved_and_trigger_gene_discovery(tmp_path: Path) -> None:
    _go(tmp_path, Fakes(tmp_path / "drive"))
    f = Fakes(tmp_path / "drive")
    _go(tmp_path, f, results=RESULTS)
    rows = wf.read_results(tmp_path / "drive" / "out" / "evolution" / "tainghe" / "the_he_1")
    assert rows["G1V01"] == (12000, 40) and len(rows) == 3
    assert f.discovered == [1] and f.written == []


def test_later_results_for_the_same_video_replace_the_old_ones(tmp_path: Path) -> None:
    _go(tmp_path, Fakes(tmp_path / "drive"))
    _go(tmp_path, Fakes(tmp_path / "drive"), results=RESULTS)
    _go(tmp_path, Fakes(tmp_path / "drive"), results="G1V01 20000 90")
    rows = wf.read_results(tmp_path / "drive" / "out" / "evolution" / "tainghe" / "the_he_1")
    assert rows["G1V01"] == (20000, 90) and len(rows) == 3


@pytest.mark.parametrize("bad", ["G1V01 12000", "G1V01 nhiều 3", "G9V99 100 1"])
def test_malformed_or_unknown_results_are_rejected(tmp_path: Path, bad: str) -> None:
    _go(tmp_path, Fakes(tmp_path / "drive"))
    with pytest.raises(wf.StepFailed):
        _go(tmp_path, Fakes(tmp_path / "drive"), results=bad)


def test_new_generation_needs_results_first(tmp_path: Path) -> None:
    _go(tmp_path, Fakes(tmp_path / "drive"))
    with pytest.raises(wf.StepFailed, match="2 video"):
        _go(tmp_path, Fakes(tmp_path / "drive"), new_generation=True)


def test_new_generation_is_bred_from_results(tmp_path: Path) -> None:
    _go(tmp_path, Fakes(tmp_path / "drive"))
    _go(tmp_path, Fakes(tmp_path / "drive"), results=RESULTS)
    f = Fakes(tmp_path / "drive")
    _go(tmp_path, f, new_generation=True)
    assert f.written == [[f"G2V{i:02d}" for i in range(1, 11)]]
    assert f.rendered[0] == "G2V01"


def test_leaving_the_new_generation_box_ticked_does_not_skip_ahead(tmp_path: Path) -> None:
    _go(tmp_path, Fakes(tmp_path / "drive"))
    _go(tmp_path, Fakes(tmp_path / "drive"), results=RESULTS)
    _go(tmp_path, Fakes(tmp_path / "drive"), new_generation=True)
    with pytest.raises(wf.StepFailed, match="thế hệ 2"):
        _go(tmp_path, Fakes(tmp_path / "drive"), new_generation=True)


def test_approved_gene_reaches_the_next_generation(tmp_path: Path) -> None:
    _go(tmp_path, Fakes(tmp_path / "drive"))
    _go(tmp_path, Fakes(tmp_path / "drive"), results=RESULTS, approve="gõ hộp xuống bàn ở giây đầu")
    _go(tmp_path, Fakes(tmp_path / "drive"), new_generation=True)
    path = tmp_path / "drive" / "out" / "evolution" / "tainghe" / "the_he_2" / "genomes.json"
    assert json.loads(path.read_text(encoding="utf-8"))[-1]["them"] == "gõ hộp xuống bàn ở giây đầu"
