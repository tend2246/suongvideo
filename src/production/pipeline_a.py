"""Pipeline A – footage thật + giọng AI (đặc tả mục 12.1–12.6, 15.5, 16.4; PIPE-A-01).

Hình trước, thoại sau: chọn clip cho từng slot theo vai trò và kiểm lời có khớp hình/claim; sau TTS mới khớp thời lượng
clip theo thời lượng lời thật (12.4). Writer L7 (T9) sẽ cấp `voiceover_vi`; ở đây lời nhận từ người vận hành hoặc test.
Mốc `clip_start_sec/clip_end_sec` là giây tuyệt đối trong file nguồn của clip.
"""

from __future__ import annotations

import json
import shutil
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from src.adapters.tts_backend import TTSBackend
from src.assets.clip_retriever import retrieve_clips
from src.core.schemas import EditPlan, EditSlot, PipelineType
from src.models.gateway import ModelGateway
from src.production.alignment import align_slot
from src.production.audio_engine import VoiceResult, build_voice
from src.production.subtitle_gen import build_ass, build_cues
from src.production.text_normalizer import Lexicon, normalize_text, normalize_with_marks, syllable_count
from src.production.video_renderer import render_video, write_manifest
from src.qa.post_render import run_post_render, update_run_status
from src.qa.preflight import run_preflight

DESIGN_WIDTH, DESIGN_HEIGHT = 1080, 1920  # khung thiết kế của file ASS; libass tự co theo khung video


class PlanError(RuntimeError):
    def __init__(self, problems: list[str]) -> None:
        super().__init__("; ".join(problems))
        self.problems = problems


def fit_clip(clip_len: float, audio_dur: float, cfg_fitting: dict[str, Any]) -> dict[str, Any]:
    """Mục 12.4. L ≥ D: cắt. 0,85D ≤ L < D: kéo giãn nếu D/L ≤ max_speed (mặc định 1,15). Còn lại: fallback."""
    if clip_len >= audio_dur:
        return {"mode": "cut", "stretch": 1.0, "use_sec": audio_dur}
    ratio = audio_dur / clip_len if clip_len > 0 else float("inf")
    if clip_len >= float(cfg_fitting["min_ratio"]) * audio_dur and ratio <= float(cfg_fitting["max_speed"]):
        return {"mode": "stretch", "stretch": ratio, "use_sec": clip_len}
    return {"mode": "fallback", "stretch": ratio, "use_sec": clip_len}


