"""Lệnh `production plan` và `production make` (mục 11.4, 21). Mặc định chạy khô: gateway provider `fake`, TTS giả.

`--live` cần SVF_GOOGLE_TTS_API_KEY và voice_id (D-043, Q-004); model API đi qua BudgetGuard (configs/budget.yaml).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import yaml

from src.core.db import DEFAULT_DB_PATH, open_db
from src.production.config import REPO_ROOT, font_problem, load_cost_config, load_persona, load_production_config

TASKS = ("L6", "L7", "L8", "L9", "L10", "S1")


def add_args(sub: Any) -> None:
    for name, help_text in (
        ("plan", "Dựng genome, lời thoại, kiểm Validator, Guard và chi phí từ blueprint (không render)"),
        ("make", "Vòng đầy đủ: plan, render, chấm, sửa tối đa 2 vòng, nhãn DANG/SUA/HUY"),
    ):
        c = sub.add_parser(name, help=help_text)
        c.add_argument("--blueprint-id", required=True)
        c.add_argument("--db", default=str(DEFAULT_DB_PATH))
        c.add_argument("--out-root", default=str(REPO_ROOT / "data" / "runs"))
        c.add_argument("--pipeline", choices=["A", "B"], default="A")
        c.add_argument("--fake-responses", default=None, help="thư mục phản hồi giả cho provider fake (chạy khô)")
        c.add_argument("--live", action="store_true", help="TTS và model thật (cần khóa và voice_id)")
        c.add_argument("--allow-trial", action="store_true")


def _gateway(conn: Any, args: argparse.Namespace) -> Any:
    from src.models.config import ModelsConfig, load_models_config
    from src.models.cost_guard import BudgetGuard
    from src.models.gateway import ModelGateway

    config = load_models_config()
    if args.live:
        budget = yaml.safe_load((REPO_ROOT / "configs" / "budget.yaml").read_text(encoding="utf-8"))
        return ModelGateway(config, conn, live=True, allow_trial=args.allow_trial, cost_guard=BudgetGuard(conn, budget))
    data = config.model_dump()
    for t in TASKS:
        data["tasks"][t]["model"] = "fake_text"
        data["tasks"][t]["fallback"] = []
    if args.fake_responses:
        data["providers"]["fake"]["fixtures_dir"] = str(Path(args.fake_responses))
    return ModelGateway(ModelsConfig.model_validate(data), conn)


def _ids(conn: Any, blueprint_id: str) -> tuple[str, str]:
    n = conn.execute("SELECT COUNT(*) FROM production_runs").fetchone()[0] + 1
    while conn.execute("SELECT 1 FROM creative_genomes WHERE genome_id = ?", (f"g_{blueprint_id}_{n:03d}",)).fetchone():
        n += 1
    return f"g_{blueprint_id}_{n:03d}", f"V_{blueprint_id}_{n:03d}"


def _profile(conn: Any, bp: Any) -> Any:
    from src.evaluation.j8b import load_profile

    ev = bp.source_eval[0]
    return load_profile(conn, ev.profile_id, ev.profile_version)


def _tts(args: argparse.Namespace, out_root: Path, persona: dict[str, Any]) -> tuple[Any, str] | None:
    from src.adapters.tts_backend import CachedTTS, FakeTTSBackend, GoogleChirpBackend
    from src.models.secrets import get_api_key

    if not args.live:
        return FakeTTSBackend(out_root / "_tts"), "fake-voice"
    voice_id = persona.get("voice_id")
    if not voice_id:
        print("Dừng: voice_id chưa chọn trong configs/personas/default.yaml (Q-004: chọn sau khi nghe thử).")
        return None
    key = get_api_key("SVF_GOOGLE_TTS_API_KEY")
    if not key:
        print("Dừng: thiếu SVF_GOOGLE_TTS_API_KEY trong .env (D-043).")
        return None
    problem = font_problem(load_production_config())
    if problem:
        print(f"Dừng: {problem}")
        return None
    backend = GoogleChirpBackend(
        out_root / "_tts", api_key=key, language_code=str(persona.get("language_code", "vi-VN"))
    )
    return CachedTTS(backend, out_root / "_tts_cache", str(persona.get("model_version", "chirp3-hd"))), str(voice_id)


def run(args: argparse.Namespace) -> int:
    from src.production.cost_plan import gate_cost
    from src.production.director import (
        BlueprintNotApproved,
        DirectorError,
        load_blueprint,
        plan_visuals,
        record_genome,
    )
    from src.production.guards import run_text_guards
    from src.production.review_cli import load_team
    from src.production.subtitle_gen import load_style
    from src.production.writer import WriterError, write_script

    if args.pipeline == "B":
        print("Dừng: Pipeline B chạy qua `pipeline-b run` (T8); `production plan|make` mới hỗ trợ Pipeline A.")
        return 2
    out_root = Path(args.out_root)
    persona = load_persona()
    cfg = load_production_config()
    cost_cfg = load_cost_config()
    conn = open_db(args.db)
    try:
        try:
            bp = load_blueprint(conn, args.blueprint_id)
        except KeyError:
            print(f"Dừng: không có blueprint {args.blueprint_id}")
            return 2
        if bp.review_status != "approved":
            print(f"Dừng: blueprint {args.blueprint_id} chưa duyệt (dùng `blueprint approve`; mục 16.6).")
            return 2
        profile = _profile(conn, bp)
        if profile is None:
            print("Dừng: chưa có hồ sơ đánh giá của blueprint trong eval_profiles.")
            return 2
        tts_pair = _tts(args, out_root, persona)
        if tts_pair is None:
            return 2
        tts, voice_id = tts_pair
        gateway = _gateway(conn, args)
        genome_id, variant_code = _ids(conn, args.blueprint_id)
        persona = {**persona, "voice_id": persona.get("voice_id") or voice_id}
        if args.live is False:
            print("Chế độ thử: gateway fake, TTS giả, không gọi API trả phí. Thêm --live để chạy thật.")
        if args.production_cmd == "plan":
            try:
                plan = plan_visuals(
                    conn, args.blueprint_id, gateway=gateway, cfg=cfg, genome_id=genome_id, variant_code=variant_code,
                    include_review=True,
                )  # fmt: skip
                record_genome(conn, plan)
                texts = write_script(conn, plan=plan, blueprint=bp, gateway=gateway, cfg=cfg, persona=persona)
            except (BlueprintNotApproved, DirectorError, WriterError) as exc:
                print(f"Dừng: {exc}")
                return 2
            by_id = {t.slot_id: t for t in texts}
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
            verdict = run_text_guards(
                conn,
                product_id=plan.product_id,
                slots=slots,
                claim_ids_used=[r for s in slots for r in s["claim_refs"]],
                profile=profile,
                gateway=gateway,
                cfg=cfg,
            )
            chars = sum(len(s["voiceover_vi"]) for s in slots)
            cost = gate_cost(
                pipeline="A", tts_chars=chars, new_images=0, library_images_available=0, has_footage=True,
                cost_cfg=cost_cfg,
            )  # fmt: skip
            plan_input = {
                "genome_id": genome_id,
                "variant_code": variant_code,
                "product_id": plan.product_id,
                "blueprint_ids": [args.blueprint_id],
                "title_internal": variant_code,
                "music_mood": bp.voiceover.tone,
                "slots": slots,
            }
            target = out_root / genome_id / "plan_input.json"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(plan_input, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"Đã ghi {target}")
            print(f"Ước tính chi phí: {cost.est_cost_vnd:.0f}đ (trần {cost_cfg['cost_cap_vnd_per_video']}đ)")
            if verdict.blocked:
                print("Guard CHẶN: " + "; ".join(f"{v['gate']}: {v['detail']}" for v in verdict.violations))
                return 2
            if cost.action != "proceed":
                print(f"Vượt trần chi phí: {cost.reason}")
                return 2
            return 0
        from src.evaluation.eval_config import load_eval_config
        from src.production.make_video import make_video

        res = make_video(
            conn,
            blueprint_id=args.blueprint_id,
            pipeline="A",
            gateway=gateway,
            tts=tts,
            voice_id=str(voice_id),
            out_root=out_root,
            cfg=cfg,
            cfg_b=None,
            styles=load_style(),
            cost_cfg=cost_cfg,
            eval_cfg=load_eval_config(),
            team_cfg=load_team(),
            profile=profile,
            persona=persona,
            genome_id=genome_id,
            variant_code=variant_code,
        )
        print(f"Kết quả: {res.status}" + (f" ({res.reason})" if res.reason else ""))
        if res.label:
            print(f"Nhãn trước đăng: {res.label}; số vòng sửa: {res.rounds}")
        if res.run_dir:
            print(f"Thư mục chạy: {res.run_dir}")
        print(f"Cần người duyệt: {'có' if res.approval_required else 'không'}")
        for w in res.warnings:
            print(f"  Cảnh báo: {w}")
        if res.status == "DANG":
            return 0
        return 2 if res.status in ("blocked", "cancelled") else 1
    finally:
        conn.close()
