"""Pipeline B bậc B-ảnh (đặc tả mục 13.1–13.6, 9.4, 9.5, 7.5 G-7, 11.10, 22.13; D-046, D-047, D-048).

Luồng: nhân vật đã duyệt + reference pack sản phẩm → prompt (tiền tố chung) → ảnh Batch 1K →
kiểm V2 (G-7, đúng sản phẩm, đúng nhân vật) → ghi media_assets → clip chuyển động (zoompan) → dựng như Pipeline A.
Ảnh không qua V2 được tạo lại tối đa `max_regen_per_image` lần rồi bỏ;
V2 chưa `qualified` thì mọi ảnh phải qua người duyệt.
"""

from __future__ import annotations

import hashlib
import io
import json
import shutil
import sqlite3
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from PIL import Image
from pydantic import BaseModel, Field

from src.adapters.image_backend import ImageBackend, ImageRequest, ImageResult
from src.adapters.tts_backend import TTSBackend
from src.models.gateway import ModelGateway
from src.models.task_registry import register_task
from src.production.character import (
    CharacterBible,
    check_genes,
    load_character,
    reference_paths,
    require_approved,
    stored_reference_paths,
)
from src.production.cost_b import apply_cost_cap, estimate_genome_cost_vnd, raw_image_vnd
from src.production.motion_clip import register_motion_clip, render_motion_clip
from src.production.pipeline_a import run_pipeline_a
from src.production.product_reference import ProductReferencePack, build_reference_pack

V2_MAX_SIDE = 1024
V2_MAX_PRODUCT_REFS = 3
V2_MAX_CHARACTER_REFS = 2
POLL_GUARD = 1000  # chặn vòng chờ vô hạn khi poll_interval_sec = 0


class V2Output(BaseModel):
    """Đầu ra tác vụ V2 (mục 11.9): G-7, VisualTruthGuard, nhất quán nhân vật."""

    g7_violations: list[str] = Field(default_factory=list)
    g7_suspect: bool = False
    fidelity_issues: list[str] = Field(default_factory=list)
    fidelity_ok: bool
    character_match: Literal["dong_nhat", "khac", "khong_chac"]
    confidence: float = Field(ge=0, le=1)


def _blocked(out: Any) -> bool:
    data = out.model_dump() if isinstance(out, BaseModel) else dict(out)
    return bool(data.get("g7_violations")) or bool(data.get("g7_suspect"))


def score_v2(pairs: list[tuple[Any, Any]], thresholds: dict[str, float] | None = None) -> tuple[dict[str, Any], bool]:
    """Recall vi phạm và tỷ lệ chặn nhầm (mục 11.10). "Bị chặn" = có vi phạm G-7 hoặc nghi ngờ."""
    if thresholds is None:
        from src.evaluation.eval_config import load_eval_config

        thresholds = load_eval_config()["v2_qualify"]
    pos = [out for exp, out in pairs if exp.get("g7_violation")]
    neg = [out for exp, out in pairs if not exp.get("g7_violation")]
    recall = sum(_blocked(o) for o in pos) / len(pos) if pos else None
    false_block = sum(_blocked(o) for o in neg) / len(neg) if neg else None
    metrics: dict[str, Any] = {
        "recall": recall,
        "false_block_rate": false_block,
        "n_violating": len(pos),
        "n_clean": len(neg),
    }
    passed = (
        recall is not None
        and false_block is not None
        and recall >= float(thresholds["recall_min"])
        and false_block <= float(thresholds["false_block_max"])
    )
    return metrics, passed


register_task("V2", V2Output, score_v2)


@dataclass
class ImageAsset:
    shot_id: str
    asset_id: str
    path: Path
    review: bool
    flags: list[str] = field(default_factory=list)


