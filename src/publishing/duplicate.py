"""Kiểm tra chống chép và trùng lặp trước hàng chờ (đặc tả mục 17.6, 16.5; REF-05, PUB-03; D-014, D-054).

Năm phép so: asset `reference_only` (chặn cứng); lời giống video gốc (embedding E1); khung hình trùng pHash với video
gốc; giống video đã đăng của mình cùng sản phẩm; quá số video từ cùng video gốc trên một kênh. Thiếu dữ liệu để so
thì `unverified` và vẫn chặn (không đoán). Báo cáo không chứa lời thoại hay mã băm của video gốc (D-014).
"""

from __future__ import annotations

import json
import sqlite3
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from src.analysis.blueprint_builder import _cos, _source_sentences
from src.analysis.media_tools import hamming
from src.core.schemas import PRODUCTION_RIGHTS
from src.evaluation.feature_extractor import transcript_texts

Embedder = Callable[[list[str]], list[list[float]]]
REF_CACHE_MARK = "data/reference_cache"
HARD_REASONS = {"reference_only_asset", "source_text_similar", "source_frame_hash", "own_video_similar",
                "same_source_channel_limit"}  # fmt: skip


@dataclass
class DuplicateReport:
    status: Literal["clean", "blocked", "unverified"]
    reasons: list[str] = field(default_factory=list)
    checks: dict[str, Any] = field(default_factory=dict)
    evolution_hint: str | None = None

    @property
    def blocked(self) -> bool:
        return self.status != "clean"

    def to_json(self) -> str:
        return json.dumps(
            {
                "status": self.status,
                "reasons": self.reasons,
                "checks": self.checks,
                "evolution_hint": self.evolution_hint,
            },
            ensure_ascii=False,
        )


def edit_plan_texts(edit_plan: dict[str, Any]) -> list[str]:
    return [
        str(s.get("voiceover_vi")).strip()
        for s in edit_plan.get("slots", [])
        if str(s.get("voiceover_vi") or "").strip()
    ]


def source_video_ids(conn: sqlite3.Connection, variant_code: str) -> list[str]:
    row = conn.execute(
        "SELECT g.seed_blueprint_ids_json FROM production_runs r JOIN creative_genomes g ON g.genome_id = r.genome_id "
        "WHERE r.variant_code = ?",
        (variant_code,),
    ).fetchone()
    ids: list[str] = []
    for bp in json.loads(row[0] or "[]") if row else []:
        b = conn.execute(
            "SELECT source_video_ids_json FROM creative_blueprints WHERE blueprint_id = ?", (bp,)
        ).fetchone()
        for v in json.loads(b[0] or "[]") if b else []:
            if v not in ids:
                ids.append(str(v))
    return ids


def _reference_only(conn: sqlite3.Connection, edit_plan: dict[str, Any]) -> list[str]:
    """Asset trong edit plan không thuộc quyền production, nằm trong reference_cache, hoặc không tra được (chặn)."""
    bad: list[str] = []
    for slot in edit_plan.get("slots", []):
        clip_ids = [*(slot.get("clip_ids") or []), *(slot.get("fallback_clip_ids") or [])]
        for cid in clip_ids:
            row = conn.execute(
                "SELECT c.file_path AS clip_path, a.file_path AS asset_path, a.rights_status FROM clips c "
                "LEFT JOIN media_assets a ON a.asset_id = c.asset_id WHERE c.clip_id = ?",
                (cid,),
            ).fetchone()
            paths = f"{row['clip_path'] or ''} {row['asset_path'] or ''}" if row else ""
            if (
                row is None
                or row["rights_status"] not in PRODUCTION_RIGHTS
                or REF_CACHE_MARK in paths.replace("\\", "/")
            ):
                bad.append(str(cid))
        for aid in slot.get("visual_asset_ids", []) or []:
            arow = conn.execute(
                "SELECT file_path, rights_status FROM media_assets WHERE asset_id = ?", (aid,)
            ).fetchone()
            if (
                arow is None
                or arow["rights_status"] not in PRODUCTION_RIGHTS
                or REF_CACHE_MARK in str(arow["file_path"] or "").replace("\\", "/")
            ):
                bad.append(str(aid))
    return list(dict.fromkeys(bad))


