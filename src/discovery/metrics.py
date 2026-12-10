"""Metric snapshot J5 (mục 5.6; DISC-04, DISC-07).

Mỗi lần đo một dòng, không ghi đè. Hai lần đo cùng `source_updated_at` là một lần đo;
tốc độ tăng chỉ tính từ hai lần đo khác nhau.
"""

from __future__ import annotations

import sqlite3
import uuid
from typing import Any

from src.discovery.timeutil import parse_iso

_COLS = [
    "window_days",
    "gmv",
    "orders",
    "units_sold",
    "views",
    "likes",
    "comments",
    "shares",
    "saves",
    "followers",
    "ad_gmv",
    "call_type",
    "source_updated_at",
]


def save_snapshot(conn: sqlite3.Connection, snapshot: dict[str, Any], discovery_run_id: str | None = None) -> str:
    snapshot_id = uuid.uuid4().hex
    ad_flag = snapshot.get("ad_flag")
    cols: dict[str, Any] = {
        "snapshot_id": snapshot_id,
        "video_id": snapshot["video_id"],
        "observed_at": snapshot["observed_at"],
        "discovery_run_id": discovery_run_id,
        "ad_flag": None if ad_flag is None else int(bool(ad_flag)),
        "provider_name": snapshot.get("provider"),
        "raw_payload_path": snapshot.get("raw_ref"),
    }
    cols.update({c: snapshot.get(c) for c in _COLS})
    names = ", ".join(cols)
    marks = ", ".join("?" for _ in cols)
    conn.execute(f"INSERT INTO video_metric_snapshots ({names}) VALUES ({marks})", list(cols.values()))
    conn.commit()
    return snapshot_id


def list_snapshots(conn: sqlite3.Connection, video_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM video_metric_snapshots WHERE video_id = ? ORDER BY observed_at, rowid", (video_id,)
    ).fetchall()
    out: list[dict[str, Any]] = []
    for r in rows:
        d = dict(r)
        d["provider"] = d.pop("provider_name")
        d["raw_ref"] = d.pop("raw_payload_path")
        d["ad_flag"] = None if d["ad_flag"] is None else bool(d["ad_flag"])
        if d.get("source_updated_at") is not None:
            d["source_updated_at"] = int(d["source_updated_at"])
        out.append(d)
    return out


def distinct_measurements(snapshots: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Gộp lần đo cùng source_updated_at (khác None), giữ lần đầu theo observed_at."""
    ordered = sorted(snapshots, key=lambda s: parse_iso(str(s["observed_at"])))
    seen: set[Any] = set()
    out: list[dict[str, Any]] = []
    for s in ordered:
        su = s.get("source_updated_at")
        if su is not None:
            if su in seen:
                continue
            seen.add(su)
        out.append(s)
    return out


def _days_between(a: dict[str, Any], b: dict[str, Any]) -> float:
    if a.get("source_updated_at") is not None and b.get("source_updated_at") is not None:
        return (int(b["source_updated_at"]) - int(a["source_updated_at"])) / 86400.0
    return (parse_iso(str(b["observed_at"])) - parse_iso(str(a["observed_at"]))).total_seconds() / 86400.0


def velocity(snapshots: list[dict[str, Any]], field: str = "gmv") -> float | None:
    """Δfield / Δngày giữa hai lần đo khác nhau cuối cùng có số liệu; thiếu → None (không nội suy)."""
    usable = [s for s in distinct_measurements(snapshots) if s.get(field) is not None]
    if len(usable) < 2:
        return None
    a, b = usable[-2], usable[-1]
    days = _days_between(a, b)
    if days <= 0:
        return None
    return (float(b[field]) - float(a[field])) / days