@dataclass
class ImageBatchResult:
    accepted: list[ImageAsset] = field(default_factory=list)
    reused: list[ImageAsset] = field(default_factory=list)
    dropped: list[dict[str, str]] = field(default_factory=list)
    requests_made: int = 0
    est_cost_vnd: float = 0.0
    actual_cost_vnd: float = 0.0
    warnings: list[str] = field(default_factory=list)


# ---------------------------------------------------------------- prompt


def _genes(shot: dict[str, Any]) -> dict[str, str]:
    return {k: str(shot.get(k)) for k in ("scene_id", "pose_id", "wardrobe_id", "motion_id", "camera_id")}


def build_prompt_prefix(bible: CharacterBible, pack: ProductReferencePack) -> str:
    """Tiền tố chung của cả lô (mục 13.6: cùng prompt prefix và cùng nhân vật)."""
    ident = "; ".join(f"{k}: {v}" for k, v in sorted(bible.visual_identity.items()))
    parts = [
        f"Ảnh thời trang chân thực cho video bán hàng. Nhân vật cố định {bible.character_id} "
        f"(phiên bản nhận diện {bible.identity_version}), nữ trưởng thành, xinh đẹp, tự tin; giữ nguyên khuôn mặt, "
        f"tóc, vóc dáng như ảnh nhân vật chuẩn. Đặc điểm: {ident}.",
        "Trang phục và dáng đứng ở mức ảnh thời trang mặc ra phố; không tập trung khung hình vào ngực, mông, đùi; "
        "không tư thế khêu gợi.",
        "Sản phẩm phải giống ảnh sản phẩm thật: đúng màu, hình dáng, logo, kích thước tương đối, số lượng; "
        "không thêm nút, cổng, phụ kiện hay chức năng không có; "
        "không dựng kết quả trước/sau hay hiệu quả không có bằng chứng.",
    ]
    if pack.must_have:
        parts.append("Chi tiết sản phẩm phải có: " + ", ".join(pack.must_have) + ".")
    if pack.must_not_have:
        parts.append("Chi tiết sản phẩm không được có: " + ", ".join(pack.must_not_have) + ".")
    return " ".join(parts)


def build_shot_prompt(prefix: str, shot: dict[str, Any]) -> str:
    g = _genes(shot)
    return (
        f"{prefix}\n--- Cảnh {shot['shot_id']}: vai trò {shot.get('role')}; bối cảnh {g['scene_id']}; "
        f"tư thế {g['pose_id']}; trang phục {g['wardrobe_id']}; góc máy {g['camera_id']}; "
        f"phong cách {shot.get('render_style_id')}. {shot.get('action_vi', '')}"
    )


def _seed(character_id: str, shot_id: str, attempt: int) -> int:
    digest = hashlib.sha256(f"{character_id}|{shot_id}|{attempt}".encode()).digest()
    return int.from_bytes(digest[:4], "big") % 2_000_000_000


# ---------------------------------------------------------------- thư viện ảnh


def _library_match(
    conn: sqlite3.Connection, product_id: str, bible: CharacterBible, shot: dict[str, Any]
) -> sqlite3.Row | None:
    g = _genes(shot)
    rows = conn.execute(
        "SELECT * FROM media_assets WHERE product_id = ? AND asset_type = 'ai_image' AND source_type = 'ai_generated' "
        "AND rights_status = 'owned' ORDER BY asset_id",
        (product_id,),
    ).fetchall()
    for row in rows:
        meta = json.loads(row["metadata_json"] or "{}")
        if (
            meta.get("character_id") == bible.character_id
            and meta.get("identity_version") == bible.identity_version
            and meta.get("scene_id") == g["scene_id"]
            and meta.get("pose_id") == g["pose_id"]
            and meta.get("wardrobe_id") == g["wardrobe_id"]
            and meta.get("review_status") == "approved"
            and row["file_path"]
            and Path(row["file_path"]).is_file()
        ):
            found: sqlite3.Row = row
            return found
    return None


