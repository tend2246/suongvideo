"""T9 Writer (L7; đặc tả mục 11.4 bước 3, 8.2 target_criteria, 17.6): viết lời theo hình và claim đã xác minh.

Mã test: PIPE-A-01 (hình trước, thoại sau), LLM-02 (claim grounding), REF-06 (biến gửi L7 không chứa claims_excluded
hay lời thoại nguồn; đọc từ lệnh gọi của provider `fake`, prompt = JSON biến). Dữ liệu giả (D-034).
Thứ tự phản hồi L7 là TUẦN TỰ: lần gọi thứ n lấy phần tử n của danh sách.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

import pytest

from src.production.director import VisualPlan, VisualSlot
from src.production.writer import L7Output, SlotText, WriterError, allowed_claims, write_script
from tests.j8a_fake_data import SEGMENTS, VID, seed_video
from tests.t7_helpers import NOW
from tests.t9_helpers import (
    BODY_TXT,
    CTA_TXT,
    HOOK_TXT,
    OVER_TXT,
    UNDER_TXT,
    blueprint_obj,
    call_vars,
    calls_of,
    install_fakes,
    l7_response,
    persona,
    seed_t9,
    t9_cfg,
)

PRODUCT = "1737346155651237176"
GOOD = l7_response({1: HOOK_TXT, 2: BODY_TXT, 3: CTA_TXT}, {2: ["c_pin"]})


@pytest.fixture
def conn(tmp_path: Path) -> sqlite3.Connection:
    return seed_t9(tmp_path)


def make_plan() -> VisualPlan:
    spec = [
        (1, "HOOK", "hook_visual", "c_hook"),
        (2, "BODY", "demo_action", "c_demo"),
        (3, "CTA", "cta_product", "c_cta"),
    ]
    return VisualPlan(
        genome_id="g_t9_w",
        variant_code="V_T9_W",
        product_id=PRODUCT,
        blueprint_id="bp_t9",
        pipeline_type="real_footage",
        slots=[
            VisualSlot(
                slot_id=sid,
                module_block=block,  # type: ignore[arg-type]
                role=role,
                clip_id=clip,
                visual_action=f"hành động của {clip}",
                target_duration_sec=3.0,
                fallback_clip_ids=[],
            )
            for sid, block, role, clip in spec
        ],
    )


def write(conn: sqlite3.Connection, fake_cfg: dict[str, Any], responses: list[Any]) -> tuple[Any, Any, Any]:
    gw, fake = install_fakes(fake_cfg, conn, l7=responses)
    out = write_script(
        conn, plan=make_plan(), blueprint=blueprint_obj(), gateway=gw, cfg=t9_cfg(), persona=persona(), now=NOW
    )
    return out, gw, fake


# ---------------------------------------------------------------- allowed_claims


def test_LLM_02_allowed_claims_only_verified_unexpired_not_excluded(conn: sqlite3.Connection) -> None:
    claims = allowed_claims(conn, PRODUCT, blueprint_obj(), now=NOW)
    ids = {c["claim_id"] for c in claims}
    # c_pin: verified; c_cd, c_cd_ev: verified. Loại: c_gia (cùng loại `gia` trong claims_excluded),
    # c_unver (chưa xác minh), c_expired (hết hạn)
    assert ids == {"c_pin", "c_cd", "c_cd_ev"}
    for c in claims:
        assert {"claim_id", "claim_type", "claim_value"} <= set(c)


# ---------------------------------------------------------------- write_script


def test_PIPE_A_01_write_script_returns_slot_texts(conn: sqlite3.Connection, fake_cfg: dict[str, Any]) -> None:
    out, _, fake = write(conn, fake_cfg, [GOOD])
    assert all(isinstance(s, SlotText) for s in out)
    assert [s.slot_id for s in out] == [1, 2, 3]
    assert [s.voiceover_vi for s in out] == [HOOK_TXT, BODY_TXT, CTA_TXT]
    assert out[1].claim_refs == ["c_pin"]
    assert len(calls_of(fake, "L7")) == 1
    assert calls_of(fake, "L7")[0].subject_ref == "g_t9_w"
    assert L7Output.model_validate(GOOD).slots[0].slot_id == 1


def test_PIPE_A_01_variables_have_slots_claims_criteria_persona(
    conn: sqlite3.Connection, fake_cfg: dict[str, Any]
) -> None:
    _, _, fake = write(conn, fake_cfg, [GOOD])
    v = call_vars(fake, "L7")
    assert {"slots", "claims", "target_criteria", "persona"} <= set(v)
    assert [s["slot_id"] for s in v["slots"]] == [1, 2, 3]
    assert [s["role"] for s in v["slots"]] == ["hook_visual", "demo_action", "cta_product"]
    assert v["slots"][0]["visual_action"] == "hành động của c_hook"
    # ngân sách âm tiết của slot 3,0 giây: [3,5×3; 5,2×3] = [10,5; 15,6]
    s = v["slots"][0]
    assert s["budget_min"] == pytest.approx(10.5) and s["budget_max"] == pytest.approx(15.6)
    assert {c["claim_id"] for c in v["claims"]} == {"c_pin", "c_cd", "c_cd_ev"}
    crit = {t["id"]: t for t in v["target_criteria"]}
    assert set(crit) == {"C-1", "A-4"}
    assert crit["C-1"]["weight"] == 5.0
    assert crit["C-1"]["how_to_reach_level_2"] == "nêu đúng một thông số đã xác minh"
    assert crit["A-4"]["how_to_reach_level_2"] is None


def test_REF_06_variables_do_not_contain_claims_excluded(conn: sqlite3.Connection, fake_cfg: dict[str, Any]) -> None:
    _, _, fake = write(conn, fake_cfg, [GOOD])
    text = json.dumps(call_vars(fake, "L7"), ensure_ascii=False)
    assert "giảm giá sốc hôm nay" not in text  # tom_luoc của claims_excluded
    assert "unverified_g3" not in text and "claims_excluded" not in text
    # claim cùng loại `gia` của sản phẩm cũng bị loại khỏi danh sách được dùng (S-021, D-039)
    assert "c_gia" not in text and "freeship toàn quốc" not in text
    assert "c_unver" not in text and "c_expired" not in text


def test_REF_06_variables_do_not_contain_source_transcript(conn: sqlite3.Connection, fake_cfg: dict[str, Any]) -> None:
    seed_video(conn, VID, download_status="deleted", segments=SEGMENTS)
    _, _, fake = write(conn, fake_cfg, [GOOD])  # gateway source_guard sẽ ném SourceTextLeak nếu lọt
    text = json.dumps(call_vars(fake, "L7"), ensure_ascii=False).lower()
    assert "transcript" not in text and "phash" not in text
    for seg in SEGMENTS:
        assert seg["text"] not in text


# ---------------------------------------------------------------- viết lại khi Validator báo lỗi


def test_PIPE_A_01_rewrite_after_validator_errors(conn: sqlite3.Connection, fake_cfg: dict[str, Any]) -> None:
    bad = l7_response({1: OVER_TXT, 2: BODY_TXT, 3: CTA_TXT}, {2: ["c_pin"]})  # slot 1 quá dài
    out, _, fake = write(conn, fake_cfg, [bad, GOOD])
    assert [s.voiceover_vi for s in out] == [HOOK_TXT, BODY_TXT, CTA_TXT]
    assert len(calls_of(fake, "L7")) == 2
    first, second = call_vars(fake, "L7", 0), call_vars(fake, "L7", 1)
    assert not first.get("errors")
    errors = second["errors"]
    assert errors and all(e["slot_id"] == 1 for e in errors)
    assert any(e["code"] == "budget_over" for e in errors)


def test_LLM_02_claim_outside_allowed_list_triggers_rewrite(conn: sqlite3.Connection, fake_cfg: dict[str, Any]) -> None:
    """L7 trả claim_ref ngoài danh sách được dùng (c_gia bị loại) → coi là claim_not_verified, viết lại."""
    bad = l7_response({1: HOOK_TXT, 2: BODY_TXT, 3: CTA_TXT}, {2: ["c_gia"]})
    out, _, fake = write(conn, fake_cfg, [bad, GOOD])
    assert out[1].claim_refs == ["c_pin"]
    codes = {e["code"] for e in call_vars(fake, "L7", 1)["errors"]}
    assert "claim_not_verified" in codes


def test_LLM_02_unverifiable_claim_raises_writer_error_after_max_rewrites(
    conn: sqlite3.Connection, fake_cfg: dict[str, Any]
) -> None:
    bad = l7_response({1: HOOK_TXT, 2: BODY_TXT, 3: CTA_TXT}, {2: ["c_ma_gia"]})
    gw, fake = install_fakes(fake_cfg, conn, l7=[bad])
    with pytest.raises(WriterError) as exc:
        write_script(
            conn, plan=make_plan(), blueprint=blueprint_obj(), gateway=gw, cfg=t9_cfg(), persona=persona(), now=NOW
        )
    assert "2" in str(exc.value) and "claim_not_verified" in str(exc.value)
    # 1 lần viết đầu + max_rewrites (2) lần viết lại
    assert len(calls_of(fake, "L7")) == 3


def test_PIPE_A_01_max_rewrites_comes_from_config(conn: sqlite3.Connection, fake_cfg: dict[str, Any]) -> None:
    bad = l7_response({1: UNDER_TXT, 2: BODY_TXT, 3: CTA_TXT}, {2: ["c_pin"]})
    gw, fake = install_fakes(fake_cfg, conn, l7=[bad])
    cfg = t9_cfg()
    cfg["writer"]["max_rewrites"] = 0
    with pytest.raises(WriterError):
        write_script(conn, plan=make_plan(), blueprint=blueprint_obj(), gateway=gw, cfg=cfg, persona=persona(), now=NOW)
    assert len(calls_of(fake, "L7")) == 1
