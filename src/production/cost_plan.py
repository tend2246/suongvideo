"""Kiểm trần chi phí trước khi render và báo cáo chi phí của một video (đặc tả mục 22.13, 22.11; COST-01; D-051).

Pipeline A: chi phí gồm TTS (hết hạn mức miễn phí) và LLM nếu gán API; không còn bậc để hạ nên vượt trần → HUY
`cost_cap`. Pipeline B: `apply_cost_cap` của T8 (hạ ảnh mới, chuyển sang A, hủy). Trần, đơn giá, tỷ giá từ
configs/production_cost.yaml.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Literal

from src.production.cost_b import CostDecision, apply_cost_cap, estimate_genome_cost_vnd


def estimate_plan_cost(
    *,
    pipeline: Literal["A", "B"],
    tts_chars: int,
    new_images: int,
    cost_cfg: dict[str, Any],
    llm_api: bool = False,
    tts_used_chars_this_month: int = 0,
) -> float:
    return estimate_genome_cost_vnd(
        new_images=new_images if pipeline == "B" else 0,
        tts_chars=tts_chars,
        cost_cfg=cost_cfg,
        tts_used_chars_this_month=tts_used_chars_this_month,
        llm_api=llm_api,
    )


def gate_cost(
    *,
    pipeline: Literal["A", "B"],
    tts_chars: int,
    new_images: int,
    library_images_available: int,
    has_footage: bool,
    cost_cfg: dict[str, Any],
    llm_api: bool = False,
    tts_used_chars_this_month: int = 0,
) -> CostDecision:
    if pipeline == "B":
        return apply_cost_cap(
            new_images=new_images,
            library_images_available=library_images_available,
            tts_chars=tts_chars,
            cost_cfg=cost_cfg,
            has_footage=has_footage,
            tts_used_chars_this_month=tts_used_chars_this_month,
            llm_api=llm_api,
        )
    est = estimate_plan_cost(
        pipeline="A",
        tts_chars=tts_chars,
        new_images=0,
        cost_cfg=cost_cfg,
        llm_api=llm_api,
        tts_used_chars_this_month=tts_used_chars_this_month,
    )
    if est > float(cost_cfg["cost_cap_vnd_per_video"]):
        return CostDecision(est, 0, [], "cancel", reason="cost_cap", label="HUY")
    return CostDecision(est, 0, [], "proceed")


def run_models_by_task(conn: sqlite3.Connection, subject_ref_prefix: str) -> dict[str, dict[str, Any]]:
    """Gom `model_calls` của một genome (subject_ref = prefix hoặc prefix:...) theo tác vụ."""
    rows = conn.execute(
        "SELECT task_id, status, tokens_in, tokens_out, cost_usd FROM model_calls "
        "WHERE subject_ref = ? OR subject_ref LIKE ? ORDER BY task_id, call_id",
        (subject_ref_prefix, subject_ref_prefix + ":%"),
    ).fetchall()
    out: dict[str, dict[str, Any]] = {}
    for r in rows:
        t = out.setdefault(
            r["task_id"], {"calls": 0, "repaired": 0, "failed": 0, "tokens_in": 0, "tokens_out": 0, "usd": 0.0}
        )
        t["calls"] += 1
        t["repaired"] += int(r["status"] == "repaired")
        t["failed"] += int(r["status"] == "failed")
        t["tokens_in"] += int(r["tokens_in"] or 0)
        t["tokens_out"] += int(r["tokens_out"] or 0)
        t["usd"] += float(r["cost_usd"] or 0.0)
    return out


def write_cost_report(
    path: Path,
    *,
    run_id: str,
    pipeline: str,
    estimated_vnd: float,
    actual_images_vnd: float,
    tts_vnd: float,
    models_by_task: dict[str, dict[str, Any]],
    cost_cfg: dict[str, Any],
) -> dict[str, Any]:
    """`cost_report_<run_id>.json` rút gọn theo mẫu mục 22.11 cho một video; cảnh báo khi lệch ước tính quá mức."""
    total = actual_images_vnd + tts_vnd
    deviation = (total - estimated_vnd) / estimated_vnd * 100 if estimated_vnd > 0 else 0.0
    warn_pct = float(cost_cfg["cost_deviation_warn_pct"])
    warnings: list[str] = []
    if abs(deviation) > warn_pct:
        warnings.append(
            f"chi phí thật lệch {deviation:+.1f}% so với ước tính (> {warn_pct:g}%): cập nhật đơn giá trong "
            "configs/production_cost.yaml"
        )
    report: dict[str, Any] = {
        "run_id": run_id,
        "mode": pipeline,
        "fx": {"usd_vnd": cost_cfg["fx"]["usd_vnd"], "card_fee_pct": cost_cfg["fx"]["card_fee_pct"]},
        "models": {
            "by_task": models_by_task,
            "local_seconds": sum(float(v.get("latency_s", 0.0)) for v in models_by_task.values()),
            "batch": pipeline == "B",
            "usd": sum(float(v.get("usd", 0.0)) for v in models_by_task.values()),
        },
        "cost": {"images_vnd": actual_images_vnd, "tts_vnd": tts_vnd, "vnd_total": total},
        "estimated_vnd": estimated_vnd,
        "deviation_pct": deviation,
        "warnings": warnings,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report
