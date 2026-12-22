"""J8b – chấm video cào về theo hồ sơ đánh giá (đặc tả mục 7.4, 7.10, 7.13; EVAL-01, 02, 06, 07, 09).

Điểm từng tiêu chí do L2 (khối `eval`) trả về; ở đây áp luật tất định: tiêu chí thiếu đầu vào = null (7.4 bước 4),
điểm không có mốc giây + mô tả hoặc chép lời thoại nguồn = null (EVAL-09), cổng đứng trước điểm (EVAL-01),
tính CQI, gắn nhãn, lưu phiếu. Không gọi nguồn D1; chấm lại chỉ đọc `video_features` đã lưu (EVAL-06).
"""

from __future__ import annotations

import json
import re
import sqlite3
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from src.core.schemas import CriterionScore, EvalProfile, VideoEval
from src.evaluation.anti_copy import allow_from_config, first_overlap, source_ngrams
from src.evaluation.eval_config import load_eval_config
from src.evaluation.feature_extractor import cached_features, transcript_texts
from src.evaluation.gates import GateVerdict, run_gates
from src.evaluation.labels import LabelResult, non_content_cause, scraped_label
from src.evaluation.profile import load_preset
from src.evaluation.scoring import compute_cqi, human_review_reasons

# nhóm tiêu chí cần lời thoại có mốc giây / khung hình (mục 7.4 bước 4)
NEEDS_TRANSCRIPT = ("A-1", "A-3", "C-1", "C-4", "C-6")
NEEDS_FRAMES = ("A-2", "A-5", "A-6", "C-2")
_TIME_MARK = re.compile(r"\d+(?:[.,]\d+)?\s*(?:[–-]\s*\d+(?:[.,]\d+)?\s*)?s\b|giây", re.IGNORECASE)


class L2EvalBlock(BaseModel):
    """Khối `eval` của L2 (J8b): điểm từng tiêu chí và các điểm trừ R-1…R-3 model nhận ra."""

    model_config = ConfigDict(extra="forbid")
    scores: dict[str, CriterionScore] = Field(default_factory=dict)
    deductions: list[str] = Field(default_factory=list)


@dataclass(frozen=True)
class GradeContext:
    """Bối cảnh xếp hạng của video (từ J5–J7): chỉ đọc, không gọi nguồn."""

    is_top: bool
    trend_label: str | None = None
    ad_share: float | None = None
    in_ad_cohort: bool = True  # D-037: top 10 pilot thuộc nhóm so sánh quảng cáo
    p_reach: float | None = None  # D-038: pilot chưa tính
    event_window: bool = False
    sale_only: bool = False
    trend_score: float | None = None
    trend_pct: float | None = None
    bao_hoa: bool = False  # R-4 từ J3
    has_trend_carriers: bool = False  # S-017: chưa có → A-7 null


class ReviewRequired(RuntimeError):
    """Phiếu cần người chấm trước khi gắn nhãn (mục 7.4); chưa ghi gì."""

    def __init__(self, reasons: list[str]) -> None:
        super().__init__("cần người chấm: " + ", ".join(reasons))
        self.reasons = reasons


def persist_profile(conn: sqlite3.Connection, profile: EvalProfile) -> None:
    conn.execute(
        "INSERT OR IGNORE INTO eval_profiles (profile_id, version, category_id, preset, status, axes_json, alpha, "
        "cqi_threshold, gates_json, criteria_json, deductions_json, asl_percentiles_json, change_note) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            profile.profile_id,
            profile.version,
            profile.category_id,
            profile.preset,
            profile.status,
            profile.axes.model_dump_json(),
            profile.alpha,
            profile.cqi_threshold,
            json.dumps({"gates": profile.gates, "refs": profile.gate_refs}, ensure_ascii=False),
            json.dumps([c.model_dump() for c in profile.criteria], ensure_ascii=False),
            json.dumps(profile.deductions),
            json.dumps(profile.asl_percentiles),
            "khởi tạo từ hồ sơ mẫu",
        ),
    )
    conn.commit()


def _has_asl(profile: EvalProfile) -> bool:
    return all(profile.asl_percentiles.get(k) is not None for k in ("p10", "p25", "p75", "p90"))


