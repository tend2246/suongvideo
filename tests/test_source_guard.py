"""REF-06 – lời gốc không vào bước viết (đặc tả mục 5.8, 11.9, 24 REF-06; D-014).

Gateway nhận `source_guard` (khối source_guard của configs/evaluation.yaml). Với tác vụ L5, L6, L7, L9 và có
conn: prompt chứa chuỗi ≥ min_words từ liên tiếp của bất kỳ discovered_videos.transcript_text nào, hoặc chứa
nguyên mã băm khung hình trong frame_phashes_json → `SourceTextLeak`, calls_log status "failed"
với error "blocked_source_text…",
provider `fake` không nhận request. L2 (J8a) được đọc lời thoại nên không bị chặn.

Prompt: PROMPT_TEMPLATE của fake_cfg ("Vai trò cố định.\\n{{ text }}"). Lời thoại, pHash: dữ liệu giả (D-025).
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel

from src.core.db import open_db
from src.models.config import load_models_config
from src.models.gateway import ModelGateway, SourceTextLeak, load_source_guard
from src.models.providers.fake import FakeProvider
from tests.j8a_fake_data import PHASHES, SEGMENTS, VID, VID2, seed_video
from tests.test_reference_analyzer import write_responses


class _Out(BaseModel):
    ok: bool


@pytest.fixture
def conn() -> sqlite3.Connection:
    c = open_db(":memory:")
    seed_video(c, VID, download_status="deleted", segments=SEGMENTS, phashes=PHASHES)
    seed_video(c, VID2, download_status="blocked")  # không có lời thoại: không ảnh hưởng
    return c


@pytest.fixture
def guard() -> dict[str, Any]:
    g = load_source_guard()
    assert g is not None
    assert g["tasks"] == ["L5", "L6", "L7", "L9"] and g["min_words"] == 8  # D-036
    return dict(g)


def make_guarded(
    cfg: dict[str, Any], conn: sqlite3.Connection, guard: dict[str, Any]
) -> tuple[ModelGateway, FakeProvider]:
    fake = FakeProvider(Path(cfg["providers"]["fake"]["fixtures_dir"]))
    gw = ModelGateway(load_models_config(cfg), conn, providers={"fake": fake}, source_guard=guard)
    return gw, fake


@pytest.mark.parametrize("task_id", ["L5", "L6", "L7", "L9"])
def test_REF_06_writing_task_with_source_transcript_blocked(
    fake_cfg: dict[str, Any], conn: sqlite3.Connection, guard: dict[str, Any], task_id: str
) -> None:
    """REF-06: biến của tác vụ viết chứa đoạn lời thoại nguồn (≥ 8 âm tiết, D-036)
    → SourceTextLeak; fake không nhận request;
    calls_log ghi blocked_source_text."""
    write_responses(fake_cfg, task_id, "default", [{"ok": True}])
    gw, fake = make_guarded(fake_cfg, conn, guard)
    leak = "Blueprint mở bằng câu: " + SEGMENTS[1]["text"]  # nguyên văn lời thoại nguồn – dữ liệu giả

    with pytest.raises(SourceTextLeak):
        gw.json(task_id, _Out, {"text": leak}, subject_ref="bp-1")

    assert fake.calls == []
    assert gw.calls_log, "phải ghi một dòng calls_log"
    assert gw.calls_log[-1]["task_id"] == task_id
    # model_calls.status theo enum mục 18.1 → "failed", lý do ở error
    assert gw.calls_log[-1]["status"] == "failed"
    assert str(gw.calls_log[-1]["error"]).startswith("blocked_source_text")


def test_REF_06_eight_syllable_fragment_blocked_seven_allowed(
    fake_cfg: dict[str, Any], conn: sqlite3.Connection, guard: dict[str, Any]
) -> None:
    """REF-06, min_words = 8 (D-036): đúng 8 âm tiết liên tiếp của lời thoại → chặn; 7 → cho gọi."""
    write_responses(fake_cfg, "L5", "default", [{"ok": True}])
    gw, fake = make_guarded(fake_cfg, conn, guard)

    # 8 âm tiết liên tiếp của SEGMENTS[2]: "bấm vào giỏ hàng bên dưới để mua"
    with pytest.raises(SourceTextLeak):
        gw.json("L5", _Out, {"text": "CTA kiểu bấm vào giỏ hàng bên dưới để mua nhé"})
    assert fake.calls == []

    # 7 âm tiết: "bấm vào giỏ hàng bên dưới để" + âm tiết khác → không chặn
    res = gw.json("L5", _Out, {"text": "CTA kiểu bấm vào giỏ hàng bên dưới để xem"})
    assert res.status == "ok"
    assert len(fake.calls) == 1


def test_REF_06_paraphrase_allowed_prompt_has_no_transcript(
    fake_cfg: dict[str, Any], conn: sqlite3.Connection, guard: dict[str, Any]
) -> None:
    """REF-06 (kiểm bằng provider fake ghi lại prompt): biến diễn giải → gọi được; prompt không chứa lời thoại."""
    write_responses(fake_cfg, "L5", "default", [{"ok": True}])
    gw, fake = make_guarded(fake_cfg, conn, guard)

    res = gw.json("L5", _Out, {"text": "Hook nêu vấn đề máy nóng khi chơi game, sau đó lắp thiết bị làm mát"})

    assert res.status == "ok"
    assert len(fake.calls) == 1
    prompt = fake.calls[-1].prompt
    for seg in SEGMENTS:
        assert seg["text"] not in prompt


def test_REF_06_frame_phash_in_prompt_blocked(
    fake_cfg: dict[str, Any], conn: sqlite3.Connection, guard: dict[str, Any]
) -> None:
    """Mục 5.8, 17.6: mã băm khung hình của video gốc không đưa vào prompt tác vụ viết."""
    write_responses(fake_cfg, "L6", "default", [{"ok": True}])
    gw, fake = make_guarded(fake_cfg, conn, guard)

    with pytest.raises(SourceTextLeak):
        gw.json("L6", _Out, {"text": f"tham chiếu khung {PHASHES[2]['phash']}"})
    assert fake.calls == []
    # model_calls.status theo enum mục 18.1 → "failed", lý do ở error
    assert gw.calls_log[-1]["status"] == "failed"
    assert str(gw.calls_log[-1]["error"]).startswith("blocked_source_text")


def test_REF_06_text_api_also_guarded(
    fake_cfg: dict[str, Any], conn: sqlite3.Connection, guard: dict[str, Any]
) -> None:
    """REF-06: chặn ở cổng chung, áp cho cả gateway.text (không chỉ gateway.json)."""
    write_responses(fake_cfg, "L9", "default", ["văn bản"])
    gw, fake = make_guarded(fake_cfg, conn, guard)
    with pytest.raises(SourceTextLeak):
        gw.text("L9", {"text": SEGMENTS[0]["text"]})
    assert fake.calls == []


def test_REF_06_L2_reads_transcript_not_blocked(
    fake_cfg: dict[str, Any], conn: sqlite3.Connection, guard: dict[str, Any]
) -> None:
    """Mục 7.3, 11.9: L2 (J8a) nhận lời thoại S1 làm đầu vào → không bị source_guard chặn."""
    write_responses(fake_cfg, "L2", "default", [{"ok": True}])
    gw, fake = make_guarded(fake_cfg, conn, guard)

    res = gw.json("L2", _Out, {"text": " ".join(s["text"] for s in SEGMENTS)}, subject_ref=VID)

    assert res.status == "ok"
    assert SEGMENTS[0]["text"] in fake.calls[-1].prompt
