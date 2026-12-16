"""Nạp footage có quyền vào pool Pipeline A (đặc tả mục 9.1–9.3; D-041, S-023).

- `register_asset`: chỉ nhận owned | licensed | shop_owned, đủ trường quyền mục 9.3; từ chối file trong
  data/reference_cache/ và mọi nguồn `reference_only`.
- `index_asset`: ffprobe → tách cảnh (bộ lọc scene của ffmpeg) → chia clip → đo chất lượng → tag V1 qua Model Gateway
  → ghi bảng `clips`. Ngưỡng chất lượng null thì clip nhận `review` (không tự duyệt, không loại).
"""

from __future__ import annotations

import hashlib
import json
import math
import sqlite3
import statistics
import tempfile
from itertools import pairwise
from pathlib import Path
from typing import Any, Literal, Protocol

import yaml
from PIL import Image, ImageFilter, ImageStat
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from src.analysis.media_tools import FfmpegMediaTools, MediaToolError, _exe, _run
from src.core.schemas import PRODUCTION_RIGHTS, RightsStatus
from src.models.gateway import ModelGateway

REPO_ROOT = Path(__file__).resolve().parents[2]
REF_CACHE_MARK = "reference_cache"

ROLE_TAXONOMY: frozenset[str] = frozenset(
    {
        "hook_visual",
        "hook_pain",
        "product_reveal",
        "unboxing",
        "product_overview",
        "closeup_detail",
        "how_to_use",
        "demo_action",
        "proof_visual",
        "comparison",
        "objection_handle",
        "try_on",
        "outfit_full_body",
        "outfit_detail",
        "lifestyle_context",
        "reaction",
        "transition",
        "cta_product",
    }
)


class RightsError(ValueError):
    """Asset không đủ điều kiện vào production pool (mục 9.3, 5.8)."""


class RightsInfo(BaseModel):
    source_type: str
    owner: str
    license_type: str
    permission_reference: str
    captured_at: str
    allowed_usage: list[str]
    rights_status: RightsStatus
    shop_id: str | None = None

    @field_validator("source_type", "owner", "license_type", "permission_reference", "captured_at")
    @classmethod
    def _not_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("trường quyền không được rỗng (mục 9.3)")
        return v

    @field_validator("allowed_usage")
    @classmethod
    def _usage(cls, v: list[str]) -> list[str]:
        if not v:
            raise ValueError("allowed_usage không được rỗng")
        return v

    @model_validator(mode="after")
    def _shop(self) -> RightsInfo:
        if self.rights_status == "shop_owned" and not self.shop_id:
            raise ValueError("shop_owned bắt buộc có shop_id (mục 9.3)")
        return self


def register_asset(
    conn: sqlite3.Connection,
    file_path: Path,
    product_id: str,
    rights: RightsInfo,
    asset_type: str = "raw_footage",
) -> str:
    path = Path(file_path)
    if rights.rights_status not in PRODUCTION_RIGHTS:
        raise RightsError(
            f"Quyền '{rights.rights_status}' không được vào production pool; chỉ nhận {sorted(PRODUCTION_RIGHTS)}"
        )
    if REF_CACHE_MARK in str(path).replace("\\", "/"):
        raise RightsError(f"{path} nằm trong data/reference_cache/; video tham khảo không vào pool")
    if not path.is_file():
        raise RightsError(f"Không thấy file {path}")
    abs_path = str(path.resolve())
    asset_id = "A-" + hashlib.sha1(abs_path.encode("utf-8")).hexdigest()[:12]
    conn.execute(
        "INSERT OR IGNORE INTO media_assets (asset_id, product_id, asset_type, file_path, source_type, owner, "
        "license_type, permission_reference, allowed_usage_json, rights_status, shop_id, metadata_json) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            asset_id,
            product_id,
            asset_type,
            abs_path,
            rights.source_type,
            rights.owner,
            rights.license_type,
            rights.permission_reference,
            json.dumps(rights.allowed_usage, ensure_ascii=False),
            rights.rights_status,
            rights.shop_id,
            json.dumps({"captured_at": rights.captured_at}, ensure_ascii=False),
        ),
    )
    conn.commit()
    return asset_id