def _null(sc: CriterionScore, why: str) -> CriterionScore:
    return CriterionScore(score=None, evidence=why, by=sc.by)


def apply_input_rules(
    scores: Mapping[str, CriterionScore],
    features: Mapping[str, Any],
    profile: EvalProfile,
    *,
    sources: list[str],
    allow: list[tuple[str, ...]],
    min_words: int,
    has_trend_carriers: bool,
) -> dict[str, CriterionScore]:
    """Luật tất định trên điểm model trả: thiếu đầu vào → null; thiếu mốc giây/mô tả hoặc chép nguyên văn → null."""
    has_ts = bool(features.get("transcript_has_timestamps"))
    frames = int(features.get("keyframe_count") or 0)
    src = source_ngrams(sources, min_words, allow) if sources else set()
    out: dict[str, CriterionScore] = {}
    for c in profile.criteria:
        sc = scores.get(c.id)
        if sc is None:
            continue
        if sc.score is None:
            # điểm null vẫn có thể mang evidence chép lời thoại nguồn: kiểm như điểm thường (EVAL-09)
            if src and first_overlap(sc.evidence, src, min_words, allow):
                out[c.id] = _null(sc, "bỏ evidence: chép nguyên văn lời thoại nguồn (EVAL-09)")
            else:
                out[c.id] = sc
        elif c.id in NEEDS_TRANSCRIPT and not has_ts and frames == 0:
            out[c.id] = _null(sc, "thiếu lời thoại có mốc giây và khung hình")
        elif c.id in NEEDS_FRAMES and frames == 0:
            out[c.id] = _null(sc, "thiếu khung hình")
        elif c.id == "A-7" and not has_trend_carriers:
            out[c.id] = _null(sc, "chưa có trend_carriers tuần này")
        elif c.id == "A-8" and not _has_asl(profile):
            out[c.id] = _null(sc, "chưa có phân vị ASL của Top Trend cùng mặt hàng")
        elif not _TIME_MARK.search(sc.evidence) or len(_TIME_MARK.sub("", sc.evidence).strip(" :–-.,")) < 3:
            out[c.id] = _null(sc, "bỏ điểm: evidence thiếu mốc giây hoặc mô tả (EVAL-09)")
        elif src and first_overlap(sc.evidence, src, min_words, allow):
            out[c.id] = _null(sc, "bỏ điểm: evidence chép nguyên văn lời thoại nguồn (EVAL-09)")
        else:
            out[c.id] = sc
    return out


