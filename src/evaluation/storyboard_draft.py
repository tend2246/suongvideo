"""Đường dự phòng của người vận hành (mục 7.3; lệnh `storyboard draft`, mục 21 nhóm 20).

Người vận hành xem video trên TikTok, mô tả bằng lời của mình (gõ: --notes; nói: --audio, chuyển chữ bằng S1).
L2 điền mẫu templates/storyboard_template.json, chỉ trường có căn cứ trong phần mô tả, thiếu thì null;
`storyboard_source = operator`; người vận hành duyệt (`storyboard approve`) trước khi J8a dùng.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

from src.evaluation.anti_copy import allow_from_config, scrub_features
from src.evaluation.feature_extractor import OK_STATUSES, storyboard_inputs, transcript_texts
from src.evaluation.schemas import L2Output
from src.models.gateway import ModelGateway


def draft_storyboard(
    conn: sqlite3.Connection,
    gateway: ModelGateway,
    video_id: str,
    *,
    notes_text: str | None,
    audio_path: Path | None,
    storyboard_dir: Path,
    cfg: dict[str, Any],
) -> dict[str, Any]:
    if not notes_text and audio_path is None:
        raise ValueError("cần --notes hoặc --audio")
    inputs = storyboard_inputs(conn, video_id)
    notes = notes_text or ""
    if audio_path is not None:
        asr = gateway.transcribe(audio_path, subject_ref=video_id)
        spoken = asr.get("text") if isinstance(asr, dict) else None
        notes = "\n".join(x for x in (notes, spoken or "") if x)
    variables = {
        "mode": "operator",
        "video_id": video_id,
        "metadata": json.dumps(inputs["metadata"], ensure_ascii=False, default=str),
        "product_context": "{}",
        "transcript": "",
        "scenes": "",
        "operator_notes": notes,
        "max_verbatim_words": int(cfg["anti_copy"]["max_verbatim_words"]),
    }
    res = gateway.json("L2", L2Output, variables, subject_ref=video_id)
    if res.status not in OK_STATUSES or res.output is None:
        raise RuntimeError(f"L2 {res.status}")
    features = dict(res.output["features"])
    features.update(
        video_id=video_id,
        schema_version=cfg["j8a"]["schema_version"],
        storyboard_source="operator",
        sample_role=features.get("sample_role") or "product_lookup",
    )
    features, flags = scrub_features(
        features,
        transcript_texts(conn, video_id),
        int(cfg["anti_copy"]["max_verbatim_words"]),
        allow_from_config(conn, cfg),
    )
    review = [{"field": f["field"], "reason": "verbatim_source"} for f in flags]  # không lưu đoạn trùng
    draft = {**features, "review_flags": review, "trang_thai": "draft", "model_ref": res.model_ref}
    path = Path(storyboard_dir) / f"{video_id}.draft.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(draft, ensure_ascii=False, indent=2), encoding="utf-8")
    return draft


def approve_storyboard(video_id: str, *, by: str, storyboard_dir: Path, now: datetime) -> dict[str, Any]:
    if not by or not by.strip():
        raise ValueError("cần tên người duyệt (--by)")
    draft_path = Path(storyboard_dir) / f"{video_id}.draft.json"
    if not draft_path.is_file():
        raise FileNotFoundError(f"chưa có bản nháp {draft_path}")
    data: dict[str, Any] = json.loads(draft_path.read_text(encoding="utf-8"))
    data.update(trang_thai="approved", nguoi_duyet=by.strip(), ngay_duyet=now.isoformat())
    out = Path(storyboard_dir) / f"{video_id}.approved.json"
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return data
