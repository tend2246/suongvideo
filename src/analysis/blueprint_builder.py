"""Dựng Creative Blueprint one_to_one từ một video MAU_HOC (đặc tả mục 8.2, 8.5, 16.2; ANAL-01, PILOT-03).

Model (L5) chỉ viết phần cấu trúc và ý; trường tất định (nguồn, source_eval, target_criteria, claims_excluded)
do code điền. Lời thoại gốc không vào prompt (REF-06); kiểm chép bằng code: so chuỗi âm tiết và embedding E1.
"""

from __future__ import annotations

import json
import math
import re
import sqlite3
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any, Literal

from src.analysis.blueprint_schema import Blueprint, L5Output, SourceEval, TargetCriterion
from src.analysis.blueprint_steps import load_steps, step_menu
from src.evaluation.anti_copy import allow_from_config, first_overlap, scrub_features, source_ngrams
from src.evaluation.eval_config import load_eval_config
from src.evaluation.feature_extractor import cached_features, storyboard_ready, transcript_texts
from src.evaluation.profile import load_core, load_preset
from src.models.gateway import ModelGateway

OK_STATUSES = ("ok", "repaired")
Embedder = Callable[[list[str]], list[list[float]]]

# trường của video_features đưa vào prompt L5 (diễn giải đã lọc chép ở J8a; không có claims, caption, lời thoại)
_SOURCE_FIELDS = (
    "hook_type",
    "hook_dien_giai",
    "lo_san_pham_giay",
    "format",
    "kieu_loi",
    "do_dai_giay",
    "so_canh",
    "asl_giay",
    "cta_type",
    "cta_giay",
    "nhac_gia",
    "nhac_khuyen_mai",
    "chu_tren_man_hinh",
    "video_ai",
    "storyboard",
    "kich_ban_dien_giai",
    "nhac_mood",
)
REWRITE_NOTE = (
    "Lần trả lời trước có câu quá giống nội dung nguồn hoặc không qua kiểm blueprint. "
    "Viết lại toàn bộ bằng cách diễn đạt khác; chỉ mô tả cấu trúc và ý, không viết lời thoại."
)


class BlueprintError(RuntimeError):
    pass


class NotEligible(BlueprintError):
    """Video không được làm nguồn blueprint (mục 8.5, D-032)."""


class StoryboardPending(BlueprintError):
    """Chưa có storyboard (PILOT-03)."""


class CopyDetected(BlueprintError):
    """L5 vẫn chép nguồn hoặc vi phạm QA sau số lần viết lại tối đa."""


@dataclass
class BuildResult:
    video_id: str
    status: Literal["built", "exists", "waiting_storyboard", "ineligible", "failed"]
    blueprint: Blueprint | None = None
    reason: str | None = None


def _words(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.lower()))


def _strings(value: Any) -> Iterable[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from _strings(v)
    elif isinstance(value, list | tuple):
        for v in value:
            yield from _strings(v)


def qa_blueprint(bp: Blueprint) -> list[str]:
    """Blueprint QA (mục 16.2): trả danh sách lỗi, rỗng là đạt."""
    issues: list[str] = []
    if not bp.source_video_ids:
        issues.append("thiếu source_video_ids")
    if not bp.source_eval:
        issues.append("thiếu source_eval")
    for e in bp.source_eval:
        if e.eval_label != "MAU_HOC" and not bp.exploration:
            issues.append(f"nhãn nguồn không hợp lệ: {e.eval_label}")
    narrative = _words(" ".join([*_strings(bp.body.model_dump()), *_strings(bp.cta.model_dump())]))
    for c in bp.claims_excluded:
        phrase = _words(str(c.get("tom_luoc") or ""))
        if phrase and phrase in narrative:
            issues.append("claims_excluded xuất hiện trong body/CTA")
    return issues


def _cos(a: list[float], b: list[float]) -> float:
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(x * x for x in b))
    return sum(x * y for x, y in zip(a, b, strict=False)) / (na * nb) if na and nb else 0.0