def count_library_images(conn: sqlite3.Connection, product_id: str, bible: CharacterBible) -> int:
    rows = conn.execute(
        "SELECT metadata_json, file_path FROM media_assets WHERE product_id = ? AND asset_type = 'ai_image' "
        "AND source_type = 'ai_generated' AND rights_status = 'owned'",
        (product_id,),
    ).fetchall()
    n = 0
    for r in rows:
        meta = json.loads(r["metadata_json"] or "{}")
        if (
            meta.get("character_id") == bible.character_id
            and meta.get("identity_version") == bible.identity_version
            and meta.get("review_status") == "approved"
            and r["file_path"]
            and Path(r["file_path"]).is_file()
        ):
            n += 1
    return n


def _shrunk_jpeg(path: Path | str) -> bytes:
    with Image.open(path) as src:
        im = src.convert("RGB")
        im.thumbnail((V2_MAX_SIDE, V2_MAX_SIDE))
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=88)
        return buf.getvalue()


# ---------------------------------------------------------------- tạo ảnh


def _poll(backend: ImageBackend, job_id: str, cfg: dict[str, Any], sleep: Callable[[float], None]) -> list[ImageResult]:
    interval = float(cfg.get("poll_interval_sec", 0))
    timeout = float(cfg.get("poll_timeout_sec", 0))
    waited = 0.0
    polls = 0
    while True:
        status = backend.collect(job_id)
        if status.state == "done":
            return status.results
        if status.state == "failed":
            raise RuntimeError(f"job ảnh {job_id} thất bại")
        waited += interval
        polls += 1
        if waited > timeout or polls > POLL_GUARD:
            raise TimeoutError(f"job ảnh {job_id} chưa xong sau {timeout:g} giây")
        sleep(interval)


def _inspect(
    gateway: ModelGateway | None,
    *,
    image_path: Path,
    shot: dict[str, Any],
    product_name: str,
    pack: ProductReferencePack,
    char_refs: list[Path],
    character_id: str,
) -> dict[str, Any]:
    """Chạy V2 cho một ảnh. Trả {"drop": reason | None, "flags": [...]}."""
    flags: list[str] = []
    if gateway is None or gateway.effective_status("V2") != "qualified":
        flags += ["v2_unqualified", "g7_review"]  # mục 11.10 điểm 5
    if gateway is None:
        return {"drop": None, "flags": flags}
    prod_refs = [i["file_path"] for i in pack.images[:V2_MAX_PRODUCT_REFS]]
    refs = char_refs[:V2_MAX_CHARACTER_REFS]
    images = [_shrunk_jpeg(image_path), *(_shrunk_jpeg(p) for p in prod_refs), *(_shrunk_jpeg(p) for p in refs)]
    variables = {
        "shot_id": shot["shot_id"],
        "action_vi": shot.get("action_vi", ""),
        "product_name": product_name,
        "must_have": pack.must_have,
        "must_not_have": pack.must_not_have,
        "n_product_refs": len(prod_refs),
        "n_character_refs": len(refs),
    }
    res = gateway.json("V2", V2Output, variables, subject_ref=f"{character_id}:{shot['shot_id']}", images=images)
    if res.output is None:
        return {"drop": None, "flags": [*flags, "v2_failed", "g7_review"]}
    out = V2Output.model_validate(res.output)
    if out.g7_violations:
        return {"drop": "g7_violation", "flags": flags}
    if not out.fidelity_ok:
        return {"drop": "fidelity", "flags": flags}
    if out.g7_suspect:
        flags.append("g7_review")
    if out.character_match != "dong_nhat":
        flags.append("character_review")
    return {"drop": None, "flags": flags}


