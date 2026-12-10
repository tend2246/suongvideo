"""`source probe` (mục 21 nhóm 19; SRC-01): gọi thử chuỗi lệnh của một sản phẩm, lưu phản hồi thô,
đối soát credit ghi nhận với số dư nguồn.

Chuỗi: product_detail → product_video_list (kỳ pilot) → video_detail cho n video đầu.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from src.discovery.providers.fastmoss import FastMossProvider
from src.discovery.timeutil import utc_now_iso


def plan(n_videos: int) -> list[str]:
    """Khóa tool dự kiến gọi (dùng để ước tính credit ở chế độ thử)."""
    return ["product_detail", "product_video_list"] + ["video_detail"] * n_videos


def _video_ids(resp: Any) -> list[str]:
    if not isinstance(resp, dict):
        return []
    return [str(v["video_id"]) for v in resp.get("videos") or [] if isinstance(v, dict) and v.get("video_id")]


def run_probe(provider: FastMossProvider, product_id: str, n_videos: int, out_dir: Path) -> dict[str, Any]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    start = len(provider.calls)
    before = provider.credit_balance()
    provider.product_detail(product_id)
    videos, _ = provider.list_product_videos(product_id, int(provider.cfg["pilot_period_days"]))
    for vid in _video_ids(videos)[:n_videos]:
        provider.get_video_detail(vid)
    after = provider.credit_balance()
    calls = provider.calls[start:]
    recorded = sum(int(c["credit_recorded"]) for c in calls)
    reconcile = provider.ledger.reconcile(before, after) if before is not None and after is not None else None
    report: dict[str, Any] = {
        "provider": provider.provider_name,
        "product_id": str(product_id),
        "n_videos": n_videos,
        "created_at": utc_now_iso(),
        "calls": calls,
        "credits_before": before,
        "credits_after": after,
        "credits_recorded": recorded,
        "reconcile": reconcile,
    }
    (out_dir / "probe_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report
