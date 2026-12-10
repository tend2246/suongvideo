"""Rights guard ở pre-render QA (mục 5.8, 9.3, 16.4; D-002; REF-04).

Chặn edit plan khi:
- có chuỗi nào trỏ vào data/reference_cache/ (file video tham khảo tải tạm);
- asset hình/tiếng có quyền ngoài owned | licensed | shop_owned, nhất là `reference_only`;
- clip trỏ tới asset như trên; asset hoặc clip không tồn tại.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from src.core.schemas import PRODUCTION_RIGHTS
from src.discovery.reference_fetcher import DEFAULT_CACHE_DIR

REF_CACHE_MARK = "reference_cache"


def _strings(obj: Any) -> list[str]:
    if isinstance(obj, str):
        return [obj]
    if isinstance(obj, dict):
        return [s for v in obj.values() for s in _strings(v)]
    if isinstance(obj, list | tuple):
        return [s for v in obj for s in _strings(v)]
    return []


def _asset_violation(conn: sqlite3.Connection, asset_id: str, where: str) -> str | None:
    row = conn.execute("SELECT rights_status, file_path FROM media_assets WHERE asset_id = ?", (asset_id,)).fetchone()
    if row is None:
        return f"{where}: asset {asset_id} không tồn tại"
    status = row["rights_status"]
    if status == "reference_only":
        return f"{where}: asset {asset_id} có nguồn video tham khảo reference_only, không được vào production"
    if status not in PRODUCTION_RIGHTS:
        return f"{where}: asset {asset_id} quyền {status}, chỉ nhận {sorted(PRODUCTION_RIGHTS)}"
    if row["file_path"] and REF_CACHE_MARK in str(row["file_path"]).replace("\\", "/"):
        return f"{where}: asset {asset_id} trỏ vào data/reference_cache/"
    return None


def check_edit_plan(
    conn: sqlite3.Connection, plan: dict[str, Any] | BaseModel, *, cache_dir: Path = DEFAULT_CACHE_DIR
) -> dict[str, Any]:
    data = plan.model_dump(mode="json") if isinstance(plan, BaseModel) else plan
    violations: list[str] = []
    cache_abs = str(Path(cache_dir).resolve()).replace("\\", "/")
    for s in _strings(data):
        norm = s.replace("\\", "/")
        if f"data/{REF_CACHE_MARK}" in norm or norm.startswith(cache_abs) or f"/{REF_CACHE_MARK}/" in norm:
            violations.append(f"edit plan tham chiếu file trong data/reference_cache/: {s}")
    for slot in data.get("slots") or []:
        where = f"slot {slot.get('slot_id')}"
        for aid in slot.get("visual_asset_ids") or []:
            v = _asset_violation(conn, str(aid), where)
            if v:
                violations.append(v)
        for cid in slot.get("clip_ids") or []:
            row = conn.execute("SELECT asset_id, file_path FROM clips WHERE clip_id = ?", (str(cid),)).fetchone()
            if row is None:
                violations.append(f"{where}: clip {cid} không tồn tại")
                continue
            v = _asset_violation(conn, str(row["asset_id"]), f"{where} clip {cid}")
            if v:
                violations.append(v)
            if REF_CACHE_MARK in str(row["file_path"]).replace("\\", "/"):
                violations.append(f"{where}: clip {cid} trỏ vào data/reference_cache/")
    return {"status": "block" if violations else "pass", "violations": violations}
