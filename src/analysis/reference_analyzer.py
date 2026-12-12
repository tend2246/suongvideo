"""`reference analyze` / `reference purge` – Pass 2 (S1) và Pass 3 (V3, pHash) trên file video tham khảo
(mục 5.3, 8.1, 11.9; D-014; REF-03).

Thứ tự trên máy 6 GB VRAM (mỗi lúc một model): S1 cho cả lô → V3 cho cả lô → L2 (J8a, qua `after_analysis`)
cho cả lô → xóa file.
Giữ nội bộ: `transcript_text` (lời thoại nguyên văn có mốc giây, JSON danh sách segment) và
`frame_phashes_json`; hai trường này chỉ dùng cho J3 và chống chép (mục 17.6), không đưa vào prompt
của L5, L6, L7, L9, và không đưa vào prompt V3.
"""

from __future__ import annotations

import json
import shutil
import sqlite3
import time
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

from src.analysis.media_tools import MediaTools, max_frames_for
from src.analysis.schemas import V3Output
from src.analysis.transcript_cleaner import clean_transcript_segments, segments_to_srt
from src.discovery.reference_fetcher import fetcher_cfg
from src.discovery.timeutil import utc_now_iso
from src.models.gateway import ModelGateway

__all__ = ["V3Output", "analyze_batch", "find_video_file", "pending_videos", "purge"]

_NOT_VIDEO = {".wav", ".part", ".json", ".jpg", ".jpeg", ".png", ".ytdl", ".srt"}


def find_video_file(folder: Path) -> Path | None:
    files = [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() not in _NOT_VIDEO]
    return max(files, key=lambda p: p.stat().st_size) if files else None


def pending_videos(conn: sqlite3.Connection, cache_dir: Path) -> list[str]:
    """Video đã tải (fetched) còn thư mục cache – đầu vào của analyze."""
    rows = conn.execute("SELECT video_id FROM discovered_videos WHERE download_status = 'fetched'").fetchall()
    return [r["video_id"] for r in rows if (Path(cache_dir) / r["video_id"]).is_dir()]


def _scene_count(frames: list[dict[str, Any]]) -> int | None:
    """Số cảnh thật do bộ tách cảnh phát hiện (không phải số khung đã chọn)."""
    if not frames:
        return None
    reported = [int(n) for n in (f.get("n_scenes") for f in frames) if n]
    return reported[0] if reported else len({f["scene_index"] for f in frames})


def _asl(n_scenes: int | None, duration: float | None) -> float | None:
    """Average Shot Length `asl_giay` (mục 7.3, 8.1 Pass 3): thời lượng / số cảnh."""
    if not duration or not n_scenes:
        return None
    return round(duration / n_scenes, 3)


def remove_cache(folder: Path) -> bool:
    """Xóa thư mục cache; True khi thư mục thật sự không còn (WSL/Windows có thể khóa file)."""
    shutil.rmtree(folder, ignore_errors=True)
    return not folder.exists()


def _mark_deleted(conn: sqlite3.Connection, video_id: str) -> None:
    conn.execute(
        "UPDATE discovered_videos SET download_status = 'deleted', media_deleted_at = ? WHERE video_id = ?",
        (utc_now_iso(), video_id),
    )
    conn.commit()


def _parse_json_list(raw: Any) -> list[Any]:
    if not raw:
        return []
    try:
        val = json.loads(raw)
        return val if isinstance(val, list) else []
    except (TypeError, json.JSONDecodeError):
        return []


