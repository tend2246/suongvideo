"""Ghi `model_calls` (mục 18.1) và cache kết quả (mục 11.9 bước 9).

Cache khóa theo task_id + model_ref + prompt_version + input_hash, lưu file JSON ngoài DB (mục 18.2:
payload lớn để ngoài DB). Chỉ cache kết quả hợp lệ.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from pathlib import Path
from typing import Any

COLUMNS = (
    "call_id",
    "task_id",
    "model_ref",
    "prompt_version",
    "input_hash",
    "subject_ref",
    "attempt",
    "is_fallback",
    "status",
    "tokens_in",
    "tokens_out",
    "latency_ms",
    "cost_usd",
    "error",
)


def input_hash(payload: Any) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


class UsageLog:
    def __init__(self, conn: sqlite3.Connection | None) -> None:
        self.conn = conn
        self.entries: list[dict[str, Any]] = []

    def record(self, **fields: Any) -> dict[str, Any]:
        row = {c: fields.get(c) for c in COLUMNS}
        row["call_id"] = row["call_id"] or uuid.uuid4().hex
        row["attempt"] = row["attempt"] or 1
        row["is_fallback"] = int(bool(row["is_fallback"]))
        row["cost_usd"] = row["cost_usd"] or 0.0
        self.entries.append(row)
        if self.conn is not None:
            placeholders = ", ".join("?" for _ in COLUMNS)
            self.conn.execute(
                f"INSERT INTO model_calls ({', '.join(COLUMNS)}) VALUES ({placeholders})",
                tuple(row[c] for c in COLUMNS),
            )
            self.conn.commit()
        return row


class ResultCache:
    def __init__(self, cache_dir: Path | None) -> None:
        self.cache_dir = cache_dir

    def _path(self, task_id: str, model_ref: str, prompt_version: str | None, ihash: str) -> Path:
        assert self.cache_dir is not None
        key = input_hash([task_id, model_ref, prompt_version, ihash])
        return self.cache_dir / task_id / f"{key}.json"

    def get(self, task_id: str, model_ref: str, prompt_version: str | None, ihash: str) -> Any | None:
        if self.cache_dir is None:
            return None
        p = self._path(task_id, model_ref, prompt_version, ihash)
        if not p.is_file():
            return None
        return json.loads(p.read_text(encoding="utf-8"))["output"]

    def put(self, task_id: str, model_ref: str, prompt_version: str | None, ihash: str, output: Any) -> None:
        if self.cache_dir is None:
            return
        p = self._path(task_id, model_ref, prompt_version, ihash)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"output": output}, ensure_ascii=False), encoding="utf-8")