def grade_scraped_video(
    conn: sqlite3.Connection,
    video_id: str,
    profile: EvalProfile,
    *,
    eval_block: L2EvalBlock | Mapping[str, Any],
    verdicts: Mapping[str, GateVerdict],
    ctx: GradeContext,
    reviewer: str | None = None,
    features: Mapping[str, Any] | None = None,
) -> VideoEval:
    """Chấm một video cào về theo một phiên bản hồ sơ và ghi `video_evals` (phiếu cũ giữ nguyên)."""
    cfg = load_eval_config()
    block = eval_block if isinstance(eval_block, L2EvalBlock) else L2EvalBlock.model_validate(eval_block)
    if features is None:
        features = cached_features(conn, video_id, str(cfg["j8a"]["schema_version"])) or {}
    persist_profile(conn, profile)

    outcome = run_gates(profile, subject_type="scraped", verdicts=verdicts)
    scores: dict[str, CriterionScore] = {}
    a = c_ = cqi = completeness = None
    deductions: dict[str, float] = {}
    cause = None
    label: LabelResult
    if outcome.gates_failed:  # cổng đứng trước điểm, dừng chấm (EVAL-01)
        label = scraped_label(profile, gates_failed=outcome.gates_failed, is_top=ctx.is_top, cqi=None, cause=None)
    else:
        scores = apply_input_rules(
            block.scores,
            features,
            profile,
            sources=transcript_texts(conn, video_id),
            allow=allow_from_config(conn, cfg),
            min_words=int(cfg["anti_copy"]["max_verbatim_words"]),
            has_trend_carriers=ctx.has_trend_carriers,
        )
        # R-3 chỉ áp dụng khi T2 = lý tính (7.7); R-4 chỉ lấy từ bao_hoa của J3
        applied = [
            r
            for r in block.deductions
            if r in profile.deductions and r != "R-4" and (r != "R-3" or profile.axes.T2 == "ly_tinh")
        ]
        if ctx.bao_hoa:
            applied.append("R-4")
        res = compute_cqi(profile, scores, applied)
        a, c_, cqi, completeness, deductions = res.A, res.C, res.cqi, res.completeness, res.deductions
        always = bool(load_preset(profile.preset).get("always_human_review"))
        reasons = human_review_reasons(profile, cqi_completeness=completeness, always_human=always)
        if outcome.g7_review:  # nghi ngờ G-7 → chuyển người duyệt (7.5, 16.6)
            reasons.append("g7_review")
        if reasons and not reviewer:
            raise ReviewRequired(reasons)
        cause = non_content_cause(
            trend_label=ctx.trend_label,
            ad_share=ctx.ad_share,
            in_ad_cohort=ctx.in_ad_cohort,
            p_reach=ctx.p_reach,
            event_window=ctx.event_window,
            sale_only=ctx.sale_only,
        )
        label = scraped_label(
            profile,
            gates_failed=[],
            is_top=ctx.is_top,
            cqi=cqi,
            cause=cause,
            paid_driven=ctx.trend_label == "PAID_DRIVEN",
        )

    ev = VideoEval(
        eval_id=uuid.uuid4().hex,
        subject_type="scraped",
        video_id=video_id,
        profile_id=profile.profile_id,
        profile_version=profile.version,
        profile_status=profile.status,
        gates=outcome.gates,
        gates_failed=outcome.gates_failed,
        scores=scores,
        A=a,
        C=c_,
        deductions=deductions,
        cqi=cqi,
        cqi_completeness=completeness,
        cqi_advisory=label.cqi_advisory,
        non_content_cause=cause if label.label == "THANG_NGOAI_NOI_DUNG" else None,
        trend_score=ctx.trend_score,
        trend_pct=ctx.trend_pct,
        eval_label=label.label,
        paid_reference=label.paid_reference,
        reviewed_by=reviewer,
    )
    _insert_eval(conn, ev, outcome.g7_review)
    return ev


def load_profile(conn: sqlite3.Connection, profile_id: str, version: str) -> EvalProfile | None:
    """Dựng lại EvalProfile từ bảng eval_profiles (None nếu chưa có)."""
    row = conn.execute(
        "SELECT * FROM eval_profiles WHERE profile_id = ? AND version = ?", (profile_id, version)
    ).fetchone()
    if row is None:
        return None
    return EvalProfile.model_validate(
        {
            "profile_id": row["profile_id"],
            "category_id": row["category_id"],
            "preset": row["preset"],
            "version": row["version"],
            "status": row["status"],
            "axes": json.loads(row["axes_json"]),
            "alpha": row["alpha"],
            "cqi_threshold": row["cqi_threshold"],
            "asl_percentiles": json.loads(row["asl_percentiles_json"] or "{}"),
            "gates": json.loads(row["gates_json"])["gates"],
            "gate_refs": json.loads(row["gates_json"]).get("refs") or {},
            "criteria": json.loads(row["criteria_json"]),
            "deductions": json.loads(row["deductions_json"]),
            "calibration": json.loads(row["calibration_json"] or "{}"),
        }
    )


