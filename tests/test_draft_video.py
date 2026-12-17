"""`production draft`: kịch bản của `trend scripts` + kho cảnh + giọng đọc → MP4 nháp (D-061).

TTS giả (ffmpeg sin) và footage lavfi trong tmp_path; không tải model, không gọi mạng.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path
from typing import Any

import pytest

from src.adapters.tts_backend import FakeTTSBackend, VieNeuBackend
from src.production import draft_video as dv
from src.production.cli import add_parser
from tests import t7_helpers as h

PRODUCT = h.PILOT_PRODUCT


def script(sid: str = "KB01", status: str = "DANG") -> dict[str, Any]:
    lines = [
        ("hook", "Đeo tai nghe này vào là thấy khác hẳn luôn."),
        ("body", "Phần chụp tai êm, ôm vừa đầu, ngồi lâu không bị cấn."),
        ("cta", "Anh em thích thì bấm vào giỏ hàng nha."),
    ]
    return {
        "script_id": sid,
        "status": status,
        "beats": [{"phan": p, "tu_giay": 0.0, "den_giay": 3.0, "loi_thoai": t} for p, t in lines],
    }


def clip(cid: str, dur: float, roles: list[str]) -> dict[str, Any]:
    return {"clip_id": cid, "start_ms": 1000, "duration_sec": dur, "role_tags": roles}


# ---------------------------------------------------------------- chọn kịch bản


def test_default_script_is_the_first_one_labelled_DANG() -> None:
    scripts = [script("KB01", "HUY"), script("KB02", "SUA"), script("KB03", "DANG")]
    assert dv.pick_script(scripts, None)["script_id"] == "KB03"
    assert dv.pick_script(scripts, "kb02")["script_id"] == "KB02"


@pytest.mark.parametrize("wanted", ["KB01", "KB99", None])
def test_rejected_or_missing_script_is_refused(wanted: str | None) -> None:
    with pytest.raises(dv.DraftError):
        dv.pick_script([script("KB01", "HUY")], wanted)


# ---------------------------------------------------------------- chia cảnh cho từng câu


def test_long_line_is_covered_by_several_clips() -> None:
    clips = [clip("a", 3.0, ["demo_action"]), clip("b", 3.0, ["closeup_detail"]), clip("c", 3.0, [])]
    out = dv.plan_segments_for([("body", 7.5)], clips)
    assert len(out) == 3
    assert sum(d["slot_duration_sec"] for d in out) == pytest.approx(7.5)
    assert len({d["clip_id"] for d in out}) == 3
    assert all(d["clip_end_sec"] - d["clip_start_sec"] <= 3.0 + 1e-6 for d in out)


def test_clip_role_matching_the_beat_is_preferred() -> None:
    clips = [clip("a", 5.0, ["demo_action"]), clip("z", 5.0, ["cta_product"])]
    assert dv.plan_segments_for([("cta", 2.0)], clips)[0]["clip_id"] == "z"
    assert dv.plan_segments_for([("body", 2.0)], clips)[0]["clip_id"] == "a"


def test_tiny_remainder_does_not_create_a_flash_cut() -> None:
    clips = [clip("a", 3.0, []), clip("b", 3.0, [])]
    out = dv.plan_segments_for([("body", 3.2)], clips)
    assert len(out) == 1 and out[0]["slot_duration_sec"] == pytest.approx(3.2)


def test_clips_are_reused_only_after_all_have_been_used() -> None:
    clips = [clip("a", 2.0, []), clip("b", 2.0, [])]
    out = dv.plan_segments_for([("body", 8.0)], clips)
    assert [d["clip_id"] for d in out] == ["a", "b", "a", "b"]


# ---------------------------------------------------------------- kho cảnh


def test_only_checked_face_free_production_clips_are_used(tmp_path: Path) -> None:
    conn = h.db_with_product()
    video = tmp_path / "v.mp4"
    video.write_bytes(b"x")
    h.insert_asset(conn, "ok", video, rights="licensed")
    h.insert_asset(conn, "ref", video, rights="reference_only")
    roles = ["demo_action"]
    h.insert_clip(conn, "good", "ok", video, roles=roles)
    h.insert_clip(conn, "face", "ok", video, roles=roles)
    h.insert_clip(conn, "rejected", "ok", video, roles=roles, status="reject")
    h.insert_clip(conn, "waiting", "ok", video, roles=roles, status="review")
    h.insert_clip(conn, "unchecked", "ok", video, roles=roles, status="review", confidence=None)
    h.insert_clip(conn, "reference", "ref", video, roles=roles)
    conn.execute("UPDATE clips SET has_human_face = 1 WHERE clip_id = 'face'")
    assert [c["clip_id"] for c in dv.load_pool(conn, PRODUCT, include_review=False)] == ["good"]
    assert {c["clip_id"] for c in dv.load_pool(conn, PRODUCT, include_review=True)} == {"good", "waiting"}


def test_empty_pool_says_what_to_do() -> None:
    conn: sqlite3.Connection = h.db_with_product()
    with pytest.raises(dv.DraftError, match="make footage"):
        dv.build_draft(
            conn, script(), PRODUCT, tts=None, voice="x", out_dir=Path("khong_dung"), cfg=h.prod_cfg(),
            styles=h.small_style(),
        )  # type: ignore[arg-type]  # fmt: skip


# ---------------------------------------------------------------- VieNeu adapter


class FakeVieneu:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def infer(self, text: str, voice: str) -> str:
        self.calls.append((text, voice))
        return "audio"

    def save(self, audio: Any, path: str) -> None:
        Path(path).write_bytes(b"RIFF" + str(audio).encode())


def test_vieneu_backend_loads_the_model_once_and_writes_wav(tmp_path: Path) -> None:
    built: list[FakeVieneu] = []

    def factory() -> FakeVieneu:
        built.append(FakeVieneu())
        return built[-1]

    tts = VieNeuBackend(tmp_path, factory=factory)
    assert built == []
    first = tts.synthesize("xin chào", "Hải Đăng")
    second = tts.synthesize("tạm biệt", "Hải Đăng")
    assert len(built) == 1 and built[0].calls == [("xin chào", "Hải Đăng"), ("tạm biệt", "Hải Đăng")]
    assert first != second and Path(first).read_bytes().startswith(b"RIFF")


# ---------------------------------------------------------------- cả lệnh, render bằng ffmpeg thật


def test_draft_command_renders_a_real_mp4(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    footage = h.make_video(tmp_path / "raw" / "footage.mp4", seconds=12.0, audio=False)
    db = tmp_path / "factory.db"
    conn = h.db_with_product(db)
    h.insert_asset(conn, "a1", footage, rights="licensed")
    for i in range(4):
        h.insert_clip(conn, f"c{i}", "a1", footage, roles=["demo_action"], start_ms=i * 3000, end_ms=(i + 1) * 3000)
    conn.close()
    scripts = tmp_path / "latest.json"
    scripts.write_text(json.dumps({"scripts": [script()]}, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(dv, "load_production_config", h.prod_cfg)
    monkeypatch.setattr(dv, "make_tts", lambda out_dir: FakeTTSBackend(out_dir))

    parser = argparse.ArgumentParser()
    add_parser(parser.add_subparsers())
    args = parser.parse_args(
        ["production", "draft", "--scripts", str(scripts), "--product-id", PRODUCT, "--db", str(db),
         "--out-root", str(tmp_path / "videos")]
    )  # fmt: skip
    assert dv.cmd_draft(args) == 0
    finals = list((tmp_path / "videos").glob("KB01_*/final.mp4"))
    assert len(finals) == 1
    assert h.stream_of(finals[0], "video")["width"] == 360
    assert h.stream_of(finals[0], "audio")
    assert h.probe_dur(finals[0]) > 4.0
    assert "giỏ hàng" in (finals[0].parent / "subtitles.ass").read_text(encoding="utf-8")


def test_cleaner_prompt_does_not_rename_other_games_to_PUBG() -> None:
    from src.analysis.transcript_cleaner import _build_cleaning_prompt

    assert "-> 'PUBG'" not in _build_cleaning_prompt([], {})


def test_vieneu_is_forced_onto_onnx_even_when_a_gpu_is_present(monkeypatch: pytest.MonkeyPatch) -> None:
    # Có CUDA thì VieNeu mặc định chọn bản PyTorch, cần torch + transformers ngoài gói lõi (lỗi trên Colab A100).
    import sys
    from types import ModuleType

    from src.adapters.tts_backend import _load_vieneu

    seen: dict[str, Any] = {}
    fake = ModuleType("vieneu")
    fake.Vieneu = lambda **kwargs: seen.update(kwargs)  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "vieneu", fake)
    _load_vieneu()
    assert seen == {"backend": "onnx"}


def test_make_video_keeps_tokenizers_below_1() -> None:
    # tokenizers 1.0 bỏ Tokenizer.encode, VieNeu còn gọi hàm đó nhưng chỉ khai tokenizers>=0.20 (lỗi trên Colab).
    makefile = (Path(__file__).resolve().parents[1] / "Makefile").read_text(encoding="utf-8")
    line = next(x for x in makefile.splitlines() if "--with vieneu" in x)
    assert '--with "tokenizers<1"' in line