def _source_sentences(sources: list[str]) -> list[str]:
    out: list[str] = []
    for s in sources:
        out.append(s)
        out += [p.strip() for p in re.split(r"[.!?…;\n]+", s) if p.strip()]
    return list(dict.fromkeys(out))


def copy_problems(
    creative: dict[str, Any],
    sources: list[str],
    embedder: Embedder,
    *,
    allow: list[tuple[str, ...]],
    cfg: dict[str, Any],
) -> list[str]:
    """Câu của blueprint chép nguồn: trùng ≥ N âm tiết liên tiếp, hoặc embedding giống ≥ ngưỡng. Trả lý do (không nêu
    đoạn trùng vì đó là lời thoại nguồn)."""
    if not sources:
        return []
    n = int(cfg["anti_copy"]["max_verbatim_words"])
    bp_cfg = cfg["blueprint"]
    texts = list(dict.fromkeys(s for s in _strings(creative) if s.strip()))
    src = source_ngrams(sources, n, allow)
    problems = [f"verbatim:{i}" for i, t in enumerate(texts) if first_overlap(t, src, n, allow)]
    min_syl = int(bp_cfg["min_sentence_syllables"])
    cand = [t for t in texts if len(re.findall(r"\w+", t)) >= min_syl]
    sents = _source_sentences(sources)
    if cand and sents:
        vecs = embedder(cand + sents)
        cv, sv = vecs[: len(cand)], vecs[len(cand) :]
        limit = float(bp_cfg["copy_similarity_max"])
        problems += [f"embedding:{i}" for i, v in enumerate(cv) if any(_cos(v, s) >= limit for s in sv)]
    return problems


def _latest_eval(conn: sqlite3.Connection, video_id: str) -> sqlite3.Row | None:
    row: sqlite3.Row | None = conn.execute(
        "SELECT * FROM video_evals WHERE video_id = ? AND subject_type = 'scraped' "
        "ORDER BY scored_at DESC, rowid DESC LIMIT 1",
        (video_id,),
    ).fetchone()
    return row


def _target_criteria(conn: sqlite3.Connection, ev: sqlite3.Row, min_weight: float) -> list[TargetCriterion]:
    prof = conn.execute(
        "SELECT preset, criteria_json FROM eval_profiles WHERE profile_id = ? AND version = ?",
        (ev["profile_id"], ev["profile_version"]),
    ).fetchone()
    if prof is None:
        raise BlueprintError(f"thiếu eval_profile {ev['profile_id']}@{ev['profile_version']}")
    anchors = {c["id"]: c.get("anchors") for c in load_core()["criteria"]}
    anchors |= {c["id"]: c.get("anchors") for c in (load_preset(prof["preset"]).get("extra_criteria") or [])}
    out: list[TargetCriterion] = []
    for c in json.loads(prof["criteria_json"]):
        if float(c["weight"]) >= min_weight:
            level2 = (anchors.get(c["id"]) or {}).get("2")
            out.append(TargetCriterion(id=c["id"], weight=float(c["weight"]), how_to_reach_level_2=level2))
    return out


def _claims_excluded(conn: sqlite3.Connection, product_id: str, features: dict[str, Any]) -> list[dict[str, Any]]:
    """Claim của video nguồn không có claim cùng loại đã verified ở D5 → chưa xác minh ở G-3 (S-021)."""
    verified = {
        r["claim_type"]
        for r in conn.execute(
            "SELECT claim_type FROM product_claims WHERE product_id = ? AND verification_status = 'verified'",
            (product_id,),
        )
    }
    return [
        {"tom_luoc": c.get("tom_luoc"), "claim_type": c.get("claim_type"), "reason": "unverified_g3"}
        for c in features.get("claims") or []
        if c.get("claim_type") not in verified
    ]


def _existing(
    conn: sqlite3.Connection, video_id: str, product_id: str, ev: sqlite3.Row
) -> tuple[Blueprint | None, int]:
    rows = conn.execute(
        "SELECT blueprint_json, version FROM creative_blueprints WHERE blueprint_mode = 'one_to_one' "
        "AND product_id = ? AND source_video_ids_json = ? ORDER BY version DESC",
        (product_id, json.dumps([video_id])),
    ).fetchall()
    for r in rows:
        bp = Blueprint.model_validate_json(r["blueprint_json"])
        se = bp.source_eval[0]
        if se.profile_id == ev["profile_id"] and se.profile_version == ev["profile_version"]:
            return bp, int(r["version"])
    return None, int(rows[0]["version"]) if rows else 0


