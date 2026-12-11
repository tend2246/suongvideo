"""T9 Director (L6; đặc tả mục 11.2–11.4): shortlist clip, schema động khóa clip_id, ghi genome.

Mã test: PIPE-A-01 (chọn hình trước, thoại sau), REF-06 (biến gửi L6 không chứa lời thoại nguồn).
Phản hồi L6 giả: DỮ LIỆU GIẢ (D-034). Dạng đầu ra L6 (`slots[*].slot_id/clip_id/visual_action`) là GIẢ ĐỊNH của test.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from src.production.director import (
    BlueprintNotApproved,
    DirectorError,
    VisualPlan,
    build_l6_schema,
    build_slot_skeleton,
    load_blueprint,
    plan_visuals,
    record_genome,
)
from tests.j8a_fake_data import SEGMENTS, VID, seed_video
from tests.t9_helpers import (
    BP_ID,
    DEFAULT_L6,
    blueprint_obj,
    call_vars,
    calls_of,
    install_fakes,
    l6_response,
    seed_t9,
    t9_cfg,
)


@pytest.fixture
def conn(tmp_path: Path) -> sqlite3.Connection:
    return seed_t9(tmp_path)


# ---------------------------------------------------------------- load_blueprint


def test_PIPE_A_01_load_blueprint_returns_stored_blueprint(conn: sqlite3.Connection) -> None:
    bp = load_blueprint(conn, BP_ID)
    assert bp.blueprint_id == BP_ID and bp.review_status == "approved"
    assert bp.body.sequence == ["lap_san_pham"]


def test_PIPE_A_01_load_blueprint_unknown_raises_key_error(conn: sqlite3.Connection) -> None:
    with pytest.raises(KeyError):
        load_blueprint(conn, "bp_khong_co")


# ---------------------------------------------------------------- khung slot


def test_PIPE_A_01_skeleton_hook_body_cta_roles() -> None:
    """Mỗi mục body.sequence một slot BODY; HOOK 1 slot hook_visual; CTA 1 slot cta_product."""
    bp = blueprint_obj(sequence=["van_de", "lap_san_pham", "ket_qua"])
    slots = build_slot_skeleton(bp, t9_cfg())
    assert [s["slot_id"] for s in slots] == [1, 2, 3, 4, 5]
    assert [s["module_block"] for s in slots] == ["HOOK", "BODY", "BODY", "BODY", "CTA"]
    assert slots[0]["role"] == "hook_visual" and slots[-1]["role"] == "cta_product"
    # body_roles = [demo_action, closeup_detail]: hai slot đầu theo thứ tự, slot còn lại mặc định demo_action
    assert [s["role"] for s in slots[1:4]] == ["demo_action", "closeup_detail", "demo_action"]


def test_PIPE_A_01_skeleton_target_duration_positive_or_none() -> None:
    slots = build_slot_skeleton(blueprint_obj(), t9_cfg())
    for s in slots:
        assert s["target_duration_sec"] is None or s["target_duration_sec"] > 0


def test_PIPE_A_01_skeleton_at_most_20_slots() -> None:
    """EditPlan cho tối đa 20 slot (mục 19.3): body dài hơn vẫn không vượt 20."""
    bp = blueprint_obj(sequence=[f"buoc_{i}" for i in range(25)])
    assert len(build_slot_skeleton(bp, t9_cfg())) <= 20


# ---------------------------------------------------------------- schema động (mục 11.3)


def test_PIPE_A_01_l6_schema_accepts_only_candidate_ids() -> None:
    schema = build_l6_schema({1: ["c_hook"], 2: ["c_demo", "c_demo_b"], 3: ["c_cta"]})
    ok = schema.model_validate(DEFAULT_L6)
    assert ok is not None
    schema.model_validate(l6_response({1: "c_hook", 2: "c_demo_b", 3: "c_cta"}))


def test_PIPE_A_01_l6_schema_rejects_unknown_clip_id() -> None:
    schema = build_l6_schema({1: ["c_hook"], 2: ["c_demo"], 3: ["c_cta"]})
    with pytest.raises(ValidationError):
        schema.model_validate(l6_response({1: "c_hook", 2: "c_bia_dat", 3: "c_cta"}))


def test_PIPE_A_01_l6_schema_rejects_clip_of_other_slot() -> None:
    """Clip hợp lệ nhưng thuộc shortlist của slot khác vẫn bị từ chối."""
    schema = build_l6_schema({1: ["c_hook"], 2: ["c_demo"], 3: ["c_cta"]})
    with pytest.raises(ValidationError):
        schema.model_validate(l6_response({1: "c_cta", 2: "c_demo", 3: "c_cta"}))


# ---------------------------------------------------------------- plan_visuals


def test_PIPE_A_01_plan_visuals_picks_from_shortlist(conn: sqlite3.Connection, fake_cfg: dict[str, Any]) -> None:
    gw, fake = install_fakes(fake_cfg, conn, l6=[l6_response({1: "c_hook", 2: "c_demo_b", 3: "c_cta"})])
    plan = plan_visuals(
        conn, BP_ID, gateway=gw, cfg=t9_cfg(), genome_id="g_t9", variant_code="V_T9", include_review=True
    )
    assert isinstance(plan, VisualPlan)
    assert (plan.genome_id, plan.variant_code, plan.blueprint_id) == ("g_t9", "V_T9", BP_ID)
    assert plan.pipeline_type == "real_footage"
    assert [s.clip_id for s in plan.slots] == ["c_hook", "c_demo_b", "c_cta"]
    assert [s.module_block for s in plan.slots] == ["HOOK", "BODY", "CTA"]
    # fallback = clip còn lại cùng vai trò; slot không có clip khác thì rỗng
    assert plan.slots[1].fallback_clip_ids == ["c_demo"]
    assert plan.slots[0].fallback_clip_ids == []
    assert len(calls_of(fake, "L6")) == 1
    assert calls_of(fake, "L6")[0].subject_ref == "g_t9"


def test_PIPE_A_01_plan_visuals_unapproved_blueprint_does_not_call_gateway(
    tmp_path: Path, fake_cfg: dict[str, Any]
) -> None:
    conn = seed_t9(tmp_path, approved=False)
    gw, fake = install_fakes(fake_cfg, conn)
    with pytest.raises(BlueprintNotApproved):
        plan_visuals(conn, BP_ID, gateway=gw, cfg=t9_cfg(), genome_id="g_t9", variant_code="V_T9")
    assert fake.calls == []
    assert issubclass(BlueprintNotApproved, DirectorError)


def test_PIPE_A_01_plan_visuals_empty_slot_names_slot_and_role(
    conn: sqlite3.Connection, fake_cfg: dict[str, Any]
) -> None:
    conn.execute("UPDATE clips SET is_active = 0 WHERE clip_id = 'c_cta'")
    conn.commit()
    gw, fake = install_fakes(fake_cfg, conn)
    with pytest.raises(DirectorError) as exc:
        plan_visuals(conn, BP_ID, gateway=gw, cfg=t9_cfg(), genome_id="g_t9", variant_code="V_T9", include_review=True)
    msg = str(exc.value)
    assert "3" in msg and "cta_product" in msg
    assert calls_of(fake, "L6") == []  # không có shortlist thì không hỏi model


def test_PIPE_A_01_plan_visuals_l6_failure_raises(conn: sqlite3.Connection, fake_cfg: dict[str, Any]) -> None:
    gw, _ = install_fakes(fake_cfg, conn, l6=["đây không phải JSON"])
    with pytest.raises(DirectorError):
        plan_visuals(conn, BP_ID, gateway=gw, cfg=t9_cfg(), genome_id="g_t9", variant_code="V_T9", include_review=True)


def test_PIPE_A_01_plan_visuals_l6_clip_outside_shortlist_raises(
    conn: sqlite3.Connection, fake_cfg: dict[str, Any]
) -> None:
    """Model trả clip_id không thuộc shortlist: schema động từ chối → L6 thất bại → DirectorError."""
    gw, _ = install_fakes(fake_cfg, conn, l6=[l6_response({1: "c_hook", 2: "c_cta", 3: "c_cta"})])
    with pytest.raises(DirectorError):
        plan_visuals(conn, BP_ID, gateway=gw, cfg=t9_cfg(), genome_id="g_t9", variant_code="V_T9", include_review=True)


def test_PIPE_A_01_plan_visuals_variables_have_structure_and_candidates_only(
    conn: sqlite3.Connection, fake_cfg: dict[str, Any]
) -> None:
    gw, fake = install_fakes(fake_cfg, conn)
    plan_visuals(conn, BP_ID, gateway=gw, cfg=t9_cfg(), genome_id="g_t9", variant_code="V_T9", include_review=True)
    text = json.dumps(call_vars(fake, "L6"), ensure_ascii=False)
    for needle in ("neu_van_de", "lap_san_pham", "truc_tiep"):  # hook.pattern, body.sequence, cta.type
        assert needle in text
    for needle in ("c_hook", "c_demo", "c_demo_b", "c_cta", "Tay gắn sò lạnh vào lưng điện thoại"):
        assert needle in text  # candidate: clip_id, action_vi


def test_REF_06_plan_visuals_variables_do_not_contain_source_transcript(
    conn: sqlite3.Connection, fake_cfg: dict[str, Any]
) -> None:
    seed_video(conn, VID, download_status="deleted", segments=SEGMENTS)
    gw, fake = install_fakes(fake_cfg, conn)
    plan_visuals(conn, BP_ID, gateway=gw, cfg=t9_cfg(), genome_id="g_t9", variant_code="V_T9", include_review=True)
    text = json.dumps(call_vars(fake, "L6"), ensure_ascii=False).lower()
    assert "transcript" not in text and "phash" not in text
    for seg in SEGMENTS:
        assert seg["text"] not in text  # gateway source_guard cũng sẽ ném SourceTextLeak nếu lọt


# ---------------------------------------------------------------- record_genome


def test_PIPE_A_01_record_genome_writes_seed_row(conn: sqlite3.Connection, fake_cfg: dict[str, Any]) -> None:
    gw, _ = install_fakes(fake_cfg, conn)
    plan = plan_visuals(
        conn, BP_ID, gateway=gw, cfg=t9_cfg(), genome_id="g_t9", variant_code="V_T9", include_review=True
    )
    record_genome(conn, plan)
    row = conn.execute("SELECT * FROM creative_genomes WHERE genome_id = 'g_t9'").fetchone()
    assert row["operation"] == "seed" and row["status"] == "planned"
    assert row["generation"] == 1 and row["pipeline_type"] == "real_footage"
    assert json.loads(row["seed_blueprint_ids_json"]) == [BP_ID]
    genes = json.loads(row["genes_json"])
    assert genes["asset_gene"]["clip_ids"] == ["c_hook", "c_demo", "c_cta"]