def _register_image(
    conn: sqlite3.Connection,
    *,
    src: Path,
    dest_dir: Path,
    shot: dict[str, Any],
    bible: CharacterBible,
    product_id: str,
    result: ImageResult,
    prompt_version: str,
    ref_asset_ids: list[str],
    flags: list[str],
) -> ImageAsset:
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{shot['shot_id']}_{src.stem}.png"
    shutil.copyfile(src, dest)
    asset_id = "AI-" + hashlib.sha1(str(dest.resolve()).encode("utf-8")).hexdigest()[:12]
    g = _genes(shot)
    review = bool(flags)
    meta = {
        "model_version": result.model_version,
        "seed": result.seed,
        "prompt_version": prompt_version,
        "reference_asset_ids": ref_asset_ids,
        "character_id": bible.character_id,
        "identity_version": bible.identity_version,
        "scene_id": g["scene_id"],
        "pose_id": g["pose_id"],
        "wardrobe_id": g["wardrobe_id"],
        "flags": flags,
        "review_status": "review" if review else "approved",
    }
    conn.execute(
        "INSERT OR REPLACE INTO media_assets (asset_id, product_id, asset_type, file_path, source_type, owner, "
        "license_type, permission_reference, allowed_usage_json, rights_status, metadata_json) "
        "VALUES (?, ?, 'ai_image', ?, 'ai_generated', 'svf-pipeline-b', 'ai_generated', 'D-046', ?, 'owned', ?)",
        (
            asset_id,
            product_id,
            str(dest.resolve()),
            json.dumps(["production"]),
            json.dumps(meta, ensure_ascii=False),
        ),
    )
    conn.commit()
    return ImageAsset(shot["shot_id"], asset_id, dest, review, list(flags))