def analyze_batch(
    conn: sqlite3.Connection,
    gateway: ModelGateway,
    tools: MediaTools,
    video_ids: list[str],
    *,
    cache_dir: Path,
    cfg: dict[str, Any] | None = None,
    after_analysis: Callable[[str], Any] | None = None,
    keep_files: bool = False,
    phase: int = 2,
    clean_transcript: bool | None = None,
    srt_dir: Path | None = None,
) -> dict[str, Any]:
    """`after_analysis(video_id)`: J8a (L2) cho cả lô, chạy trước khi xóa file (mục 5.3 quy tắc 6, 11.9).

    - `phase=1`: S1 (tách nhạc + câu ngắn) -> Agent lọc chính tả & xuất `.srt` -> L2 storytelling (bỏ qua V3).
    - `phase=2`: S1 -> V3 (khung hình, pHash, cảnh quay) -> L2 (mặc định cũ).
    """
    if phase not in (1, 2):
        raise ValueError(f"phase phải là 1 hoặc 2, nhận {phase!r}")
    cfg = cfg if cfg is not None else fetcher_cfg()
    acfg = cfg["analysis"]
    cache_dir = Path(cache_dir)
    srt_root = Path(srt_dir) if srt_dir is not None else None
    should_clean = (phase == 1) if clean_transcript is None else bool(clean_transcript)
    errors: dict[str, str] = {}
    work: dict[str, dict[str, Any]] = {}

    for vid in video_ids:
        row = conn.execute(
            "SELECT download_status, caption, hashtags_json, creator_name FROM discovered_videos WHERE video_id = ?",
            (vid,),
        ).fetchone()
        folder = cache_dir / vid
        if row is None:
            errors[vid] = "không có trong discovered_videos"
        elif row["download_status"] != "fetched":
            errors[vid] = f"download_status = {row['download_status']}, không phân tích"
        elif not folder.is_dir() or find_video_file(folder) is None:
            errors[vid] = "không thấy file trong data/reference_cache"
        else:
            work[vid] = {
                "folder": folder,
                "video": find_video_file(folder),
                "metadata": {
                    "caption": row["caption"],
                    "hashtags": _parse_json_list(row["hashtags_json"]),
                    "creator_name": row["creator_name"],
                },
            }

    # Pass 2 – S1 cho cả lô
    s1_total = len(work)
    for idx, (vid, w) in enumerate(list(work.items()), start=1):
        t0 = time.monotonic()
        print(f"[S1 {idx}/{s1_total}] {vid}: tách audio & nhận dạng lời thoại...", flush=True)
        try:
            wav = tools.extract_audio(w["video"], w["folder"] / f"{vid}.wav")
            asr = gateway.transcribe(wav, subject_ref=vid)
            segments = list(asr.get("segments") or []) if isinstance(asr, dict) else None  # thiếu → null
            vocals_sep = bool(asr.get("vocals_separated")) if isinstance(asr, dict) else False
            w["segments"] = segments
            w["vocals_separated"] = vocals_sep
            # ghi ngay sau Pass 2 để không mất lời thoại khi bước sau lỗi (mục 5.3 quy tắc 7)
            conn.execute(
                "UPDATE discovered_videos SET transcript_text = ? WHERE video_id = ?",
                (None if segments is None else json.dumps(segments, ensure_ascii=False), vid),
            )
            conn.commit()
            n_segs = len(segments) if segments is not None else 0
            sep_note = ", đã tách nhạc" if vocals_sep else ""
            print(f"[S1 {idx}/{s1_total}] {vid}: OK ({n_segs} đoạn{sep_note}, {time.monotonic() - t0:.1f}s)", flush=True)
        except Exception as exc:
            print(f"[S1 {idx}/{s1_total}] {vid}: LỖI ({type(exc).__name__}: {exc})", flush=True)
            errors[vid] = f"S1: {type(exc).__name__}: {exc}"
            del work[vid]

    # Giải phóng VRAM của S1 (ví dụ PhoWhisper-large) trước khi Ollama nạp model lớn
    providers_map = getattr(gateway, "_providers", None)
    if isinstance(providers_map, dict):
        for prov in providers_map.values():
            unload_fn = getattr(prov, "unload", None)
            if callable(unload_fn):
                unload_fn()

    # Pass 2b – Agent lọc chính tả câu từ & xuất .srt (mặc định bật ở Phase 1)
    if should_clean and work:
        clean_total = len(work)
        for idx, (vid, w) in enumerate(work.items(), start=1):
            segs = w.get("segments")
            if not segs:
                w["clean_info"] = {"status": "skipped", "changes": [], "model_ref": None}
                continue
            t0 = time.monotonic()
            print(f"[Cleaner {idx}/{clean_total}] {vid}: rà soát chính tả {len(segs)} câu...", flush=True)
            clean_res = clean_transcript_segments(gateway, vid, segs, metadata=w.get("metadata"))
            w["segments"] = clean_res["segments"]
            w["clean_info"] = clean_res
            conn.execute(
                "UPDATE discovered_videos SET transcript_text = ? WHERE video_id = ?",
                (json.dumps(w["segments"], ensure_ascii=False), vid),
            )
            conn.commit()
            n_chg = len(clean_res.get("changes") or [])
            mref = clean_res.get("model_ref") or "-"
            print(
                f"[Cleaner {idx}/{clean_total}] {vid}: {clean_res['status']} ({mref}, sửa {n_chg}/{len(segs)} câu, "
                f"{time.monotonic() - t0:.1f}s)",
                flush=True,
            )

    if srt_root is not None:
        for vid, w in work.items():
            srt_body = segments_to_srt(w.get("segments") or [])
            if srt_body:
                srt_root.mkdir(parents=True, exist_ok=True)
                (srt_root / f"{vid}.srt").write_text(srt_body, encoding="utf-8")

    # Pass 3 – Phase 1: chỉ lưu thời lượng + metadata sạch, bỏ qua V3; Phase 2: khung hình, pHash, V3
    if phase == 1:
        p1_total = len(work)
        for idx, (vid, w) in enumerate(work.items(), start=1):
            duration = tools.duration(w["video"])
            clean_info = w.get("clean_info") or {}
            analysis = {
                "pass": "1-text",
                "phase": 1,
                "do_dai_giay": duration,
                "vocals_separated": bool(w.get("vocals_separated")),
                "cleaning_status": clean_info.get("status"),
                "cleaning_changes": clean_info.get("changes") or [],
            }
            conn.execute(
                "INSERT INTO video_analyses (analysis_id, video_id, analysis_json, model_ref, confidence) "
                "VALUES (?, ?, ?, ?, ?)",
                (
                    uuid.uuid4().hex,
                    vid,
                    json.dumps(analysis, ensure_ascii=False),
                    clean_info.get("model_ref"),
                    None,
                ),
            )
            conn.commit()
            print(f"[Phase 1 {idx}/{p1_total}] {vid}: đã lưu lời thoại sạch & bỏ qua V3.", flush=True)
    else:
        v3_total = len(work)
        for idx, (vid, w) in enumerate(list(work.items()), start=1):
            t0 = time.monotonic()
            print(f"[V3 {idx}/{v3_total}] {vid}: trích khung hình & chấm cảnh...", flush=True)
            try:
                duration = tools.duration(w["video"])
                frames = tools.extract_frames(w["video"], w["folder"] / "frames", max_frames_for(duration, acfg))
                phashes = [{"t": f["t"], "phash": tools.phash(f["path"])} for f in frames]
                sheets = tools.contact_sheets(
                    [f["path"] for f in frames],
                    int(acfg["contact_sheet_max_images"]),
                    int(acfg["contact_sheet_max_side"]),
                )
                scenes = [{"index": f["scene_index"], "t": f["t"]} for f in frames]
                variables = {"video_id": vid, "duration_sec": duration, "scenes": scenes}  # không có lời thoại
                v3_outputs: list[dict[str, Any]] = []
                model_ref = None
                for sheet in sheets:
                    res = gateway.json("V3", V3Output, variables, subject_ref=vid, images=[sheet])
                    if res.status not in ("ok", "repaired") or res.output is None:
                        raise RuntimeError(f"V3 {res.status}")
                    v3_outputs.append(res.output)
                    model_ref = res.model_ref
                v3 = v3_outputs[0] if len(v3_outputs) == 1 else _merge_v3(v3_outputs)
            except Exception as exc:
                print(f"[V3 {idx}/{v3_total}] {vid}: LỖI ({type(exc).__name__}: {exc})", flush=True)
                errors[vid] = f"V3: {type(exc).__name__}: {exc}"
                del work[vid]
                continue
            n_scenes = _scene_count(frames)
            analysis: dict[str, Any] = {
                "pass": "2-3",
                "scenes": scenes,
                "so_canh": n_scenes,
                "asl_giay": _asl(n_scenes, duration),
                "do_dai_giay": duration,
            }
            analysis["v3"] = v3
            conn.execute(
                "UPDATE discovered_videos SET frame_phashes_json = ? WHERE video_id = ?",
                (json.dumps(phashes), vid),
            )
            conn.execute(
                "INSERT INTO video_analyses (analysis_id, video_id, analysis_json, model_ref, confidence) "
                "VALUES (?, ?, ?, ?, ?)",
                (uuid.uuid4().hex, vid, json.dumps(analysis, ensure_ascii=False), model_ref, v3.get("confidence")),
            )
            conn.commit()
            print(
                f"[V3 {idx}/{v3_total}] {vid}: OK ({n_scenes} cảnh, a5={v3.get('a5')}, a6={v3.get('a6')}, c2={v3.get('c2')}, {time.monotonic() - t0:.1f}s)",
                flush=True,
            )

    # L2 (J8a) cho cả lô; lỗi J8a không giữ file lại (file vẫn xóa ngay sau đây)
    j8a: dict[str, Any] = {}
    if after_analysis is not None:
        l2_total = len(work)
        for idx, vid in enumerate(list(work), start=1):
            t0 = time.monotonic()
            print(f"[L2 {idx}/{l2_total}] {vid}: tổng hợp storyboard J8a...", flush=True)
            try:
                out = after_analysis(vid)
                j8a[vid] = out
                status = out.get("status") if isinstance(out, dict) else "ok"
                print(f"[L2 {idx}/{l2_total}] {vid}: {status} ({time.monotonic() - t0:.1f}s)", flush=True)
            except Exception as exc:
                print(f"[L2 {idx}/{l2_total}] {vid}: LỖI ({type(exc).__name__}: {exc})", flush=True)
                errors[vid] = f"L2: {type(exc).__name__}: {exc}"

    # Phân tích xong (Pass 2, Pass 3, J8a) → xóa file nếu không bật keep_files (mục 5.3 quy tắc 6)
    deleted: list[str] = []
    if not keep_files:
        for vid, w in work.items():
            if remove_cache(w["folder"]):
                _mark_deleted(conn, vid)
                deleted.append(vid)
            else:
                errors[vid] = "không xóa được thư mục cache; chạy lại `reference purge`"
    return {"analyzed": list(work), "errors": errors, "deleted": deleted, "j8a": j8a}


