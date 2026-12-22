"""`production draft`: dựng MP4 nháp từ kịch bản của `trend scripts` và kho cảnh (D-061).

Đường ngắn, không qua blueprint: chọn kịch bản → giọng VieNeu-TTS (local) → chia cảnh cho từng câu → phụ đề → render.
Kết quả là bản nháp để người xem và sửa; không ghi `production_runs`, không vào hàng chờ đăng.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
from datetime import datetime
from importlib.util import find_spec
from pathlib import Path
from typing import Any

from src.adapters.tts_backend import TTSBackend, VieNeuBackend
from src.assets.clip_retriever import retrieve_clips
from src.assets.pool_indexer import ROLE_TAXONOMY
from src.core.db import DEFAULT_DB_PATH, open_db
from src.production.alignment import align_slot
from src.production.audio_engine import build_voice
from src.production.config import REPO_ROOT, font_problem, load_production_config
from src.production.subtitle_gen import build_ass, build_cues, load_style
from src.production.text_normalizer import Lexicon, load_lexicon
from src.production.video_renderer import render_video

# Vai trò cảnh hợp với từng phần của kịch bản; hết cảnh hợp thì dùng cảnh khác.
ROLES_FOR_BEAT: dict[str, set[str]] = {
    "hook": {"hook_visual", "hook_pain", "product_reveal"},
    "body": {"demo_action", "closeup_detail", "how_to_use", "product_overview", "unboxing"},
    "proof": {"proof_visual", "demo_action", "comparison", "closeup_detail"},
    "cta": {"cta_product", "product_overview", "product_reveal"},
}
MIN_SEGMENT_SEC = 0.6  # phần dư ngắn hơn mức này nhập vào cảnh trước (giữ khung cuối) thay vì chớp một cảnh mới


class DraftError(RuntimeError):
    pass


def add_parser(ss: Any) -> None:
    d = ss.add_parser("draft", help="Dựng MP4 nháp từ kịch bản trend-scripts + kho cảnh + giọng VieNeu-TTS (D-061)")
    d.add_argument("--scripts", required=True, type=Path, help="latest.json của `trend scripts`")
    d.add_argument("--script", default=None, help="mã kịch bản, ví dụ KB03 (mặc định: kịch bản DANG đầu tiên)")
    d.add_argument("--product-id", required=True)
    d.add_argument("--db", default=str(DEFAULT_DB_PATH))
    d.add_argument("--voice", default="Hải Đăng", help="tên giọng có sẵn của VieNeu-TTS")
    d.add_argument("--out-root", default=str(REPO_ROOT / "data" / "videos"))
    d.add_argument("--include-review", action="store_true", help="dùng cả cảnh đang ở trạng thái review")


def pick_script(scripts: list[dict[str, Any]], wanted: str | None) -> dict[str, Any]:
    if wanted:
        found = next((s for s in scripts if str(s.get("script_id", "")).lower() == wanted.lower()), None)
        if found is None:
            raise DraftError(f"Không có kịch bản {wanted}")
        if found.get("status") == "HUY":
            raise DraftError(f"{wanted} bị gắn HUY (chép lời nguồn hoặc dính từ cấm); chọn kịch bản khác")
        return found
    found = next((s for s in scripts if s.get("status") == "DANG"), None)
    if found is None:
        raise DraftError("Không có kịch bản nào nhãn DANG. Chọn một kịch bản SUA bằng KB=<mã> hoặc sinh lại kịch bản")
    return found


def load_pool(conn: sqlite3.Connection, product_id: str, *, include_review: bool) -> list[dict[str, Any]]:
    """Cảnh được dùng: có quyền production, đã có tag V1 và V1 không thấy mặt người."""
    pool: dict[str, dict[str, Any]] = {}
    for role in sorted(ROLE_TAXONOMY):
        for c in retrieve_clips(conn, product_id, role, limit=10_000, include_review=include_review):
            if not c["has_human_face"] and c["tag_confidence"] is not None:
                pool[c["clip_id"]] = c
    return [pool[k] for k in sorted(pool)]


def plan_segments_for(beats: list[tuple[str, float]], clips: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Chia thời lượng từng câu thành các đoạn cảnh. Ưu tiên cảnh ít dùng nhất, rồi cảnh hợp vai trò."""
    uses = {str(c["clip_id"]): 0 for c in clips}
    out: list[dict[str, Any]] = []
    for phan, duration in beats:
        roles = ROLES_FOR_BEAT.get(phan, set())
        remaining = duration
        while remaining > 1e-6:
            c = min(clips, key=lambda c: (uses[str(c["clip_id"])], not roles & set(c["role_tags"]), str(c["clip_id"])))
            uses[str(c["clip_id"])] += 1
            use = min(float(c["duration_sec"]), remaining)
            length = remaining if remaining - use < MIN_SEGMENT_SEC else use
            start = float(c["start_ms"]) / 1000.0
            out.append(
                {
                    "clip_id": c["clip_id"],
                    "clip_start_sec": start,
                    "clip_end_sec": start + use,
                    "slot_duration_sec": length,
                    "audio_duration_sec": length,
                    "fit": {"mode": "cut", "stretch": 1.0, "use_sec": use},
                }
            )
            remaining -= length
    return out


