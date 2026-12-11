"""Báo cáo pilot và báo cáo chi phí (đặc tả mục 2.6, 22.14, 23.1 DoD, 21 nhóm 15 và 17).

Số liệu đến từ DB của lần chạy. Mục chưa có dữ liệu (số liệu sau đăng D3/D4, chi phí thật) ghi "chờ chạy thật" hoặc
"chờ dữ liệu", không ước đoán. Lần chạy thử (`mode = dry_run`) ghi rõ mọi số liệu là DỮ LIỆU GIẢ.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from src.pilot.runner import PipelineResult, write_json

WAIT_REAL = "chờ chạy thật"
WAIT_DATA = "chờ dữ liệu (D3/D4, T11)"


def _count(conn: sqlite3.Connection, sql: str, *args: Any) -> int:
    return int(conn.execute(sql, args).fetchone()[0])


def _reference_only_in_plans(conn: sqlite3.Connection) -> int:
    """Số video có clip thuộc asset `reference_only` trong edit plan đã ghi (phải bằng 0, PILOT-02)."""
    bad = 0
    for r in conn.execute("SELECT edit_plan_path FROM production_runs WHERE edit_plan_path IS NOT NULL"):
        path = Path(r["edit_plan_path"])
        if not path.is_file():
            continue
        plan = json.loads(path.read_text(encoding="utf-8"))
        clips = [
            c for s in plan.get("slots", []) for c in [*(s.get("clip_ids") or []), *(s.get("fallback_clip_ids") or [])]
        ]
        if (
            clips
            and conn.execute(
                "SELECT 1 FROM clips c JOIN media_assets a ON a.asset_id = c.asset_id WHERE a.rights_status = "
                f"'reference_only' AND c.clip_id IN ({','.join('?' * len(clips))}) LIMIT 1",
                clips,
            ).fetchone()
        ):
            bad += 1
    return bad


def cost_report(conn: sqlite3.Connection, *, month: str | None = None, product_id: str | None = None) -> dict[str, Any]:
    """Chi phí đã ghi: model (cost_usd), credit FastMoss của lần chạy (nếu có), TTS/ảnh ước tính theo từng video."""
    where = ""
    args: tuple[str, ...] = ()
    if month:
        where, args = " WHERE substr(created_at, 1, 7) = ?", (month,)
    by_task = {
        r["task_id"]: {"calls": r["n"], "cost_usd": round(r["c"] or 0.0, 6)}
        for r in conn.execute(
            f"SELECT task_id, COUNT(*) AS n, SUM(cost_usd) AS c FROM model_calls{where} GROUP BY task_id", args
        )
    }
    total_usd = round(sum(v["cost_usd"] for v in by_task.values()), 6)
    return {
        "month": month,
        "model_calls": by_task,
        "model_cost_usd": total_usd,
        "fastmoss_credits": None,
        "fastmoss_note": "chưa đo: pilot đọc CSV đã có, không gọi FastMoss; credit thật xem `source probe`",
        "product_id": product_id,
    }


def build_report(res: PipelineResult, conn: sqlite3.Connection, *, mode: str, cache_dirs: list[Path]) -> dict[str, Any]:
    fake = mode == "dry_run"
    leftovers = [str(p) for d in cache_dirs if d.exists() for p in d.iterdir()]
    fetched = res.reference.get("fetched", [])
    undeleted = [
        v
        for v in fetched
        if _count(conn, "SELECT COUNT(*) FROM discovered_videos WHERE video_id = ? AND media_deleted_at IS NULL", v)
    ]
    queued = [v for v in res.videos if v.status == "queued"]
    if res.started_at and res.finished_at:
        sec = round((res.finished_at - res.started_at).total_seconds(), 1)
        elapsed: Any = {"giay": sec, "ghi_chu": "đo của lần chạy thử, không phải thời gian thật" if fake else None}
    else:
        elapsed = WAIT_REAL
    ref_only = _reference_only_in_plans(conn)
    rows: list[dict[str, Any]] = []
    for v in res.videos:
        run = (
            conn.execute("SELECT * FROM production_runs WHERE variant_code = ?", (v.variant_code,)).fetchone()
            if v.variant_code
            else None
        )
        genome = run["genome_id"] if run else None
        rows.append(
            {
                "source_video_id": v.source_video_id,
                "blueprint_id": v.blueprint_id,
                "variant_code": v.variant_code,
                "genome_id": genome,
                "status": v.status,
                "reason": v.reason,
                "pre_publish_label": run["pre_publish_label"] if run else None,
                "cqi": run["cqi"] if run else None,
                "channel_id": v.channel_id,
                "publish_id": v.publish_id,
                "est_cost_vnd": v.est_cost_vnd,
            }
        )
    est = [v.est_cost_vnd for v in res.videos if v.est_cost_vnd is not None]
    report: dict[str, Any] = {
        "mode": mode,
        "data_is_fake": fake,
        "note": "DỮ LIỆU GIẢ: chạy thử không mạng, provider fake, video tải giả (D-034)" if fake else None,
        "product_id": res.product_id,
        "pipeline": res.pipeline,
        "steps": [{"name": s.name, "status": s.status, "detail": s.detail} for s in res.steps],
        "stop_points": res.stop_points,
        "reference": {
            "fetched": len(fetched),
            "blocked": len(res.reference.get("blocked", [])),
            "failed": len(res.reference.get("failed", [])),
            "operator_routed": res.reference.get("operator_queue", []),
            "skipped_daily_cap": len(res.reference.get("skipped_daily_cap", [])),
            "cache_empty": not leftovers,
            "cache_leftovers": leftovers,
            "fetched_without_media_deleted_at": undeleted,
        },
        "labels": {
            lab: sum(1 for g in res.grades if g.label == lab)
            for lab in sorted({g.label for g in res.grades if g.label})
        },
        "blueprints": len(res.videos),
        "videos": rows,
        "queued": len(queued),
        "checks": {
            "reference_only_assets_in_pool_used": ref_only,
            "queued_with_failed_gate": _count(
                conn,
                "SELECT COUNT(*) FROM publish_items p JOIN production_runs r ON r.run_id = p.production_run_id "
                "WHERE p.status = 'queued' AND COALESCE(r.pre_publish_label, '') <> 'DANG'",
            ),
            "every_queued_has_blueprint_genome_channel": all(
                r["blueprint_id"] and r["genome_id"] and r["channel_id"] for r in rows if r["status"] == "queued"
            ),
        },
        "cost": {
            "est_cost_vnd_total": round(sum(est), 2) if est else None,
            "est_cost_vnd_per_video_avg": round(sum(est) / len(est), 2) if est else None,
            "actual_vs_estimate": WAIT_REAL,
            "model": cost_report(conn, product_id=res.product_id),
        },
        "kpi_2_6": {
            "ty_le_duoc_phan_bo_chi_tieu": WAIT_DATA,
            "roi_nhom_pilot": WAIT_DATA,
            "chi_phi_tren_don": WAIT_DATA,
            "ty_le_tot_chuyen_doi": WAIT_DATA,
            "chi_phi_san_xuat_tren_video": (
                {"est_vnd": round(sum(est) / len(est), 2), "ghi_chu": "ước tính, chưa phải chi phí thật"}
                if est
                else None
            ),
            "thoi_gian_link_den_10_video": elapsed,
            "tuan_thu_video_bi_go": WAIT_DATA,
        },
        "waiting_real_run": [
            "reference fetch --live rồi reference analyze --live (S1, V3, L2 thật) trên 10 video",
            "models qualify cho L2, L5, L7, L8, L10, V2, V3, S1",
            "ảnh/footage sản phẩm hợp lệ (Q-010), giọng TTS (Q-004), kênh đăng thật (Q-006)",
            "số liệu D3/D4 sau đăng để tính KPI mục 2.6 (T11)",
        ],
    }
    if fake:
        report["waiting_real_run"].insert(0, "toàn bộ số liệu trong báo cáo này là giả; chạy thật để có số liệu thật")
    return report


def render_markdown(report: dict[str, Any]) -> str:
    ref = report["reference"]
    cache_state = "có" if ref["cache_empty"] else f"KHÔNG – {ref['cache_leftovers']}"
    lines = [f"# Báo cáo pilot – sản phẩm {report['product_id']}", ""]
    if report["data_is_fake"]:
        lines += [f"> **{report['note']}**", ""]
    lines += [
        f"- Chế độ: `{report['mode']}`; Pipeline: `{report['pipeline']}`",
        f"- Video tham khảo: tải {ref['fetched']}, bị chặn {ref['blocked']}, lỗi {ref['failed']}, "
        f"chuyển người vận hành (G29): {len(ref['operator_routed'])}",
        f"- `data/reference_cache/` rỗng sau lô: {cache_state}",
        f"- Nhãn video tham khảo: {report['labels']}",
        f"- Blueprint one_to_one: {report['blueprints']}; vào hàng chờ đăng: {report['queued']}",
        f"- Điểm dừng: {report['stop_points'] or 'không'}",
        "",
        "## Kiểm tra",
        "",
    ]
    lines += [f"- {k}: {v}" for k, v in report["checks"].items()]
    lines += [
        "",
        "## Video",
        "",
        "| Video gốc | Blueprint | Video | Nhãn | Trạng thái | Kênh | Lý do |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in report["videos"]:
        lines.append(
            f"| {r['source_video_id']} | {r['blueprint_id']} | {r['variant_code'] or ''} | "
            f"{r['pre_publish_label'] or ''} | {r['status']} | {r['channel_id'] or ''} | {r['reason'] or ''} |"
        )
    cost = report["cost"]
    n_calls = sum(v["calls"] for v in cost["model"]["model_calls"].values())
    lines += [
        "",
        "## Chi phí (mục 22.14)",
        "",
        f"- Ước tính sản xuất mỗi video: {cost['est_cost_vnd_per_video_avg']} đ; thật so với ước tính: "
        f"{cost['actual_vs_estimate']}",
        f"- Model: {cost['model']['model_cost_usd']} USD ({n_calls} lệnh)",
        "",
        "## KPI mục 2.6",
        "",
    ]
    lines += [f"- {k}: {v}" for k, v in report["kpi_2_6"].items()]
    lines += ["", "## Chờ chạy thật", ""] + [f"- {w}" for w in report["waiting_real_run"]]
    return "\n".join(lines) + "\n"


def write_reports(report: dict[str, Any], out_dir: Path) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    write_json(out_dir / "pilot_report.json", report)
    write_json(out_dir / "cost_report.json", report["cost"])
    md = out_dir / "pilot_report.md"
    md.write_text(render_markdown(report), encoding="utf-8")
    return out_dir / "pilot_report.json", md


def load_report(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(Path(path).read_text(encoding="utf-8"))
    return data
