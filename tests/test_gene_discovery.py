"""Khám phá gen mới từ video thắng bất thường ở các vòng đời sau (D-064). Không gọi model thật."""

from __future__ import annotations

import csv
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from src.evolution import gene_discovery as gd
from src.models.gateway import ModelGateway

CFG = {
    "min_generation": 1,
    "outlier_ratio": 2.0,
    "min_views": 1000,
    "min_orders": 3,
    "min_videos_in_generation": 5,
    "max_videos": 3,
}


def _row(vid: str, views: int | None, orders: int | None, gen: int = 1) -> dict[str, Any]:
    return {"the_he": gen, "video_id": vid, "file": f"{vid}.mp4", "luot_xem": views, "don_hang": orders}


BASE = [_row(f"thuong{i}", 10000, 10) for i in range(6)]


def test_picks_videos_far_above_generation_median() -> None:
    rows = [*BASE, _row("vuot", 10000, 40), _row("hoi_hon", 10000, 15)]
    assert [r["video_id"] for r in gd.pick_outliers(rows, CFG)] == ["vuot"]


def test_strongest_first_and_capped() -> None:
    rows = [*BASE, *[_row(f"v{n}", 10000, n) for n in (30, 50, 40, 60)], *BASE]
    assert [r["video_id"] for r in gd.pick_outliers(rows, CFG)] == ["v60", "v50", "v40"]


@pytest.mark.parametrize(("views", "orders"), [(500, 100), (5000, 2), (None, 50), (10000, None)])
def test_lucky_or_incomplete_videos_are_not_outliers(views: int | None, orders: int | None) -> None:
    assert gd.pick_outliers([*BASE, _row("x", views, orders)], CFG) == []


def test_too_few_videos_to_call_anything_unusual() -> None:
    assert gd.pick_outliers([*BASE[:3], _row("vuot", 10000, 90)], CFG) == []


def test_median_of_zero_orders_still_needs_min_orders() -> None:
    zero = [_row(f"z{i}", 10000, 0) for i in range(6)]
    assert [r["video_id"] for r in gd.pick_outliers([*zero, _row("vuot", 10000, 5)], CFG)] == ["vuot"]


def test_load_results_keeps_blank_numbers_null(tmp_path: Path) -> None:
    path = _csv(tmp_path, [_row("a", None, 4, gen=2), _row("b", 2000, 7, gen=1)])
    rows = gd.load_results(path, generation=2)
    assert [(r["video_id"], r["luot_xem"], r["don_hang"]) for r in rows] == [("a", None, 4)]


def _csv(tmp_path: Path, rows: list[dict[str, Any]]) -> Path:
    path = tmp_path / "ket_qua.csv"
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=["the_he", "video_id", "file", "luot_xem", "don_hang"])
        writer.writeheader()
        writer.writerows(rows)
    return path


class FakeTools:
    def duration(self, video: Path) -> float:
        return 40.0

    def extract_audio(self, video: Path, out_wav: Path) -> Path:
        out_wav.write_bytes(b"wav")
        return out_wav

    def extract_frames(self, video: Path, out_dir: Path, max_frames: int) -> list[dict[str, Any]]:
        out_dir.mkdir(parents=True, exist_ok=True)
        return [{"path": out_dir / "f.jpg", "t": 0.0, "scene_index": 0}]

    def contact_sheets(self, frames: list[Path], max_images: int, max_side: int) -> list[bytes]:
        return [b"sheet"]


class FakeGateway:
    def __init__(self, output: dict[str, Any] | None) -> None:
        self.output = output
        self.calls: list[tuple[str, str, list[bytes] | None]] = []

    def transcribe(self, wav: Path, **_kw: Any) -> dict[str, Any]:
        return {"segments": [{"start": 0.0, "text": "nghe tiếng gõ hộp nè"}]}

    def json_prompt(self, task_id: str, schema: Any, prompt: str, **kw: Any) -> Any:
        self.calls.append((task_id, prompt, kw.get("images")))
        return SimpleNamespace(output=self.output, status="ok" if self.output else "failed")


FOUND = {
    "de_xuat": [
        {"gen": "mo_dau", "gia_tri": "go_hop", "mo_ta": "Gõ hộp xuống bàn tạo tiếng", "bang_chung": "giây 0, khung 1"}
    ]
}


def _run(tmp_path: Path, rows: list[dict[str, Any]], gw: FakeGateway, generation: int = 1) -> dict[str, Any]:
    for row in rows:
        (tmp_path / row["file"]).write_bytes(b"mp4")
    return gd.run(
        gw, FakeTools(), _csv(tmp_path, rows), tmp_path / "out",
        generation=generation, cfg=CFG, acfg={"frames_min_cap": 12, "frames_max_cap": 20, "sec_per_frame_cap": 3,
        "contact_sheet_max_images": 6, "contact_sheet_max_side": 1024},
    )  # fmt: skip


def test_first_lifecycle_is_skipped(tmp_path: Path) -> None:
    gw = FakeGateway(FOUND)
    out = _run(tmp_path, [*BASE, _row("vuot", 10000, 40)], gw, generation=0)
    assert out["status"] == "vong_dau" and gw.calls == []


def test_no_outlier_means_no_model_call(tmp_path: Path) -> None:
    gw = FakeGateway(FOUND)
    assert _run(tmp_path, BASE, gw)["status"] == "khong_co_video_bat_thuong"
    assert gw.calls == []


def test_outlier_is_shown_to_model_with_frames_speech_and_current_genes(tmp_path: Path) -> None:
    gw = FakeGateway(FOUND)
    out = _run(tmp_path, [*BASE, _row("vuot", 10000, 40)], gw)
    assert out == {"status": "xong", "videos": ["vuot"], "errors": {}}
    ((task, prompt, images),) = gw.calls
    assert task == "L2" and images == [b"sheet"]
    assert "nghe tiếng gõ hộp nè" in prompt and "tra_loi_binh_luan" in prompt
    report = (tmp_path / "out" / "de_xuat_gen_the_he_1.md").read_text(encoding="utf-8")
    assert "go hop" in report and "vuot" in report and "chờ bạn duyệt" in report


def test_finding_nothing_new_is_a_valid_answer(tmp_path: Path) -> None:
    gw = FakeGateway({"de_xuat": []})
    _run(tmp_path, [*BASE, _row("vuot", 10000, 40)], gw)
    report = (tmp_path / "out" / "de_xuat_gen_the_he_1.md").read_text(encoding="utf-8")
    assert "Không thấy gì ngoài danh sách" in report


def test_model_failure_is_reported_per_video(tmp_path: Path) -> None:
    out = _run(tmp_path, [*BASE, _row("vuot", 10000, 40)], FakeGateway(None))
    assert list(out["errors"]) == ["vuot"]


def test_missing_file_is_reported_per_video(tmp_path: Path) -> None:
    gw = FakeGateway(FOUND)
    path = _csv(tmp_path, [*BASE, _row("vuot", 10000, 40)])
    out = gd.run(gw, FakeTools(), path, tmp_path / "out", generation=1, cfg=CFG, acfg={})
    assert "không thấy file" in out["errors"]["vuot"] and gw.calls == []


def test_gateway_json_prompt_forwards_images(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, Any] = {}
    monkeypatch.setattr(ModelGateway, "_run", lambda self, task_id, variables, **kw: seen.update(kw))
    gw = object.__new__(ModelGateway)
    gw.json_prompt("L2", gd.Discovery, "p", images=[b"img"], temperature=0.0, max_tokens=10, num_ctx=None, timeout_s=5)
    assert seen["images"] == [b"img"]
