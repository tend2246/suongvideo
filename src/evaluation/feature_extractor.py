"""J8a – trích đặc trưng và storyboard (mục 7.3, 8.1; tác vụ L2 mục 11.9).

Ba đường:
- `media`: lời thoại có mốc giây (S1) + cảnh V3 từ file tải về (D7) → L2.
- `operator`: storyboard người vận hành đã duyệt (`<storyboard_dir>/<video_id>.approved.json`), không gọi L2.
- còn lại (không có mốc thời gian): tạo việc cho người vận hành, L2 chỉ trên metadata, confidence ≤ 0,5;
  không ghi `video_features` để phân tích lại khi có storyboard (S-016); blueprint chờ (PILOT-03).

Lời thoại nguyên văn chỉ là đầu vào của L2 ở bước này (mục 5.8), không đi tiếp sang L5, L6, L7, L9.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable
from pathlib import Path
from typing import Any

from src.evaluation.anti_copy import AllowList, allow_from_config, rewrite_copied, scrub_features
from src.evaluation.schemas import J8aFeatures, L2Output
from src.models.gateway import ModelGateway

OK_STATUSES = ("ok", "repaired")
READY_SOURCES = ("media", "operator", "mixed")


def _loads(raw: Any) -> Any:
    if raw in (None, ""):
        return None
    try:
        return json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        return None


def _has_timestamps(segments: Any) -> bool:
    """S1 đã chạy: danh sách rỗng (video không lời) hoặc mọi segment có start/end số."""
    if not isinstance(segments, list):
        return False
    return all(
        isinstance(s, dict) and isinstance(s.get("start"), int | float) and isinstance(s.get("end"), int | float)
        for s in segments
    )


def transcript_texts(conn: sqlite3.Connection, video_id: str) -> list[str]:
    """Nguồn để so chép nguyên văn (EVAL-09): lời thoại S1 và caption của video gốc."""
    row = conn.execute(
        "SELECT transcript_text, caption FROM discovered_videos WHERE video_id = ?", (video_id,)
    ).fetchone()
    if row is None:
        return []
    out: list[str] = [str(row["caption"])] if row["caption"] else []
    segs = _loads(row["transcript_text"])
    if isinstance(segs, list):
        out += [str(s.get("text", "")) for s in segs if isinstance(s, dict) and s.get("text")]
    elif row["transcript_text"]:
        out.append(str(row["transcript_text"]))
    return out


def storyboard_inputs(conn: sqlite3.Connection, video_id: str) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM discovered_videos WHERE video_id = ?", (video_id,)).fetchone()
    if row is None:
        raise KeyError(f"video {video_id} chưa có trong discovered_videos")
    segments = _loads(row["transcript_text"])
    arow = conn.execute(
        "SELECT analysis_json FROM video_analyses WHERE video_id = ? ORDER BY created_at DESC, rowid DESC LIMIT 1",
        (video_id,),
    ).fetchone()
    analysis = _loads(arow["analysis_json"]) if arow else None
    scenes: list[dict[str, Any]] | None = None
    if isinstance(analysis, dict):
        v3_by_index = {
            s.get("index"): s for s in ((analysis.get("v3") or {}).get("scenes") or []) if isinstance(s, dict)
        }
        merged: dict[Any, dict[str, Any]] = {}
        for f in analysis.get("scenes") or []:
            idx = f.get("index")
            if idx not in merged:  # giây bắt đầu của cảnh = khung đầu tiên của cảnh
                merged[idx] = {"index": idx, "t": f.get("t"), **{k: v for k, v in v3_by_index.get(idx, {}).items()}}
        scenes = list(merged.values()) or None
    metadata = {
        "caption": row["caption"],
        "hashtags": _loads(row["hashtags_json"]),
        "duration_sec": row["duration_sec"],
        "posted_at": row["posted_at"],
        "product_ids": _loads(row["product_ids_json"]),
        "creator_name": row["creator_name"],
        "language": row["language"],
    }
    return {
        "video_id": video_id,
        "canonical_url": row["canonical_url"],
        "metadata": metadata,
        "transcript_segments": segments if isinstance(segments, list) else None,
        "transcript_has_timestamps": _has_timestamps(segments),
        "scenes": scenes,
        "so_canh": analysis.get("so_canh") if isinstance(analysis, dict) else None,
        "asl_giay": analysis.get("asl_giay") if isinstance(analysis, dict) else None,
        "do_dai_giay": (analysis.get("do_dai_giay") if isinstance(analysis, dict) else None) or row["duration_sec"],
        "keyframe_count": len(analysis.get("scenes") or []) if isinstance(analysis, dict) else None,
        "download_status": row["download_status"],
    }


def cached_features(conn: sqlite3.Connection, video_id: str, schema_version: str) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT features_json FROM video_features WHERE video_id = ? AND schema_version = ?",
        (video_id, schema_version),
    ).fetchone()
    data = _loads(row["features_json"]) if row else None
    return data if isinstance(data, dict) else None


def storyboard_ready(conn: sqlite3.Connection, video_id: str, schema_version: str | None = None) -> bool:
    """Blueprint chỉ dựng khi đã có storyboard (PILOT-03)."""
    if schema_version is None:
        from src.evaluation.eval_config import load_eval_config

        schema_version = str(load_eval_config()["j8a"]["schema_version"])
    f = cached_features(conn, video_id, schema_version)
    return bool(f and f.get("storyboard_source") in READY_SOURCES and f.get("storyboard"))


def _save(conn: sqlite3.Connection, features: dict[str, Any], model_ref: str | None) -> None:
    conn.execute(
        "INSERT OR REPLACE INTO video_features (video_id, schema_version, sample_role, features_json, d1_raw_path, "
        "confidence, model_ref) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            features["video_id"],
            features["schema_version"],
            features.get("sample_role") or "product_lookup",
            json.dumps(features, ensure_ascii=False),
            features.get("d1_raw_ref"),
            features.get("confidence"),
            model_ref,
        ),
    )
    conn.commit()


def _finalize(
    features: dict[str, Any],
    inputs: dict[str, Any],
    *,
    source: str | None,
    sample_role: str,
    cfg: dict[str, Any],
    sources_text: list[str],
    allow: AllowList = (),
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Ghi đè trường tất định (không để model tự điền), rồi lọc câu chép nguyên văn (EVAL-09)."""
    j8a = cfg["j8a"]
    out = dict(features)
    out["video_id"] = inputs["video_id"]
    out["schema_version"] = j8a["schema_version"]
    out["sample_role"] = sample_role
    out["storyboard_source"] = source
    out["transcript_has_timestamps"] = inputs["transcript_has_timestamps"]
    out["keyframe_count"] = inputs["keyframe_count"]
    out["do_dai_giay"] = inputs["do_dai_giay"]
    if source == "media":
        out["so_canh"] = inputs["so_canh"]
        out["asl_giay"] = inputs["asl_giay"]
    out, flags = scrub_features(out, sources_text, int(cfg["anti_copy"]["max_verbatim_words"]), allow)
    # lưu chỉ tên trường bị xóa; không lưu đoạn trùng (chính là lời thoại nguồn)
    out["review_flags"] = [{"field": f["field"], "reason": "verbatim_source"} for f in flags]
    return out, flags


