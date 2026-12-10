"""Cổng kiểm định model (đặc tả mục 11.10) và lệnh duyệt.

- `run_qualification`: chạy `tests/golden/<task_id>/`, ghi `data/model_qualification/<task_id>/<model_key>/<ngày>.json`
  và một dòng `model_qualifications` (chưa duyệt).
- `approve`: chỉ người dùng chạy; ghi `approved_by` và đổi `status` của tác vụ trong models.yaml sang `qualified`.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import sqlite3
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

from src.models.config import REPO_ROOT, ModelsConfig
from src.models.gateway import ModelGateway
from src.models.task_registry import SCORERS, TASK_SCHEMAS

GOLDEN_ROOT = REPO_ROOT / "tests" / "golden"
OUT_ROOT = REPO_ROOT / "data" / "model_qualification"
DEFAULT_JSON_VALID_MIN = 0.98  # [GĐ] G26; giá trị gốc ở runtime.qualify_json_valid_min trong models.yaml
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp"}
AUDIO_EXT = {".wav", ".m4a", ".mp3", ".flac", ".ogg"}


class QualifyError(RuntimeError):
    pass


def load_cases(task_id: str, golden_root: Path = GOLDEN_ROOT) -> list[dict[str, Any]]:
    d = golden_root / task_id
    cases: list[dict[str, Any]] = []
    if d.is_dir():
        for case in sorted(p for p in d.iterdir() if p.is_dir()):
            inp, exp = case / "input.json", case / "expected.json"
            if not inp.is_file() or not exp.is_file():
                continue
            files = sorted(case.iterdir())
            cases.append(
                {
                    "id": case.name,
                    "input": json.loads(inp.read_text(encoding="utf-8")),
                    "expected": json.loads(exp.read_text(encoding="utf-8")),
                    "images": [f.read_bytes() for f in files if f.suffix.lower() in IMAGE_EXT],
                    "audio": [f for f in files if f.suffix.lower() in AUDIO_EXT],
                }
            )
    if not cases:
        raise QualifyError(
            f"Thiếu bộ dữ liệu chuẩn {d}/ (mỗi mẫu một thư mục con có input.json và expected.json). "
            "Xem tests/golden/README.md để biết cần dữ liệu gì cho tác vụ này."
        )
    return cases


def config_for_model(config: ModelsConfig, task_id: str, model_key: str) -> ModelsConfig:
    """Bản cấu hình chỉ đổi model của một tác vụ (không fallback) để kiểm định đúng model đó."""
    if model_key not in config.models:
        raise QualifyError(f"model '{model_key}' chưa khai trong models.yaml")
    data = config.model_dump()
    data["tasks"][task_id]["model"] = model_key
    data["tasks"][task_id]["fallback"] = []
    return ModelsConfig.model_validate(data)


def run_qualification(
    config: ModelsConfig,
    task_id: str,
    model_key: str,
    conn: sqlite3.Connection | None,
    make_gateway: Callable[[ModelsConfig], ModelGateway],
    *,
    golden_root: Path = GOLDEN_ROOT,
    out_root: Path = OUT_ROOT,
    today: dt.date | None = None,
) -> dict[str, Any]:
    cases = load_cases(task_id, golden_root)
    cfg = config_for_model(config, task_id, model_key)
    gw = make_gateway(cfg)
    schema = TASK_SCHEMAS.get(task_id)
    pairs: list[tuple[Any, Any]] = []
    valid = 0
    latencies: list[int] = []
    for case in cases:
        if task_id == "S1" and case["audio"]:
            output: Any = gw.transcribe(case["audio"][0], subject_ref=case["id"])
            valid += 1
        elif task_id == "E1":
            output = gw.embed(list(case["input"].get("texts", [])))
            valid += 1
        else:
            if schema is not None:
                res = gw.json(task_id, schema, case["input"], subject_ref=case["id"], images=case["images"] or None)
            else:
                res = gw.text(task_id, case["input"], subject_ref=case["id"], images=case["images"] or None)
            output = res.output
            latencies.append(res.latency_ms)
            valid += res.status in ("ok", "repaired")
        pairs.append((case["expected"], output))

    json_valid_min = float(config.runtime.get("qualify_json_valid_min") or DEFAULT_JSON_VALID_MIN)
    metrics: dict[str, Any] = {
        "n": len(cases),
        "json_valid_rate": valid / len(cases),
        "latency_ms_avg": (sum(latencies) / len(latencies)) if latencies else None,
    }
    scorer = SCORERS.get(task_id)
    if scorer is None:
        passed = False
        metrics["note"] = "chưa có bộ chấm riêng của tác vụ; cần dựng ở task dùng tác vụ (mục 11.10)"
    else:
        task_metrics, task_pass = scorer(pairs)
        metrics.update(task_metrics)
        passed = task_pass and metrics["json_valid_rate"] >= json_valid_min

    model_ref = gw.model_ref(model_key)
    prompt_version = gw.prompt_version(task_id) or "none"
    day = (today or dt.date.today()).isoformat()
    report = {
        "task_id": task_id,
        "model_key": model_key,
        "model_ref": model_ref,
        "prompt_version": prompt_version,
        "golden_set": f"tests/golden/{task_id}/",
        "date": day,
        "metrics": metrics,
        "passed": passed,
    }
    out = out_root / task_id / model_key / f"{day}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    report["report_path"] = str(out)
    if conn is not None:
        conn.execute(
            "INSERT INTO model_qualifications (qualification_id, task_id, model_key, model_ref, prompt_version,"
            " golden_set, metrics_json, passed) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                uuid.uuid4().hex,
                task_id,
                model_key,
                model_ref,
                prompt_version,
                report["golden_set"],
                json.dumps(metrics, ensure_ascii=False),
                int(passed),
            ),
        )
        conn.commit()
    return report


def approve(
    conn: sqlite3.Connection,
    config: ModelsConfig,
    models_yaml: Path,
    task_id: str,
    model_key: str,
    by: str,
) -> None:
    """Ghi người duyệt cho lần kiểm định đạt mới nhất khớp model/digest/prompt hiện tại, rồi đổi status."""
    if not by.strip():
        raise QualifyError("cần tên người duyệt (--by)")
    task = config.tasks.get(task_id)  # type: ignore[call-overload]
    if task is None:
        raise QualifyError(f"tác vụ '{task_id}' chưa khai")
    if task.model != model_key:
        raise QualifyError(
            f"tasks.{task_id}.model đang là '{task.model}'; đổi sang '{model_key}' trong models.yaml trước khi duyệt"
        )
    gw = ModelGateway(config, conn)
    row = conn.execute(
        "SELECT qualification_id FROM model_qualifications WHERE task_id = ? AND model_key = ? AND model_ref = ?"
        " AND prompt_version = ? AND passed = 1 ORDER BY created_at DESC, rowid DESC LIMIT 1",
        (task_id, model_key, gw.model_ref(model_key), gw.prompt_version(task_id) or "none"),
    ).fetchone()
    if row is None:
        raise QualifyError(
            f"chưa có lần kiểm định đạt của {task_id}/{model_key} khớp model, digest và prompt hiện tại; "
            "chạy `models qualify` trước"
        )
    text = models_yaml.read_text(encoding="utf-8")
    pattern = re.compile(rf"^(\s*{re.escape(task_id)}:\s*\{{.*?\bstatus:\s*)(trial|qualified)\b", re.MULTILINE)
    new_text, n = pattern.subn(r"\1qualified", text, count=1)
    if n != 1:
        raise QualifyError(f"không tìm thấy dòng tasks.{task_id} dạng một dòng trong {models_yaml}; sửa tay status")
    conn.execute("UPDATE model_qualifications SET approved_by = ? WHERE qualification_id = ?", (by, row[0]))
    conn.commit()
    models_yaml.write_text(new_text, encoding="utf-8")