def _insert_eval(
    conn: sqlite3.Connection,
    ev: VideoEval,
    g7_review: bool,
    *,
    guard_review: bool = False,
    clip_review: bool = False,
) -> None:
    marks = (("g7_review", g7_review), ("guard_review", guard_review), ("clip_review", clip_review))
    flags = {key: True for key, on in marks if on}
    conn.execute(
        "INSERT INTO video_evals (eval_id, subject_type, video_id, genome_id, production_run_id, profile_id, "
        "profile_version, profile_status, "
        "gates_json, gates_failed_json, scores_json, score_a, score_c, deductions_json, cqi, cqi_completeness, "
        "cqi_advisory, non_content_cause, trend_score, trend_pct, eval_label, paid_reference, reviewed_by) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            ev.eval_id,
            ev.subject_type,
            ev.video_id,
            ev.genome_id,
            ev.production_run_id,
            ev.profile_id,
            ev.profile_version,
            ev.profile_status,
            json.dumps({**ev.gates, **flags}),
            json.dumps(ev.gates_failed),
            json.dumps({k: v.model_dump() for k, v in ev.scores.items()}, ensure_ascii=False),
            ev.A,
            ev.C,
            json.dumps(ev.deductions),
            ev.cqi,
            ev.cqi_completeness,
            int(ev.cqi_advisory),
            ev.non_content_cause,
            ev.trend_score,
            ev.trend_pct,
            ev.eval_label,
            int(ev.paid_reference),
            ev.reviewed_by,
        ),
    )
    conn.commit()


Scorer = Callable[[dict[str, Any], EvalProfile], L2EvalBlock]


def rescore_video(
    conn: sqlite3.Connection,
    video_id: str,
    profile: EvalProfile,
    *,
    scorer: Scorer,
    ctx: GradeContext,
    verdicts: Mapping[str, GateVerdict] | None = None,
    reviewer: str | None = None,
) -> VideoEval:
    """Chấm lại theo phiên bản hồ sơ mới từ `video_features` đã lưu (EVAL-06): không gọi nguồn D1; đã có phiếu của
    đúng (video, hồ sơ, phiên bản) thì không chấm lại. `verdicts` mặc định lấy từ phiếu gần nhất (cổng của guard
    không phụ thuộc phiên bản hồ sơ); cổng mới của hồ sơ chưa có phán quyết = unverified."""
    row = conn.execute(
        "SELECT eval_id FROM video_evals WHERE video_id = ? AND profile_id = ? AND profile_version = ?",
        (video_id, profile.profile_id, profile.version),
    ).fetchone()
    if row is not None:
        return _load_eval(conn, row["eval_id"])
    cfg = load_eval_config()
    features = cached_features(conn, video_id, str(cfg["j8a"]["schema_version"]))
    if features is None:
        raise LookupError(f"video {video_id} chưa có video_features (J8a)")
    if verdicts is None:
        last = conn.execute(
            "SELECT gates_json FROM video_evals WHERE video_id = ? ORDER BY scored_at DESC, rowid DESC LIMIT 1",
            (video_id,),
        ).fetchone()
        old = json.loads(last["gates_json"]) if last else {}
        verdicts = {k: v for k, v in old.items() if v in ("pass", "fail", "unverified")}
        if old.get("g7_review"):  # giữ cờ nghi ngờ G-7 qua lần chấm lại
            verdicts["G-7"] = "suspect"
    block = scorer(dict(features), profile)
    return grade_scraped_video(
        conn, video_id, profile, eval_block=block, verdicts=verdicts, ctx=ctx, reviewer=reviewer, features=features
    )


def _load_eval(conn: sqlite3.Connection, eval_id: str) -> VideoEval:
    r = conn.execute("SELECT * FROM video_evals WHERE eval_id = ?", (eval_id,)).fetchone()
    gates = {k: v for k, v in json.loads(r["gates_json"]).items() if k != "g7_review"}
    return VideoEval(
        eval_id=r["eval_id"],
        subject_type=r["subject_type"],
        video_id=r["video_id"],
        profile_id=r["profile_id"],
        profile_version=r["profile_version"],
        profile_status=r["profile_status"],
        gates=gates,
        gates_failed=json.loads(r["gates_failed_json"] or "[]"),
        scores={k: CriterionScore(**v) for k, v in json.loads(r["scores_json"]).items()},
        A=r["score_a"],
        C=r["score_c"],
        deductions=json.loads(r["deductions_json"] or "{}"),
        cqi=r["cqi"],
        cqi_completeness=r["cqi_completeness"],
        cqi_advisory=bool(r["cqi_advisory"]),
        non_content_cause=r["non_content_cause"],
        trend_score=r["trend_score"],
        trend_pct=r["trend_pct"],
        eval_label=r["eval_label"],
        paid_reference=bool(r["paid_reference"]),
        reviewed_by=r["reviewed_by"],
    )