def _build(
    conn: sqlite3.Connection,
    gateway: ModelGateway,
    video_id: str,
    product_id: str,
    embedder: Embedder | None,
    sequence: list[str] | None = None,
) -> tuple[Blueprint, bool]:
    cfg = load_eval_config()
    bp_cfg = cfg["blueprint"]
    ev = _latest_eval(conn, video_id)
    if ev is None:
        raise NotEligible(f"{video_id}: chưa có phiếu chấm J8b")
    if ev["eval_label"] != "MAU_HOC":
        raise NotEligible(f"{video_id}: nhãn {ev['eval_label']} không làm nguồn one_to_one (mục 8.5)")
    video = conn.execute(
        "SELECT duration_sec, category_id, trend_label FROM discovered_videos WHERE video_id = ?", (video_id,)
    ).fetchone()
    min_dur = float(bp_cfg["min_source_duration_sec"])
    if video is not None and video["duration_sec"] is not None and float(video["duration_sec"]) < min_dur:
        raise NotEligible(f"{video_id}: dưới {min_dur:g} giây không làm blueprint (D-032)")
    product = conn.execute("SELECT * FROM products WHERE product_id = ?", (product_id,)).fetchone()
    if product is None:
        raise BlueprintError(f"sản phẩm {product_id} chưa có trong products")
    existing, last_version = _existing(conn, video_id, product_id, ev)
    if existing is not None:
        return existing, False
    if not storyboard_ready(conn, video_id):
        raise StoryboardPending(f"{video_id}: chưa có storyboard (PILOT-03)")
    features = cached_features(conn, video_id, str(cfg["j8a"]["schema_version"])) or {}
    sources = transcript_texts(conn, video_id)
    allow = allow_from_config(conn, cfg)
    # lọc lại chép trước khi vào prompt L5: không tin hoàn toàn bước lọc ở J8a (REF-06)
    safe_features, _ = scrub_features(features, sources, int(cfg["anti_copy"]["max_verbatim_words"]), allow)

    target = _target_criteria(conn, ev, float(bp_cfg["strong_weight_min"]))
    scores = json.loads(ev["scores_json"])
    se = SourceEval(
        video_id=video_id,
        eval_label=ev["eval_label"],
        trend_label=video["trend_label"] if video is not None else None,
        cqi=ev["cqi"],
        profile_id=ev["profile_id"],
        profile_version=ev["profile_version"],
        paid_reference=bool(ev["paid_reference"]),
        strong_criteria=[k for k, v in scores.items() if v.get("score") == 2],
    )
    excluded = _claims_excluded(conn, product_id, features)
    variables: dict[str, Any] = {
        "product": json.dumps(
            {
                "ten": product["product_name"],
                "danh_muc": json.loads(product["category_path_json"] or "[]"),
                "ho_so": json.loads(product["product_profile_json"] or "{}"),
            },
            ensure_ascii=False,
        ),
        "source_features": json.dumps(
            {k: safe_features.get(k) for k in _SOURCE_FIELDS if safe_features.get(k) not in (None, [], "")},
            ensure_ascii=False,
        ),
        "target_criteria": json.dumps([t.model_dump() for t in target], ensure_ascii=False),
        "steps": step_menu(),
        "hooks": list(load_steps()["hooks"]),
        "sequence": sequence or [],
        "rewrite_note": "",
    }
    embed: Embedder = embedder or (lambda texts: gateway.embed(texts))
    version = last_version + 1
    for attempt in range(int(bp_cfg["max_rewrites"]) + 1):
        if attempt:
            variables["rewrite_note"] = REWRITE_NOTE
        res = gateway.json("L5", L5Output, variables, subject_ref=video_id)
        if res.status not in OK_STATUSES or res.output is None:
            raise BlueprintError(f"{video_id}: L5 {res.status}")
        creative = L5Output.model_validate(res.output)
        if sequence:  # trình tự đo từ video nguồn là trường tất định, không để model đổi
            creative.body.sequence = list(sequence)
        bp = Blueprint(
            **creative.model_dump(),
            blueprint_id=f"BP1_{video_id}" + (f"_v{version}" if version > 1 else ""),
            product_id=product_id,
            source_video_ids=[video_id],
            category_id=video["category_id"] if video is not None else None,
            source_eval=[se],
            target_criteria=target,
            claims_excluded=excluded,
            profile_status=ev["profile_status"],
            paid_reference=se.paid_reference,
        )
        problems = qa_blueprint(bp) + copy_problems(creative.model_dump(), sources, embed, allow=allow, cfg=cfg)
        if not problems:
            _store(conn, bp, version)
            return bp, True
    raise CopyDetected(f"{video_id}: L5 vẫn chép nguồn hoặc không qua QA sau {bp_cfg['max_rewrites']} lần viết lại")


