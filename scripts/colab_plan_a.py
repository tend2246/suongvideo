"""Chạy Plan A (Pipeline A: cảnh quay thật + giọng AI) trên Google Colab, mỗi nhiệm vụ một lệnh (D-078).

    nap-canh   tách và dán nhãn clip tự quay trong `source/<sản phẩm>/` (D-079); không có thì dùng ZIP footage của kênh
    blueprint  lập blueprint từ các video học bán tốt, in ra để duyệt, ghi việc duyệt (mục 8.2, 16.6; D-084)
    kich-ban   viết lời theo blueprint đã duyệt (không có thì theo bảng gen), từ thông tin đã khai và các cảnh;
               với ZIP thì nghe lời video của kênh (đã có thì dùng lại)
    ke-hoach   đọc lời bằng VieNeu, chia lời thành slot, chọn cho mỗi slot một cảnh đủ dài
    duyet      lưu video nào người dùng duyệt hoặc bỏ
    dung       chạy `run_pipeline_a`: kiểm trước render, phụ đề, render, QA sau render

Khác `colab_draft.py` (bản nháp D-061): đi qua đủ kiểm tra quyền, claim, trùng cảnh và QA của Pipeline A.
L10 kiểm lời theo nghĩa, L8 chấm kịch bản và video (D-081); điểm chỉ để tham khảo.
Không đưa vào hàng chờ đăng. Kết quả lưu ở `suongvideo/out/<sản phẩm>/plan_a/`.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import shutil
import sqlite3
import sys
import tempfile
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
for _p in (str(REPO_ROOT), str(REPO_ROOT / "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from colab_draft import (  # noqa: E402
    Runner,
    StepFailed,
    Workspace,
    index_footage,
    open_workspace,
    restore_workspace,
    run_command,
    write_scripts,
)

from src.adapters.tts_backend import CachedTTS, TTSBackend  # noqa: E402
from src.assets.clip_retriever import retrieve_clips  # noqa: E402
from src.assets.own_normalize import list_videos, prepare  # noqa: E402
from src.assets.pool_indexer import ROLE_TAXONOMY  # noqa: E402
from src.core.db import open_db  # noqa: E402
from src.production import facts as fx  # noqa: E402
from src.production import gene_recipe, plan_a_log  # noqa: E402
from src.production.audio_engine import probe_duration, trim_silence  # noqa: E402
from src.production.config import REPO_ROOT as SVF_ROOT  # noqa: E402
from src.production.config import font_problem, load_production_config  # noqa: E402
from src.production.draft_video import ROLES_FOR_BEAT, DraftError, make_tts, pick_script  # noqa: E402
from src.production.pipeline_a import (  # noqa: E402
    assign_clips,
    fit_clip,
    run_pipeline_a,
    validate_slot_text,
)
from src.production.subtitle_gen import load_style  # noqa: E402
from src.production.text_normalizer import load_lexicon, normalize_text  # noqa: E402

FONT_URL = "https://raw.githubusercontent.com/google/fonts/main/ofl/bevietnampro/BeVietnamPro-Bold.ttf"  # giấy phép OFL
MAX_SLOTS = 20  # EditSlot.slot_id
MIN_WORDS_TO_SPLIT = 8
BLOCKS = {"hook": "HOOK", "cta": "CTA"}


@dataclass
class Segment:
    """Một đoạn lời sẽ thành một slot; `options` là clip dùng được → vai trò của clip ở slot này."""

    phan: str
    text: str
    duration: float
    refs: list[str]
    options: dict[str, str] = field(default_factory=dict)
    clip_id: str | None = None  # cảnh mà câu này được viết cho (D-079)


# ---------------------------------------------------------------- thông tin thật của sản phẩm


def save_facts(conn: sqlite3.Connection, product: str, facts: str) -> dict[str, str]:
    """Mỗi thông tin người vận hành khai là một claim đã xác minh. Lần này không khai lại thì claim cũ bị thu hồi."""
    now = datetime.now(UTC).isoformat(timespec="seconds")
    conn.execute(
        "UPDATE product_claims SET verification_status = 'revoked' WHERE product_id = ? AND claim_id LIKE 'pa_%'",
        (product,),
    )
    out: dict[str, str] = {}
    for fact in (f.strip() for f in facts.split(";")):
        if not fact:
            continue
        claim_id = "pa_" + hashlib.sha256(f"{product}|{fact}".encode()).hexdigest()[:12]
        claim_type = "gia" if fact.lower().startswith("giá") else "thong_so"
        conn.execute(
            "INSERT OR REPLACE INTO product_claims (claim_id, product_id, claim_type, claim_value, "
            "verification_status, verified_at, notes) VALUES (?, ?, ?, ?, 'verified', ?, ?)",
            (claim_id, product, claim_type, fact, now, "người vận hành khai trong notebook Plan A"),
        )
        out[claim_id] = fact
    conn.commit()
    return out


def refs_for(text: str, facts: dict[str, str], product_name: str = "") -> tuple[list[str], list[str]]:
    """(claim đúng số và đơn vị trong lời, các số không có trong thông tin nào). Số trong tên sản phẩm thì bỏ qua."""
    refs: list[str] = []
    missing: list[str] = []
    names = set(fx.NUMBER.findall(product_name))
    for num, unit in fx.pairs(text):
        if num in names:
            continue
        found = [cid for cid, fact in facts.items() if fx.supports(fact, num, unit)]
        refs += [c for c in found if c not in refs]
        if not found:
            missing.append(fx.show(num, unit))
    return refs, missing


# ---------------------------------------------------------------- lời → slot → cảnh


def split_text(text: str) -> tuple[str, str] | None:
    """Tách đôi ở dấu câu gần giữa nhất, không có dấu câu thì ở khoảng trắng gần giữa."""
    if len(text.split()) < MIN_WORDS_TO_SPLIT:
        return None
    mid = len(text) / 2
    for pattern in (r"(?<=[.!?…;:])\s+", r"(?<=,)\s+", r"\s+"):
        cuts = [m for m in re.finditer(pattern, text) if min(m.start(), len(text) - m.end()) >= len(text) * 0.2]
        if cuts:
            cut = min(cuts, key=lambda m: abs(m.start() - mid))
            return text[: cut.start()].strip(), text[cut.end() :].strip()
    return None


def load_role_pool(conn: sqlite3.Connection, product: str, *, include_review: bool) -> list[tuple[dict[str, Any], str]]:
    """Mọi cặp (clip, vai trò) mà `plan_pipeline_a` cũng nhìn thấy; bỏ clip có mặt người."""
    return [
        (clip, role)
        for role in sorted(ROLE_TAXONOMY)
        for clip in retrieve_clips(conn, product, role, limit=50, include_review=include_review)
        if not clip["has_human_face"]
    ]


def clip_options(
    seg: Segment,
    pool: list[tuple[dict[str, Any], str]],
    claims: dict[str, dict[str, Any]],
    planned: dict[str, int],
    cfg: dict[str, Any],
) -> dict[str, str]:
    """Clip đủ dài và qua kiểm lời/claim: hợp phần kịch bản xếp trước, rồi clip ít dùng, rồi độ tin cậy."""
    wanted = ROLES_FOR_BEAT.get(seg.phan, set())
    ranked = sorted(
        pool,
        key=lambda cr: (
            cr[1] not in wanted,
            int(cr[0]["usage_count"] or 0) + planned.get(cr[0]["clip_id"], 0),
            -float(cr[0]["tag_confidence"] or 0),
            cr[0]["clip_id"],
        ),
    )
    out: dict[str, str] = {}
    for clip, role in ranked:
        if clip["clip_id"] in out:
            continue
        if fit_clip(float(clip["duration_sec"]), seg.duration, cfg["fitting"])["mode"] == "fallback":
            continue
        slot = {"role": role, "voiceover_vi": seg.text, "claim_refs": seg.refs}
        if not validate_slot_text(slot, clip, claims, cfg):
            out[clip["clip_id"]] = role
    return out


def keep_written_scenes(segments: list[Segment]) -> list[str]:
    """Câu viết cho cảnh nào thì giữ đúng cảnh đó, câu khác không được lấy. Trả về các câu không giữ được."""
    taken: set[str] = set()
    moved: list[str] = []
    for s in segments:
        if s.clip_id is None:
            continue
        if s.clip_id in s.options and s.clip_id not in taken:
            taken.add(s.clip_id)
            s.options = {s.clip_id: s.options[s.clip_id]}
        else:
            moved.append(s.text)
            s.clip_id = None
    for s in segments:
        if s.clip_id is None:
            s.options = {c: r for c, r in s.options.items() if c not in taken}
    return moved


def build_plan(
    conn: sqlite3.Connection,
    script: dict[str, Any],
    product: str,
    *,
    facts: dict[str, str],
    measure: Callable[[str], float],
    cfg: dict[str, Any],
    planned: dict[str, int],
    include_review: bool = False,
    product_name: str = "",
    stamp: str,
) -> dict[str, Any]:
    """Kế hoạch `run_pipeline_a` cho một kịch bản. Không dựng được thì `StepFailed` nói rõ câu nào, vì sao."""
    pool = load_role_pool(conn, product, include_review=include_review)
    if not pool:
        raise StepFailed("kho cảnh chưa có cảnh nào dùng được. Chạy phần nạp cảnh, hoặc tick DUNG_CA_CANH_REVIEW.")
    claims = {
        r["claim_id"]: dict(r)
        for r in conn.execute("SELECT * FROM product_claims WHERE product_id = ?", (product,)).fetchall()
    }
    problems: list[str] = []
    segments: list[Segment] = []

    def add(phan: str, text: str, clip_id: str | None) -> None:
        refs, _ = refs_for(text, facts, product_name)
        seg = Segment(phan, text, measure(text), refs, clip_id=clip_id)
        seg.options = clip_options(seg, pool, claims, planned, cfg)
        halves = None if seg.options else split_text(text)
        if halves:
            for half in halves:
                add(phan, half, clip_id)
            return
        if not seg.options:
            problems.append(f"câu “{text}” ({seg.duration:.1f}s): không có cảnh nào đủ dài và hợp nội dung")
        segments.append(seg)

    for beat in script.get("beats") or []:
        text = str(beat.get("loi_thoai") or "").strip()
        if not text:
            continue
        missing = refs_for(text, facts, product_name)[1]
        if missing:
            problems.append(f"câu “{text}” có số {', '.join(missing)} chưa khai ở ô THONG_TIN")
            continue
        add(str(beat.get("phan") or "body"), text, beat.get("clip_id"))
    if not segments and not problems:
        problems.append("kịch bản không có lời thoại")
    if len(segments) > MAX_SLOTS:
        problems.append(f"lời bị chia thành {len(segments)} đoạn, tối đa {MAX_SLOTS}: cần cảnh dài hơn")
    for text in keep_written_scenes(segments):
        print(f"  Đổi cảnh: câu “{text}” không vừa cảnh đã viết cho nó, lấy cảnh khác")
    picked = assign_clips({i: list(s.options) for i, s in enumerate(segments, start=1)})
    lacking = [i for i, s in enumerate(segments, start=1) if s.options and i not in picked]
    if lacking:
        problems.append(f"thiếu cảnh khác nhau: cần {len(segments)}, còn thiếu cho {len(lacking)} đoạn")
    if problems:
        raise StepFailed("; ".join(problems))

    for cid in picked.values():
        planned[cid] = planned.get(cid, 0) + 1
    run_id = f"PA_{product}_{script['script_id']}_{stamp}"
    return {
        "genome_id": run_id,
        "variant_code": run_id,
        "product_id": product,
        "blueprint_ids": [script["blueprint_id"]] if script.get("blueprint_id") else [],
        "title_internal": str(script.get("tieu_de") or script["script_id"]),
        "music_mood": "none",
        "slots": [
            {
                "slot_id": i,
                "module_block": BLOCKS.get(s.phan, "BODY"),
                "role": s.options[picked[i]],
                "clip_id": picked[i],
                "voiceover_vi": s.text,
                "claim_refs": s.refs,
            }
            for i, s in enumerate(segments, start=1)
        ],
    }


# ---------------------------------------------------------------- clip tự quay (D-079)


def own_source(args: argparse.Namespace) -> Path:
    return Path(args.drive_dir) / "source" / str(args.product)


def step_scan_own(ws: Workspace, args: argparse.Namespace, make_gateway: Callable[[sqlite3.Connection], Any]) -> int:
    from src.assets import own_scan

    print(f"Dùng clip tự quay trong {own_source(args)}")
    clips = prepare(own_source(args), ws.footage_dir)
    if not clips:
        raise StepFailed("không đọc được clip nào. Kiểm tra lại các file trên Drive.")
    labels = ws.out / "nhan"
    cfg = load_production_config()
    cfg["own_source"]["allow_faces"] = bool(args.faces)
    product = args.product_name.strip() or args.product
    conn = open_db(ws.footage_db)
    try:
        data = own_scan.scan_with_gateway(clips, labels, cfg, make_gateway(conn), product=product)
        edits = own_scan.read_edits(labels)
        count = own_scan.load_pool(
            conn, clips, data, edits, product_id=args.product, product_name=product,
            permission=args.permission.strip() or "người dùng tự quay, tự đưa lên Drive",
        )  # fmt: skip
    finally:
        conn.close()
        ws.save(ws.footage_db)
    ready = count.get("usable", 0) + count.get("approved", 0)
    print(f"Kho cảnh: {ready} dùng được, {count.get('review', 0)} cần xem, {count.get('reject', 0)} loại")
    ok = ("usable", "approved")
    faces = [s["id"] for _, _, s in own_scan.merge_review(data, edits) if s.get("face_ok") and s["status"] in ok]
    if faces:
        print(f"{len(faces)} cảnh có mặt người được dùng. Người trong hình phải là bạn hoặc đã đồng ý lên video.")
    print(
        f"Sửa nhãn: tải {labels / 'duyet.html'} về, mở bằng trình duyệt, để duyet.json vào cùng thư mục rồi chạy lại."
    )
    return 0 if ready else 1


def learned_lines(drive_dir: Path) -> list[str]:
    """Lời các video học của giai đoạn trước, chỉ để chặn chép lời; không đưa vào prompt (D-014)."""
    from src.production.trend_script_generator import _collect_source_transcripts

    db = drive_dir / "out" / "gen" / "state" / "factory.db"
    if not db.is_file():
        return []
    with tempfile.TemporaryDirectory() as tmp:
        conn = open_db(Path(shutil.copy2(db, Path(tmp) / "hoc.db")))
        try:
            return _collect_source_transcripts(conn)
        finally:
            conn.close()


# ---------------------------------------------------------------- blueprint từ video học (D-084)


def _blueprint_db(ws: Workspace) -> Path:
    """DB blueprint của sản phẩm; phiên Colab mới thì lấy lại bản trên Drive."""
    path: Path = ws.work / "blueprint.db"
    saved = ws.out / "state" / path.name
    if not path.is_file() and saved.is_file():
        shutil.copy2(saved, path)
    return path


def _own_scenes(ws: Workspace, cfg: dict[str, Any]) -> list[dict[str, Any]]:
    from src.assets import own_scan
    from src.production import scene_script

    labels = ws.out / "nhan"
    return scene_script.scenes_from(own_scan.read_labels(labels), own_scan.read_edits(labels), cfg)


def _named(codes: str, ids: list[str]) -> tuple[list[str], list[str]]:
    """(mã blueprint, mã không hiểu) từ "1, 3", "tất cả" hoặc mã đầy đủ; số thứ tự là số in ở lần xem trước."""
    if codes.strip().lower() in ("tất cả", "tat ca", "all"):
        return ids, []
    found, unknown = list[str](), list[str]()
    for code in filter(None, (c.strip() for c in codes.split(","))):
        if code.isdigit() and 1 <= int(code) <= len(ids):
            found.append(ids[int(code) - 1])
        elif code.startswith("BP"):
            found.append(code)
        else:
            unknown.append(code)
    return found, unknown


def _review_blueprints(ws: Workspace, conn: sqlite3.Connection, args: argparse.Namespace) -> bool:
    """Ghi duyệt, bỏ; trả về có bản nào vừa bị bỏ không. Chỉ nhận blueprint đã in ra ở lần chạy trước: người duyệt
    phải đọc rồi mới duyệt (16.6)."""
    from src.analysis import learned_blueprints as lb
    from src.production.approval import ApprovalError, approve_blueprint, reject_blueprint
    from src.production.review_cli import load_team

    shown = lb.listing(conn, args.product)
    if not shown:
        if args.approve or args.reject:
            print(
                "Chưa có blueprint nào được in ra để đọc, nên chưa ghi duyệt. Đọc các blueprint dưới đây rồi điền lại."
            )
        return False
    ids, box = [bp.blueprint_id for bp in shown], {"approve": args.approve.strip(), "reject": args.reject.strip()}
    done = ws.out / "state" / "duyet_blueprint.json"
    by_number = any(c and not c.strip().startswith("BP") for v in box.values() for c in v.split(","))
    if by_number and done.is_file() and json.loads(done.read_text(encoding="utf-8")) == box:
        # bỏ một bản thì số thứ tự dồn lại: áp số cũ lần nữa là duyệt hoặc bỏ nhầm bản khác
        print(
            "Các số trong ô duyệt đã ghi ở lần chạy trước nên không áp lại. Muốn duyệt hoặc bỏ thêm thì điền mã BP1_…"
        )
        return False
    (yes, odd), (no, odd_too) = _named(args.approve, ids), _named(args.reject, ids)
    if odd or odd_too:
        raise StepFailed(f"không có blueprint {', '.join([*odd, *odd_too])}. Hiện có {len(shown)} bản, đánh số từ 1.")
    team = load_team()
    try:
        for code in no:
            reject_blueprint(conn, code, args.by, team)
        for code in yes:
            if code not in no:
                approve_blueprint(conn, code, args.by, team)
    except ApprovalError as exc:
        raise StepFailed(f"chưa ghi được việc duyệt: {exc}") from exc
    if any(box.values()):
        done.parent.mkdir(parents=True, exist_ok=True)
        done.write_text(json.dumps(box, ensure_ascii=False), encoding="utf-8")
    return bool(no)


def step_blueprint(ws: Workspace, args: argparse.Namespace, make_gateway: Callable[[sqlite3.Connection], Any]) -> int:
    """Video học bán tốt → blueprint → in cho người đọc → ghi duyệt. Chưa duyệt bản nào thì dừng ở đây."""
    from src.analysis import learned_blueprints as lb
    from src.discovery.product_store import upsert_product
    from src.evaluation.eval_config import load_eval_config
    from src.models.providers.base import ProviderConfigError
    from src.production import blueprint_script

    cfg, eval_cfg = load_production_config(), load_eval_config()
    rules = eval_cfg["blueprint"]["learned"]
    want = args.blueprints or int(cfg["own_source"]["script"]["count"])
    product = args.product_name.strip() or args.product
    learning = args.drive_dir / "out" / "gen" / "state" / "factory.db"
    with (REPO_ROOT / rules["csv"]).open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    db = _blueprint_db(ws)
    conn = open_db(db)
    try:
        upsert_product(conn, product_id=args.product, sku_code=args.product, product_name=product)
        save_facts(conn, args.product, args.facts)
        dropped = _review_blueprints(ws, conn, args)
        have = lb.listing(conn, args.product)
        settled = any(bp.review_status == "approved" for bp in have) and not dropped
        if len(have) < want and not settled:  # đã duyệt được bản nào thì đi viết, không học thêm vài phút nữa
            if learning.is_file():
                lb.import_learning(conn, learning, [])
                picks = lb.pick_sources(rows, lb.spoken_words(conn), rules)
                lb.import_learning(conn, learning, picks)
                print(
                    f"Học dàn ý từ {len(picks)} video bán tốt của bộ học. Lần đầu mất vài phút mỗi video.", flush=True
                )
                try:
                    lb.prepare(conn, make_gateway(conn), picks, args.product, want=want, product=product, cfg=eval_cfg)
                except ProviderConfigError as exc:  # thiếu thư viện embedding thì không kiểm chép được, không bỏ qua
                    raise StepFailed(str(exc)) from exc
            elif not have:
                raise StepFailed(f"chưa có bộ video học {learning}. Bỏ tick THEO_BLUEPRINT để viết theo bảng gen.")
        found = lb.listing(conn, args.product)
        if not found:
            raise StepFailed("chưa lập được blueprint nào, xem lý do từng video ở trên.")
        sold = {r["video_id"]: f"bán {r['units_sold']} món" for r in rows}
        links = {r["video_id"]: r["canonical_url"] for r in conn.execute("SELECT * FROM discovered_videos")}
        scenes = _own_scenes(ws, cfg)
        for i, bp in enumerate(found, 1):
            vid = bp.source_video_ids[0]
            print(blueprint_script.describe(i, bp, scenes, args.facts, url=links.get(vid, vid), sold=sold.get(vid, "")))
        ready = sum(bp.review_status == "approved" for bp in found)
        if not ready:
            raise StepFailed(
                "chưa duyệt blueprint nào. Đọc các blueprint ở trên, điền số thứ tự vào ô DUYET_BLUEPRINT "
                "(ví dụ 1,3 hoặc tất cả) rồi chạy tiếp từ phần này."
            )
        print(f"\nĐã duyệt {ready}/{len(found)} blueprint. Mỗi blueprint đã duyệt cho một kịch bản.")
    finally:
        conn.close()
        ws.save(db)
    return 0


def _keep_old_scripts(ws: Workspace) -> None:
    """Cất kịch bản cũ cạnh bản mới thay vì ghi đè."""
    if ws.scripts_json.is_file():
        folder = ws.out / "scripts"
        folder.mkdir(parents=True, exist_ok=True)
        kept = folder / f"cu_{datetime.now():%m%d-%H%M%S}.json"
        shutil.copy2(ws.scripts_json, kept)
        print(f"Kịch bản cũ được cất ở {kept}")


def step_write_blueprint(
    ws: Workspace, args: argparse.Namespace, make_gateway: Callable[[sqlite3.Connection], Any]
) -> int:
    """Mỗi blueprint đã duyệt một kịch bản (8.5). Gateway dùng DB blueprint để REF-06 so prompt với lời video học."""
    from src.analysis import learned_blueprints as lb
    from src.production import blueprint_script, scene_script

    cfg = load_production_config()
    scenes, product = _own_scenes(ws, cfg), args.product_name.strip() or args.product
    conn = open_db(_blueprint_db(ws))
    try:
        found = [bp for bp in lb.listing(conn, args.product) if bp.review_status == "approved"]
        found = found[: int(cfg["own_source"]["script"]["count"])]
        if not found:
            raise StepFailed("chưa duyệt blueprint nào. Chạy phần blueprint, đọc rồi điền ô DUYET_BLUEPRINT.")
        old = json.loads(ws.scripts_json.read_text(encoding="utf-8"))["scripts"] if ws.scripts_json.is_file() else []
        if not args.new_scripts and {s.get("blueprint_id") for s in old} == {bp.blueprint_id for bp in found}:
            print(f"Dùng lại kịch bản đã có trong {ws.out / 'scripts'} (tick KICH_BAN_MOI để viết lại).")
            scripts = scene_script.review_existing(
                old, scenes, product=product, facts=args.facts, cfg=cfg, gateway=lambda: make_gateway(conn)
            )
            if scripts is None:
                return 0
        else:
            save_facts(conn, args.product, args.facts)
            plans = [
                blueprint_script.recipe(f"KB{i:02d}", bp, scenes, args.facts, lb.still_excluded(conn, bp))
                for i, bp in enumerate(found, 1)
            ]
            for plan in plans:
                steps = " → ".join(s["ten"] for s in plan["outline"]["steps"])
                print(f"  {plan['script_id']} theo {plan['outline']['blueprint_id']}: {steps}")
            scripts = scene_script.write_scripts(
                scenes, plans, product=product, facts=args.facts, cfg=cfg, gateway=make_gateway(conn),
                sources=learned_lines(args.drive_dir),
            )  # fmt: skip
            _keep_old_scripts(ws)
    finally:
        conn.close()
        ws.save(_blueprint_db(ws))
    _save_scripts(ws, scripts)
    return 0


def _save_scripts(ws: Workspace, scripts: list[dict[str, Any]]) -> None:
    from src.production import scene_script

    text = json.dumps({"scripts": scripts}, ensure_ascii=False, indent=1)
    for folder in (ws.scripts_dir, ws.out / "scripts"):
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "latest.json").write_text(text, encoding="utf-8")
        (folder / "latest.md").write_text(scene_script.to_markdown(scripts), encoding="utf-8")


def step_write_own(ws: Workspace, args: argparse.Namespace, make_gateway: Callable[[sqlite3.Connection], Any]) -> int:
    from src.production import scene_script

    if _blueprint_db(ws).is_file() and not args.no_blueprint:
        return step_write_blueprint(ws, args, make_gateway)
    cfg = load_production_config()
    scenes = _own_scenes(ws, cfg)
    product = args.product_name.strip() or args.product
    conn = open_db(ws.footage_db)
    try:
        if not args.new_scripts and ws.scripts_json.is_file():
            print(f"Dùng lại kịch bản đã có trong {ws.out / 'scripts'} (tick KICH_BAN_MOI để viết lại).")
            old = json.loads(ws.scripts_json.read_text(encoding="utf-8"))["scripts"]
            reviewed = scene_script.review_existing(
                old, scenes, product=product, facts=args.facts, cfg=cfg, gateway=lambda: make_gateway(conn)
            )
            if not any(s.get("genes") for s in old):
                print("Các kịch bản này chưa theo bảng gen trội. Tick KICH_BAN_MOI để viết theo công thức mới.")
            if reviewed is None:
                return 0
            scripts = reviewed
        else:
            count = int(cfg["own_source"]["script"]["count"])
            source, plans, missing = gene_recipe.recipes(
                args.drive_dir / "out", args.product, scenes, args.facts, count=count
            )
            print(f"Công thức lấy từ {source}")
            for plan in plans:
                print(f"  {plan['script_id']}: {' + '.join(gene_recipe.label(v) for v in plan['genes'].values())}")
            for value, why in missing.items():
                print(f"  Chưa dùng được gen “{gene_recipe.label(value)}”: {why}")
            learned = learned_lines(args.drive_dir)
            print(f"Chặn chép lời: so với {len(learned)} video học" if learned else "Chưa có lời video học để so")
            scripts = scene_script.write_scripts(
                scenes, plans, product=product, facts=args.facts, cfg=cfg, gateway=make_gateway(conn), sources=learned
            )
    finally:
        conn.close()
    _save_scripts(ws, scripts)
    return 0


# ---------------------------------------------------------------- các nhiệm vụ


def _tts(ws: Workspace, factory: Callable[[Path], TTSBackend]) -> CachedTTS:
    return CachedTTS(factory(ws.work / "tts"), ws.work / "tts_cache", "vieneu")


def step_plan(ws: Workspace, args: argparse.Namespace, factory: Callable[[Path], TTSBackend]) -> int:
    if not ws.scripts_json.is_file():
        raise StepFailed("chưa có kịch bản. Chạy phần viết kịch bản trước.")
    if not ws.footage_db.is_file():
        raise StepFailed("chưa có kho cảnh. Chạy phần nạp cảnh trước.")
    scripts = list(json.loads(ws.scripts_json.read_text(encoding="utf-8")).get("scripts") or [])
    wanted: list[str] = [s.strip() for s in args.kb.split(",") if s.strip()]
    if not wanted:
        wanted = [str(s["script_id"]) for s in scripts if s.get("status") == "DANG"][: args.videos]
    if not wanted:  # điểm máy chấm mới là tham khảo: điểm thấp vẫn dựng được, còn lỗi lời thì không tự dựng
        wanted = [str(s["script_id"]) for s in scripts if s.get("da_kiem") and not s["loi_can_sua"]][: args.videos]
        if wanted:
            print(f"Chưa có bản DANG. Lấy {', '.join(wanted)}: lời không có lỗi nhưng điểm máy chấm còn thấp.")
    if not wanted:
        labels = ", ".join(f"{s.get('script_id')}={s.get('status')}" for s in scripts) or "không có kịch bản nào"
        raise StepFailed(f"không có kịch bản nhãn DANG ({labels}). Chọn mã SUA bạn thấy ổn ở ô KICH_BAN.")
    cfg = load_production_config()
    lexicon = load_lexicon()
    tts = _tts(ws, factory)
    trimmed = ws.work / "do_dai.wav"

    def measure(text: str) -> float:
        raw = Path(tts.synthesize(normalize_text(text, lexicon), args.voice))
        return probe_duration(trim_silence(raw, trimmed, cfg["audio"]))

    plans_dir = ws.work / "plan_a" / "ke_hoach"
    shutil.rmtree(plans_dir, ignore_errors=True)  # chỉ dựng những kế hoạch của lần này
    plans_dir.mkdir(parents=True)
    planned: dict[str, int] = {}
    stamp = f"{datetime.now():%m%d-%H%M%S}"
    ok = 0
    conn = open_db(ws.footage_db)
    try:
        facts = save_facts(conn, args.product, args.facts)
        for sid in wanted:
            try:
                script = pick_script(scripts, sid)
                plan = build_plan(
                    conn, script, args.product, facts=facts, measure=measure, cfg=cfg, planned=planned,
                    include_review=args.review, product_name=args.product_name, stamp=stamp,
                )  # fmt: skip
            except (StepFailed, DraftError) as exc:
                print(f"\n{sid}: KHÔNG lập được kế hoạch: {exc}")
                continue
            log = {"script_id": sid, "genes": script.get("genes"), "blueprint_id": script.get("blueprint_id")}
            data = {"voice": args.voice, "include_review": args.review, "plan_input": plan, "so": log}
            text = json.dumps(data, ensure_ascii=False, indent=2)
            (plans_dir / f"{sid}.json").write_text(text, encoding="utf-8")
            ok += 1
            print(f"\n{sid} (nhãn {script.get('status')}): {len(plan['slots'])} đoạn")
            for s in plan["slots"]:
                print(f"  {s['slot_id']:>2}. [{s['module_block']:<4} {s['role']:<16}] {s['voiceover_vi']}")
    finally:
        conn.close()
        ws.save(ws.footage_db)
    print(f"\nLập được {ok}/{len(wanted)} kế hoạch.")
    return 0 if ok else 1


def ensure_font(cfg: dict[str, Any], fetch: Callable[[str, Path], Any] = urllib.request.urlretrieve) -> None:
    if font_problem(cfg) is None:
        return
    target = SVF_ROOT / cfg["fonts"]["dir"] / cfg["fonts"]["default_font_file"]
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_suffix(".part")
    try:
        fetch(FONT_URL, part)
    except OSError as exc:
        raise StepFailed(f"không tải được font phụ đề ({exc}). Chạy lại ô này.") from exc
    part.replace(target)
    print(f"Đã tải font phụ đề {target.name}")


def _gateway(conn: sqlite3.Connection) -> Any:
    """Gateway chỉ dùng model chạy trên máy (S1 căn phụ đề); mọi lần gọi có phí đều bị chặn."""
    from src.models.cli import block_paid_calls
    from src.models.config import load_models_config
    from src.models.gateway import ModelGateway

    return ModelGateway(load_models_config(), conn, live=True, allow_trial=True, cost_guard=block_paid_calls)


def show_score(gateway: Any, video: Path, plan: dict[str, Any], cfg: dict[str, Any], out: Path) -> None:
    """L8 xem khung hình video và chấm (11.7). Chỉ báo điểm: lỗi chấm không được làm mất video đã dựng."""
    from src.production import scene_review

    slots = [{k: s[k] for k in ("slot_id", "role", "voiceover_vi")} for s in plan["slots"]]
    try:
        score = scene_review.score_video(gateway, video, slots, cfg=cfg, ref=plan["genome_id"])
    except Exception as exc:
        print(f"  Chưa chấm được điểm video: {type(exc).__name__}: {exc}")
        return
    print(f"  Điểm máy chấm video, chỉ để tham khảo: {scene_review.describe(score)}")
    if score is None:
        return
    out.write_text(json.dumps(score, ensure_ascii=False, indent=2), encoding="utf-8")
    if not score["dat"]:
        print("  Điểm kỹ thuật dưới mức đạt: xem kỹ độ khớp hình và lời trước khi dùng.")
    for n in score["cau_yeu"]:
        print(f"    Nên xem lại câu {n}: {slots[n - 1]['voiceover_vi']}")


def step_render(
    ws: Workspace,
    factory: Callable[[Path], TTSBackend],
    gateway_factory: Callable[[sqlite3.Connection], Any] = _gateway,
    cfg: dict[str, Any] | None = None,
) -> int:
    plans = sorted((ws.work / "plan_a" / "ke_hoach").glob("*.json"))
    if not plans:
        raise StepFailed("chưa có kế hoạch nào. Chạy phần lập kế hoạch trước.")
    cfg = cfg or load_production_config()
    ensure_font(cfg)
    tts = _tts(ws, factory)
    dest_root = ws.out / "plan_a"
    done = 0
    conn = open_db(ws.footage_db)
    try:
        for path in plans:
            data = json.loads(path.read_text(encoding="utf-8"))
            print(f"\n===== Dựng {path.stem}", flush=True)
            gateway = gateway_factory(conn)
            res = run_pipeline_a(
                conn, plan_input=data["plan_input"], out_root=ws.work / "plan_a" / "runs", tts=tts,
                voice_id=data["voice"], gateway=gateway, cfg=cfg, styles=load_style(),
                lexicon=load_lexicon(), include_review=data["include_review"],
            )  # fmt: skip
            for v in res["preflight"]["violations"]:
                print(f"  CHẶN: {v}")
            for w in res["preflight"]["warnings"]:
                print(f"  Cảnh báo: {w}")
            if res["status"] == "blocked":
                continue
            for line in res["qa"]["failures"] + res["qa"]["warnings"]:
                print(f"  QA: {line}")
            passed = res["status"] in ("complete", "needs_review")
            done += passed
            run_dir = Path(res["run_dir"])
            dest = dest_root / ("videos" if passed else "qa_khong_dat")
            dest.mkdir(parents=True, exist_ok=True)
            shutil.copy2(run_dir / "final.mp4", dest / f"{run_dir.name}.mp4")
            shutil.copy2(run_dir / "qa_report.json", dest / f"{run_dir.name}_qa.json")
            shutil.copy2(run_dir / "edit_plan.json", dest / f"{run_dir.name}_ke_hoach.json")
            notes = {"complete": "đạt QA", "needs_review": "có cảnh báo QA, cần xem kỹ"}
            note = notes.get(res["status"], "KHÔNG đạt QA")
            print(f"  {note}: {dest / (run_dir.name + '.mp4')}")
            if passed:
                slots = {"slots": data["plan_input"]["slots"]}
                twins = plan_a_log.record(dest_root, run_dir.name, slots | data.get("so", {}), qa=note, cfg=cfg)
                if twins:
                    print(f"  TRÙNG: lời và cảnh gần giống {', '.join(twins)}. Không nên đăng cả hai trên một kênh.")
                if near := plan_a_log.read(dest_root)[-1]["chung_canh"]:
                    print(f"  GẦN GIỐNG: {plan_a_log.describe_shared(near)}. Đăng cả hai dễ bị coi là video lặp lại.")
            if passed and gateway is not None:
                show_score(gateway, run_dir / "final.mp4", data["plan_input"], cfg, dest / f"{run_dir.name}_diem.json")
    finally:
        conn.close()
        ws.save(ws.footage_db)  # giữ usage_count để lần sau chọn cảnh khác
    print(f"\nXong {done}/{len(plans)} video. Xem lại hình, lời và các con số trước khi đăng.")
    return 0 if done else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("step", choices=["nap-canh", "blueprint", "kich-ban", "ke-hoach", "dung", "duyet"])
    p.add_argument("--drive-dir", type=Path, default=Path("/content/drive/MyDrive/suongvideo"))
    p.add_argument("--work-root", type=Path, default=Path("/content/svf_work"))
    p.add_argument("--product", required=True)
    p.add_argument("--channel", default="", help="kênh của ZIP footage; clip tự quay thì không cần")
    p.add_argument("--permission", default="", help="bằng chứng quyền dùng; bắt buộc với ZIP của kênh")
    p.add_argument("--product-name", default="")
    p.add_argument("--facts", default="", help="thông tin đúng với hàng thật, cách nhau bằng ;")
    p.add_argument("--videos", type=int, default=1, help="số kịch bản DANG đầu tiên sẽ dựng")
    p.add_argument("--kb", default="", help="mã kịch bản muốn dựng, cách nhau bằng dấu phẩy")
    p.add_argument("--voice", default="Hải Đăng")
    p.add_argument("--review", action="store_true", help="dùng cả cảnh đang chờ duyệt chất lượng")
    p.add_argument("--faces", action="store_true", help="dùng cả cảnh có mặt người (chính chủ hoặc đã đồng ý)")
    p.add_argument("--new-scripts", action="store_true", help="viết lại kịch bản dù đã có")
    p.add_argument("--blueprints", type=int, default=0, help="số blueprint cần có; 0 là bằng số kịch bản")
    p.add_argument("--no-blueprint", action="store_true", help="viết theo bảng gen trội như trước")
    p.add_argument("--by", default="", help="id người duyệt có vai reviewer trong configs/team.yaml")
    p.add_argument("--approve", default="", help="mã video, mã kịch bản hoặc số thứ tự blueprint đã xem và đồng ý dùng")
    p.add_argument("--reject", default="", help="mã video, mã kịch bản hoặc số thứ tự blueprint muốn bỏ")
    p.add_argument("--note", default="")
    p.set_defaults(scripts_json=None)
    return p


def main(
    argv: Sequence[str] | None = None,
    *,
    runner: Runner = run_command,
    tts_factory: Callable[[Path], TTSBackend] = make_tts,
    gateway_factory: Callable[[sqlite3.Connection], Any] | None = None,
) -> int:
    args = build_parser().parse_args(argv)
    args.product_note = "; ".join(x for x in (args.product_name.strip(), args.facts.strip()) if x)
    if args.step == "duyet":
        root = args.drive_dir / "out" / args.product / "plan_a"
        unknown = plan_a_log.decide(root, args.approve, args.reject, args.note)
        print(f"Sổ video:\n{plan_a_log.summary(root)}")
        if unknown:
            print(f"Dừng: không có video nào mã {', '.join(unknown)}")
        return 2 if unknown else 0
    try:
        if own_source(args).is_dir() and list_videos(own_source(args)):
            from src.assets.own_label import LabelError
            from src.models.gateway import SourceTextLeak
            from src.production.scene_script import SceneScriptError

            ws = restore_workspace(args, "tu_quay")
            try:
                if args.step == "nap-canh":
                    return step_scan_own(ws, args, gateway_factory or _gateway)
                if args.step == "blueprint":
                    return step_blueprint(ws, args, gateway_factory or _gateway)
                if args.step == "kich-ban":
                    return step_write_own(ws, args, gateway_factory or _gateway)
            except (LabelError, SceneScriptError, SourceTextLeak) as exc:
                raise StepFailed(str(exc)) from exc
        elif not (args.drive_dir / "footage" / f"footage_{args.product}.zip").is_file():
            raise StepFailed(
                f"chưa có clip nào trong {own_source(args)}. Chép clip tự quay vào đó "
                "(hoặc dùng ZIP của kênh, tạo bằng `make footage-download`)."
            )
        elif not args.permission.strip():
            raise StepFailed("điền ô QUYEN: chủ kênh đồng ý cho dùng video ở đâu, ngày nào.")
        else:
            ws = open_workspace(args)
        if args.step == "blueprint":
            raise StepFailed("viết theo blueprint chỉ dùng được với clip tự quay. Bỏ tick THEO_BLUEPRINT.")
        if args.step == "nap-canh":
            index_footage(ws, args, runner)
        elif args.step == "kich-ban":
            write_scripts(ws, args, runner)
        elif args.step == "ke-hoach":
            return step_plan(ws, args, tts_factory)
        else:
            return step_render(ws, tts_factory)
    except (StepFailed, DraftError) as exc:
        print(f"Dừng: {exc}")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
