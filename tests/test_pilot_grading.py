"""T12: chấm và gắn nhãn video tham khảo của `pipeline run` (src/pilot/grading.py; mục 7.4, 7.10, 24 PILOT-03, EVAL-02).

Dữ liệu giả (D-034): video, đặc trưng và khối eval dựng từ tests/j8a_fake_data.py như test_j8b.
"""

from __future__ import annotations

import json
import sqlite3

import pytest

from src.core.db import open_db
from src.evaluation.j8b import L2EvalBlock
from src.pilot.grading import grade_videos, pilot_profile, scraped_verdicts
from tests.j8a_fake_data import SEGMENTS, VID, seed_video
from tests.test_j8b import full_block


@pytest.fixture
def conn() -> sqlite3.Connection:
    c = open_db(":memory:")
    seed_video(c, VID, download_status="deleted", segments=SEGMENTS)
    feats = {"video_id": VID, "schema_version": "j8a-v1", "transcript_has_timestamps": True, "keyframe_count": 4}
    c.execute(
        "INSERT INTO video_features (video_id, schema_version, sample_role, features_json) VALUES (?, ?, ?, ?)",
        (VID, "j8a-v1", "product_lookup", json.dumps(feats)),
    )
    c.commit()
    return c


def test_PILOT_03_scraped_verdicts_quantitative_claim_without_listing_is_unverified() -> None:
    """Mục 7.4 G-3: claim định lượng của video cào về không đối chiếu được với listing → unverified (không trượt)."""
    feats = {"claims": [{"tom_luoc": "giảm 15 độ", "claim_type": "thong_so", "giay": 4.0}]}
    assert scraped_verdicts(feats) == {"G-3": "unverified"}


def test_PILOT_03_scraped_verdicts_no_quantitative_claim_is_pass() -> None:
    """G-3: chỉ có claim công dụng (không định lượng) hoặc không claim → pass."""
    feats = {"claims": [{"tom_luoc": "làm mát máy", "claim_type": "cong_dung", "giay": 4.0}]}
    assert scraped_verdicts(feats) == {"G-3": "pass"}
    assert scraped_verdicts({"claims": []}) == {"G-3": "pass"}
    assert scraped_verdicts({}) == {"G-3": "pass"}


def test_PILOT_03_grade_no_features_when_no_j8a(conn: sqlite3.Connection) -> None:
    """PILOT-03: chưa có J8a (storyboard) → no_features, không nhãn."""
    profile = pilot_profile("dien_tu")
    out = grade_videos(conn, video_ids=["999000111"], eval_blocks={}, profile=profile)
    assert [(o.video_id, o.status, o.label) for o in out] == [("999000111", "no_features", None)]


def test_EVAL_02_grade_graded_then_already_graded_is_idempotent(conn: sqlite3.Connection) -> None:
    """Chấm lần hai cùng hồ sơ không sinh phiếu mới: already_graded, giữ nhãn và CQI cũ."""
    profile = pilot_profile("dien_tu")
    block = full_block(profile).model_dump()
    first = grade_videos(conn, video_ids=[VID], eval_blocks={VID: block}, profile=profile)
    assert first[0].status == "graded"
    assert first[0].label == "MAU_HOC"  # video top, điểm 2/2 mọi tiêu chí → không rớt ngưỡng
    n_rows = conn.execute("SELECT COUNT(*) FROM video_evals").fetchone()[0]
    second = grade_videos(conn, video_ids=[VID], eval_blocks={VID: block}, profile=profile)
    assert second[0].status == "already_graded"
    assert (second[0].label, second[0].cqi) == (first[0].label, first[0].cqi)
    assert conn.execute("SELECT COUNT(*) FROM video_evals").fetchone()[0] == n_rows


def test_EVAL_02_grade_no_eval_when_block_missing(conn: sqlite3.Connection) -> None:
    """L2 không trả khối eval → no_eval, không đoán điểm."""
    out = grade_videos(conn, video_ids=[VID], eval_blocks={VID: None}, profile=pilot_profile("dien_tu"))
    assert out[0].status == "no_eval" and out[0].label is None
    assert conn.execute("SELECT COUNT(*) FROM video_evals").fetchone()[0] == 0


def test_EVAL_02_grade_needs_review_when_completeness_below_0_7(conn: sqlite3.Connection) -> None:
    """Mục 19.5, D-053: thiếu đặc trưng (không lời thoại, không khung hình) làm cqi_completeness < 0,7 → cần người chấm:
    status needs_review, chưa nhãn, chưa ghi phiếu."""
    conn.execute("UPDATE video_features SET features_json = ?", (json.dumps({"keyframe_count": 0}),))
    conn.commit()
    profile = pilot_profile("dien_tu")
    block: L2EvalBlock = full_block(profile)
    out = grade_videos(conn, video_ids=[VID], eval_blocks={VID: block.model_dump()}, profile=profile)
    assert out[0].status == "needs_review" and out[0].label is None
    assert "completeness_lt_0_7" in (out[0].reason or "")
    assert conn.execute("SELECT COUNT(*) FROM video_evals").fetchone()[0] == 0
