"""Critic (L8; đặc tả mục 11.7, 7.10): chấm video tự làm đã render, gắn nhãn DANG/SUA/HUY trước đăng.

Điểm kỹ thuật (0–10) = 0,55 × visual–audio alignment + 0,45 × naturalness & pacing (D-052); dưới `tech_ok_min`
(G14) thì SUA dù CQI đạt. CQI tính bằng `compute_cqi` trên điểm L8; tiêu chí thiếu đầu vào để null, không chấm 0.
Cổng ghép từ GuardVerdict và cờ G-7 của L8; cổng chưa kiểm chứng của video tự làm tính là trượt (D-044).
L8 lỗi: không điểm, CQI null, completeness 0 → bắt buộc người duyệt, nhãn không phải DANG.
"""

from __future__ import annotations

import sqlite3
import tempfile
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from src.analysis.media_tools import FfmpegMediaTools
from src.assets.pool_indexer import load_analysis_cfg
from src.core.schemas import CriterionScore, EvalProfile, VideoEval
from src.evaluation.gates import run_gates
from src.evaluation.j8b import _insert_eval, persist_profile
from src.evaluation.labels import LabelResult, own_label
from src.evaluation.profile import load_preset
from src.evaluation.scoring import compute_cqi, human_review_reasons
from src.models.task_registry import register_task
from src.production.guards import GuardVerdict


class L8Criterion(BaseModel):
    score: Literal[0, 1, 2] | None = None
    evidence: str = ""


class L8Output(BaseModel):
    criteria: dict[str, L8Criterion]
    visual_audio_alignment: float = Field(ge=0, le=10)
    naturalness_pacing: float = Field(ge=0, le=10)
    weak_slots: list[int] = []
    g7_suspect: bool = False


@dataclass
class OwnGrade:
    eval: VideoEval
    label: LabelResult
    technical: float | None
    tech_ok: bool
    weak_slots: list[int] = field(default_factory=list)
    review_reasons: list[str] = field(default_factory=list)
    l8_ok: bool = True


def technical_score(alignment: float, naturalness: float, cfg: dict[str, Any]) -> float:
    w = cfg["critic"]["weights"]
    return float(w["alignment"]) * alignment + float(w["naturalness"]) * naturalness


def tech_ok(score: float | None, cfg: dict[str, Any]) -> bool:
    return score is not None and score >= float(cfg["critic"]["tech_ok_min"])


def _sheets(video_path: Path, cfg: dict[str, Any], media: Any) -> list[bytes]:
    media = media or FfmpegMediaTools(load_analysis_cfg())
    with tempfile.TemporaryDirectory() as tmp:
        frames = media.extract_frames(video_path, Path(tmp), int(cfg["critic"]["max_frames"]))
        return list(
            media.contact_sheets(
                [f["path"] for f in frames],
                int(cfg["critic"]["max_frames"]),
                int(cfg["clips"]["contact_sheet_max_side"]),
            )
        )


def watch_video(
    gateway: Any,
    video_path: Path,
    slots: list[dict[str, Any]],
    *,
    profile: EvalProfile,
    cfg: dict[str, Any],
    ref: str,
    media: Any = None,
) -> L8Output | None:
    """L8 xem khung hình kèm lời từng slot; lỗi thì None."""
    variables = {
        "criteria": [{"id": c.id, "group": c.group, "anchors": c.anchors} for c in profile.criteria],
        "slots": slots,
    }
    res = gateway.json("L8", L8Output, variables, subject_ref=ref, images=_sheets(video_path, cfg, media))
    return None if res.output is None else L8Output.model_validate(res.output)


def criterion_scores(out: L8Output, profile: EvalProfile) -> dict[str, CriterionScore]:
    known = {c.id for c in profile.criteria}
    return {
        cid: CriterionScore(score=cs.score, evidence=cs.evidence or "không có", by="llm")
        for cid, cs in out.criteria.items()
        if cid in known
    }


