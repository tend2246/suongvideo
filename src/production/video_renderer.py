"""Render video Pipeline A bằng FFmpeg (đặc tả mục 15.1, 15.2, 15.4, 15.5, 12.4; RENDER-01).

Mỗi slot: cắt đoạn clip theo `clip_start_sec..clip_end_sec` (giây tuyệt đối trong file nguồn), đổi tốc độ theo
`fit.stretch`, scale+crop "cover" về khung 9:16, đặt fps; nối các slot; đốt phụ đề ASS;
tiếng = voice master (và nhạc nền có ducking nếu có).
Tiếng gốc của clip bị bỏ (audio_policy mặc định `mute_original`). SFX theo anchor chưa làm ở T7.
Chỉ biến đổi để trình bày (mục 15.2): không lật, không crop ngẫu nhiên, không đổi màu.
"""

from __future__ import annotations

import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]


class RenderError(RuntimeError):
    pass


def _esc_filter_path(path: Path) -> str:
    """Escape hai lớp của ffmpeg: giá trị option (`:` và `'`), rồi cả filtergraph. Thiếu lớp hai thì `C:/...` hỏng."""
    s = str(path).replace("\\", "/")
    for ch in (":", "'"):
        s = s.replace(ch, "\\" + ch)
    for ch in ("\\", "'", ",", "[", "]", ";"):
        s = s.replace(ch, "\\" + ch)
    return s


def _focus_center(clip: dict[str, Any]) -> tuple[float, float]:
    raw = clip.get("focus_region_json")
    try:
        region = json.loads(raw) if raw else None
    except (TypeError, json.JSONDecodeError):
        region = None
    if isinstance(region, list) and len(region) == 4:
        x, y, w, h = (float(v) for v in region)
        return min(max(x + w / 2, 0.0), 1.0), min(max(y + h / 2, 0.0), 1.0)
    return 0.5, 0.5


def _slot_filter(i: int, d: dict[str, Any], clip: dict[str, Any], cfg_render: dict[str, Any], length: float) -> str:
    w, h, fps = int(cfg_render["width"]), int(cfg_render["height"]), int(cfg_render["fps"])
    start, end = float(d["clip_start_sec"]), float(d["clip_end_sec"])
    stretch = float((d.get("fit") or {}).get("stretch", 1.0))
    fx, fy = _focus_center(clip)
    crop = f"crop={w}:{h}:x='max(0,min(iw-{w},{fx:.4f}*iw-{w}/2))':y='max(0,min(ih-{h},{fy:.4f}*ih-{h}/2))'"
    parts = [
        f"trim=start={start:.3f}:end={end:.3f}",
        f"setpts=(PTS-STARTPTS)*{stretch:.6f}",
        f"scale={w}:{h}:force_original_aspect_ratio=increase",
        crop,
        f"fps={fps}",
        "setsar=1",
        f"tpad=stop_mode=clone:stop_duration={max(length, 0.0):.3f}",
        f"trim=duration={length:.3f}",
        "setpts=PTS-STARTPTS",
    ]
    return f"[{i}:v]" + ",".join(parts) + f"[v{i}]"