def _max_or_none(values: list[Any]) -> int | None:
    nums = [int(v) for v in values if v is not None]
    return max(nums) if nums else None


def _merge_v3(outputs: list[dict[str, Any]]) -> dict[str, Any]:
    """Nhiều contact sheet: điểm lấy cao nhất (tiêu chí có xuất hiện ở bất kỳ đoạn nào), cảnh nối tiếp.
    Cách gộp do T2b chọn, đặc tả chưa quy định (docs/spec_issues.md S-008)."""
    return {
        "a5": _max_or_none([o.get("a5") for o in outputs]),
        "a6": _max_or_none([o.get("a6") for o in outputs]),
        "c2": _max_or_none([o.get("c2") for o in outputs]),
        "scenes": [s for o in outputs for s in o.get("scenes", [])],
        "confidence": min(o["confidence"] for o in outputs),
    }


def purge(conn: sqlite3.Connection, cache_dir: Path) -> list[str]:
    """Xóa mọi thư mục còn sót trong cache; video fetched → deleted + media_deleted_at."""
    cache_dir = Path(cache_dir)
    removed: list[str] = []
    if not cache_dir.is_dir():
        return removed
    for child in list(cache_dir.iterdir()):
        if child.is_dir():
            if not remove_cache(child):
                continue
        else:
            child.unlink(missing_ok=True)
        row = conn.execute("SELECT download_status FROM discovered_videos WHERE video_id = ?", (child.name,)).fetchone()
        if row is not None and row["download_status"] == "fetched":
            _mark_deleted(conn, child.name)
            removed.append(child.name)
    return removed
