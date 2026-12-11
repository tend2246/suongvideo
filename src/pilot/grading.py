"""P2–P3: chấm J8b và gắn nhãn video tham khảo thuộc top GMV của sản phẩm (đặc tả mục 7.4, 7.10, 23.1).

Điểm từng tiêu chí là khối `eval` do L2 trả cùng lúc với J8a (mục 11.9). Phán quyết cổng của video cào về:
- G-3: `claim_guard` trên claim của storyboard; không đối chiếu được với listing thì `unverified` (không trượt);
- cổng còn lại chưa có nguồn phán quyết → để trống = `unverified` (video cào về giữ nguyên, mục 7.5).
Phiếu cần người chấm (`ReviewRequired`) không bị bỏ qua: video ghi trạng thái `needs_review`, chưa có nhãn.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from typing import Any

from src.core.schemas import EvalProfile
from src.evaluation.eval_config import load_eval_config
from src.evaluation.feature_extractor import cached_features
from src.evaluation.gates import ClaimCheck, GateVerdict, claim_guard
from src.evaluation.j8b import GradeContext, ReviewRequired, grade_scraped_video, persist_profile
from src.evaluation.profile import build_eval_profile

QUANTITATIVE_CLAIM_TYPES = {"thong_so", "ket_qua", "gia", "bao_hanh"}


@dataclass(frozen=True)
class GradeOutcome:
    video_id: str
    status: str  # graded | needs_review | no_features | no_eval | already_graded
    label: str | None = None
    cqi: float | None = None
    reason: str | None = None


def pilot_profile(preset: str, *, t4: str | None = None) -> EvalProfile:
    """Hồ sơ đánh giá mẫu (`preset`) của pilot; mã hồ sơ cố định để chạy lại không sinh bản mới."""
    return build_eval_profile(preset, profile_id=f"pilot_{preset}", t4=t4, status="preset")


def scraped_verdicts(features: dict[str, Any]) -> dict[str, GateVerdict]:
    claims = [
        ClaimCheck(
            text=str(c.get("tom_luoc") or ""),
            quantitative_or_absolute=c.get("claim_type") in QUANTITATIVE_CLAIM_TYPES,
            listing_match=None,  # chưa có listing D5 để đối chiếu → unverified, không đoán
        )
        for c in features.get("claims") or []
    ]
    return {"G-3": claim_guard(claims, subject_type="scraped")}


def grade_videos(
    conn: sqlite3.Connection,
    *,
    video_ids: list[str],
    eval_blocks: dict[str, dict[str, Any] | None],
    profile: EvalProfile,
) -> list[GradeOutcome]:
    """Chấm và gắn nhãn từng video theo `video_ids` (đã sắp theo GMV, đều là top của sản phẩm)."""
    cfg = load_eval_config()
    schema = str(cfg["j8a"]["schema_version"])
    persist_profile(conn, profile)
    out: list[GradeOutcome] = []
    for vid in video_ids:
        done = conn.execute(
            "SELECT eval_label, cqi FROM video_evals WHERE video_id = ? AND profile_id = ? AND profile_version = ? "
            "AND subject_type = 'scraped'",
            (vid, profile.profile_id, profile.version),
        ).fetchone()
        if done is not None:
            out.append(GradeOutcome(vid, "already_graded", done["eval_label"], done["cqi"]))
            continue
        features = cached_features(conn, vid, schema)
        if features is None:
            out.append(GradeOutcome(vid, "no_features", reason="chưa có storyboard hoặc J8a (PILOT-03)"))
            continue
        block = eval_blocks.get(vid)
        if block is None:
            out.append(GradeOutcome(vid, "no_eval", reason="L2 không trả khối eval"))
            continue
        row = conn.execute("SELECT trend_label FROM discovered_videos WHERE video_id = ?", (vid,)).fetchone()
        ctx = GradeContext(is_top=True, trend_label=row["trend_label"] if row else None)
        try:
            ev = grade_scraped_video(
                conn, vid, profile, eval_block=block, verdicts=scraped_verdicts(features), ctx=ctx, features=features
            )
        except ReviewRequired as exc:
            out.append(GradeOutcome(vid, "needs_review", reason=json.dumps(exc.reasons)))
            continue
        out.append(GradeOutcome(vid, "graded", ev.eval_label, ev.cqi))
    return out
