"""QA trước render Pipeline A (đặc tả mục 16.4; PIPE-A-01, REF-04).

Một điều kiện chặn là không render. T7 làm: asset/clip (quyền, file, reference_cache), claim, slot trùng,
audio vượt footage, thời lượng campaign, audio câm/peak, nhãn HUY, trần chi phí.
Fidelity nhân vật/sản phẩm (Pipeline B) và chống chép (T10) không nằm ở đây.
"""

from __future__ import annotations

import re
import sqlite3
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from src.discovery.reference_fetcher import DEFAULT_CACHE_DIR
from src.qa.rights_guard import check_edit_plan


def _parse_time(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace(" ", "T"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def _probe_ok(path: Path) -> bool:
    try:
        proc = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    try:
        return proc.returncode == 0 and float(proc.stdout.strip()) > 0
    except ValueError:
        return False


def _voice_peak_db(path: Path) -> float | None:
    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af", "volumedetect", "-f", "null", "-"],
        capture_output=True,
        text=True,
        errors="replace",
        timeout=300,
        check=False,
    )
    m = re.search(r"max_volume: (-?[0-9.]+|-inf) dB", proc.stderr)
    if proc.returncode != 0 or not m:
        return None
    return float("-inf") if m.group(1) == "-inf" else float(m.group(1))


def run_preflight(
    conn: sqlite3.Connection,
    edit_plan: dict[str, Any],
    *,
    cfg: dict[str, Any],
    voice_path: Path | None = None,
    label: str | None = None,
    est_cost_vnd: float | None = None,
    cost_cap_vnd: float | None = None,
    now: datetime | None = None,
    cache_dir: Path = DEFAULT_CACHE_DIR,
) -> dict[str, Any]:
    now = now or datetime.now(UTC)
    violations: list[str] = []
    warnings: list[str] = []
    slots = edit_plan.get("slots") or []
    details = edit_plan.get("slot_details") or []

    guard = check_edit_plan(conn, {"slots": slots}, cache_dir=cache_dir)
    violations += guard["violations"]

    # file clip tồn tại và đọc được
    clip_ids = [str(c) for s in slots for c in (s.get("clip_ids") or [])]
    for cid in dict.fromkeys(clip_ids):
        row = conn.execute("SELECT file_path FROM clips WHERE clip_id = ?", (cid,)).fetchone()
        if row is None:
            continue  # rights_guard đã báo clip không tồn tại
        path = Path(row["file_path"])
        if not path.is_file():
            violations.append(f"clip {cid}: thiếu file {path}")
        elif not _probe_ok(path):
            violations.append(f"clip {cid}: file hỏng, ffprobe không đọc được {path}")

    # claim
    claim_ids = list(dict.fromkeys(str(c) for s in slots for c in (s.get("claim_refs") or [])))
    for claim_id in claim_ids:
        row = conn.execute(
            "SELECT verification_status, expires_at FROM product_claims WHERE claim_id = ?", (claim_id,)
        ).fetchone()
        if row is None:
            violations.append(f"claim {claim_id}: không có nguồn trong product_claims")
            continue
        if row["verification_status"] != "verified":
            violations.append(f"claim {claim_id}: trạng thái {row['verification_status']}, chưa/không còn verified")
        expires = _parse_time(row["expires_at"])
        if expires is not None and expires < now:
            violations.append(f"claim {claim_id}: đã hết hạn {row['expires_at']}")

    # slot trùng, audio vượt footage
    seen: dict[str, int] = {}
    allowed = set(cfg.get("preflight", {}).get("duplicate_slot_allowed_roles") or [])
    for d in details:
        cid = str(d["clip_id"])
        role = next((s.get("role") for s in slots if s.get("slot_id") == d["slot_id"]), None)
        if cid in seen and role not in allowed:
            violations.append(f"clip {cid} dùng ở hai slot ({seen[cid]} và {d['slot_id']}) không có chủ đích")
        seen.setdefault(cid, int(d["slot_id"]))
        fit = d.get("fit") or {}
        if fit.get("mode") == "fallback":
            violations.append(f"slot {d['slot_id']}: audio dài hơn khả năng footage, chưa có clip thay hợp lệ")

    # thời lượng campaign
    total = sum(float(d.get("slot_duration_sec") or d.get("audio_duration_sec") or 0.0) for d in details)
    rng = cfg["campaign"]["duration_sec"]
    lo, hi = rng.get("min"), rng.get("max")
    if lo is None and hi is None:
        warnings.append("campaign.duration_sec chưa cấu hình (null): không kiểm khoảng thời lượng (S-023)")
    elif total <= 0:
        # chặn sớm trước TTS: chưa có thời lượng thoại; kiểm lại ở lượt preflight sau khi có audio
        warnings.append("chưa biết thời lượng các slot: kiểm khoảng thời lượng campaign sau khi có audio")
    else:
        if lo is not None and total < float(lo):
            violations.append(f"thời lượng {total:.1f}s ngắn hơn tối thiểu {lo}s của campaign")
        if hi is not None and total > float(hi):
            violations.append(f"thời lượng {total:.1f}s dài hơn tối đa {hi}s của campaign")

    # audio
    if voice_path is not None:
        peak = _voice_peak_db(Path(voice_path))
        pre = cfg["preflight"]
        if peak is None:
            violations.append(f"voice {voice_path}: không đọc được audio")
        elif peak < float(pre["min_voice_peak_db"]):
            violations.append(f"voice câm hoặc quá nhỏ (đỉnh {peak} dB)")
        elif peak > float(pre["max_voice_peak_db"]):
            violations.append(f"voice chạm trần (đỉnh {peak} dB > {pre['max_voice_peak_db']} dB)")

    if label == "HUY":
        violations.append("nhãn trước đăng ở tầng plan là HUY (mục 7.10)")
    if est_cost_vnd is not None and cost_cap_vnd is not None and est_cost_vnd > cost_cap_vnd:
        violations.append(f"chi phí ước tính {est_cost_vnd:.0f}đ vượt trần {cost_cap_vnd:.0f}đ/video (mục 22.13)")

    return {"status": "block" if violations else "pass", "violations": violations, "warnings": warnings}