def _store(conn: sqlite3.Connection, bp: Blueprint, version: int) -> None:
    conn.execute(
        "INSERT INTO creative_blueprints (blueprint_id, product_id, format_family, recommended_pipeline, "
        "source_video_ids_json, category_id, source_eval_json, profile_status, exploration, paid_reference, "
        "blueprint_mode, blueprint_json, version) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            bp.blueprint_id,
            bp.product_id,
            bp.format_family,
            bp.recommended_pipeline,
            json.dumps(bp.source_video_ids),
            bp.category_id,
            json.dumps([e.model_dump() for e in bp.source_eval], ensure_ascii=False),
            bp.profile_status,
            int(bp.exploration),
            int(bp.paid_reference),
            bp.blueprint_mode,
            bp.model_dump_json(),
            version,
        ),
    )
    conn.commit()


def build_blueprint(
    conn: sqlite3.Connection,
    gateway: ModelGateway,
    video_id: str,
    product_id: str,
    *,
    embedder: Embedder | None = None,
    sequence: list[str] | None = None,
) -> Blueprint:
    """Một blueprint one_to_one cho một video MAU_HOC. Đã có blueprint cùng phiên bản hồ sơ → trả lại, không gọi L5.
    `sequence`: trình tự ý đã lấy từ lời có mốc giây của video nguồn; không có thì L5 tự đọc từ storyboard."""
    return _build(conn, gateway, video_id, product_id, embedder, sequence)[0]


def build_pilot_blueprints(
    conn: sqlite3.Connection,
    gateway: ModelGateway,
    product_id: str,
    *,
    embedder: Embedder | None = None,
) -> list[BuildResult]:
    """Mỗi video MAU_HOC một blueprint (mục 8.5 điều 2). Thứ tự (D-032 b): video creator trước tài khoản
    shop/thương hiệu, trong cùng nhóm theo CQI giảm dần. Lỗi từng video không dừng lô."""
    rows = conn.execute(
        "SELECT e.video_id, e.cqi, COALESCE(v.is_brand_official, 0) AS brand FROM video_evals e "
        "JOIN discovered_videos v ON v.video_id = e.video_id WHERE e.subject_type = 'scraped' AND e.rowid = "
        "(SELECT e2.rowid FROM video_evals e2 WHERE e2.video_id = e.video_id AND e2.subject_type = 'scraped' "
        "ORDER BY e2.scored_at DESC, e2.rowid DESC LIMIT 1) AND e.eval_label = 'MAU_HOC' "
        "ORDER BY brand ASC, e.cqi DESC, e.video_id"
    ).fetchall()
    results: list[BuildResult] = []
    for r in rows:
        vid = r["video_id"]
        try:
            bp, created = _build(conn, gateway, vid, product_id, embedder)
            results.append(BuildResult(vid, "built" if created else "exists", bp))
        except StoryboardPending as e:
            results.append(BuildResult(vid, "waiting_storyboard", reason=str(e)))
        except NotEligible as e:
            results.append(BuildResult(vid, "ineligible", reason=str(e)))
        except Exception as e:
            results.append(BuildResult(vid, "failed", reason=f"{type(e).__name__}: {e}"))
    return results
