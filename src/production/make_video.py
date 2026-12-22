"""Vòng sản xuất đầy đủ cho một video (đặc tả mục 11.4, 7.10, 22.13, 16.6).

blueprint đã duyệt → Visual Director (L6) → Writer (L7) → Validator → Guard (L10) → cổng chi phí → render
(Pipeline A) → Critic (L8) → nếu SUA: Micro-repair (L9) tối đa `repair.max_rounds` vòng → nhãn DANG/HUY → xác định
có cần người duyệt không. Bước nào dừng thì trả trạng thái và lý do rõ; không bước nào gọi API trả phí ngoài gateway.
Pipeline B chạy qua lệnh `pipeline-b` (T8); `make_video` mới kiểm trần chi phí của B rồi dừng.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path
from typing import Any, Literal, cast

from src.core.schemas import EvalProfile
from src.production.approval import required_review_reasons, review_requirement
from src.production.cost_b import CostDecision
from src.production.cost_plan import gate_cost
from src.production.critic import OwnGrade, grade_own_video
from src.production.director import DirectorError, load_blueprint, plan_visuals, record_genome
from src.production.guards import GuardVerdict, run_text_guards
from src.production.pipeline_a import run_pipeline_a
from src.production.repair import repair_slot, slots_to_repair
from src.production.validator import issues_by_slot, load_clips, validate_script
from src.production.writer import SlotText, WriterError, write_script

Status = Literal["DANG", "SUA", "HUY", "blocked", "cancelled", "needs_review"]


@dataclass
class MakeResult:
    status: Status
    reason: str | None = None
    run_dir: Path | None = None
    label: str | None = None
    rounds: int = 0
    grade: OwnGrade | None = None
    cost: CostDecision | None = None
    approval_required: bool = False
    warnings: list[str] = field(default_factory=list)


def _set_run(conn: sqlite3.Connection, variant_code: str, **cols: Any) -> None:
    sets = ", ".join(f"{k} = ?" for k in cols)
    conn.execute(f"UPDATE production_runs SET {sets} WHERE variant_code = ?", (*cols.values(), variant_code))
    conn.commit()


def _clips_in_review(conn: sqlite3.Connection, clip_ids: list[str]) -> list[str]:
    marks = ",".join("?" * len(clip_ids))
    rows = conn.execute(
        f"SELECT clip_id FROM clips WHERE review_status = 'review' AND clip_id IN ({marks}) ORDER BY clip_id", clip_ids
    ).fetchall()
    return [str(r["clip_id"]) for r in rows]


def _stamp(now: datetime | None) -> str | None:
    return now.strftime("%Y-%m-%d %H:%M:%S") if now else None


def make_video(
    conn: sqlite3.Connection,
    *,
    blueprint_id: str,
    pipeline: Literal["A", "B"],
    gateway: Any,
    tts: Any,
    voice_id: str,
    out_root: Path,
    cfg: dict[str, Any],
    cfg_b: dict[str, Any] | None,
    styles: dict[str, Any],
    cost_cfg: dict[str, Any],
    eval_cfg: dict[str, Any],
    team_cfg: dict[str, Any],
    profile: EvalProfile,
    persona: dict[str, Any],
    genome_id: str,
    variant_code: str,
    backend: Any = None,
    character_id: str | None = None,
    now: datetime | None = None,
    include_review: bool = True,
    media: Any = None,
    extra_verdicts: Callable[[Path, dict[str, Any]], dict[str, str]] | None = None,
) -> MakeResult:
    try:
        bp = load_blueprint(conn, blueprint_id)
    except KeyError:
        return MakeResult("blocked", "blueprint_not_found")
    if bp.review_status != "approved":  # 16.6: blueprint duyệt 100% trước khi sinh video
        return MakeResult("blocked", "blueprint_not_approved")
    if pipeline == "B":
        return MakeResult("blocked", "pipeline_b_use_pipeline_b_command")
    try:
        plan = plan_visuals(
            conn, blueprint_id, gateway=gateway, cfg=cfg, genome_id=genome_id, variant_code=variant_code,
            include_review=include_review,
        )  # fmt: skip
    except DirectorError as exc:
        return MakeResult("blocked", f"director: {exc}")
    record_genome(conn, plan)
    run_id = f"run_{variant_code}"
    created = _stamp(now)
    conn.execute(
        "INSERT INTO production_runs (run_id, genome_id, variant_code, product_id, created_at) "
        "VALUES (?, ?, ?, ?, COALESCE(?, CURRENT_TIMESTAMP))",
        (run_id, genome_id, variant_code, plan.product_id, created),
    )
    conn.commit()
    try:
        texts = write_script(conn, plan=plan, blueprint=bp, gateway=gateway, cfg=cfg, persona=persona, now=now)
    except WriterError as exc:
        _set_run(conn, variant_code, render_status="blocked")
        return MakeResult("blocked", f"writer: {exc}")
    by_id: dict[int, SlotText] = {t.slot_id: t for t in texts}
    slots: list[dict[str, Any]] = [
        {
            "slot_id": s.slot_id,
            "module_block": s.module_block,
            "role": s.role,
            "clip_id": s.clip_id,
            "voiceover_vi": by_id[s.slot_id].voiceover_vi,
            "claim_refs": by_id[s.slot_id].claim_refs,
            "caption_highlight": by_id[s.slot_id].caption_highlight,
            "target_duration_sec": s.target_duration_sec,
        }
        for s in plan.slots
    ]

    def guard() -> GuardVerdict:
        return run_text_guards(
            conn,
            product_id=plan.product_id,
            slots=slots,
            claim_ids_used=[r for s in slots for r in s["claim_refs"]],
            profile=profile,
            gateway=gateway,
            cfg=cfg,
            now=now,
        )

    verdict = guard()
    if verdict.blocked:
        _set_run(conn, variant_code, pre_publish_label="HUY", render_status="blocked")
        detail = "; ".join(f"{v['gate']}: {v['detail']}" for v in verdict.violations) or "guard"
        return MakeResult("blocked", f"guard: {detail}")

    chars = sum(len(str(s["voiceover_vi"])) for s in slots)
    cost = gate_cost(
        pipeline="A", tts_chars=chars, new_images=0, library_images_available=0, has_footage=True, cost_cfg=cost_cfg
    )
    if cost.action != "proceed":
        _set_run(conn, variant_code, pre_publish_label="HUY", render_status="cancelled")
        return MakeResult("cancelled", cost.reason, label="HUY", cost=cost)
    cap = float(cost_cfg["cost_cap_vnd_per_video"])
    max_rounds = int(cfg["repair"]["max_rounds"])
    rounds = 0
    while True:
        plan_input = {
            "genome_id": genome_id,
            "variant_code": variant_code,
            "product_id": plan.product_id,
            "blueprint_ids": [blueprint_id],
            "title_internal": variant_code,
            "music_mood": bp.voiceover.tone,
            "slots": slots,
        }
        res = run_pipeline_a(
            conn,
            plan_input=plan_input,
            out_root=out_root,
            tts=tts,
            voice_id=voice_id,
            gateway=gateway,
            cfg=cfg,
            styles=styles,
            include_review=include_review,
            now=now,
            est_cost_vnd=cost.est_cost_vnd,
            cost_cap_vnd=cap,
        )
        run_dir: Path = res["run_dir"]
        if res["status"] == "blocked":
            _set_run(conn, variant_code, render_status="blocked")
            return MakeResult("blocked", "render: " + "; ".join(res["preflight"]["violations"]), run_dir, rounds=rounds)
        if res["status"] == "qa_failed":
            return MakeResult("blocked", "qa_failed", run_dir, rounds=rounds)
        edit_plan = json.loads((run_dir / "edit_plan.json").read_text(encoding="utf-8"))
        _set_run(
            conn,
            variant_code,
            edit_plan_path=str(run_dir / "edit_plan.json"),
            output_mp4_path=str(run_dir / "final.mp4"),
            manifest_path=str(run_dir / "run_manifest.json"),
        )
        clip_ids = [str(d["clip_id"]) for d in edit_plan["slot_details"]]
        unreviewed = _clips_in_review(conn, clip_ids)
        grade = grade_own_video(
            conn,
            genome_id=genome_id,
            production_run_id=run_id,
            video_path=run_dir / "final.mp4",
            edit_plan=edit_plan,
            profile=profile,
            guard=verdict
            if extra_verdicts is None
            else replace(verdict, gates={**verdict.gates, **extra_verdicts(run_dir / "final.mp4", edit_plan)}),
            gateway=gateway,
            cfg=cfg,
            eval_cfg=eval_cfg,
            sua_rounds=rounds,
            media=media,
            clip_review=bool(unreviewed),
        )
        label = grade.label.label
        reason = grade.label.reason
        if label == "SUA" and rounds >= max_rounds:
            label, reason = "HUY", f"sua_after_{rounds}_rounds"
        if label == "SUA":
            clips = load_clips(conn, [s["clip_id"] for s in slots])
            issues = issues_by_slot(
                validate_script(
                    conn,
                    product_id=plan.product_id,
                    slots=slots,
                    clips=clips,
                    claims_excluded=bp.claims_excluded,
                    cfg=cfg,
                    now=now,
                )
            )
            targets = slots_to_repair(grade, issues)
            if not targets:
                label, reason = "HUY", "no_repairable_slot"
            else:
                for sid in targets:
                    slot = next(s for s in slots if s["slot_id"] == sid)
                    why = [f"{i.code}: {i.detail}" for i in issues.get(sid, [])]
                    if sid in grade.weak_slots:
                        tech = "chưa chấm" if grade.technical is None else f"{grade.technical:.1f}/10"
                        why.append(f"Critic chấm slot này thấp (điểm kỹ thuật {tech})")
                    new = repair_slot(
                        conn,
                        slot={**slot, "genome_id": genome_id},
                        issues=why,
                        blueprint=bp,
                        gateway=gateway,
                        cfg=cfg,
                        persona=persona,
                    )
                    slot["voiceover_vi"], slot["claim_refs"] = new.voiceover_vi, new.claim_refs
                    slot["caption_highlight"] = new.caption_highlight
                rounds += 1
                verdict = guard()
                if verdict.blocked:
                    _set_run(conn, variant_code, render_status="blocked", repair_rounds=rounds)
                    return MakeResult("blocked", "guard sau khi sửa", run_dir, rounds=rounds)
                continue
        _set_run(conn, variant_code, pre_publish_label=label, repair_rounds=rounds)
        reasons = required_review_reasons(
            t4=profile.axes.T4 or "",
            cqi_completeness=grade.eval.cqi_completeness,
            g7_review="g7_review" in grade.review_reasons,
            sensitive_claim=verdict.review_required,
            rights_unclear=False,
            ai_image_flags=[],
            qa_review=res["status"] == "needs_review",
            clip_review=bool(unreviewed),
        )
        need = review_requirement(
            conn, variant_code=variant_code, blueprint_id=blueprint_id, team_cfg=team_cfg, reasons=reasons
        )
        warnings = [f"QA sau render: {res['qa']['status']}"] if res["status"] == "needs_review" else []
        if unreviewed:
            warnings.append(f"Video dùng clip đang chờ duyệt chất lượng: {', '.join(unreviewed)}")
        return MakeResult(
            cast(Status, label if label in ("DANG", "HUY") else "HUY"),
            reason,
            run_dir,
            label,
            rounds,
            grade,
            cost,
            bool(need["required"]),
            warnings,
        )