def generate_images(
    conn: sqlite3.Connection,
    *,
    product_id: str,
    character_id: str,
    shots: list[dict[str, Any]],
    backend: ImageBackend,
    gateway: ModelGateway | None,
    out_dir: Path,
    cfg: dict[str, Any],
    cost_cfg: dict[str, Any],
    sleep: Callable[[float], None] = time.sleep,
    base_dir: Path | None = None,
    forced_reuse: dict[str, str] | None = None,
) -> ImageBatchResult:
    bible = load_character(conn, character_id)
    require_approved(bible)
    problems: list[str] = []
    for shot in shots:
        problems += [f"{shot['shot_id']}: {v}" for v in check_genes(bible, _genes(shot))]
    if problems:
        raise ValueError("; ".join(problems))
    pack = build_reference_pack(
        conn, product_id, must_have=cfg.get("must_have", ()), must_not_have=cfg.get("must_not_have", ())
    )
    result = ImageBatchResult()

    forced = dict(forced_reuse or {})
    to_generate: list[dict[str, Any]] = []
    for shot in shots:
        row = None
        if shot["shot_id"] in forced:
            row = conn.execute("SELECT * FROM media_assets WHERE asset_id = ?", (forced[shot["shot_id"]],)).fetchone()
        else:
            row = _library_match(conn, product_id, bible, shot)
        if row is not None:
            result.reused.append(ImageAsset(shot["shot_id"], row["asset_id"], Path(row["file_path"]), False, []))
        else:
            to_generate.append(shot)
    max_new = int(cfg["max_new_images_per_video"])
    if len(to_generate) > max_new:
        raise ValueError(f"cần {len(to_generate)} ảnh mới, vượt tối đa {max_new} ảnh mới mỗi video (mục 13.6)")

    resolution = str(cfg.get("resolution", "1K"))
    result.est_cost_vnd = estimate_genome_cost_vnd(new_images=len(to_generate), tts_chars=0, cost_cfg=cost_cfg)
    char_refs = reference_paths(bible, base_dir) if base_dir is not None else stored_reference_paths(conn, character_id)
    ref_paths = [*char_refs, *(Path(i["file_path"]) for i in pack.images)]
    ref_asset_ids = [i["asset_id"] for i in pack.images]
    prefix = build_prompt_prefix(bible, pack)
    row = conn.execute("SELECT product_name FROM products WHERE product_id = ?", (product_id,)).fetchone()
    product_name = str(row["product_name"]) if row else product_id
    prompt_version = str(cfg.get("prompt_version", "v1"))
    max_regen = int(cfg.get("max_regen_per_image", 1))
    ok_images = 0

    pending = list(to_generate)
    for attempt in range(max_regen + 1):
        if not pending:
            break
        by_id = {f"{s['shot_id']}#{attempt}": s for s in pending}
        reqs = [
            ImageRequest(
                rid, build_shot_prompt(prefix, s), ref_paths, _seed(character_id, s["shot_id"], attempt), resolution
            )
            for rid, s in by_id.items()
        ]
        result.requests_made += len(reqs)
        job = backend.submit_batch(reqs)
        retry: list[dict[str, Any]] = []
        for res in _poll(backend, job, cfg, sleep):
            shot = by_id[res.request_id]
            if res.status != "ok" or res.path is None:
                result.dropped.append({"shot_id": shot["shot_id"], "reason": "generation_error"})
                continue
            ok_images += 1
            verdict = _inspect(
                gateway,
                image_path=res.path,
                shot=shot,
                product_name=product_name,
                pack=pack,
                char_refs=char_refs,
                character_id=character_id,
            )
            if verdict["drop"] is not None:
                if attempt < max_regen:
                    retry.append(shot)
                else:
                    result.dropped.append({"shot_id": shot["shot_id"], "reason": verdict["drop"]})
                continue
            result.accepted.append(
                _register_image(
                    conn,
                    src=res.path,
                    dest_dir=out_dir,
                    shot=shot,
                    bible=bible,
                    product_id=product_id,
                    result=res,
                    prompt_version=prompt_version,
                    ref_asset_ids=ref_asset_ids,
                    flags=verdict["flags"],
                )
            )
        pending = retry

    order = {s["shot_id"]: i for i, s in enumerate(shots)}
    result.accepted.sort(key=lambda a: order[a.shot_id])
    result.reused.sort(key=lambda a: order[a.shot_id])
    result.actual_cost_vnd = ok_images * raw_image_vnd(cost_cfg, resolution)
    dev = float(cfg.get("cost_deviation_warn", 0.30))
    if result.est_cost_vnd > 0 and abs(result.actual_cost_vnd - result.est_cost_vnd) / result.est_cost_vnd > dev:
        result.warnings.append(
            f"chi phí thật {result.actual_cost_vnd:.0f}đ lệch ước tính {result.est_cost_vnd:.0f}đ quá {dev:.0%}: "
            "cập nhật đơn giá (mục 22.13)"
        )
    return result


# ---------------------------------------------------------------- chạy cả video


