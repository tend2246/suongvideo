"""J0 – khởi tạo run, kiểm ngân sách, run_manifest (mục 5.9, 5.10); chạy pilot chế độ A không mạng (T3).

Chuỗi pilot: J0 → J1 → J2A (CSV đã xuất từ FastMoss) → J3 → J4 → J5 → nhãn (REPOST/WATCH) → Top Trend.
J6 (TrendScore theo nhóm so sánh), J8a, J8b ở task sau.
"""

from __future__ import annotations

import csv
import hashlib
import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from src.discovery.category_profiler import build_product_context, load_category_profile
from src.discovery.collector import check_pilot_product, load_pilot_videos
from src.discovery.deduplicator import cluster_reup, upsert_video
from src.discovery.hard_filter import hard_filter
from src.discovery.metrics import compute_metrics, label_trend, save_snapshot
from src.discovery.relevance_ranker import classify_relevance
from src.discovery.scoring_config import load_trend_scoring
from src.discovery.sources import REPO_ROOT
from src.discovery.timeutil import utc_now_iso
from src.discovery.trend_labeler import build_product_shortlist, build_top_trend

DEFAULT_OUT_ROOT = REPO_ROOT / "data" / "discovery" / "runs"
DEFAULT_DATA_DIR = REPO_ROOT / "data" / "input"
CONFIG_FILES = ["trend_scoring.yaml", "discovery_sources.yaml", "budget.yaml", "models.yaml"]

COUNT_KEYS = [
    "candidates",
    "after_dedup",
    "after_filter",
    "repost",
    "top_trend",
    "watch",
    "deep_analyzed",
    "control_sample",
    "evaluated",
    "mau_hoc",
    "loai_cong",
]


def configs_hash(root: Path = REPO_ROOT / "configs") -> str:
    h = hashlib.sha256()
    for name in CONFIG_FILES:
        path = root / name
        if path.is_file():
            h.update(name.encode())
            h.update(path.read_bytes())
    for path in sorted((root / "category_profiles").glob("*.yaml")):
        h.update(path.name.encode())
        h.update(path.read_bytes())
    return h.hexdigest()[:16]


def _write_cost_report(run_dir: Path, manifest: dict[str, Any]) -> None:
    """Báo cáo chi phí của run (mục 5.10). Pilot đọc CSV đã có: 0 credit, 0 lệnh gọi."""
    credits = sum(int(s.get("credits") or 0) for s in manifest["sources"])
    calls = sum(int(s.get("calls") or 0) for s in manifest["sources"])
    report = {
        "run_id": manifest["run_id"],
        "credit_estimate": manifest.get("credit_estimate"),
        "credits_used": credits,
        "calls": calls,
        "sources": manifest["sources"],
        "balance_before": None,  # pilot không gọi FastMoss nên không đối soát số dư
        "balance_after": None,
    }
    _write_json(run_dir / f"cost_report_{manifest['run_id']}.json", report)
    md = (
        f"# Báo cáo chi phí run {manifest['run_id']}\n\n"
        f"- Credit ước tính: {report['credit_estimate']}\n- Credit đã dùng: {credits}\n- Lệnh gọi: {calls}\n"
        "- Số dư trước/sau: không đối soát (không gọi FastMoss)\n"
    )
    (run_dir / f"cost_report_{manifest['run_id']}.md").write_text(md, encoding="utf-8")


def validate_run(run_dir: Path, manifest: dict[str, Any], videos: list[dict[str, Any]]) -> list[str]:
    """Kiểm trước khi đánh dấu succeeded (mục 5.10)."""
    problems: list[str] = []
    for v in videos:
        missing = [k for k in ("video_id", "observed_at", "source") if not v.get(k)]
        if missing:
            problems.append(f"video {v.get('video_id')} thiếu {missing}")
    for name in (f"cost_report_{manifest['run_id']}.json", f"cost_report_{manifest['run_id']}.md"):
        if not (run_dir / name).is_file():
            problems.append(f"thiếu {name}")
    required = {"run_id", "mode", "started_at", "status", "targets", "configs_hash", "scoring_version", "counts"}
    if not required <= manifest.keys():
        problems.append(f"manifest thiếu {sorted(required - manifest.keys())}")
    return problems


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str), encoding="utf-8")


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False, default=str) + "\n")


