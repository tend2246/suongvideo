"""T9 sửa slot (L9; đặc tả mục 11.4 bước 6, 7.10, 11.7): chỉ sửa slot lỗi, tối đa 2 vòng, rồi HUY.

Mã test: EVAL-05 (vòng SUA), REF-06 (L9 không nhận lời thoại nguồn). Vòng sửa chạy đủ (render, chấm lại) nằm ở
tests/test_make_video.py; ở đây là hai hàm đơn lẻ `slots_to_repair` và `repair_slot`. Dữ liệu giả (D-034).
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from src.production.repair import L9Output, repair_slot, slots_to_repair
from src.production.validator import SlotIssue
from src.production.writer import SlotText
from tests.j8a_fake_data import SEGMENTS, VID, seed_video
from tests.t9_helpers import (
    CTA_TXT,
    OVER_TXT,
    REPAIR_TXT,
    blueprint_obj,
    call_vars,
    calls_of,
    install_fakes,
    persona,
    seed_t9,
    t9_cfg,
)


@pytest.fixture
def conn(tmp_path: Path) -> sqlite3.Connection:
    return seed_t9(tmp_path)


def issue(slot_id: int, code: str = "budget_over") -> SlotIssue:
    return SlotIssue(slot_id=slot_id, code=code, detail=f"lỗi {code} ở slot {slot_id}")


# ---------------------------------------------------------------- slots_to_repair


def test_EVAL_05_slots_to_repair_union_of_weak_and_validator_slots() -> None:
    grade = SimpleNamespace(weak_slots=[2, 3])
    assert slots_to_repair(grade, {3: [issue(3)], 1: [issue(1)]}) == [1, 2, 3]  # type: ignore[arg-type]


def test_EVAL_05_slots_to_repair_only_weak_slots() -> None:
    assert slots_to_repair(SimpleNamespace(weak_slots=[2]), {}) == [2]  # type: ignore[arg-type]


def test_EVAL_05_slots_to_repair_none_when_clean() -> None:
    assert slots_to_repair(SimpleNamespace(weak_slots=[]), {}) == []  # type: ignore[arg-type]


# ---------------------------------------------------------------- repair_slot


SLOT = {
    "slot_id": 2,
    "role": "demo_action",
    "clip_id": "c_demo",
    "voiceover_vi": OVER_TXT,
    "claim_refs": ["c_pin"],
    "target_duration_sec": 3.0,
}


def run_repair(conn: sqlite3.Connection, fake_cfg: dict[str, Any], l9: list[Any] | None = None) -> tuple[Any, Any]:
    gw, fake = install_fakes(fake_cfg, conn, l9=l9)
    out = repair_slot(
        conn,
        slot=dict(SLOT),
        issues=["budget_over: lời 22 âm tiết vượt ngân sách"],
        blueprint=blueprint_obj(),
        gateway=gw,
        cfg=t9_cfg(),
        persona=persona(),
    )
    return out, fake


def test_EVAL_05_repair_slot_returns_new_text_for_same_slot(conn: sqlite3.Connection, fake_cfg: dict[str, Any]) -> None:
    out, fake = run_repair(conn, fake_cfg)
    assert isinstance(out, SlotText) and out.slot_id == 2
    assert out.voiceover_vi == REPAIR_TXT and out.claim_refs == ["c_pin"]
    assert len(calls_of(fake, "L9")) == 1
    assert L9Output.model_validate({"slot": out.model_dump()}).slot.slot_id == 2


def test_EVAL_05_repair_slot_sends_only_the_failing_slot_and_reasons(
    conn: sqlite3.Connection, fake_cfg: dict[str, Any]
) -> None:
    _, fake = run_repair(conn, fake_cfg)
    text = json.dumps(call_vars(fake, "L9"), ensure_ascii=False)
    assert "budget_over: lời 22 âm tiết vượt ngân sách" in text  # lý do lỗi
    assert OVER_TXT in text  # lời hiện tại của slot lỗi
    assert CTA_TXT not in text  # không gửi slot khác (BODY_TXT nằm trong OVER_TXT nên dùng lời CTA)


def test_REF_06_repair_slot_variables_do_not_contain_source_transcript(
    conn: sqlite3.Connection, fake_cfg: dict[str, Any]
) -> None:
    seed_video(conn, VID, download_status="deleted", segments=SEGMENTS)
    _, fake = run_repair(conn, fake_cfg)  # gateway source_guard ném SourceTextLeak nếu lọt (L9 nằm trong danh sách)
    text = json.dumps(call_vars(fake, "L9"), ensure_ascii=False).lower()
    assert "transcript" not in text and "phash" not in text
    for seg in SEGMENTS:
        assert seg["text"] not in text
