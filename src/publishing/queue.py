"""Hàng chờ đăng, hạn mức và lịch (đặc tả mục 17.5, 17.6, 16.6; PUB-01, PUB-02, PUB-03; D-049, D-054).

`enqueue` chỉ nhận video `DANG`, đã qua duyệt khi bắt buộc, đúng kênh, và qua kiểm chống chép/trùng lặp. Video trùng
nhận `blocked_duplicate` và quay lại Evolution (mutation L2 trở lên), không đổi kênh để lách.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from pathlib import Path
from typing import Any, Literal

from src.production.approval import ready_for_queue
from src.publishing.channels import get_channel
from src.publishing.duplicate import (
    DuplicateReport,
    Embedder,
    check_duplicates,
    edit_plan_texts,
    similar_queued_items,
    source_video_ids,
)
from src.publishing.matching import match_channel

STAMP = "%Y-%m-%d %H:%M:%S"


@dataclass
class EnqueueResult:
    status: Literal["queued", "blocked_duplicate", "refused"]
    reason: str | None = None
    publish_id: str | None = None
    report: DuplicateReport | None = None


def run_t4(conn: sqlite3.Connection, run_id: str) -> str:
    """T4 của hồ sơ đánh giá đã chấm video này ("" nếu chưa có phiếu: không đoán)."""
    row = conn.execute(
        "SELECT p.axes_json FROM video_evals e JOIN eval_profiles p "
        "ON p.profile_id = e.profile_id AND p.version = e.profile_version "
        "WHERE e.production_run_id = ? ORDER BY e.scored_at DESC, e.rowid DESC LIMIT 1",
        (run_id,),
    ).fetchone()
    return str(json.loads(row[0]).get("T4") or "") if row else ""


def _read_json(path: str | None) -> dict[str, Any] | None:
    if not path or not Path(path).is_file():
        return None
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else None


def enqueue(
    conn: sqlite3.Connection,
    *,
    variant_code: str,
    channel_id: str,
    embedder: Embedder | None,
    media: Any,
    team_cfg: dict[str, Any],
    cfg: dict[str, Any],
    now: datetime | None = None,
) -> EnqueueResult:
    now = now or datetime.now(UTC)
    run = conn.execute("SELECT * FROM production_runs WHERE variant_code = ?", (variant_code,)).fetchone()
    if run is None:
        return EnqueueResult("refused", "run_not_found")
    channel = get_channel(conn, channel_id)
    if channel is None:
        return EnqueueResult("refused", "channel_not_found")
    if run["pre_publish_label"] != "DANG":
        return EnqueueResult("refused", "not_dang")
    t4 = run_t4(conn, run["run_id"])
    if not ready_for_queue(conn, variant_code, t4=t4, team_cfg=team_cfg):
        return EnqueueResult("refused", "not_approved")
    mismatch = match_channel(conn, product_id=run["product_id"], t4=t4, channel=channel)
    if mismatch:
        return EnqueueResult("refused", "channel_mismatch:" + ",".join(mismatch))
    old = conn.execute(
        "SELECT publish_id, status, channel_id, tiktok_video_id, duplicate_check_json FROM publish_items "
        "WHERE production_run_id = ?",
        (run["run_id"],),
    ).fetchone()
    if old is not None:
        refusal = _refuse_requeue(old, channel_id)
        if refusal:
            return EnqueueResult("refused", refusal, old["publish_id"])
    edit_plan = _read_json(run["edit_plan_path"])
    manifest = _read_json(run["manifest_path"]) or {}
    video = Path(run["output_mp4_path"]) if run["output_mp4_path"] else None
    if edit_plan is None or video is None or not video.is_file():
        return EnqueueResult("refused", "missing_artifacts")

    report = check_duplicates(
        conn,
        variant_code=variant_code,
        channel_id=channel_id,
        video_path=video,
        edit_plan=edit_plan,
        embedder=embedder,
        media=media,
        cfg=cfg,
        now=now,
    )
    sources = source_video_ids(conn, variant_code)
    texts = edit_plan_texts(edit_plan)
    publish_id = f"pub_{variant_code}"
    status = "blocked_duplicate" if report.blocked else "queued"
    check = json.loads(report.to_json())
    check["fingerprint"] = report.checks.get("fingerprint")
    if not report.blocked:
        check["similar_queued"] = similar_queued_items(
            conn,
            run_id=run["run_id"],
            product_id=run["product_id"],
            fingerprint=check["fingerprint"],
            embedder=embedder,
            cfg=cfg,
        )
    conn.execute(
        "INSERT OR REPLACE INTO publish_items (publish_id, production_run_id, channel_id, product_id, status, "
        "aigc_label_required, duplicate_check_json, approved_by, caption, block_reason, source_video_id, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            publish_id,
            run["run_id"],
            channel_id,
            run["product_id"],
            status,
            int(
                bool(edit_plan.get("disclosure_required") or manifest.get("aigc_label_required"))
                or _is_ai_pipeline(conn, run["genome_id"])
            ),
            json.dumps(check, ensure_ascii=False),
            run["approved_by"],
            " ".join(dict.fromkeys([texts[0], texts[-1]])) if texts else None,
            report.reasons[0] if report.blocked else None,
            sources[0] if sources else None,
            now.strftime(STAMP),
        ),
    )
    conn.commit()
    if report.blocked:
        return EnqueueResult("blocked_duplicate", report.reasons[0], publish_id, report)
    return EnqueueResult("queued", None, publish_id, report)


def _refuse_requeue(old: sqlite3.Row, channel_id: str) -> str | None:
    """Lý do không cho ghi đè mục cũ của cùng video; None nếu được enqueue lại."""
    status = old["status"]
    if status == "posted" or old["tiktok_video_id"]:
        return "already_queued" if status == "posted" else "already_posted"
    if status == "queued":
        return "already_queued"
    if status == "blocked_duplicate":
        stored = json.loads(old["duplicate_check_json"] or "{}")
        if stored.get("status") != "unverified":
            return "blocked_duplicate_final"  # 17.6: quay lại Evolution
        if old["channel_id"] != channel_id:
            return "blocked_duplicate_other_channel"  # 17.6: không đổi kênh để lách
    return None


def _is_ai_pipeline(conn: sqlite3.Connection, genome_id: str | None) -> bool:
    """Video ảnh AI (Pipeline B) luôn cần nhãn AI (D-049), kể cả khi edit plan/manifest thiếu khóa."""
    row = conn.execute("SELECT pipeline_type FROM creative_genomes WHERE genome_id = ?", (genome_id,)).fetchone()
    return row is None or row["pipeline_type"] == "ai_character"


def _windows(spec: list[str]) -> list[tuple[time, time]]:
    out: list[tuple[time, time]] = []
    for w in spec:
        a, b = w.split("-")
        out.append((time.fromisoformat(a.strip()), time.fromisoformat(b.strip())))
    return out


def _is_first_of_blueprint(conn: sqlite3.Connection, run_id: str) -> bool:
    row = conn.execute(
        "SELECT g.seed_blueprint_ids_json FROM production_runs r JOIN creative_genomes g ON g.genome_id = r.genome_id "
        "WHERE r.run_id = ?",
        (run_id,),
    ).fetchone()
    for bp in json.loads(row[0] or "[]") if row else []:
        first = conn.execute(
            "SELECT r.run_id FROM production_runs r JOIN creative_genomes g ON g.genome_id = r.genome_id "
            "WHERE g.seed_blueprint_ids_json LIKE ? ORDER BY r.created_at, r.run_id LIMIT 1",
            (f'%"{bp}"%',),
        ).fetchone()
        if first is not None and first[0] == run_id:
            return True
    return False


def schedule(
    conn: sqlite3.Connection, *, channel_id: str, start: datetime, cfg: dict[str, Any], now: datetime | None = None
) -> list[tuple[str, datetime]]:
    channel = get_channel(conn, channel_id)
    if channel is None:
        raise KeyError(channel_id)
    gap = timedelta(minutes=int(channel["min_gap_minutes"]))
    cap = min(int(channel["daily_post_cap"]), int(cfg["queue"]["hard_daily_post_cap"]))
    windows = _windows(channel["post_window"])
    pending = conn.execute(
        "SELECT p.publish_id, p.source_video_id, r.cqi, r.run_id, p.created_at FROM publish_items p "
        "JOIN production_runs r ON r.run_id = p.production_run_id "
        "WHERE p.channel_id = ? AND p.status = 'queued' AND p.scheduled_at IS NULL",
        (channel_id,),
    ).fetchall()
    queue = sorted(
        pending,
        key=lambda r: (
            -(r["cqi"] if r["cqi"] is not None else -1.0),  # 17.5: CQI cao hơn trước (chưa có "kế hoạch" trong DB)
            0 if _is_first_of_blueprint(conn, r["run_id"]) else 1,
            r["created_at"] or "",
            r["publish_id"],
        ),
    )
    taken: list[tuple[datetime, str | None]] = []
    for r in conn.execute(
        "SELECT scheduled_at, source_video_id FROM publish_items WHERE channel_id = ? AND scheduled_at IS NOT NULL "
        "AND status IN ('queued', 'posted')",
        (channel_id,),
    ).fetchall():
        taken.append((datetime.strptime(r["scheduled_at"], STAMP), r["source_video_id"]))
    placed: list[tuple[str, datetime]] = []

    def neighbors_ok(t: datetime, source: str | None) -> bool:
        if any(abs(when - t) < gap for when, _ in taken):
            return False
        before = max((x for x in taken if x[0] < t), default=None, key=lambda x: x[0])
        after = min((x for x in taken if x[0] > t), default=None, key=lambda x: x[0])
        return all(n is None or source is None or n[1] != source for n in (before, after))

    for d in range(int(cfg["queue"]["schedule_horizon_days"])):
        if not queue:
            break
        day = (start + timedelta(days=d)).date()
        used = sum(1 for when, _ in taken if when.date() == day)
        for lo, hi in windows:
            t = max(datetime.combine(day, lo), start)
            end = datetime.combine(day, hi)
            while t <= end and queue and used < cap:
                pick = next((q for q in queue if neighbors_ok(t, q["source_video_id"])), None)
                if pick is not None:
                    queue.remove(pick)
                    taken.append((t, pick["source_video_id"]))
                    placed.append((pick["publish_id"], t))
                    used += 1
                t += gap
    for pid, when in placed:
        conn.execute("UPDATE publish_items SET scheduled_at = ? WHERE publish_id = ?", (when.strftime(STAMP), pid))
    conn.commit()
    return placed
