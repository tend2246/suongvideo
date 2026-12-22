"""Nhóm lệnh `production` (mục 21): dựng video Pipeline A từ kế hoạch. Mặc định TTS giả, không gọi API trả phí."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from src.core.db import DEFAULT_DB_PATH, open_db
from src.production.config import REPO_ROOT, font_problem, load_cost_config, load_persona, load_production_config


def add_parser(sub: Any) -> None:
    p = sub.add_parser("production", help="Sản xuất video Pipeline A (mục 12, 14, 15)")
    ss = p.add_subparsers(dest="production_cmd", required=True)
    r = ss.add_parser("render", help="Dựng một video từ kế hoạch (plan_input JSON)")
    r.add_argument("--plan-file", required=True, help="JSON: genome_id, variant_code, product_id, slots, ...")
    r.add_argument("--db", default=str(DEFAULT_DB_PATH))
    r.add_argument("--out-root", default=str(REPO_ROOT / "data" / "runs"))
    r.add_argument("--live", action="store_true", help="TTS Google Chirp 3: HD và ASR thật (cần voice_id và khóa)")
    r.add_argument("--allow-trial", action="store_true")
    r.add_argument("--include-review", action="store_true", help="cho phép clip đang chờ duyệt chất lượng")
    from src.production import draft_video, make_cli

    make_cli.add_args(ss)
    draft_video.add_parser(ss)


PLAN_KEYS = ("genome_id", "variant_code", "product_id", "blueprint_ids", "title_internal", "music_mood", "slots")


def normalize_plan_file(plan: dict[str, Any]) -> dict[str, Any]:
    """Nhận plan_input lẫn `edit_plan.json`: bỏ khóa thừa (vd `pipeline_type`), `clip_ids[0]` thành `clip_id`."""
    out = {k: plan[k] for k in PLAN_KEYS if k in plan}
    slots = []
    for s in out.get("slots", []):
        s = dict(s)
        if not s.get("clip_id") and s.get("clip_ids"):
            s["clip_id"] = s["clip_ids"][0]
        slots.append(s)
    out["slots"] = slots
    return out


def cmd_render(args: argparse.Namespace) -> int:
    from src.adapters.tts_backend import CachedTTS, FakeTTSBackend, GoogleChirpBackend, estimate_tts_cost_vnd
    from src.models.secrets import get_api_key
    from src.production.pipeline_a import run_pipeline_a
    from src.production.subtitle_gen import load_style
    from src.production.text_normalizer import load_lexicon

    try:
        plan_input = json.loads(Path(args.plan_file).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Lỗi file kế hoạch: {exc}")
        return 2
    plan_input = normalize_plan_file(plan_input)
    cfg = load_production_config()
    cost_cfg = load_cost_config()
    out_root = Path(args.out_root)
    chars = sum(len(str(s.get("voiceover_vi") or "")) for s in plan_input.get("slots", []))
    est_cost = estimate_tts_cost_vnd(chars, cost_cfg)
    print(
        f"Ước tính TTS: {chars} ký tự, {est_cost:.0f}đ "
        "(giả định chưa dùng ký tự nào trong tháng; hạn mức miễn phí 1 triệu ký tự)"
    )
    gateway: Any = None
    conn = open_db(args.db)
    try:
        if args.live:
            persona = load_persona()
            voice_id = persona.get("voice_id")
            if not voice_id:
                print("Dừng: voice_id chưa chọn trong configs/personas/default.yaml (Q-004: chọn sau khi nghe thử).")
                return 2
            api_key = get_api_key("SVF_GOOGLE_TTS_API_KEY")
            if not api_key:
                print("Dừng: thiếu SVF_GOOGLE_TTS_API_KEY trong .env (D-043).")
                return 2
            problem = font_problem(cfg)
            if problem:
                print(f"Dừng: {problem}")
                return 2
            from src.models.cli import block_paid_calls as guard

            if est_cost > 0:
                guard("TTS", "google_chirp3_hd", est_cost)  # vượt hạn mức miễn phí: cost guard chặn (mục 22.12)
            from src.models.config import load_models_config
            from src.models.gateway import ModelGateway

            backend = GoogleChirpBackend(
                out_root / "_tts", api_key=api_key, language_code=str(persona.get("language_code", "vi-VN"))
            )
            tts: Any = CachedTTS(backend, out_root / "_tts_cache", str(persona.get("model_version", "chirp3-hd")))
            gateway = ModelGateway(
                load_models_config(), conn, live=True, allow_trial=args.allow_trial, cost_guard=guard
            )
        else:
            voice_id = "fake-voice"
            tts = FakeTTSBackend(out_root / "_tts")
            print(
                "Chế độ thử: TTS giả, không gọi API trả phí, không gọi ASR (alignment dự phòng). "
                "Thêm --live để chạy thật."
            )
        cap = float(cost_cfg["cost_cap_vnd_per_video"])
        res = run_pipeline_a(
            conn,
            plan_input=plan_input,
            out_root=out_root,
            tts=tts,
            voice_id=str(voice_id),
            gateway=gateway,
            cfg=cfg,
            styles=load_style(),
            lexicon=load_lexicon(),
            include_review=args.include_review,
            est_cost_vnd=est_cost,
            cost_cap_vnd=cap,
        )
    finally:
        conn.close()
    print(f"Trạng thái: {res['status']} ({res['run_dir']})")
    pre = res["preflight"]
    for v in pre["violations"]:
        print(f"  CHẶN: {v}")
    for w in pre["warnings"]:
        print(f"  Cảnh báo: {w}")
    if res["qa"] is not None:
        print(f"  QA sau render: {res['qa']['status']}")
        for f in res["qa"]["failures"] + res["qa"]["warnings"]:
            print(f"    {f}")
    return 0 if res["status"] == "complete" else 1


def run(args: argparse.Namespace) -> int:
    if args.production_cmd in ("plan", "make"):
        from src.production import make_cli

        return make_cli.run(args)
    if args.production_cmd == "draft":
        from src.production.draft_video import cmd_draft

        return cmd_draft(args)
    return {"render": cmd_render}[args.production_cmd](args)