def run_pipeline_b(
    conn: sqlite3.Connection,
    *,
    plan_input: dict[str, Any],
    shots: list[dict[str, Any]],
    character_id: str,
    backend: ImageBackend,
    gateway: ModelGateway | None,
    tts: TTSBackend,
    voice_id: str,
    out_root: Path,
    cfg_b: dict[str, Any],
    cfg: dict[str, Any],
    styles: dict[str, Any],
    cost_cfg: dict[str, Any],
    include_review: bool = True,
    has_footage: bool = False,
    now: Any = None,
    sleep: Callable[[float], None] = time.sleep,
    base_dir: Path | None = None,
    lexicon: Any = None,
    music_path: Path | None = None,
) -> dict[str, Any]:
    product_id = str(plan_input["product_id"])
    run_dir = Path(out_root) / str(plan_input["genome_id"])
    bible = load_character(conn, character_id)
    require_approved(bible)

    tts_chars = sum(len(str(s.get("voiceover_vi") or "")) for s in plan_input["slots"])
    matched = {s["shot_id"] for s in shots if _library_match(conn, product_id, bible, s) is not None}
    n_new = len(shots) - len(matched)
    spare = max(0, count_library_images(conn, product_id, bible) - len(matched))
    decision = apply_cost_cap(
        new_images=n_new,
        library_images_available=spare,
        tts_chars=tts_chars,
        cost_cfg=cost_cfg,
        has_footage=has_footage,
    )
    base: dict[str, Any] = {"run_dir": run_dir, "cost": decision, "aigc_label_required": True}
    if decision.action == "cancel":
        return base | {"status": "cancelled", "label": decision.label, "reason": decision.reason}
    if decision.action == "switch_to_pipeline_a":
        return base | {"status": "switch_pipeline_a"}

    forced: dict[str, str] = {}
    if decision.new_images < n_new:  # hạ bậc: thay ảnh mới bằng ảnh thư viện chưa dùng (mục 22.13)
        used = {_library_match(conn, product_id, bible, s)["asset_id"] for s in shots if s["shot_id"] in matched}  # type: ignore[index]
        spare_rows = [
            r
            for r in conn.execute(
                "SELECT * FROM media_assets WHERE product_id = ? AND asset_type = 'ai_image' "
                "AND rights_status = 'owned' ORDER BY asset_id",
                (product_id,),
            ).fetchall()
            if r["asset_id"] not in used
            and json.loads(r["metadata_json"] or "{}").get("character_id") == bible.character_id
            and json.loads(r["metadata_json"] or "{}").get("review_status") == "approved"
        ]
        unmatched = [s for s in shots if s["shot_id"] not in matched]
        for shot, row in zip(unmatched[decision.new_images :], spare_rows, strict=False):
            forced[shot["shot_id"]] = row["asset_id"]

    images = generate_images(
        conn,
        product_id=product_id,
        character_id=character_id,
        shots=shots,
        backend=backend,
        gateway=gateway,
        out_dir=run_dir / "images",
        cfg=cfg_b,
        cost_cfg=cost_cfg,
        sleep=sleep,
        base_dir=base_dir,
        forced_reuse=forced,
    )
    base["images"] = images
    have = {a.shot_id: a for a in [*images.reused, *images.accepted]}
    missing = [s["shot_id"] for s in shots if s["shot_id"] not in have]
    if missing:
        run_dir.mkdir(parents=True, exist_ok=True)
        return base | {"status": "blocked", "violations": [f"shot {m}: không có ảnh hợp lệ" for m in missing]}

    duration = float(cfg_b["motion_clip_duration_sec"])
    for shot in shots:
        img = have[shot["shot_id"]]
        clip_path = render_motion_clip(
            img.path,
            run_dir / "motion" / f"{shot['shot_id']}.mp4",
            motion_id=str(shot["motion_id"]),
            duration_sec=duration,
            cfg=cfg_b,
        )
        register_motion_clip(
            conn,
            asset_id=img.asset_id,
            product_id=product_id,
            clip_path=clip_path,
            role_tags=[str(shot["role"])],
            duration_sec=duration,
            action_vi=str(shot.get("action_vi", "")),
            review_status="review" if img.review else "approved",
            width=int(cfg_b["width"]),
            height=int(cfg_b["height"]),
            fps=float(cfg_b["fps"]),
        )

    res = run_pipeline_a(
        conn,
        plan_input=plan_input,
        out_root=out_root,
        tts=tts,
        voice_id=voice_id,
        gateway=gateway,
        cfg=cfg,
        styles=styles,
        lexicon=lexicon,
        include_review=include_review,
        now=now,
        est_cost_vnd=decision.est_cost_vnd,
        cost_cap_vnd=float(cost_cfg["cost_cap_vnd_per_video"]),
        music_path=music_path,
        pipeline_type="ai_character",
        aigc=True,
    )
    out = base | res
    out["images"] = images
    if out["status"] == "complete" and any(a.review for a in have.values()):
        out["status"] = (
            "needs_review"  # ảnh có cờ g7_review, V2 chưa qualified hoặc nhân vật chưa chắc: người duyệt xem
        )
    return out
