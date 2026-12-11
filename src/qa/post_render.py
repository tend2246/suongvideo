"""QA sau render (đặc tả mục 16.5; QA-01, RENDER-01).

ffprobe kiểm định dạng; blackdetect, silencedetect, volumedetect, freezedetect kiểm khung đen, câm, clipping, đứng hình;
kiểm phụ đề trong safe zone và manifest đủ khóa. Mức nặng của từng mục đọc từ `post_render.<mục>.severity`
(`fail` → video không đạt, `warn` → cần người xem). Chống chép với video gốc (mục 17.6) chạy ở T10, ghi `pending`.
Chỉ khi QA đạt mới đánh dấu `render_status = complete`.
"""

from __future__ import annotations

import json
import re
import sqlite3
import subprocess
from pathlib import Path
from typing import Any

from src.production.subtitle_gen import check_safe_zone

VIDEO_CODEC_NAMES = {"libx264": "h264", "h264_nvenc": "h264", "libx265": "hevc", "hevc_nvenc": "hevc"}


def probe_video(path: Path) -> dict[str, Any]:
    proc = subprocess.run(
        ["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)],
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    data = json.loads(proc.stdout)
    streams = data.get("streams", [])
    v: dict[str, Any] = next((s for s in streams if s.get("codec_type") == "video"), {})
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    num, _, den = str(v.get("avg_frame_rate", "0/1")).partition("/")
    fps = float(num) / float(den) if float(den or 0) else 0.0
    return {
        "width": v.get("width"),
        "height": v.get("height"),
        "fps": fps,
        "vcodec": v.get("codec_name"),
        "pix_fmt": v.get("pix_fmt"),
        "acodec": a.get("codec_name") if a else None,
        "has_audio": a is not None,
        "duration": float(data["format"]["duration"]),
    }


def _detect(video: Path, cfg_pr: dict[str, Any], has_audio: bool) -> str:
    blk, frz, sil = cfg_pr["black"], cfg_pr["freeze"], cfg_pr["silence"]
    vf = (
        f"blackdetect=d={blk['min_duration_sec']}:pix_th={blk['pix_th']},"
        f"freezedetect=n={frz['noise_db']}dB:d={frz['min_duration_sec']}"
    )
    cmd = ["ffmpeg", "-hide_banner", "-nostats", "-i", str(video), "-vf", vf]
    if has_audio:
        cmd += ["-af", f"silencedetect=n={sil['noise_db']}dB:d={sil['min_duration_sec']},volumedetect"]
    cmd += ["-f", "null", "-"]
    proc = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=900, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg phân tích lỗi: {proc.stderr[-400:]}")
    return proc.stderr


def _check(name: str, severity: str, problem: str | None) -> dict[str, str]:
    if problem is None:
        return {"status": "pass", "detail": "đạt"}
    return {"status": "fail" if severity == "fail" else "warn", "detail": problem}


def run_post_render(
    video: Path,
    cfg: dict[str, Any],
    *,
    manifest: dict[str, Any] | None = None,
    ass_text: str | None = None,
    style: dict[str, Any] | None = None,
    out_path: Path | None = None,
) -> dict[str, Any]:
    r, pr = cfg["render"], cfg["post_render"]
    info = probe_video(video)
    checks: dict[str, dict[str, str]] = {}

    problems: list[str] = []
    if (info["width"], info["height"]) != (r["width"], r["height"]):
        problems.append(f"độ phân giải {info['width']}x{info['height']} khác {r['width']}x{r['height']}")
    if abs(float(info["fps"]) - float(r["fps"])) > 0.01:
        problems.append(f"fps {info['fps']:.3f} khác {r['fps']}")
    if info["vcodec"] != VIDEO_CODEC_NAMES.get(r["video_codec"], r["video_codec"]):
        problems.append(f"codec hình {info['vcodec']} khác {r['video_codec']}")
    if info["pix_fmt"] != r["pix_fmt"]:
        problems.append(f"pix_fmt {info['pix_fmt']} khác {r['pix_fmt']}")
    if not info["has_audio"]:
        problems.append("không có luồng audio")
    elif info["acodec"] != r["audio_codec"]:
        problems.append(f"codec audio {info['acodec']} khác {r['audio_codec']}")
    checks["format"] = _check("format", "fail", "; ".join(problems) or None)

    log = _detect(video, pr, bool(info["has_audio"]))
    duration = float(info["duration"])

    blacks = [float(m) for m in re.findall(r"black_duration:([0-9.]+)", log)]
    checks["black"] = _check(
        "black",
        pr["black"]["severity"],
        f"{len(blacks)} đoạn khung đen, dài nhất {max(blacks):.2f}s" if blacks else None,
    )

    freezes = [float(m) for m in re.findall(r"freeze_duration: ([0-9.]+)", log)]
    if not freezes:
        starts = re.findall(r"freeze_start: ([0-9.]+)", log)
        freezes = [max(duration - float(s), 0.0) for s in starts]
    checks["freeze"] = _check(
        "freeze",
        pr["freeze"]["severity"],
        f"{len(freezes)} đoạn đứng hình, dài nhất {max(freezes):.2f}s" if freezes else None,
    )

    if info["has_audio"]:
        sil = [float(m) for m in re.findall(r"silence_duration: ([0-9.]+)", log)]
        if not sil:
            sil = [max(duration - float(s), 0.0) for s in re.findall(r"silence_start: ([0-9.]+)", log)]
        checks["silence"] = _check(
            "silence",
            pr["silence"]["severity"],
            f"{len(sil)} đoạn câm, dài nhất {max(sil):.2f}s" if sil else None,
        )
        mv = re.search(r"max_volume: (-?[0-9.]+) dB", log)
        peak = float(mv.group(1)) if mv else None
        clipped = peak is not None and peak >= float(pr["clipping"]["max_volume_db"])
        checks["clipping"] = _check(
            "clipping", pr["clipping"]["severity"], f"đỉnh âm lượng {peak} dB chạm trần" if clipped else None
        )
    else:
        checks["silence"] = {"status": "fail", "detail": "không có audio"}
        checks["clipping"] = {"status": "fail", "detail": "không có audio"}

    if ass_text is not None:
        sz = check_safe_zone(ass_text, style or {}, int(r["width"]), int(r["height"])) if style else []
        checks["subtitle_safe_zone"] = _check("subtitle_safe_zone", "fail", "; ".join(sz) or None)

    required = list(pr["required_manifest_keys"])
    missing = required if manifest is None else [k for k in required if k not in manifest]
    checks["manifest"] = _check("manifest", "fail", f"thiếu khóa manifest: {missing}" if missing else None)

    failures = [f"{k}: {v['detail']}" for k, v in checks.items() if v["status"] == "fail"]
    warnings = [f"{k}: {v['detail']}" for k, v in checks.items() if v["status"] == "warn"]
    status = "fail" if failures else ("review" if warnings else "pass")
    report: dict[str, Any] = {
        "status": status,
        "checks": checks,
        "failures": failures,
        "warnings": warnings,
        "probe": info,
        "anti_copy": "pending",  # mục 17.6, chạy ở T10 trước khi vào hàng chờ
    }
    if out_path is not None:
        Path(out_path).parent.mkdir(parents=True, exist_ok=True)
        Path(out_path).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def update_run_status(conn: sqlite3.Connection, variant_code: str, report: dict[str, Any]) -> bool:
    qa = str(report["status"])
    render = {"pass": "complete", "fail": "qa_failed", "review": "needs_review"}.get(qa, "qa_failed")
    cur = conn.execute(
        "UPDATE production_runs SET qa_status = ?, render_status = ? WHERE variant_code = ?",
        (qa, render, variant_code),
    )
    conn.commit()
    return cur.rowcount > 0