def start_run(
    mode: str,
    targets: dict[str, list[str]],
    *,
    out_root: Path,
    now: datetime,
    ledger_estimate: int,
    daily_budget: float | None,
    cfg_trend: dict[str, Any],
    profiles: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    run_id = f"{now.astimezone(UTC).strftime('%Y%m%dT%H%M%SZ')}_{mode}"
    warnings: list[str] = []
    if daily_budget is None:
        warnings.append("daily_budget_unknown: chưa đủ số liệu ngân sách ngày (mục 22.12)")
    elif ledger_estimate > daily_budget:
        warnings.append(f"credit_estimate_over_daily_budget: {ledger_estimate} > {daily_budget:.2f}")
    manifest: dict[str, Any] = {
        "run_id": run_id,
        "mode": mode,
        "started_at": utc_now_iso(now),
        "ended_at": None,
        "status": "running",
        "targets": {"product_ids": targets.get("product_ids", []), "category_ids": targets.get("category_ids", [])},
        "configs_hash": configs_hash(),
        "scoring_version": cfg_trend["version"],
        # hồ sơ đánh giá có phiên bản từ T5 (T5); chưa có thì null
        "eval_profile_versions": {
            str(p.get("eval_profile_id")): p.get("eval_profile_version") for p in profiles.values()
        },
        "model_refs": {},
        "model_status": {},
        "credit_estimate": ledger_estimate,
        "sources": [],
        "counts": dict.fromkeys(COUNT_KEYS, 0),
        "degraded": False,
        "warnings": warnings,
    }
    _write_json(Path(out_root) / run_id / "run_manifest.json", manifest)
    return manifest


def finish_run(manifest: dict[str, Any], status: str, counts: dict[str, int], out_root: Path) -> dict[str, Any]:
    manifest["status"] = status
    manifest["ended_at"] = utc_now_iso()
    manifest["counts"].update(counts)
    _write_json(Path(out_root) / manifest["run_id"] / "run_manifest.json", manifest)
    return manifest


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _db_media_fields(conn: sqlite3.Connection, video_id: str) -> dict[str, Any]:
    row = conn.execute(
        "SELECT transcript_text, frame_phashes_json, sound_id, language FROM discovered_videos WHERE video_id = ?",
        (video_id,),
    ).fetchone()
    if row is None:
        return {}
    return {
        "transcript": row["transcript_text"],
        "frame_phashes": row["frame_phashes_json"],
        "sound_id": row["sound_id"],
        "language": row["language"],
    }


def run_pilot(
    conn: sqlite3.Connection,
    *,
    target_product_id: str,
    data_dir: Path = DEFAULT_DATA_DIR,
    out_root: Path = DEFAULT_OUT_ROOT,
    now: datetime | None = None,
) -> dict[str, Any]:
    now = now or datetime.now(UTC)
    observed_at = utc_now_iso(now)
    cfg = load_trend_scoring()
    pilot_cfg = cfg["pilot"]
    data_dir = Path(data_dir)

    # J1
    profile = load_category_profile(str(pilot_cfg["category_id"]))
    products = {r["product_id"]: r for r in _read_csv(data_dir / "pilot_products.csv")}
    fm_rows = {r["product_id"]: r for r in _read_csv(data_dir / "pilot_products_fastmoss.csv")}
    if str(target_product_id) not in products:
        raise ValueError(f"sản phẩm {target_product_id} không có trong pilot_products.csv")
    peers = [float(r["gia_tu_dong"]) for r in fm_rows.values() if r.get("gia_tu_dong")]

    # J0: pilot đọc CSV đã có, 0 credit
    manifest = start_run(
        "A",
        {"product_ids": [str(target_product_id)], "category_ids": [str(profile["category_id"])]},
        out_root=out_root,
        now=now,
        ledger_estimate=0,
        daily_budget=None,
        cfg_trend=cfg,
        profiles={str(profile["category_id"]): profile},
    )
    run_dir = Path(out_root) / manifest["run_id"]
    context = build_product_context(
        products[str(target_product_id)], fm_rows.get(str(target_product_id)), profile, peers, cfg
    )
    _write_json(run_dir / "category_profile.json", profile)
    _write_json(run_dir / "product_context.json", context)

    # J2A
    csv_path = data_dir / "pilot_videos_fastmoss.csv"
    pairs = load_pilot_videos(csv_path, str(target_product_id), observed_at, raw_ref=str(csv_path))
    target_snaps = [s for r, s in pairs if str(target_product_id) in r["product_ids"]]
    pilot_check = check_pilot_product(target_snaps, int(pilot_cfg["min_videos_90d"]))
    if not pilot_check["ok"]:
        manifest["warnings"].append(f"pilot_product_lt_min_videos: {pilot_check}")
    manifest["sources"].append(
        {"name": "pilot_csv", "status": "ok", "calls": 0, "credits": 0, "errors": 0, "path": str(csv_path)}
    )
    _write_jsonl(run_dir / "candidates_A.jsonl", [r for r, _ in pairs])

    # J3: khử trùng theo video_id rồi gom cụm reup
    for rec, snap in pairs:
        upsert_video(conn, rec)
        save_snapshot(conn, snap, discovery_run_id=manifest["run_id"])
    unique: dict[str, tuple[dict[str, Any], dict[str, Any]]] = {}
    for rec, snap in pairs:
        unique.setdefault(str(rec["video_id"]), (rec, snap))
    l3_of = {pid: (row.get("category_l3_id") or None) for pid, row in fm_rows.items()}
    records = []
    for rec, _ in unique.values():
        l3 = {l3_of.get(str(p)) for p in rec["product_ids"]} - {None}
        # danh mục cấp 3 của sản phẩm (pilot_products_fastmoss.csv); nhiều hoặc thiếu → None (không đoán)
        records.append(dict(rec, category_id=next(iter(l3)) if len(l3) == 1 else None))
    # transcript_text, frame_phashes_json chỉ dùng cho J3 (D-014, mục 17.6): đưa vào cluster_reup, không ghi ra artifact
    j3_inputs = [dict(rec, **_db_media_fields(conn, str(rec["video_id"]))) for rec in records]
    if any(r.get("transcript") for r in j3_inputs):
        manifest["warnings"].append("j3_transcript_similarity_not_run: cần E1 qua Model Gateway (chạy thật)")
    clusters = cluster_reup(j3_inputs, cfg)
    del j3_inputs
    _write_jsonl(run_dir / "videos_dedup.jsonl", records)
    _write_json(run_dir / "clusters.json", clusters["clusters"])

    # J4
    items = [{"record": r, "snapshot": unique[str(r["video_id"])][1]} for r in records]
    kept, filter_log = hard_filter(items, mode="pilot", profile=profile, cfg_trend=cfg, now=now)
    _write_json(run_dir / "filter_log.json", filter_log)
    _write_jsonl(run_dir / "videos_filtered.jsonl", [i["record"] for i in kept])
    kept_ids = {str(i["record"]["video_id"]) for i in kept}

    # J5 + nhãn + relevance
    metrics_rows: list[dict[str, Any]] = []
    videos: list[dict[str, Any]] = []
    for rec in records:
        vid = str(rec["video_id"])
        snap = unique[vid][1]
        m = compute_metrics(
            [snap], posted_at=rec.get("posted_at"), now=now, followers=rec.get("follower_count"), cfg_trend=cfg
        )
        info = clusters["by_video"].get(vid)
        label = label_trend(m, info, ad_flag=rec.get("is_ad"), cfg_trend=cfg)
        rel_class, rel_score = classify_relevance(rec, str(target_product_id), cfg)
        m.update({"trend_label": label, "relevance_class": rel_class})
        metrics_rows.append(m)
        videos.append(
            {
                "video_id": vid,
                "observed_at": snap["observed_at"],
                "source": rec["provider_name"],
                "product_id": rec["product_ids"][0] if rec["product_ids"] else None,
                "relevance_class": rel_class,
                "trend_label": label,
                "kept": vid in kept_ids,
                "gmv": snap.get("gmv"),
                "vel_G": m.get("vel_G"),
                "conf_flag": m.get("conf_flag"),
                "is_ad": rec.get("is_ad"),
                "is_brand_official": rec.get("is_brand_official"),
                "canonical_url": rec.get("canonical_url"),
            }
        )
        conn.execute(
            "UPDATE discovered_videos SET relevance_class = ?, relevance_score = ?, trend_label = ?, "
            "duplicate_cluster_id = ?, is_original = ?, bao_hoa = ? WHERE video_id = ?",
            (
                rel_class,
                rel_score,
                label,
                info["cluster_id"] if info else None,
                int(info["is_original"]) if info else 1,
                int(info["bao_hoa"]) if info else 0,
                vid,
            ),
        )
    conn.commit()
    _write_jsonl(run_dir / "snapshots.jsonl", [s for _, s in unique.values()])
    _write_jsonl(run_dir / "metrics.jsonl", metrics_rows)

    shortlist = build_product_shortlist(videos, int(pilot_cfg["product_shortlist_k"]))
    _write_json(run_dir / f"shortlist_product_{target_product_id}.json", shortlist)
    top = build_top_trend(videos, len(videos))

    counts = {
        "candidates": len(pairs),
        "after_dedup": len(records),
        "after_filter": len(kept),
        "repost": sum(1 for v in videos if v["trend_label"] == "REPOST"),
        "top_trend": len(top),
        "watch": sum(1 for v in videos if v["trend_label"] == "WATCH" and v["kept"]),
    }
    manifest["shortlist_product"] = len(shortlist)
    manifest["label_counts"] = {
        lab: sum(1 for v in videos if v["trend_label"] == lab) for lab in sorted({v["trend_label"] for v in videos})
    }
    _write_cost_report(run_dir, manifest)
    problems = validate_run(run_dir, manifest, videos)
    if problems:
        manifest["warnings"].extend(problems)
        return finish_run(manifest, "failed", counts, out_root)
    return finish_run(manifest, "succeeded", counts, out_root)