def _max_cos(embedder: Embedder, mine: list[str], others: list[str]) -> float:
    vecs = embedder(mine + others)
    a, b = vecs[: len(mine)], vecs[len(mine) :]
    return max((_cos(x, y) for x in a for y in b), default=0.0)


def _phash_list(raw: Any) -> list[str]:
    try:
        data = json.loads(raw) if isinstance(raw, str) else raw
    except json.JSONDecodeError:
        return []
    out: list[str] = []
    for item in data or []:
        h = item.get("phash") if isinstance(item, dict) else item
        if h:
            out.append(str(h))
    return out


def _mean_nearest(mine: list[str], other: list[str]) -> float | None:
    if not mine or not other:
        return None
    return sum(min(hamming(a, b) for b in other) for a in mine) / len(mine)


def similar_queued_items(
    conn: sqlite3.Connection,
    *,
    run_id: str,
    product_id: str,
    fingerprint: dict[str, Any],
    embedder: Embedder | None,
    cfg: dict[str, Any],
) -> list[str]:
    """publish_id của các mục `queued` cùng sản phẩm mà video này giống (cùng phép so với video đã đăng).

    Mục 17.6 chỉ chặn khi giống video ĐÃ ĐĂNG, nên danh sách này không chặn enqueue; `build_package` dùng nó để
    chặn khi một trong hai video đã ra khỏi hệ thống. Không so được thì tính là giống (không đoán)."""
    dcfg = cfg["duplicate"]
    lines, hashes = fingerprint.get("lines") or [], fingerprint.get("phashes") or []
    out: list[str] = []
    for r in conn.execute(
        "SELECT publish_id, duplicate_check_json FROM publish_items "
        "WHERE status = 'queued' AND product_id = ? AND production_run_id != ?",
        (product_id, run_id),
    ).fetchall():
        fp = json.loads(r["duplicate_check_json"] or "{}").get("fingerprint")
        if not fp or not fp.get("lines") or not lines or embedder is None:
            out.append(str(r["publish_id"]))
            continue
        avg = _mean_nearest(hashes, fp.get("phashes") or [])
        if avg is not None and avg > float(dcfg["own_avg_hash_hamming_max"]):
            continue
        try:
            similar = avg is None or _max_cos(embedder, lines, fp["lines"]) >= float(dcfg["own_text_similarity_max"])
        except Exception:
            similar = True
        if similar:
            out.append(str(r["publish_id"]))
    return out