def _parse_time(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace(" ", "T"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def validate_slot_text(
    slot: dict[str, Any],
    clip: dict[str, Any],
    claims: dict[str, dict[str, Any]],
    cfg: dict[str, Any],
    now: datetime | None = None,
) -> list[str]:
    """Kiểm lời của slot với clip (mục 11.4 bước 4, 12.3). Trả danh sách lỗi; rỗng là qua."""
    now = now or datetime.now(UTC)
    problems: list[str] = []
    proof_types = set(cfg["validator"]["proof_claim_types"])
    proof_roles = set(cfg["validator"]["proof_roles"])
    tags = set(clip.get("role_tags") or [])
    text = str(slot.get("voiceover_vi") or "")
    refs = [str(c) for c in (slot.get("claim_refs") or [])]
    if slot.get("role") not in tags:
        problems.append(f"vai trò {slot.get('role')} không nằm trong role_tags của clip {clip.get('clip_id')}")
    for ref in refs:
        c = claims.get(ref)
        if c is None:
            problems.append(f"claim {ref} không có nguồn trong product_claims")
            continue
        if c.get("verification_status") != "verified":
            problems.append(f"claim {ref} trạng thái {c.get('verification_status')}, chưa verified")
        expires = _parse_time(c.get("expires_at"))
        if expires is not None and expires < now:
            problems.append(f"claim {ref} đã hết hạn {c.get('expires_at')}")
        if c.get("claim_type") in proof_types and not (tags & proof_roles):
            problems.append(
                f"claim {ref} ({c.get('claim_type')}) cần hình chứng minh nhưng clip không có vai trò chứng minh"
            )
    if any(ch.isdigit() for ch in text) and not refs:
        problems.append("lời có số liệu nhưng claim_refs rỗng")
    max_rate = float(cfg["speech"]["syllables_per_sec"]["max"])
    clip_len = float(clip.get("duration_sec") or 0.0)
    budget = clip_len * float(cfg["fitting"]["max_speed"]) * max_rate
    syl = syllable_count(normalize_text(text)) if text.strip() else 0
    if syl > budget + 1e-9:
        problems.append(f"lời {syl} âm tiết vượt ngân sách {budget:.1f} âm tiết của clip {clip_len:.1f}s")
    return problems


def _claims_for(conn: sqlite3.Connection, product_id: str, refs: list[str]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for ref in refs:
        row = conn.execute(
            "SELECT * FROM product_claims WHERE claim_id = ? AND product_id = ?", (ref, product_id)
        ).fetchone()
        if row is not None:
            out[ref] = dict(row)
    return out


def assign_clips(options: dict[int, list[str]]) -> dict[int, str]:
    """Mỗi slot một clip, không trùng. Ưu tiên thứ tự trong danh sách; hết clip trống thì nhờ slot trước đổi clip
    khác nếu nó còn lựa chọn. Slot không xếp được thì vắng mặt trong kết quả."""
    owner: dict[str, int] = {}

    def place(sid: int, seen: set[str]) -> bool:
        for cid in options[sid]:
            if cid not in owner and cid not in seen:
                owner[cid] = sid
                return True
        for cid in options[sid]:
            if cid in seen:
                continue
            seen.add(cid)
            if place(owner[cid], seen):
                owner[cid] = sid
                return True
        return False

    for sid in options:
        place(sid, set())
    return {sid: cid for cid, sid in owner.items()}


def plan_pipeline_a(
    conn: sqlite3.Connection,
    *,
    genome_id: str,
    variant_code: str,
    product_id: str,
    blueprint_ids: list[str],
    title_internal: str,
    music_mood: str,
    slots: list[dict[str, Any]],
    cfg: dict[str, Any],
    include_review: bool = False,
    now: datetime | None = None,
    pipeline_type: PipelineType = "real_footage",
    aigc: bool = False,
) -> dict[str, Any]:
    problems: list[str] = []
    candidates: dict[int, list[dict[str, Any]]] = {}
    rejected: dict[int, list[str]] = {}
    for slot in slots:
        sid = int(slot["slot_id"])
        pool = retrieve_clips(conn, product_id, str(slot["role"]), limit=50, include_review=include_review)
        preferred = slot.get("clip_id")  # clip Visual Director đã chọn (T9) được thử trước
        if preferred:
            pool.sort(key=lambda c: c["clip_id"] != preferred)
        claims = _claims_for(conn, product_id, [str(c) for c in (slot.get("claim_refs") or [])])
        if not pool:
            problems.append(f"slot {sid}: không có clip hợp lệ cho vai trò {slot['role']}")
            continue
        valid: list[dict[str, Any]] = []
        reasons: list[str] = []
        for clip in pool:
            errs = validate_slot_text(slot, clip, claims, cfg, now)
            if errs:
                reasons.append(f"{clip['clip_id']}: {errs[0]}")
            else:
                valid.append(clip)
        candidates[sid] = valid
        rejected[sid] = reasons
    picked = assign_clips({sid: [c["clip_id"] for c in valid] for sid, valid in candidates.items()})
    for sid, reasons in rejected.items():
        if sid not in picked:
            why = "; ".join(reasons[:3]) if reasons else "mọi clip đã dùng ở slot khác"
            problems.append(f"slot {sid}: không clip nào qua kiểm lời/claim ({why})")
    if problems:
        raise PlanError(problems)

    used = set(picked.values())
    edit_slots: list[EditSlot] = []
    details: list[dict[str, Any]] = []
    for slot in slots:
        sid = int(slot["slot_id"])
        clip = next(c for c in candidates[sid] if c["clip_id"] == picked[sid])
        fallbacks = [c["clip_id"] for c in candidates[sid] if c["clip_id"] not in used]
        edit_slots.append(
            EditSlot(
                slot_id=sid,
                module_block=slot["module_block"],
                role=str(slot["role"]),
                visual_asset_ids=[str(clip["asset_id"])],
                clip_ids=[clip["clip_id"]],
                voiceover_vi=str(slot.get("voiceover_vi") or ""),
                claim_refs=[str(c) for c in (slot.get("claim_refs") or [])],
                target_duration_sec=slot.get("target_duration_sec"),
                caption_highlight=slot.get("caption_highlight"),
                sfx=slot.get("sfx"),
            )
        )
        details.append(
            {
                "slot_id": sid,
                "clip_id": clip["clip_id"],
                "visual_action": clip.get("action_vi"),
                "voiceover_vi": str(slot.get("voiceover_vi") or ""),
                "claim_refs": [str(c) for c in (slot.get("claim_refs") or [])],
                "fallback_clip_ids": fallbacks,
                "alignment_status": None,
            }
        )
    plan = EditPlan(
        genome_id=genome_id,
        variant_code=variant_code,
        product_id=product_id,
        pipeline_type=pipeline_type,
        blueprint_ids=blueprint_ids,
        title_internal=title_internal,
        music_mood=music_mood,
        slots=edit_slots,
        aigc_status="substantial" if aigc else "none",
        disclosure_required=aigc,
    )
    return {"edit_plan": plan.model_dump(mode="json"), "slot_details": details}


def silent_seconds(plan: dict[str, Any], clips: dict[str, dict[str, Any]]) -> dict[int, float]:
    """Thời lượng của slot không lời: `target_duration_sec`, không có thì cả clip."""
    out: dict[int, float] = {}
    for slot, d in zip(plan["edit_plan"]["slots"], plan["slot_details"], strict=True):
        if not str(slot["voiceover_vi"]).strip():
            clip = clips.get(str(d["clip_id"]), {})
            out[int(d["slot_id"])] = float(slot.get("target_duration_sec") or clip.get("duration_sec") or 0.0)
    return out


def finalize_slot_timing(
    plan: dict[str, Any], voice: VoiceResult, clips: dict[str, dict[str, Any]], cfg: dict[str, Any]
) -> dict[str, Any]:
    """Điền thời lượng thoại thật, đoạn cắt clip, kiểu khớp (mục 12.4–12.5); clip thiếu dài thì thử clip dự phòng."""
    durations = {s.slot_id: float(s.duration_sec) for s in voice.slots} | voice.silences
    ordered = [int(d["slot_id"]) for d in plan["slot_details"]]
    problems: list[str] = []
    tries: dict[int, list[str]] = {}
    fits: dict[int, dict[str, dict[str, Any]]] = {}
    for idx, d in enumerate(plan["slot_details"]):
        sid = int(d["slot_id"])
        tried = [str(d["clip_id"]), *[str(c) for c in d.get("fallback_clip_ids") or []]]
        if sid in durations:
            dur = durations[sid]
            nxt = ordered[idx + 1] if idx + 1 < len(ordered) else None
            slot_len = float(voice.offsets[nxt]) - float(voice.offsets[sid]) if nxt in voice.offsets else dur
            d["audio_duration_sec"] = dur
            d["slot_duration_sec"] = max(slot_len, dur)
        else:
            first = clips.get(tried[0], {})
            target = plan["edit_plan"]["slots"][idx].get("target_duration_sec")
            dur = float(target or first.get("duration_sec") or 0.0)
            d["audio_duration_sec"] = dur
            d["slot_duration_sec"] = dur
        options = {c: fit_clip(float(clips[c]["duration_sec"]), dur, cfg["fitting"]) for c in tried if c in clips}
        tries[sid] = tried
        fits[sid] = {c: fit for c, fit in options.items() if fit["mode"] != "fallback"}
    picked = assign_clips({sid: list(options) for sid, options in fits.items()})
    for idx, d in enumerate(plan["slot_details"]):
        sid = int(d["slot_id"])
        tried = tries[sid]
        if sid not in picked:
            why = "clip đủ dài đã dùng ở slot khác" if fits[sid] else "không clip nào đủ dài"
            problems.append(f"slot {sid}: {why} cho thoại {d['audio_duration_sec']:.2f}s (đã thử {tried})")
            continue
        cid = picked[sid]
        fit, clip = fits[sid][cid], clips[cid]
        start = float(clip["start_ms"]) / 1000.0
        d["clip_id"] = cid
        d["fallback_clip_ids"] = [c for c in tried if c != cid]
        d["fit"] = fit
        d["clip_start_sec"] = start
        d["clip_end_sec"] = start + float(fit["use_sec"])
        plan["edit_plan"]["slots"][idx]["clip_ids"] = [cid]
        plan["edit_plan"]["slots"][idx]["visual_asset_ids"] = (
            [str(clip.get("asset_id"))] if clip.get("asset_id") else []
        )
    if problems:
        raise PlanError(problems)
    return plan


def _load_clips(conn: sqlite3.Connection, plan: dict[str, Any]) -> dict[str, dict[str, Any]]:
    ids: list[str] = []
    for d in plan["slot_details"]:
        ids += [str(d["clip_id"]), *[str(c) for c in d.get("fallback_clip_ids") or []]]
    out: dict[str, dict[str, Any]] = {}
    for cid in dict.fromkeys(ids):
        row = conn.execute("SELECT * FROM clips WHERE clip_id = ?", (cid,)).fetchone()
        if row is not None:
            d = dict(row)
            d["role_tags"] = json.loads(d.get("role_tags_json") or "[]")
            out[cid] = d
    return out


def _count_usage(conn: sqlite3.Connection, clip_ids: list[str]) -> None:
    conn.executemany(
        "UPDATE clips SET usage_count = COALESCE(usage_count, 0) + 1, last_used_at = CURRENT_TIMESTAMP "
        "WHERE clip_id = ?",
        [(c,) for c in clip_ids],
    )
    conn.commit()


def _write_json(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def run_pipeline_a(
    conn: sqlite3.Connection,
    *,
    plan_input: dict[str, Any],
    out_root: Path,
    tts: TTSBackend,
    voice_id: str,
    gateway: ModelGateway | None,
    cfg: dict[str, Any],
    styles: dict[str, Any],
    lexicon: Lexicon | None = None,
    include_review: bool = False,
    now: datetime | None = None,
    est_cost_vnd: float | None = None,
    cost_cap_vnd: float | None = None,
    label: str | None = None,
    music_path: Path | None = None,
    pipeline_type: PipelineType = "real_footage",
    aigc: bool = False,
) -> dict[str, Any]:
    run_dir = Path(out_root) / str(plan_input["genome_id"])
    (run_dir / "logs").mkdir(parents=True, exist_ok=True)
    log_lines: list[str] = []

    def log(msg: str) -> None:
        log_lines.append(f"{datetime.now(UTC).isoformat(timespec='seconds')} {msg}")
        (run_dir / "logs" / "run.log").write_text("\n".join(log_lines) + "\n", encoding="utf-8")

    def blocked(violations: list[str], warnings: list[str] | None = None) -> dict[str, Any]:
        pre = {"status": "block", "violations": violations, "warnings": warnings or []}
        log("CHẶN: " + "; ".join(violations))
        return {"status": "blocked", "run_dir": run_dir, "preflight": pre, "qa": None}

    try:
        plan = plan_pipeline_a(
            conn, **plan_input, cfg=cfg, include_review=include_review, now=now, pipeline_type=pipeline_type, aigc=aigc
        )
    except PlanError as exc:
        return blocked(exc.problems)
    log("đã chọn clip cho các slot")

    # chặn sớm trước khi tốn tiền TTS: quyền, claim, file, nhãn, chi phí (mục 16.4)
    pre1 = run_preflight(
        conn,
        plan["edit_plan"] | {"slot_details": plan["slot_details"]},
        cfg=cfg,
        label=label,
        est_cost_vnd=est_cost_vnd,
        cost_cap_vnd=cost_cap_vnd,
        now=now,
    )
    if pre1["status"] == "block":
        return blocked(pre1["violations"], pre1["warnings"])

    clips = _load_clips(conn, plan)
    silent = silent_seconds(plan, clips)
    voice = build_voice(
        [
            {"slot_id": s["slot_id"], "voiceover_vi": s["voiceover_vi"], "silence_sec": silent.get(int(s["slot_id"]))}
            for s in plan["edit_plan"]["slots"]
        ],
        tts,
        voice_id,
        run_dir,
        cfg,
        lexicon,
    )
    log(f"voice master {voice.total_duration_sec:.2f}s, {voice.chars} ký tự")

    word_rows: list[dict[str, Any]] = []
    cue_slots: list[dict[str, Any]] = []
    details = {int(d["slot_id"]): d for d in plan["slot_details"]}
    slot_inputs = {int(s["slot_id"]): s for s in plan["edit_plan"]["slots"]}
    for sa in voice.slots:
        _, marks = normalize_with_marks(sa.text, lexicon)
        al = align_slot(
            sa.spoken_text,
            sa.path,
            sa.duration_sec,
            gateway,
            cfg["alignment"],
            offset_sec=voice.offsets[sa.slot_id],
            subject_ref=f"{plan_input['genome_id']}:{sa.slot_id}",
            review_tokens=marks,
        )
        details[sa.slot_id]["alignment_status"] = al["alignment_status"]
        word_rows.append(
            {
                "slot_id": sa.slot_id,
                "alignment_status": al["alignment_status"],
                "reason": al["reason"],
                "words": al["words"],
            }
        )
        cue_slots.append(
            {"text": sa.text, "words": al["words"], "highlight": slot_inputs[sa.slot_id].get("caption_highlight")}
        )
        log(f"slot {sa.slot_id}: alignment {al['alignment_status']}" + (f" ({al['reason']})" if al["reason"] else ""))
    _write_json(run_dir / "word_timestamps.json", word_rows)

    ass_text = build_ass(build_cues(cue_slots, styles), styles, DESIGN_WIDTH, DESIGN_HEIGHT)
    ass_path = run_dir / "subtitles.ass"
    ass_path.write_text(ass_text, encoding="utf-8")

    try:
        plan = finalize_slot_timing(plan, voice, clips, cfg)
    except PlanError as exc:
        return blocked(exc.problems)
    full_plan = plan["edit_plan"] | {"slot_details": plan["slot_details"]}
    _write_json(run_dir / "edit_plan.json", full_plan)

    pre = run_preflight(
        conn,
        full_plan,
        cfg=cfg,
        voice_path=voice.master_path,
        label=label,
        est_cost_vnd=est_cost_vnd,
        cost_cap_vnd=cost_cap_vnd,
        now=now,
    )
    if pre["status"] == "block":
        return blocked(pre["violations"], pre["warnings"])

    final = render_video(full_plan, clips, voice.master_path, ass_path, run_dir, cfg, music_path=music_path)
    log("đã render final.mp4")
    r = cfg["render"]
    # đếm mỗi clip một lần cho mỗi genome: vòng sửa dựng lại cùng thư mục thì không đếm lại
    manifest_path = run_dir / "run_manifest.json"
    counted = json.loads(manifest_path.read_text(encoding="utf-8"))["clip_ids"] if manifest_path.is_file() else []
    manifest = write_manifest(
        manifest_path,
        edit_plan=full_plan,
        clips=clips,
        tts={
            "backend": type(tts).__name__,
            "voice_id": voice_id,
            "model_version": getattr(tts, "model_version", None),
            "chars": voice.chars,
        },
        render={k: r[k] for k in ("width", "height", "fps", "pix_fmt", "video_codec", "audio_codec", "crf", "preset")},
        extra={"aigc_label_required": True} if aigc else None,  # G-4, mục 13.5
    )
    _count_usage(conn, [c for c in manifest["clip_ids"] if c not in counted])
    qa = run_post_render(
        final, cfg, manifest=manifest, ass_text=ass_text, style=styles, out_path=run_dir / "qa_report.json"
    )
    update_run_status(conn, str(plan_input["variant_code"]), qa)
    log(f"QA sau render: {qa['status']}")
    if qa["status"] == "pass":
        shutil.rmtree(run_dir / "slots", ignore_errors=True)
        (run_dir / "render_intermediate.mp4").unlink(missing_ok=True)
        return {"status": "complete", "run_dir": run_dir, "preflight": pre, "qa": qa}
    status = "needs_review" if qa["status"] == "review" else "qa_failed"  # cảnh báo QA: người duyệt xem, không phải lỗi
    return {"status": status, "run_dir": run_dir, "preflight": pre, "qa": qa}