def render_video(
    edit_plan: dict[str, Any],
    clips: dict[str, dict[str, Any]],
    voice_path: Path,
    ass_path: Path | None,
    out_dir: Path,
    cfg: dict[str, Any],
    *,
    music_path: Path | None = None,
    font_dir: Path | None = None,
) -> Path:
    r = cfg["render"]
    details = edit_plan.get("slot_details") or []
    if not details:
        raise RenderError("edit_plan không có slot_details")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    final = out_dir / "final.mp4"

    cmd: list[str] = ["ffmpeg", "-y", "-v", "error"]
    chains: list[str] = []
    lengths: list[float] = []
    for i, d in enumerate(details):
        clip = clips[d["clip_id"]]
        length = float(d.get("slot_duration_sec") or d["audio_duration_sec"])
        lengths.append(length)
        cmd += ["-i", str(clip["file_path"])]
        chains.append(_slot_filter(i, d, clip, r, length))
    n = len(details)
    total = sum(lengths)
    concat_in = "".join(f"[v{i}]" for i in range(n))
    video_label = "vcat"
    chains.append(f"{concat_in}concat=n={n}:v=1:a=0[{video_label}]")
    if ass_path is not None:
        sub = f"ass=filename={_esc_filter_path(ass_path)}"
        fonts = font_dir if font_dir is not None else REPO_ROOT / cfg.get("fonts", {}).get("dir", "assets/fonts")
        if Path(fonts).is_dir():
            sub += f":fontsdir={_esc_filter_path(Path(fonts))}"
        chains.append(f"[{video_label}]{sub}[vsub]")
        video_label = "vsub"
    chains.append(f"[{video_label}]format={r['pix_fmt']}[vout]")

    cmd += ["-i", str(voice_path)]
    voice_idx = n
    if music_path is not None:
        cmd += ["-stream_loop", "-1", "-i", str(music_path)]
        a = cfg["audio"]
        d_cfg = a["ducking"]
        chains.append(f"[{voice_idx}:a]apad,asplit=2[vo1][vo2]")
        chains.append(f"[{voice_idx + 1}:a]volume={a['bgm_volume']}[bgm]")
        chains.append(
            f"[bgm][vo2]sidechaincompress=threshold={d_cfg['threshold']}:ratio={d_cfg['ratio']}"
            f":attack={d_cfg['attack_ms']}:release={d_cfg['release_ms']}[duck]"
        )
        chains.append(f"[vo1][duck]amix=inputs=2:duration=first:normalize=0,alimiter=limit={a['limiter']}[aout]")
    else:
        chains.append(f"[{voice_idx}:a]apad[aout]")

    vcodec = str(r["video_codec"])
    if r.get("encoder") == "nvenc":
        vcodec = "h264_nvenc"
        venc = ["-c:v", vcodec, "-preset", str(r["nvenc_preset"]), "-cq", str(r["crf"])]
    else:
        venc = ["-c:v", vcodec, "-preset", str(r["preset"]), "-crf", str(r["crf"])]
    cmd += ["-filter_complex", ";".join(chains), "-map", "[vout]", "-map", "[aout]", *venc]
    cmd += ["-pix_fmt", str(r["pix_fmt"]), "-r", str(r["fps"]), "-c:a", str(r["audio_codec"])]
    cmd += ["-b:a", str(r["audio_bitrate"]), "-ac", "2", "-t", f"{total:.3f}"]
    if r.get("faststart", True):
        cmd += ["-movflags", "+faststart"]
    cmd.append(str(final))
    proc = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=1800, check=False)
    if proc.returncode != 0 or not final.is_file():
        raise RenderError(f"ffmpeg render lỗi (mã {proc.returncode}): {proc.stderr[-800:]}")
    return final


def write_manifest(
    path: Path,
    *,
    edit_plan: dict[str, Any],
    clips: dict[str, dict[str, Any]],
    tts: dict[str, Any],
    render: dict[str, Any],
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    details = edit_plan.get("slot_details") or []
    clip_ids: list[str] = []
    for d in details:
        if d["clip_id"] not in clip_ids:
            clip_ids.append(d["clip_id"])
    w, h = int(render.get("width", 0)), int(render.get("height", 0))
    sources: dict[str, Any] = {}
    for cid in clip_ids:
        c = clips.get(cid, {})
        sw, sh = c.get("width"), c.get("height")
        sources[cid] = {
            "width": sw,
            "height": sh,
            "fps": c.get("fps"),
            # phép biến đổi hình (mục 15.1): scale cover + crop; scale > 1 nghĩa là nguồn nhỏ hơn khung phải phóng lên
            "scale_factor": round(max(w / sw, h / sh), 3) if sw and sh and w and h else None,
        }
    manifest: dict[str, Any] = {
        "genome_id": edit_plan["genome_id"],
        "variant_code": edit_plan["variant_code"],
        "product_id": edit_plan["product_id"],
        "pipeline_type": edit_plan["pipeline_type"],
        "blueprint_ids": list(edit_plan.get("blueprint_ids") or []),
        "clip_ids": clip_ids,
        "source_resolutions": sources,
        "tts": tts,
        "render": render,
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    if extra:
        manifest.update(extra)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest
