"""T9 duyệt theo mẫu (đặc tả mục 16.6, 7.10; APPR-01, EVAL-07; D-050).

Blueprint và video đầu tiên của mỗi blueprint luôn cần người duyệt; ngành đặc biệt (T4 = dac_biet) duyệt 100%;
phần còn lại lấy mẫu tất định theo `variant_code`. Người duyệt phải có vai `reviewer` trong team.yaml.
Dữ liệu giả (D-034); `created_at` của production_runs đặt tay để thứ tự "trước/sau" không phụ thuộc đồng hồ.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

import pytest

from src.production.approval import (
    ApprovalError,
    approve_blueprint,
    approve_run,
    ready_for_queue,
    reject_run,
    required_review_reasons,
    review_requirement,
    sample_selected,
)
from tests.t9_helpers import BP_ID, insert_run, seed_t9, team_cfg


@pytest.fixture
def conn(tmp_path: Path) -> sqlite3.Connection:
    return seed_t9(tmp_path, approved=False)


def reasons(**over: object) -> list[str]:
    args: dict[str, object] = {
        "t4": "thuong",
        "cqi_completeness": 1.0,
        "g7_review": False,
        "sensitive_claim": False,
        "rights_unclear": False,
        "ai_image_flags": [],
    }
    args.update(over)
    return required_review_reasons(**args)  # type: ignore[arg-type]


def run_row(conn: sqlite3.Connection, variant: str) -> sqlite3.Row:
    return conn.execute("SELECT * FROM production_runs WHERE variant_code = ?", (variant,)).fetchone()


# ---------------------------------------------------------------- lý do bắt buộc


def test_APPR_01_no_reason_when_everything_is_clean() -> None:
    assert reasons() == []


@pytest.mark.parametrize(
    ("over", "code"),
    [
        ({"t4": "dac_biet"}, "t4_special"),
        ({"cqi_completeness": 0.69}, "completeness_lt_0_7"),
        ({"g7_review": True}, "g7_review"),
        ({"sensitive_claim": True}, "claim_sensitive_or_unproven"),
        ({"rights_unclear": True}, "rights_unclear"),
        ({"ai_image_flags": ["g7_review"]}, "ai_image_review"),
    ],
)
def test_APPR_01_each_condition_gives_its_reason(over: dict[str, object], code: str) -> None:
    assert reasons(**over) == [code]


def test_APPR_01_completeness_boundary_and_unknown() -> None:
    assert reasons(cqi_completeness=0.7) == []  # đúng ngưỡng 0,7 không bắt buộc
    assert "completeness_lt_0_7" in reasons(cqi_completeness=None)  # chưa có thì coi là thiếu (mục 7.4)


def test_APPR_01_multiple_reasons_are_all_listed() -> None:
    got = reasons(t4="dac_biet", g7_review=True, rights_unclear=True)
    assert set(got) == {"t4_special", "g7_review", "rights_unclear"}


# ---------------------------------------------------------------- lấy mẫu tất định


def expected_hit(variant: str, pct: float) -> bool:
    """Công thức hợp đồng: int(sha256(variant)[:8 ký tự hex], 16) % 10000 < pct × 100."""
    return int(hashlib.sha256(variant.encode("utf-8")).hexdigest()[:8], 16) % 10000 < pct * 100


def test_APPR_01_sample_extremes() -> None:
    codes = [f"V_{i:04d}" for i in range(200)]
    assert all(sample_selected(c, 100) for c in codes)
    assert not any(sample_selected(c, 0) for c in codes)


def test_APPR_01_sample_is_deterministic_and_matches_formula() -> None:
    for c in ("V_T9_01", "V_T9_02", "V_ABC", "variant-không-dấu"):
        for pct in (10, 33.3, 50):
            assert sample_selected(c, pct) == sample_selected(c, pct) == expected_hit(c, pct)


def test_APPR_01_sample_rate_is_about_pct() -> None:
    codes = [f"V_{i:05d}" for i in range(2000)]
    hits = sum(sample_selected(c, 10) for c in codes)
    assert hits == sum(expected_hit(c, 10) for c in codes)
    assert 140 <= hits <= 260  # kỳ vọng 200 (10%), dung sai rộng


# ---------------------------------------------------------------- review_requirement


BP2 = "bp_khac"


def test_APPR_01_mandatory_reasons_force_review(conn: sqlite3.Connection) -> None:
    insert_run(conn, "V_OLD", created_at="2026-12-09 10:00:00")
    insert_run(conn, "V_NEW", created_at="2026-12-10 10:00:00")
    got = review_requirement(
        conn, variant_code="V_NEW", blueprint_id=BP_ID, team_cfg=team_cfg(0), reasons=["t4_special"]
    )
    assert got["required"] is True and got["why"].startswith("mandatory:") and "t4_special" in got["why"]
    only = review_requirement(
        conn, variant_code="V_NEW", blueprint_id=BP_ID, team_cfg=team_cfg(0), reasons=["g7_review"]
    )
    assert only["why"] == "mandatory:g7_review"


def test_APPR_01_first_video_of_blueprint_is_always_reviewed(conn: sqlite3.Connection) -> None:
    insert_run(conn, "V_FIRST", created_at="2026-12-10 10:00:00")
    got = review_requirement(conn, variant_code="V_FIRST", blueprint_id=BP_ID, team_cfg=team_cfg(0), reasons=[])
    assert got == {"required": True, "why": "first_of_blueprint"}


def test_APPR_01_later_video_is_not_first_and_follows_sampling(conn: sqlite3.Connection) -> None:
    insert_run(conn, "V_FIRST", created_at="2026-12-10 10:00:00")
    insert_run(conn, "V_SECOND", created_at="2026-12-10 11:00:00")
    none = review_requirement(conn, variant_code="V_SECOND", blueprint_id=BP_ID, team_cfg=team_cfg(0), reasons=[])
    assert none["required"] is False
    every = review_requirement(conn, variant_code="V_SECOND", blueprint_id=BP_ID, team_cfg=team_cfg(100), reasons=[])
    assert every == {"required": True, "why": "sampled"}


def test_APPR_01_other_blueprint_runs_do_not_count_as_first(conn: sqlite3.Connection) -> None:
    insert_run(conn, "V_OTHER", seeds=[BP2], created_at="2026-12-09 10:00:00")
    insert_run(conn, "V_MINE", seeds=[BP_ID], created_at="2026-12-10 10:00:00")
    got = review_requirement(conn, variant_code="V_MINE", blueprint_id=BP_ID, team_cfg=team_cfg(0), reasons=[])
    assert got["why"] == "first_of_blueprint"


def test_APPR_01_rejected_sibling_means_review_everything_of_that_blueprint(conn: sqlite3.Connection) -> None:
    insert_run(conn, "V_FIRST", created_at="2026-12-10 09:00:00", review_status="rejected")
    insert_run(conn, "V_SECOND", created_at="2026-12-10 10:00:00")
    got = review_requirement(conn, variant_code="V_SECOND", blueprint_id=BP_ID, team_cfg=team_cfg(0), reasons=[])
    assert got == {"required": True, "why": "blueprint_has_rejection"}


# ---------------------------------------------------------------- duyệt blueprint


def test_APPR_01_approve_blueprint_sets_review_status_in_blueprint_json(conn: sqlite3.Connection) -> None:
    approve_blueprint(conn, BP_ID, "dung", team_cfg())
    row = conn.execute("SELECT blueprint_json FROM creative_blueprints WHERE blueprint_id = ?", (BP_ID,)).fetchone()
    assert json.loads(row["blueprint_json"])["review_status"] == "approved"


@pytest.mark.parametrize("who", ["phong", "nguoi_la", ""])
def test_APPR_01_approve_blueprint_requires_reviewer_role(conn: sqlite3.Connection, who: str) -> None:
    with pytest.raises(ApprovalError):
        approve_blueprint(conn, BP_ID, who, team_cfg())
    row = conn.execute("SELECT blueprint_json FROM creative_blueprints WHERE blueprint_id = ?", (BP_ID,)).fetchone()
    assert json.loads(row["blueprint_json"])["review_status"] == "pending"


# ---------------------------------------------------------------- duyệt video


def test_APPR_01_approve_run_records_reviewer(conn: sqlite3.Connection) -> None:
    insert_run(conn, "V_A")
    approve_run(conn, "V_A", "dung", team_cfg())
    row = run_row(conn, "V_A")
    assert row["approved_by"] == "dung" and row["review_status"] == "approved"


def test_APPR_01_approve_run_requires_reviewer_role(conn: sqlite3.Connection) -> None:
    insert_run(conn, "V_A")
    with pytest.raises(ApprovalError):
        approve_run(conn, "V_A", "phong", team_cfg())
    row = run_row(conn, "V_A")
    assert row["approved_by"] is None and row["review_status"] is None


def test_APPR_01_reject_run_clears_approval(conn: sqlite3.Connection) -> None:
    insert_run(conn, "V_A")
    approve_run(conn, "V_A", "dung", team_cfg())
    reject_run(conn, "V_A", "dung", team_cfg(), note="nói sai thông số")
    row = run_row(conn, "V_A")
    assert row["review_status"] == "rejected" and row["approved_by"] is None
    assert row["review_note"] == "nói sai thông số"


def test_APPR_01_reject_run_requires_reviewer_role(conn: sqlite3.Connection) -> None:
    insert_run(conn, "V_A")
    with pytest.raises(ApprovalError):
        reject_run(conn, "V_A", "phong", team_cfg())


# ---------------------------------------------------------------- hàng chờ đăng (EVAL-07)


def test_EVAL_07_only_dang_enters_queue(conn: sqlite3.Connection) -> None:
    insert_run(conn, "V_SUA", label="SUA")
    approve_run(conn, "V_SUA", "dung", team_cfg())
    assert ready_for_queue(conn, "V_SUA", t4="thuong") is False


def test_APPR_01_special_category_needs_approved_by(conn: sqlite3.Connection) -> None:
    insert_run(conn, "V_OLD", created_at="2026-12-09 10:00:00", label="DANG", approved_by="dung")
    insert_run(conn, "V_SP", created_at="2026-12-10 10:00:00", label="DANG")
    assert ready_for_queue(conn, "V_SP", t4="dac_biet") is False
    approve_run(conn, "V_SP", "dung", team_cfg())
    assert ready_for_queue(conn, "V_SP", t4="dac_biet") is True


def test_APPR_01_first_video_of_blueprint_needs_approved_by_before_queue(conn: sqlite3.Connection) -> None:
    insert_run(conn, "V_FIRST", label="DANG")
    assert ready_for_queue(conn, "V_FIRST", t4="thuong") is False
    approve_run(conn, "V_FIRST", "dung", team_cfg())
    assert ready_for_queue(conn, "V_FIRST", t4="thuong") is True


def test_APPR_01_rejected_run_never_enters_queue(conn: sqlite3.Connection) -> None:
    insert_run(conn, "V_FIRST", label="DANG")
    reject_run(conn, "V_FIRST", "dung", team_cfg())
    assert ready_for_queue(conn, "V_FIRST", t4="thuong") is False


def test_APPR_01_blueprint_records_approver(conn: sqlite3.Connection) -> None:
    approve_blueprint(conn, BP_ID, "dung", team_cfg())
    row = conn.execute("SELECT blueprint_json FROM creative_blueprints WHERE blueprint_id = ?", (BP_ID,)).fetchone()
    assert json.loads(row["blueprint_json"])["approved_by"] == "dung"


def test_APPR_01_low_completeness_blocks_queue_until_approved(conn: sqlite3.Connection) -> None:
    """Video không thuộc T4 đặc biệt nhưng cqi_completeness < 0,7 vẫn cần approved_by trước hàng chờ."""
    insert_run(conn, "V_OLD", created_at="2026-12-09 10:00:00", label="DANG", approved_by="dung")
    insert_run(conn, "V_LOW", created_at="2026-12-10 10:00:00", label="DANG")
    from src.evaluation.j8b import persist_profile
    from tests.t9_helpers import own_profile

    p = own_profile()
    persist_profile(conn, p)
    conn.execute(
        "INSERT INTO video_evals (eval_id, subject_type, genome_id, production_run_id, profile_id, profile_version, "
        "profile_status, gates_json, scores_json, cqi_completeness, eval_label) "
        "VALUES ('e1', 'own', 'g_V_LOW', 'run_V_LOW', ?, ?, ?, '{}', '{}', 0.5, 'DANG')",
        (p.profile_id, p.version, p.status),
    )
    conn.commit()
    assert ready_for_queue(conn, "V_LOW", t4="thuong", team_cfg=team_cfg(0)) is False
    approve_run(conn, "V_LOW", "dung", team_cfg())
    assert ready_for_queue(conn, "V_LOW", t4="thuong", team_cfg=team_cfg(0)) is True