def grade_own_video(
    conn: sqlite3.Connection,
    *,
    genome_id: str,
    production_run_id: str | None,
    video_path: Path,
    edit_plan: dict[str, Any],
    profile: EvalProfile,
    guard: GuardVerdict,
    gateway: Any,
    cfg: dict[str, Any],
    eval_cfg: dict[str, Any],
    cost_ok: bool = True,
    sua_rounds: int = 0,
    media: Any = None,
    clip_review: bool = False,
) -> OwnGrade:
    persist_profile(conn, profile)
    verdicts: dict[str, Any] = dict(guard.gates)
    pre = run_gates(profile, subject_type="own", verdicts=verdicts)
    scores: dict[str, CriterionScore] = {}
    weak: list[int] = []
    technical: float | None = None
    l8_ok = False
    g7_suspect = False
    if not pre.gates_failed and gateway is not None:
        slots = [
            {"slot_id": s.get("slot_id"), "role": s.get("role"), "voiceover_vi": s.get("text") or s.get("voiceover_vi")}
            for s in edit_plan.get("slots", [])
        ]
        out = watch_video(gateway, video_path, slots, profile=profile, cfg=cfg, ref=genome_id, media=media)
        if out is not None:
            l8_ok = True
            scores = criterion_scores(out, profile)
            technical = technical_score(out.visual_audio_alignment, out.naturalness_pacing, cfg)
            valid_ids = {int(x.get("slot_id", -1)) for x in edit_plan.get("slots", [])}
            weak = [w for w in out.weak_slots if not valid_ids or w in valid_ids]
            g7_suspect = out.g7_suspect
    if g7_suspect and verdicts.get("G-7") == "pass":
        verdicts["G-7"] = "suspect"
    outcome = run_gates(profile, subject_type="own", verdicts=verdicts)
    ok_tech = tech_ok(technical, cfg)
    res_cqi = compute_cqi(profile, scores) if not outcome.gates_failed else None
    cqi = res_cqi.cqi if res_cqi else None
    completeness = res_cqi.completeness if res_cqi else None
    labels_cfg = eval_cfg["labels"]
    heavy = any(
        c.weight >= float(labels_cfg["heavy_zero_weight"]) and scores.get(c.id) is not None and scores[c.id].score == 0
        for c in profile.criteria
    )
    production = profile.status == "production"
    label: LabelResult
    if outcome.gates_failed or not cost_ok or (cqi is not None) or not production:
        if not l8_ok and not outcome.gates_failed and cost_ok:
            label = _needs_fix(production, sua_rounds, labels_cfg, "l8_failed")
        else:
            label = own_label(
                profile,
                gates_failed=outcome.gates_failed,
                tech_ok=ok_tech,
                cost_ok=cost_ok,
                cqi=cqi,
                heavy_zero=heavy,
                sua_rounds=sua_rounds,
            )
    else:  # hồ sơ production nhưng không có CQI (L8 lỗi hoặc thiếu điểm cả nhóm): không đoán
        label = _needs_fix(production, sua_rounds, labels_cfg, "l8_failed")
    reasons: list[str] = []
    if not outcome.gates_failed:
        always = bool(load_preset(profile.preset).get("always_human_review"))
        reasons = human_review_reasons(profile, cqi_completeness=completeness, always_human=always)
        if outcome.g7_review:
            reasons.append("g7_review")
    ev = VideoEval(
        eval_id=uuid.uuid4().hex,
        subject_type="own",
        genome_id=genome_id,
        production_run_id=production_run_id,
        profile_id=profile.profile_id,
        profile_version=profile.version,
        profile_status=profile.status,
        gates=outcome.gates,
        gates_failed=outcome.gates_failed,
        scores=scores,
        A=res_cqi.A if res_cqi else None,
        C=res_cqi.C if res_cqi else None,
        deductions=res_cqi.deductions if res_cqi else {},
        cqi=cqi,
        cqi_completeness=completeness,
        cqi_advisory=label.cqi_advisory,
        eval_label=label.label,
    )
    # cờ cần duyệt của guard (claim nhạy cảm, L10) và của clip phải còn khi hàng chờ tính lại lý do duyệt (16.6)
    _insert_eval(conn, ev, outcome.g7_review, guard_review=guard.review_required, clip_review=clip_review)
    if production_run_id is not None:
        conn.execute(
            "UPDATE production_runs SET cqi = ?, technical_score = ?, critic_score = ?, pre_publish_label = ?, "
            "profile_id = ?, profile_version = ? WHERE run_id = ?",
            (cqi, technical, technical, label.label, profile.profile_id, profile.version, production_run_id),
        )
        conn.commit()
    return OwnGrade(ev, label, technical, ok_tech, weak, reasons, l8_ok)


def _needs_fix(production: bool, sua_rounds: int, labels_cfg: dict[str, Any], reason: str) -> LabelResult:
    if sua_rounds >= int(labels_cfg["max_sua_rounds"]):
        return LabelResult("HUY", not production, reason="sua_after_2_rounds")
    return LabelResult("SUA", not production, reason=reason)


def score_l8(pairs: list[tuple[Any, Any]], thresholds: dict[str, float] | None = None) -> tuple[dict[str, Any], bool]:
    """Kiểm định L8 (mục 11.10): lệch trung bình tuyệt đối giữa điểm kỹ thuật của model và của người (thang 0–10).
    expected = {"technical": điểm người}; output = đầu ra L8."""
    from src.evaluation.eval_config import load_eval_config
    from src.production.config import load_production_config

    thresholds = thresholds or load_eval_config()["l8_qualify"]
    cfg = load_production_config()
    devs: list[float] = []
    for exp, out in pairs:
        data = out.model_dump() if isinstance(out, BaseModel) else dict(out)
        model_score = technical_score(float(data["visual_audio_alignment"]), float(data["naturalness_pacing"]), cfg)
        devs.append(abs(model_score - float(exp["technical"])))
    mean = sum(devs) / len(devs) if devs else None
    metrics: dict[str, Any] = {"mean_abs_dev": mean, "n": len(devs)}
    return metrics, mean is not None and mean <= float(thresholds["mean_abs_dev_max"]) + 1e-9


register_task("L8", L8Output, score_l8)