def plan_segments(duration: float, scene_starts: list[float], cfg_clips: dict[str, Any]) -> list[tuple[float, float]]:
    """Cắt theo cảnh; cảnh ngắn hơn `min_keep_sec` gộp vào cảnh trước (cảnh đầu thì gộp vào sau); cảnh dài hơn
    `target_max_sec` chia đều (đặc tả mục 9.1 bước 2: khoảng khuyến nghị, không phải luật cứng)."""
    min_keep = float(cfg_clips["min_keep_sec"])
    max_len = float(cfg_clips["target_max_sec"])
    cuts = sorted({round(t, 3) for t in scene_starts if 0.0 < t < duration})
    edges = [0.0, *cuts, duration]
    scenes = list(pairwise(edges))
    merged: list[tuple[float, float]] = []
    carry: float | None = None
    for s, e in scenes:
        if carry is not None:
            s, carry = carry, None
        if e - s < min_keep:
            if merged:
                merged[-1] = (merged[-1][0], e)
            else:
                carry = s
            continue
        merged.append((s, e))
    if carry is not None:
        merged.append((carry, duration))
    out: list[tuple[float, float]] = []
    for s, e in merged:
        parts = max(1, math.ceil((e - s) / max_len - 1e-9))
        step = (e - s) / parts
        out += [(s + i * step, s + (i + 1) * step if i < parts - 1 else e) for i in range(parts)]
    return out


_LAPLACIAN = ImageFilter.Kernel((3, 3), [0, 1, 0, 1, -4, 1, 0, 1, 0], scale=4, offset=128)


def variance_of_laplacian(image: Image.Image) -> float:
    """Độ nét = phương sai của Laplacian trên ảnh xám (đã thu nhỏ nếu quá lớn); ảnh phẳng = 0."""
    gray = image.convert("L")
    if max(gray.size) > 512:
        gray.thumbnail((512, 512))
    response = gray.filter(_LAPLACIAN)
    var = ImageStat.Stat(response).var[0]
    return float(var) * 16.0  # bù scale=4 của kernel


def quality_decision(metrics: dict[str, float], profile: dict[str, Any]) -> Literal["usable", "review", "reject"]:
    """Quyết định theo profile camera/asset (mục 9.1 bước 3). Ngưỡng null thì không đủ căn cứ → `review` (S-023)."""
    blur, bright, black = metrics["blur"], metrics["brightness"], metrics["black_ratio"]
    rj_blur, rv_blur = profile.get("blur_reject_below"), profile.get("blur_review_below")
    b_min, b_max = profile.get("brightness_min"), profile.get("brightness_max")
    black_max = profile.get("black_ratio_reject_above")
    if rj_blur is not None and blur < rj_blur:
        return "reject"
    if b_min is not None and bright < b_min:
        return "reject"
    if b_max is not None and bright > b_max:
        return "reject"
    if black_max is not None and black > black_max:
        return "reject"
    if any(v is None for v in (rj_blur, rv_blur, b_min, b_max, black_max)):
        return "review"
    if rv_blur is not None and blur < rv_blur:
        return "review"
    return "usable"


