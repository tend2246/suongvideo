"""T9 Validator (đặc tả mục 11.4 bước 4, 12.3): lời của từng slot so với clip, claim và ngân sách âm tiết.

Mã test: PIPE-A-01 (kiểm lời với hình), LLM-02 (claim không nguồn bị chặn). Dữ liệu giả (D-034).
Ngân sách: speech.syllables_per_sec {min 3,5; max 5,2} × target_duration_sec 3,0 giây = [10,5; 15,6] âm tiết.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

import pytest

from src.production.validator import SlotIssue, issues_by_slot, validate_script
from tests.t7_helpers import NOW, clip_dict
from tests.t9_helpers import BODY_TXT, CTA_TXT, HOOK_TXT, OVER_TXT, UNDER_TXT, seed_t9, t9_cfg

EXCLUDED = [{"tom_luoc": "giảm giá sốc hôm nay", "claim_type": "gia", "reason": "unverified_g3"}]


@pytest.fixture
def conn(tmp_path: Path) -> sqlite3.Connection:
    return seed_t9(tmp_path)


def clips(conn: sqlite3.Connection) -> dict[str, dict[str, Any]]:
    return {cid: clip_dict(conn, cid) for cid in ("c_hook", "c_demo", "c_demo_b", "c_cta")}


def slot(sid: int, role: str, clip: str, text: str, refs: list[str] | None = None, dur: float = 3.0) -> dict[str, Any]:
    return {
        "slot_id": sid,
        "role": role,
        "clip_id": clip,
        "voiceover_vi": text,
        "claim_refs": refs or [],
        "target_duration_sec": dur,
    }


def run(conn: sqlite3.Connection, slots: list[dict[str, Any]], excluded: list[dict[str, Any]] | None = None) -> Any:
    return validate_script(
        conn,
        product_id="1737346155651237176",
        slots=slots,
        clips=clips(conn),
        claims_excluded=EXCLUDED if excluded is None else excluded,
        cfg=t9_cfg(),
        now=NOW,
    )


def codes(issues: list[SlotIssue]) -> list[tuple[int, str]]:
    return [(i.slot_id, i.code) for i in issues]


def good_slots() -> list[dict[str, Any]]:
    return [
        slot(1, "hook_visual", "c_hook", HOOK_TXT),
        slot(2, "demo_action", "c_demo", BODY_TXT, ["c_pin"]),
        slot(3, "cta_product", "c_cta", CTA_TXT),
    ]


def test_PIPE_A_01_valid_script_has_no_issues(conn: sqlite3.Connection) -> None:
    assert run(conn, good_slots()) == []


def test_PIPE_A_01_empty_text(conn: sqlite3.Connection) -> None:
    slots = good_slots()
    slots[0]["voiceover_vi"] = "   "
    assert (1, "empty_text") in codes(run(conn, slots))


def test_PIPE_A_01_unknown_clip(conn: sqlite3.Connection) -> None:
    slots = good_slots()
    slots[2]["clip_id"] = "c_khong_co"
    assert (3, "clip_unknown") in codes(run(conn, slots))


def test_PIPE_A_01_role_not_in_clip_tags(conn: sqlite3.Connection) -> None:
    slots = good_slots()
    slots[2]["clip_id"] = "c_hook"  # clip hook_visual dùng cho slot cta_product
    assert (3, "role_mismatch") in codes(run(conn, slots))


def test_PIPE_A_01_budget_over_and_under(conn: sqlite3.Connection) -> None:
    slots = good_slots()
    slots[0]["voiceover_vi"] = OVER_TXT  # 22 > 15,6
    slots[2]["voiceover_vi"] = UNDER_TXT  # 2 < 10,5
    got = codes(run(conn, slots))
    assert (1, "budget_over") in got and (3, "budget_under") in got
    assert (2, "budget_over") not in got and (2, "budget_under") not in got


def test_PIPE_A_01_budget_scales_with_target_duration(conn: sqlite3.Connection) -> None:
    """11 âm tiết: slot 3,0 giây đạt; slot 6,0 giây ([21; 31,2]) thiếu; slot 1,5 giây ([5,25; 7,8]) dư."""
    slots = good_slots()
    slots[0]["target_duration_sec"] = 6.0
    slots[2]["target_duration_sec"] = 1.5
    got = codes(run(conn, slots))
    assert (1, "budget_under") in got and (3, "budget_over") in got


# ---------------------------------------------------------------- claim (LLM-02)


@pytest.mark.parametrize(
    ("ref", "code"),
    [
        ("c_ma_gia", "claim_not_verified"),  # không có trong product_claims
        ("c_unver", "claim_not_verified"),  # trạng thái unverified
        ("c_expired", "claim_expired"),  # hết hạn 01/01/2026 < NOW
    ],
)
def test_LLM_02_validator_flags_bad_claim_refs(conn: sqlite3.Connection, ref: str, code: str) -> None:
    slots = good_slots()
    slots[1]["claim_refs"] = [ref]
    assert (2, code) in codes(run(conn, slots))


def test_LLM_02_validator_flags_excluded_claim_by_type(conn: sqlite3.Connection) -> None:
    """c_gia đã verified nhưng cùng loại `gia` với claims_excluded của blueprint → claim_excluded (D-039)."""
    slots = good_slots()
    slots[1]["claim_refs"] = ["c_gia"]
    assert (2, "claim_excluded") in codes(run(conn, slots))


def test_LLM_02_validator_flags_excluded_claim_by_id(conn: sqlite3.Connection) -> None:
    slots = good_slots()
    slots[1]["claim_refs"] = ["c_pin"]
    excluded = [{"claim_id": "c_pin", "claim_type": "thong_so", "reason": "unverified_g3"}]
    assert (2, "claim_excluded") in codes(run(conn, slots, excluded))


def test_PIPE_A_01_no_proof_visual_for_proof_claim(conn: sqlite3.Connection) -> None:
    """Claim thông số cần hình chứng minh: clip hook_visual không có vai trò chứng minh (cfg validator)."""
    slots = good_slots()
    slots[0]["claim_refs"] = ["c_pin"]
    assert (1, "no_proof_visual") in codes(run(conn, slots))


def test_PIPE_A_01_issue_has_detail_and_groups_by_slot(conn: sqlite3.Connection) -> None:
    slots = good_slots()
    slots[0]["voiceover_vi"] = OVER_TXT
    slots[1]["claim_refs"] = ["c_unver"]
    slots[2]["voiceover_vi"] = UNDER_TXT
    issues = run(conn, slots)
    assert all(isinstance(i, SlotIssue) and i.detail for i in issues)
    grouped = issues_by_slot(issues)
    assert sorted(grouped) == [1, 2, 3]
    assert {i.code for i in grouped[1]} == {"budget_over"}
    assert {i.code for i in grouped[2]} == {"claim_not_verified"}
    assert {i.code for i in grouped[3]} == {"budget_under"}
    assert issues_by_slot([]) == {}