def build_draft(
    conn: sqlite3.Connection,
    script: dict[str, Any],
    product_id: str,
    *,
    tts: TTSBackend,
    voice: str,
    out_dir: Path,
    cfg: dict[str, Any],
    styles: dict[str, Any],
    lexicon: Lexicon | None = None,
    include_review: bool = False,
) -> Path:
    clips = load_pool(conn, product_id, include_review=include_review)
    if not clips:
        raise DraftError(
            f"Kho cảnh của '{product_id}' chưa có cảnh nào dùng được. Chạy `make footage ...` trước, "
            "hoặc thêm REVIEW=1 nếu kho chỉ có cảnh `review`"
        )
    beats = [b for b in script.get("beats") or [] if str(b.get("loi_thoai") or "").strip()]
    if not beats:
        raise DraftError(f"Kịch bản {script.get('script_id')} không có lời thoại")

    out_dir.mkdir(parents=True, exist_ok=True)
    slots = [{"slot_id": i, "voiceover_vi": str(b["loi_thoai"])} for i, b in enumerate(beats, start=1)]
    spoken = build_voice(slots, tts, voice, out_dir, cfg, lexicon)

    cue_slots: list[dict[str, Any]] = []
    for sa in spoken.slots:
        al = align_slot(
            sa.spoken_text, sa.path, sa.duration_sec, None, cfg["alignment"], offset_sec=spoken.offsets[sa.slot_id]
        )
        cue_slots.append({"text": sa.text, "words": al["words"]})
    ass_path = out_dir / "subtitles.ass"
    ass_path.write_text(build_ass(build_cues(cue_slots, styles), styles), encoding="utf-8")

    edges = [spoken.offsets[i] for i in range(1, len(beats) + 1)] + [spoken.total_duration_sec]
    timed = [(str(b.get("phan") or "body"), edges[i + 1] - edges[i]) for i, b in enumerate(beats)]
    plan = {"slot_details": plan_segments_for(timed, clips)}
    by_id = {str(c["clip_id"]): c for c in clips}
    return render_video(plan, by_id, spoken.master_path, ass_path, out_dir, cfg)


def make_tts(out_dir: Path) -> TTSBackend:
    if find_spec("vieneu") is None:
        raise DraftError("Chưa có VieNeu-TTS. Chạy qua `make video ...`, hoặc cài bằng: uv run --with vieneu ...")
    return VieNeuBackend(out_dir)


def cmd_draft(args: argparse.Namespace) -> int:
    try:
        data = json.loads(args.scripts.read_text(encoding="utf-8"))
        script = pick_script(list(data.get("scripts") or []), args.script)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Dừng: không đọc được file kịch bản {args.scripts} ({exc}). Chạy `make trend-scripts` trước.")
        return 2
    except DraftError as exc:
        print(f"Dừng: {exc}")
        return 2
    if not Path(args.db).is_file():
        print(f"Dừng: chưa có database {args.db}. Chạy `make footage ...` trước.")
        return 2

    sid = str(script["script_id"])
    out_dir = Path(args.out_root) / f"{sid}_{datetime.now():%Y%m%d-%H%M%S}"
    cfg = load_production_config()
    problem = font_problem(cfg)
    if problem:  # bản nháp vẫn dựng: Colab không có file font này
        print(f"[video] Cảnh báo: {problem} Phụ đề tạm dùng font khác.")
    conn = open_db(args.db)
    try:
        tts = make_tts(out_dir / "tts")
        print(f"[video] Dựng {sid} (nhãn {script.get('status')}) bằng giọng {args.voice}...", flush=True)
        final = build_draft(
            conn,
            script,
            args.product_id,
            tts=tts,
            voice=args.voice,
            out_dir=out_dir,
            cfg=cfg,
            styles=load_style(),
            lexicon=load_lexicon(),
            include_review=args.include_review,
        )
    except DraftError as exc:
        print(f"Dừng: {exc}")
        return 2
    finally:
        conn.close()
    print(f"[video] Xong: {final}")
    if script.get("status") != "DANG":
        print(f"[video] Lưu ý: kịch bản này nhãn {script.get('status')}, xem lại lời trước khi đăng.")
    print("[video] Đây là bản nháp: xem lại hình, lời và các con số trước khi đăng.")
    return 0
