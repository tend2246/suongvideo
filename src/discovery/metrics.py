"""Metric snapshot J5 (mục 5.6; DISC-04, DISC-07).

Mỗi lần đo một dòng, không ghi đè. Hai lần đo cùng `source_updated_at` là một lần đo;
tốc độ tăng chỉ tính từ hai lần đo khác nhau.
"""

from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime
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


# ---------------------------------------------------------------- J5: chỉ số (mục 6.4; RANK-01)

_MISSING_KEYS = ["share_cat", "GPM", "vel_G", "vel_O", "vel_U", "vel_V", "acc_G", "acc_V", "eng", "reach", "ad_share"]


def _div(a: Any, b: Any) -> float | None:
    if a is None or b is None or float(b) == 0:
        return None
    return float(a) / float(b)


def compute_metrics(
    snapshots: list[dict[str, Any]],
    *,
    posted_at: int | None,
    now: datetime,
    followers: int | None,
    cfg_trend: dict[str, Any],
) -> dict[str, Any]:
    """Chỉ số mục 6.4. Một lần đo: tốc độ trung bình từ lúc đăng, `conf_flag = single_snapshot`."""
    cfg = cfg_trend["j5_metrics"]
    eps = float(cfg["epsilon"])
    measures = distinct_measurements(snapshots)
    last = measures[-1] if measures else {}
    gmv, views, units = last.get("gmv"), last.get("views"), last.get("units_sold")
    age_days = None if posted_at is None else max((now.timestamp() - float(posted_at)) / 86400.0, eps)
    out: dict[str, Any] = {
        "video_id": last.get("video_id"),
        "observed_at": last.get("observed_at"),
        "n_lan_do": len(measures),
        "age_days": None if age_days is None else round(age_days, 4),
        "GPM": None if views in (None, 0) or gmv is None else 1000.0 * float(gmv) / float(views),
        "vel_O": None,  # Q-001: FastMoss không có số đơn
        "share_cat": None,  # cần GMV_W của danh mục (J2B, chế độ B); pilot không có
        "acc_G": None,
        "acc_V": None,
    }
    if len(measures) < 2:
        out["conf_flag"] = "single_snapshot"
        out["vel_G"] = _div(gmv, age_days)
        out["vel_U"] = _div(units, age_days)
        out["vel_V"] = _div(views, age_days)
    else:
        out["conf_flag"] = None
        out["vel_G"] = velocity(measures, "gmv")
        out["vel_U"] = velocity(measures, "units_sold")
        out["vel_V"] = velocity(measures, "views")
        if len(measures) >= 3:
            prev_g, prev_v = velocity(measures[:-1], "gmv"), velocity(measures[:-1], "views")
            if out["vel_G"] is not None and prev_g is not None:
                out["acc_G"] = out["vel_G"] / max(eps, prev_g)
            if out["vel_V"] is not None and prev_v is not None:
                out["acc_V"] = out["vel_V"] / max(eps, prev_v)
    raw_parts = [last.get("shares"), last.get("comments"), last.get("saves")]
    parts = [float(p) for p in raw_parts if p is not None]
    # thiếu một thành phần (vd saves) → eng = None, không coi là 0
    out["eng"] = None if len(parts) < len(raw_parts) or not views else sum(parts) / float(views)
    out["reach"] = (
        None if views is None or followers is None else float(views) / max(float(followers), cfg["reach_min_followers"])
    )
    out["ad_share"] = None if gmv in (None, 0) or last.get("ad_gmv") is None else float(last["ad_gmv"]) / float(gmv)
    out["missing"] = [k for k in _MISSING_KEYS if out.get(k) is None]
    return out


def label_trend(
    metrics_row: dict[str, Any],
    cluster_info: dict[str, Any] | None,
    *,
    ad_flag: bool | None,
    cfg_trend: dict[str, Any],
    trend_pct: float | None = None,
) -> str:
    """Nhãn J7 xét từ trên xuống (mục 6.6, D-024).

    Một lần đo không bao giờ nhận RISING/WINNER/COOLING (RANK-01); WATCH cần TrendScore top 20% (J6).
    VIRAL_NO_SALE, RISING, WINNER, COOLING cần phân vị trong nhóm so sánh (J6) → chưa gán ở T3.
    """
    cfg = cfg_trend["j7_labels"]
    if cluster_info is not None and not cluster_info.get("is_original", True):
        return "REPOST"
    ad_share = metrics_row.get("ad_share")
    if ad_flag is True or (ad_share is not None and float(ad_share) >= float(cfg["paid_ad_share_min"])):
        return "PAID_DRIVEN"
    if metrics_row.get("conf_flag") == "single_snapshot":
        if trend_pct is not None and float(trend_pct) >= float(cfg["top_pct_min"]):
            return "WATCH"
        return "NONE"
    return "NONE"
