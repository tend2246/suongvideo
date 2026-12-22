"""Nhóm lệnh `pipeline-b` (mục 13, 21): lập kế hoạch chi phí và dựng video B-ảnh.

Mặc định chạy khô: ảnh giả, TTS giả, không gateway, không API trả phí. `--live` cần khóa SVF_GEMINI_API_KEY,
voice_id đã chọn và `--yes-cost` (người dùng đã xem ước tính chi phí ảnh) – mục 22.12, 22.13, D-048.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from src.core.db import DEFAULT_DB_PATH, open_db
from src.production.character import CharacterNotApproved, load_character
from src.production.config import (
    REPO_ROOT,
    font_problem,
    load_cost_config,
    load_image_config,
    load_persona,
    load_pipeline_b_config,
    load_production_config,
)
from src.production.cost_b import apply_cost_cap
from src.production.pipeline_b import _library_match, count_library_images
from src.production.product_reference import ReferencePackError


def add_parser(sub: Any) -> None:
    p = sub.add_parser("pipeline-b", help="Pipeline B bậc B-ảnh (mục 13)")
    ss = p.add_subparsers(dest="pipeline_b_cmd", required=True)
    for name, text in (
        ("plan", "ước tính chi phí và bước hạ bậc, không gọi backend"),
        ("run", "tạo ảnh và dựng video"),
    ):
        c = ss.add_parser(name, help=text)
        c.add_argument("--plan-file", required=True, help="JSON: genome_id, variant_code, product_id, slots, ...")
        c.add_argument("--shots-file", required=True, help="JSON: danh sách shot (scene_id, pose_id, ...)")
        c.add_argument("--character-id", required=True)
        c.add_argument("--db", default=str(DEFAULT_DB_PATH))
        c.add_argument(
            "--has-footage", action="store_true", help="sản phẩm có footage production (cho phép chuyển Pipeline A)"
        )
    r = ss.choices["run"]
    r.add_argument("--out-root", default=str(REPO_ROOT / "data" / "runs"))
    r.add_argument("--live", action="store_true", help="Gemini Batch 1K, TTS và V2 thật (tốn tiền)")
    r.add_argument("--yes-cost", action="store_true", help="xác nhận đã xem ước tính chi phí ảnh (bắt buộc với --live)")
    r.add_argument("--allow-trial", action="store_true")


def _load_inputs(args: argparse.Namespace) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    plan = json.loads(Path(args.plan_file).read_text(encoding="utf-8"))
    shots = json.loads(Path(args.shots_file).read_text(encoding="utf-8"))
    return plan, shots


def _decide(conn: Any, plan: dict[str, Any], shots: list[dict[str, Any]], character_id: str, has_footage: bool) -> Any:
    bible = load_character(conn, character_id)
    product_id = str(plan["product_id"])
    matched = sum(1 for s in shots if _library_match(conn, product_id, bible, s) is not None)
    spare = max(0, count_library_images(conn, product_id, bible) - matched)
    chars = sum(len(str(s.get("voiceover_vi") or "")) for s in plan["slots"])
    return apply_cost_cap(
        new_images=len(shots) - matched,
        library_images_available=spare,
        tts_chars=chars,
        cost_cfg=load_cost_config(),
        has_footage=has_footage,
    )


def _print_decision(decision: Any) -> None:
    print(f"Ước tính chi phí: {decision.est_cost_vnd:,.0f}đ cho {decision.new_images} ảnh mới (Batch 1K).")
    if decision.steps:
        print("  Bước hạ bậc: " + " → ".join(decision.steps))
    if decision.action == "cancel":
        print(f"  Kết luận: {decision.label}, lý do {decision.reason} (vượt trần, không còn bậc rẻ hơn).")
    elif decision.action == "switch_to_pipeline_a":
        print("  Kết luận: chuyển Pipeline A (sản phẩm có footage).")


def run(args: argparse.Namespace) -> int:
    try:
        plan, shots = _load_inputs(args)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Lỗi file đầu vào: {exc}")
        return 2
    conn = open_db(args.db)
    try:
        try:
            if args.pipeline_b_cmd == "plan":
                decision = _decide(conn, plan, shots, args.character_id, args.has_footage)
                _print_decision(decision)
                return 2 if decision.action == "cancel" else 0
            return _run(args, conn, plan, shots)
        except (CharacterNotApproved, ReferencePackError, KeyError, ValueError, TimeoutError) as exc:
            print(f"Dừng: {exc}")
            return 2
    finally:
        conn.close()


def _run(args: argparse.Namespace, conn: Any, plan: dict[str, Any], shots: list[dict[str, Any]]) -> int:
    from src.adapters.image_backend import FakeImageBackend, GeminiBatchImageBackend
    from src.adapters.tts_backend import CachedTTS, FakeTTSBackend, GoogleChirpBackend
    from src.models.secrets import get_api_key
    from src.production.pipeline_b import run_pipeline_b
    from src.production.subtitle_gen import load_style
    from src.production.text_normalizer import load_lexicon

    out_root = Path(args.out_root)
    cost_cfg = load_cost_config()
    decision = _decide(conn, plan, shots, args.character_id, args.has_footage)
    _print_decision(decision)
    gateway: Any = None
    if args.live:
        persona = load_persona()
        if not args.yes_cost:
            print("Dừng: thêm --yes-cost để xác nhận chi phí ảnh ở trên trước lần gọi thật đầu tiên của lô.")
            return 2
        img_cfg = load_image_config()
        gem_key = get_api_key(str(img_cfg["api_key_env"]))
        if not gem_key:
            print(f"Dừng: thiếu {img_cfg['api_key_env']} trong .env (D-048).")
            return 2
        voice_id = persona.get("voice_id")
        if not voice_id:
            print("Dừng: voice_id chưa chọn trong configs/personas/default.yaml (Q-004: chọn sau khi nghe thử).")
            return 2
        tts_key = get_api_key("SVF_GOOGLE_TTS_API_KEY")
        if not tts_key:
            print("Dừng: thiếu SVF_GOOGLE_TTS_API_KEY trong .env (D-043).")
            return 2
        problem = font_problem(load_production_config())
        if problem:
            print(f"Dừng: {problem}")
            return 2
        from src.models.cli import block_paid_calls as guard
        from src.models.config import load_models_config
        from src.models.gateway import ModelGateway

        backend: Any = GeminiBatchImageBackend(gem_key, img_cfg, out_root / "_images")
        tts: Any = CachedTTS(
            GoogleChirpBackend(
                out_root / "_tts", api_key=tts_key, language_code=str(persona.get("language_code", "vi-VN"))
            ),
            out_root / "_tts_cache",
            str(persona.get("model_version", "chirp3-hd")),
        )
        gateway = ModelGateway(load_models_config(), conn, live=True, allow_trial=args.allow_trial, cost_guard=guard)
    else:
        print(
            "Chế độ thử: ảnh giả, TTS giả, không gateway (V2 chưa qualified nên ảnh phải duyệt). "
            "Thêm --live để chạy thật."
        )
        voice_id = "fake-voice"
        backend = FakeImageBackend(out_root / "_images")
        tts = FakeTTSBackend(out_root / "_tts")
    res = run_pipeline_b(
        conn,
        plan_input=plan,
        shots=shots,
        character_id=args.character_id,
        backend=backend,
        gateway=gateway,
        tts=tts,
        voice_id=str(voice_id),
        out_root=out_root,
        cfg_b=load_pipeline_b_config(),
        cfg=load_production_config(),
        styles=load_style(),
        cost_cfg=cost_cfg,
        include_review=True,
        has_footage=args.has_footage,
        lexicon=load_lexicon(),
    )
    print(f"Trạng thái: {res['status']} ({res['run_dir']})")
    if res.get("images") is not None:
        img = res["images"]
        print(
            f"  Ảnh: {len(img.accepted)} mới, {len(img.reused)} dùng lại, {len(img.dropped)} bị bỏ; nhãn AI bắt buộc."
        )
        for w in img.warnings:
            print(f"  Cảnh báo: {w}")
    for v in res.get("violations", []) or res.get("preflight", {}).get("violations", []):
        print(f"  CHẶN: {v}")
    if res["status"] in ("complete", "needs_review"):
        return 0
    return 2 if res["status"] == "cancelled" else 1