def _write_operator_task(storyboard_dir: Path, inputs: dict[str, Any], reason: str) -> Path:
    path = Path(storyboard_dir) / f"{inputs['video_id']}.task.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    task = {
        "video_id": inputs["video_id"],
        "canonical_url": inputs["canonical_url"],
        "reason": reason,
        "download_status": inputs["download_status"],
        "huong_dan": "Xem video, mô tả bằng lời của mình (templates/storyboard_template.json), "
        "chạy `storyboard draft --video-id ... --notes ...` rồi `storyboard approve`.",
    }
    path.write_text(json.dumps(task, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def extract_features(
    conn: sqlite3.Connection,
    gateway: ModelGateway,
    video_id: str,
    *,
    sample_role: str,
    product_context: dict[str, Any] | None,
    cfg: dict[str, Any],
    storyboard_dir: Path,
    allow_transcript_only: bool = False,
    rewriter: Callable[[list[str]], list[str]] | None = None,
) -> dict[str, Any]:
    """`rewriter`: viết lại các trường chép lời nguồn trước khi lọc; không có thì trường chép bị xóa như cũ."""
    schema_version = str(cfg["j8a"]["schema_version"])
    cached = cached_features(conn, video_id, schema_version)
    if cached is not None and (allow_transcript_only or cached.get("storyboard_source") != "transcript"):
        return {"status": "cached", "features": cached, "flags": cached.get("review_flags") or []}

    inputs = storyboard_inputs(conn, video_id)
    sources_text = transcript_texts(conn, video_id)
    allow = allow_from_config(conn, cfg)

    approved = Path(storyboard_dir) / f"{video_id}.approved.json"
    if approved.is_file():
        data = json.loads(approved.read_text(encoding="utf-8"))
        base = J8aFeatures.model_validate({k: v for k, v in data.items() if k in J8aFeatures.model_fields}).model_dump()
        features, _ = _finalize(
            base, inputs, source="operator", sample_role=sample_role, cfg=cfg, sources_text=sources_text, allow=allow
        )
        if features.get("so_canh") is None and features.get("storyboard"):
            features["so_canh"] = len(features["storyboard"])
        _save(conn, features, model_ref=f"operator:{data.get('nguoi_duyet')}")
        return {"status": "done", "features": features, "flags": features["review_flags"]}

    media = inputs["transcript_has_timestamps"] and bool(inputs["scenes"])
    transcript_only = allow_transcript_only and inputs["transcript_has_timestamps"] and not media
    has_story_input = media or transcript_only
    mode = "media" if media else ("transcript" if transcript_only else "metadata_only")
    variables: dict[str, Any] = {
        "mode": mode,
        "video_id": video_id,
        "metadata": json.dumps(inputs["metadata"], ensure_ascii=False, default=str),
        "product_context": json.dumps(product_context or {}, ensure_ascii=False, default=str),
        "transcript": json.dumps(inputs["transcript_segments"], ensure_ascii=False) if has_story_input else "",
        "scenes": json.dumps(inputs["scenes"], ensure_ascii=False) if media else "",
        "operator_notes": "",
        "max_verbatim_words": int(cfg["anti_copy"]["max_verbatim_words"]),
    }
    if not has_story_input:
        reason = (
            f"download_status = {inputs['download_status']}"
            if inputs["download_status"] in ("blocked", "failed")
            else "nguồn không có lời thoại có mốc giây hoặc cảnh V3"
        )
        _write_operator_task(storyboard_dir, inputs, reason)

    res = gateway.json("L2", L2Output, variables, subject_ref=video_id)
    if res.status not in OK_STATUSES or res.output is None:
        return {"status": "failed", "features": None, "flags": [], "error": res.status}
    raw = res.output.get("features") if isinstance(res.output, dict) else None
    eval_block = res.output.get("eval") if isinstance(res.output, dict) else None  # khối J8b, cho `pipeline run`
    source = "media" if media else ("transcript" if transcript_only else None)
    if media and not (raw or {}).get("storyboard"):  # lưu lại thì lần sau dùng nhầm bản rỗng (PILOT-03, D-084)
        return {"status": "failed", "features": None, "flags": [], "error": "L2 trả storyboard rỗng"}
    if raw and rewriter is not None:
        copy_cfg = cfg["anti_copy"]
        raw = rewrite_copied(
            raw, sources_text, int(copy_cfg["max_verbatim_words"]), allow, rewriter, rounds=int(copy_cfg["rewrites"])
        )
    features, _ = _finalize(
        dict(raw or {}),
        inputs,
        source=source,
        sample_role=sample_role,
        cfg=cfg,
        sources_text=sources_text,
        allow=allow,
    )
    if not has_story_input:
        cap = float(cfg["j8a"]["metadata_only_confidence_max"])
        conf = features.get("confidence")
        features["confidence"] = None if conf is None else min(float(conf), cap)  # thiếu thì giữ null
        return {"status": "waiting_operator", "features": features, "flags": features["review_flags"]}
    _save(conn, features, model_ref=res.model_ref)
    return {"status": "done", "features": features, "flags": features["review_flags"], "eval": eval_block}