class V1Tag(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action_vi: str
    shot_type: str
    role_tags: list[str]
    objects: list[str]
    product_visibility: str
    has_human_face: bool
    has_clear_logo: bool
    has_text_on_screen: bool
    focus_region: list[float] | None = None
    tag_confidence: float = Field(ge=0.0, le=1.0)

    @field_validator("role_tags")
    @classmethod
    def _roles(cls, v: list[str]) -> list[str]:
        bad = [t for t in v if t not in ROLE_TAXONOMY]
        if bad:
            raise ValueError(f"role_tags ngoài taxonomy mục 9.2: {bad}")
        return v


class FootageTools(Protocol):
    def probe(self, video: Path) -> dict[str, Any]: ...

    def scene_starts(self, video: Path) -> list[float]: ...

    def frames_at(self, video: Path, times: list[float], out_dir: Path) -> list[Path]: ...


def load_analysis_cfg() -> dict[str, Any]:
    data = yaml.safe_load((REPO_ROOT / "configs" / "discovery_sources.yaml").read_text(encoding="utf-8"))
    cfg: dict[str, Any] = data["reference_fetcher"]["analysis"]
    return cfg


class FfmpegFootageTools:
    def __init__(self, cfg_analysis: dict[str, Any] | None = None) -> None:
        self.media = FfmpegMediaTools(cfg_analysis if cfg_analysis is not None else load_analysis_cfg())

    def probe(self, video: Path) -> dict[str, Any]:
        proc = _run(
            [_exe("ffprobe"), "-v", "error", "-show_format", "-show_streams", "-of", "json", str(video)], timeout=60
        )
        data = json.loads(proc.stdout)
        streams = data.get("streams", [])
        v = next((s for s in streams if s.get("codec_type") == "video"), None)
        if v is None:
            raise MediaToolError(f"{video} không có luồng hình")
        rotation = 0
        for sd in v.get("side_data_list") or []:
            if "rotation" in sd:
                rotation = int(sd["rotation"])
        rotation = rotation or int(v.get("tags", {}).get("rotate", 0) or 0)
        width, height = int(v["width"]), int(v["height"])
        if abs(rotation) % 180 == 90:
            width, height = height, width
        num, _, den = str(v.get("avg_frame_rate", "0/1")).partition("/")
        fps = float(num) / float(den or 1) if float(den or 1) else 0.0
        return {
            "duration": float(data["format"]["duration"]),
            "width": width,
            "height": height,
            "fps": fps,
            "codec": v.get("codec_name"),
            "has_audio": any(s.get("codec_type") == "audio" for s in streams),
            "rotation": rotation,
        }

    def scene_starts(self, video: Path) -> list[float]:
        return self.media.scene_times(video)

    def frames_at(self, video: Path, times: list[float], out_dir: Path) -> list[Path]:
        out_dir.mkdir(parents=True, exist_ok=True)
        paths: list[Path] = []
        for i, t in enumerate(times):
            p = out_dir / f"f_{i:03d}.jpg"
            _run(
                [
                    _exe("ffmpeg"),
                    "-y",
                    "-v",
                    "error",
                    "-ss",
                    f"{t:.3f}",
                    "-i",
                    str(video),
                    "-frames:v",
                    "1",
                    "-q:v",
                    "3",
                    str(p),
                ],
                timeout=120,
            )
            if p.is_file():
                paths.append(p)
        return paths


def _frame_metrics(frames: list[Path], black_mean: float) -> dict[str, float]:
    blurs: list[float] = []
    brights: list[float] = []
    black = 0
    for p in frames:
        with Image.open(p) as im:
            gray = im.convert("L")
            mean = float(ImageStat.Stat(gray).mean[0])
            blurs.append(variance_of_laplacian(gray))
        brights.append(mean)
        if mean < black_mean:
            black += 1
    if not frames:
        return {"blur": 0.0, "brightness": 0.0, "black_ratio": 1.0}
    return {
        "blur": float(statistics.median(blurs)),
        "brightness": float(statistics.mean(brights)),
        "black_ratio": black / len(frames),
    }


def _times_in(start: float, end: float, ratios: list[float]) -> list[float]:
    return [start + (end - start) * r for r in ratios]


def _clip_id(asset_id: str, start_ms: int, end_ms: int) -> str:
    return f"C-{asset_id.removeprefix('A-')}-{start_ms}-{end_ms}"


def index_asset(
    conn: sqlite3.Connection,
    asset_id: str,
    gateway: ModelGateway,
    cfg: dict[str, Any],
    tools: FootageTools | None = None,
    *,
    reject_faces: bool = False,
) -> list[str]:
    """`reject_faces`: clip V1 thấy mặt người nhận `reject`; clip V1 không gắn tag được thì không ghi (chưa kiểm
    được mặt), để lần chạy sau thử lại. Clip đã ghi từ trước mà có mặt hoặc chưa có tag cũng chuyển `reject`."""
    asset = conn.execute("SELECT * FROM media_assets WHERE asset_id = ?", (asset_id,)).fetchone()
    if asset is None:
        raise RightsError(f"Asset {asset_id} chưa đăng ký (register_asset)")
    if asset["rights_status"] not in PRODUCTION_RIGHTS or REF_CACHE_MARK in str(asset["file_path"]):
        raise RightsError(f"Asset {asset_id} không đủ điều kiện vào production pool")
    footage = tools if tools is not None else FfmpegFootageTools()
    video = Path(asset["file_path"])
    info = footage.probe(video)
    clips_cfg = cfg["clips"]
    profile = cfg["quality"]["default"]
    segments = plan_segments(float(info["duration"]), footage.scene_starts(video), clips_cfg)
    ratios_q = [(i + 0.5) / int(clips_cfg["frames_for_quality"]) for i in range(int(clips_cfg["frames_for_quality"]))]
    ratios_v1 = [float(r) for r in clips_cfg["v1_frame_ratios"]]
    media = FfmpegMediaTools({})
    ids: list[str] = []
    with tempfile.TemporaryDirectory(prefix="svf_pool_") as tmp:
        for s, e in segments:
            start_ms, end_ms = round(s * 1000), round(e * 1000)
            clip_id = _clip_id(asset_id, start_ms, end_ms)
            if conn.execute("SELECT 1 FROM clips WHERE clip_id = ?", (clip_id,)).fetchone():
                ids.append(clip_id)
                if reject_faces:
                    conn.execute(
                        "UPDATE clips SET review_status = 'reject' "
                        "WHERE clip_id = ? AND (has_human_face = 1 OR tag_confidence IS NULL)",
                        (clip_id,),
                    )
                continue
            work = Path(tmp) / clip_id
            metrics = _frame_metrics(
                footage.frames_at(video, _times_in(s, e, ratios_q), work / "q"), float(clips_cfg["black_frame_mean"])
            )
            decision = quality_decision(metrics, profile)
            tag: V1Tag | None = None
            if decision != "reject":
                frames = footage.frames_at(video, _times_in(s, e, ratios_v1), work / "v1")
                if frames:
                    sheets = media.contact_sheets(
                        frames, int(clips_cfg["v1_frames"]), int(clips_cfg["contact_sheet_max_side"])
                    )
                    variables = {"clip_id": clip_id, "duration_sec": round(e - s, 2), "roles": sorted(ROLE_TAXONOMY)}
                    try:
                        res = gateway.json("V1", V1Tag, variables, subject_ref=clip_id, images=sheets[:1])
                        if res.output is not None and res.status in ("ok", "repaired"):
                            tag = V1Tag.model_validate(res.output)
                    except Exception:
                        tag = None
            status = decision if tag is not None or decision == "reject" else "review"
            if tag is None and decision == "usable":
                status = "review"
            if reject_faces and decision != "reject":
                if tag is None:
                    continue
                if tag.has_human_face:
                    status = "reject"
            ids.append(clip_id)
            conn.execute(
                "INSERT INTO clips (clip_id, asset_id, product_id, file_path, start_ms, end_ms, duration_sec, width, "
                "height, fps, action_vi, shot_type, role_tags_json, objects_json, blur_score, focus_region_json, "
                "has_clear_logo, has_text_on_screen, has_human_face, audio_policy, tag_confidence, review_status) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    clip_id,
                    asset_id,
                    asset["product_id"],
                    str(video),
                    start_ms,
                    end_ms,
                    round(e - s, 3),
                    info.get("width"),
                    info.get("height"),
                    info.get("fps"),
                    tag.action_vi if tag else None,
                    tag.shot_type if tag else None,
                    json.dumps(tag.role_tags if tag else [], ensure_ascii=False),
                    json.dumps(tag.objects if tag else [], ensure_ascii=False),
                    metrics["blur"],
                    json.dumps(tag.focus_region) if tag and tag.focus_region else None,
                    int(tag.has_clear_logo) if tag else 0,
                    int(tag.has_text_on_screen) if tag else 0,
                    int(tag.has_human_face) if tag else 0,
                    clips_cfg["default_audio_policy"],
                    tag.tag_confidence if tag else None,
                    status,
                ),
            )
    conn.commit()
    return ids


__all__ = [
    "ROLE_TAXONOMY",
    "FfmpegFootageTools",
    "FootageTools",
    "RightsError",
    "RightsInfo",
    "V1Tag",
    "index_asset",
    "plan_segments",
    "quality_decision",
    "register_asset",
    "variance_of_laplacian",
]