def check_duplicates(
    conn: sqlite3.Connection,
    *,
    variant_code: str,
    channel_id: str,
    video_path: Path,
    edit_plan: dict[str, Any],
    embedder: Embedder | None,
    media: Any,
    cfg: dict[str, Any],
    now: datetime | None = None,
) -> DuplicateReport:
    dcfg = cfg["duplicate"]
    now = now or datetime.now(UTC)
    reasons: list[str] = []
    checks: dict[str, Any] = {}
    lines = edit_plan_texts(edit_plan)

    bad_assets = _reference_only(conn, edit_plan)
    checks["reference_only_assets"] = len(bad_assets)
    if bad_assets:
        reasons.append("reference_only_asset")

    with tempfile.TemporaryDirectory() as tmp:
        frames = media.extract_frames(video_path, Path(tmp), int(dcfg["frames_for_check"]))
        mine_hashes = [str(media.phash(f["path"])) for f in frames]
    checks["fingerprint"] = {"lines": lines, "phashes": mine_hashes}

    sources = source_video_ids(conn, variant_code)
    checks["source_videos"] = len(sources)
    src_texts: list[str] = []
    src_hashes: list[str] = []
    for vid in sources:
        src_texts += transcript_texts(conn, vid)
        row = conn.execute("SELECT frame_phashes_json FROM discovered_videos WHERE video_id = ?", (vid,)).fetchone()
        src_hashes += _phash_list(row["frame_phashes_json"]) if row and row["frame_phashes_json"] else []

    # lời giống video gốc
    sents = _source_sentences(src_texts)
    if not sents:
        reasons.append("source_text_missing")
    elif embedder is None:
        reasons.append("embedder_unavailable")
    elif lines:
        try:
            best = _max_cos(embedder, lines, sents)
        except Exception:
            reasons.append("embedder_unavailable")
        else:
            checks["source_text_max_similarity"] = round(best, 4)
            if best >= float(dcfg["text_similarity_max"]):
                reasons.append("source_text_similar")

    # khung hình trùng mã băm
    if not src_hashes:
        reasons.append("source_frames_missing")
    elif not mine_hashes:
        reasons.append("own_frames_missing")
    else:
        dist = min(hamming(a, b) for a in mine_hashes for b in src_hashes)
        checks["source_frame_min_hamming"] = dist
        if dist <= int(dcfg["phash_hamming_max"]):
            reasons.append("source_frame_hash")

    # giống video đã đăng của mình, cùng sản phẩm
    product = conn.execute("SELECT product_id FROM production_runs WHERE variant_code = ?", (variant_code,)).fetchone()
    own_hit = False
    rows = []
    if product is not None:
        rows = conn.execute(
            "SELECT p.duplicate_check_json FROM publish_items p "
            "JOIN production_runs r ON r.run_id = p.production_run_id "
            "WHERE p.status = 'posted' AND p.product_id = ? AND r.variant_code != ?",
            (product["product_id"], variant_code),
        ).fetchall()
    if rows and (embedder is None or not lines):
        reasons.append("own_check_unverified")
    else:
        for r in rows:
            stored = json.loads(r[0] or "{}")
            fp = stored.get("fingerprint") or (stored.get("checks") or {}).get("fingerprint")
            if not fp or not fp.get("lines"):
                reasons.append("own_check_unverified")
                continue
            assert embedder is not None
            try:
                text_sim = _max_cos(embedder, lines, fp["lines"])
            except Exception:
                reasons.append("own_check_unverified")
                continue
            avg = _mean_nearest(mine_hashes, fp.get("phashes") or [])
            if (
                text_sim >= float(dcfg["own_text_similarity_max"])
                and avg is not None
                and avg <= float(dcfg["own_avg_hash_hamming_max"])
            ):
                own_hit = True
    checks["own_video_similar"] = own_hit
    if own_hit:
        reasons.append("own_video_similar")

    # trên cùng một kênh: quá số video từ cùng video gốc
    limit = dcfg["same_source_per_channel"]
    since = (now - timedelta(days=int(limit["days"]))).strftime("%Y-%m-%d %H:%M:%S")
    count = 0
    if sources:
        marks = ",".join("?" * len(sources))
        count = conn.execute(
            f"SELECT COUNT(*) FROM publish_items p JOIN production_runs r ON r.run_id = p.production_run_id "
            f"WHERE p.channel_id = ? AND p.source_video_id IN ({marks}) AND p.status IN ('queued', 'posted') "
            f"AND r.variant_code != ? AND COALESCE(p.posted_at, p.created_at) >= ?",
            (channel_id, *sources, variant_code, since),
        ).fetchone()[0]
    checks["same_source_on_channel"] = count
    if count >= int(limit["max"]):
        reasons.append("same_source_channel_limit")

    hard = [r for r in reasons if r in HARD_REASONS]
    status: Literal["clean", "blocked", "unverified"] = "blocked" if hard else ("unverified" if reasons else "clean")
    return DuplicateReport(status, list(dict.fromkeys(reasons)), checks, "mutation_L2_or_higher" if hard else None)
