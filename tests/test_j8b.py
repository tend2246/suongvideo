"""J8b – chấm video cào về, lưu phiếu, chấm lại theo phiên bản (đặc tả mục 7.4, 7.10, 7.13; D-037, D-038).

Mã test mục 24: EVAL-01, EVAL-02, EVAL-06, EVAL-07, EVAL-09 (phần điểm có mốc giây + mô tả), EVAL-10.
Video: id/metadata thật từ CSV pilot. Lời thoại, điểm tiêu chí, phán quyết cổng: DỮ LIỆU GIẢ (D-025).
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

import pytest

from src.core.db import open_db
from src.core.schemas import CriterionScore, EvalProfile
from src.evaluation.j8b import (
    GradeContext,
    L2EvalBlock,
    ReviewRequired,
    grade_scraped_video,
    rescore_video,
)
from src.evaluation.profile import build_eval_profile
from tests.j8a_fake_data import SEGMENTS, VID, seed_video

GOOD = "0–3s: mô tả cảnh mở đầu bằng lời của mình"
CTX = GradeContext(is_top=True, trend_label="NONE")


def profile(preset: str = "dien_tu", version: str = "1.0.0", **kw: Any) -> EvalProfile:
    return build_eval_profile(preset, profile_id=f"{preset}_test", version=version, **kw)


def full_block(p: EvalProfile, *, score: int = 2, evidence: str = GOOD) -> L2EvalBlock:
    return L2EvalBlock(scores={c.id: CriterionScore(score=score, evidence=evidence, by="llm") for c in p.criteria})


def all_pass(p: EvalProfile) -> dict[str, str]:
    return {g: "pass" for g in p.gates}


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


def rows(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute("SELECT * FROM video_evals ORDER BY rowid").fetchall()


def test_EVAL_01_failed_gate_stops_scoring_even_with_perfect_scores(conn: sqlite3.Connection) -> None:
    p = profile()
    verdicts = {**all_pass(p), "G-3": "fail"}
    ev = grade_scraped_video(conn, VID, p, eval_block=full_block(p), verdicts=verdicts, ctx=CTX)
    assert ev.eval_label == "LOAI_CONG"
    assert ev.gates_failed == ["G-3"]
    assert ev.scores == {} and ev.cqi is None  # dừng chấm
    (row,) = rows(conn)
    assert row["eval_label"] == "LOAI_CONG" and json.loads(row["gates_failed_json"]) == ["G-3"]


def test_EVAL_02_missing_inputs_null_not_zero_and_completeness(conn: sqlite3.Connection) -> None:
    p = profile()
    ev = grade_scraped_video(conn, VID, p, eval_block=full_block(p), verdicts=all_pass(p), ctx=CTX)
    # A-7 (chưa có trend_carriers) và A-8 (chưa có phân vị ASL) = null, không phải 0
    assert ev.scores["A-7"].score is None and ev.scores["A-8"].score is None
    assert ev.cqi_completeness is not None and ev.cqi_completeness < 1.0
    assert ev.cqi == pytest.approx(1.0)  # mọi tiêu chí còn lại 2/2; null không kéo điểm xuống


def test_EVAL_02_no_transcript_no_frames_nulls_and_requires_reviewer(conn: sqlite3.Connection) -> None:
    conn.execute("UPDATE video_features SET features_json = ?", (json.dumps({"keyframe_count": 0}),))
    conn.commit()
    p = profile()
    with pytest.raises(ReviewRequired) as exc:
        grade_scraped_video(conn, VID, p, eval_block=full_block(p), verdicts=all_pass(p), ctx=CTX)
    assert "completeness_lt_0_7" in exc.value.reasons
    assert rows(conn) == []  # chưa ghi gì
    ev = grade_scraped_video(conn, VID, p, eval_block=full_block(p), verdicts=all_pass(p), ctx=CTX, reviewer="dung")
    for cid in ("A-1", "A-2", "A-3", "A-5", "A-6", "C-1", "C-2", "C-4", "C-6"):
        assert ev.scores[cid].score is None, cid
    assert ev.reviewed_by == "dung"


def test_EVAL_09_score_without_time_mark_or_copying_source_is_null(conn: sqlite3.Connection) -> None:
    p = profile()
    block = full_block(p)
    block.scores["A-1"] = CriterionScore(score=2, evidence="mô tả hay nhưng không có mốc", by="llm")
    # 8 âm tiết liên tiếp của lời thoại nguồn (SEGMENTS[2]) trong evidence
    block.scores["C-7"] = CriterionScore(score=2, evidence="9–12s: bấm vào giỏ hàng bên dưới để mua nhé", by="llm")
    ev = grade_scraped_video(conn, VID, p, eval_block=block, verdicts=all_pass(p), ctx=CTX)
    assert ev.scores["A-1"].score is None and "mốc giây" in ev.scores["A-1"].evidence
    assert ev.scores["C-7"].score is None and "nguyên văn" in ev.scores["C-7"].evidence
    assert ev.scores["A-2"].score == 2  # điểm đủ evidence giữ nguyên
    stored = json.dumps([dict(r) for r in rows(conn)], default=str, ensure_ascii=False)
    assert "bấm vào giỏ hàng bên dưới để mua" not in stored  # lời thoại nguồn không ghi vào phiếu


def test_EVAL_10_preset_top10_below_threshold_still_MAU_HOC_advisory(conn: sqlite3.Connection) -> None:
    p = profile()
    ev = grade_scraped_video(conn, VID, p, eval_block=full_block(p, score=0), verdicts=all_pass(p), ctx=CTX)
    assert ev.cqi is not None and ev.cqi < p.cqi_threshold
    assert ev.eval_label == "MAU_HOC" and ev.cqi_advisory is True


def test_D037_paid_driven_top10_is_MAU_HOC_with_paid_reference(conn: sqlite3.Connection) -> None:
    p = profile()
    ctx = GradeContext(is_top=True, trend_label="PAID_DRIVEN", ad_share=0.9)
    ev = grade_scraped_video(conn, VID, p, eval_block=full_block(p), verdicts=all_pass(p), ctx=ctx)
    assert ev.eval_label == "MAU_HOC" and ev.paid_reference is True and ev.non_content_cause is None


def test_R4_saturated_cluster_deducts(conn: sqlite3.Connection) -> None:
    p = profile()
    ev = grade_scraped_video(
        conn, VID, p, eval_block=full_block(p), verdicts=all_pass(p), ctx=GradeContext(is_top=True, bao_hoa=True)
    )
    assert ev.deductions == {"R-4": 0.05}
    assert ev.cqi == pytest.approx(0.95)


def test_unverified_G3_on_scraped_does_not_fail(conn: sqlite3.Connection) -> None:
    p = profile()
    ev = grade_scraped_video(
        conn, VID, p, eval_block=full_block(p), verdicts={**all_pass(p), "G-3": "unverified"}, ctx=CTX
    )
    assert ev.gates["G-3"] == "unverified" and ev.gates_failed == [] and ev.eval_label == "MAU_HOC"


def test_EVAL_07_special_category_needs_reviewer(conn: sqlite3.Connection) -> None:
    p = profile("tpbvsk")
    with pytest.raises(ReviewRequired) as exc:
        grade_scraped_video(conn, VID, p, eval_block=full_block(p), verdicts=all_pass(p), ctx=CTX)
    assert {"t4_special", "preset_always_human"} <= set(exc.value.reasons)


def test_EVAL_06_new_profile_version_new_sheet_old_untouched(conn: sqlite3.Connection) -> None:
    v1, v2 = profile(version="1.0.0"), profile(version="1.1.0")
    first = grade_scraped_video(conn, VID, v1, eval_block=full_block(v1), verdicts=all_pass(v1), ctx=CTX)
    before = dict(rows(conn)[0])
    calls: list[str] = []

    def scorer(features: dict[str, Any], prof: EvalProfile) -> L2EvalBlock:
        calls.append(prof.version)
        assert features["transcript_has_timestamps"] is True  # chấm lại từ video_features đã lưu
        return full_block(prof, score=1)

    second = rescore_video(conn, VID, v2, scorer=scorer, ctx=CTX)
    assert calls == ["1.1.0"]
    assert second.eval_id != first.eval_id and second.profile_version == "1.1.0"
    all_rows = rows(conn)
    assert len(all_rows) == 2
    assert dict(all_rows[0]) == before  # phiếu cũ giữ nguyên
    assert second.gates == first.gates  # cổng lấy từ phiếu gần nhất, không gọi lại nguồn
    # chấm lại cùng phiên bản: không tạo phiếu, không gọi scorer
    again = rescore_video(conn, VID, v2, scorer=scorer, ctx=CTX)
    assert again.eval_id == second.eval_id and calls == ["1.1.0"] and len(rows(conn)) == 2
    assert conn.execute("SELECT COUNT(*) FROM eval_profiles").fetchone()[0] == 2


def test_EVAL_06_rescore_requires_stored_features() -> None:
    c = open_db(":memory:")
    seed_video(c, VID, download_status="deleted", segments=SEGMENTS)
    p = profile()
    with pytest.raises(LookupError):
        rescore_video(c, VID, p, scorer=lambda f, pr: full_block(pr), ctx=CTX)


def test_EVAL_09_null_score_evidence_copying_source_is_dropped(conn: sqlite3.Connection) -> None:
    p = profile()
    block = full_block(p)
    block.scores["C-8"] = CriterionScore(
        score=None, evidence="9–12s: bấm vào giỏ hàng bên dưới để mua ngay nha", by="llm"
    )
    ev = grade_scraped_video(conn, VID, p, eval_block=block, verdicts=all_pass(p), ctx=CTX)
    assert ev.scores["C-8"].score is None and "nguyên văn" in ev.scores["C-8"].evidence
    assert "bấm vào giỏ hàng bên dưới để mua" not in json.dumps([dict(r) for r in rows(conn)], ensure_ascii=False)


def test_R3_only_applies_when_T2_rational(conn: sqlite3.Connection) -> None:
    """Mục 7.7: R-3 chỉ áp dụng cho mặt hàng lý tính (dien_tu); thời trang (cảm tính) không trừ."""
    for preset, expected in (("dien_tu", {"R-3": 0.15}), ("thoi_trang", {})):
        p = profile(preset)
        block = full_block(p)
        block.deductions = ["R-3"]
        ev = grade_scraped_video(conn, VID, p, eval_block=block, verdicts=all_pass(p), ctx=CTX)
        assert ev.deductions == expected, preset


def test_G7_suspect_needs_reviewer_and_survives_rescore(conn: sqlite3.Connection) -> None:
    p = profile()
    verdicts = {**all_pass(p), "G-7": "suspect"}
    with pytest.raises(ReviewRequired) as exc:
        grade_scraped_video(conn, VID, p, eval_block=full_block(p), verdicts=verdicts, ctx=CTX)
    assert "g7_review" in exc.value.reasons
    grade_scraped_video(conn, VID, p, eval_block=full_block(p), verdicts=verdicts, ctx=CTX, reviewer="dung")
    v2 = profile(version="1.1.0")
    with pytest.raises(ReviewRequired):  # cờ g7_review giữ qua lần chấm lại
        rescore_video(conn, VID, v2, scorer=lambda f, pr: full_block(pr), ctx=CTX)
