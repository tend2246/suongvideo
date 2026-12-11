"""Helper dùng chung cho test T7 (Pipeline A: TTS, phụ đề, nạp footage, render, QA).

Mọi media sinh bằng ffmpeg lavfi trong tmp_path (ngắn, độ phân giải nhỏ); không ghi vào tests/fixtures hay
tests/golden; không gọi mạng. Phản hồi giả của Model Gateway ghi vào thư mục của provider `fake` (tmp_path),
mỗi file có trường `_note` nói rõ là dữ liệu giả (D-034).

File này không import module T7 chưa có, để lỗi import nằm ở file test.
"""

from __future__ import annotations

import copy
import json
import random
import sqlite3
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml
from PIL import Image

from src.core.db import open_db
from src.core.schemas import EditPlan
from src.discovery.product_store import upsert_product
from src.models.config import load_models_config
from src.models.gateway import ModelGateway
from src.models.providers.fake import FakeProvider

ROOT = Path(__file__).resolve().parents[1]
PILOT_PRODUCT = "1737346155651237176"
NOW = datetime(2026, 12, 11, tzinfo=UTC)
FAKE_NOTE = "DỮ LIỆU GIẢ cho test T7 (D-034); không phải phản hồi model thật."

ROLES_3 = ["hook_visual", "demo_action", "cta_product"]

# Phản hồi V1 giả hợp lệ (mục 9.1 bước 4)
V1_OK: dict[str, Any] = {
    "action_vi": "Tay gắn sò lạnh vào mặt lưng điện thoại",
    "shot_type": "can",
    "role_tags": ["demo_action", "closeup_detail"],
    "objects": ["sò lạnh", "điện thoại"],
    "product_visibility": "ro",
    "has_human_face": False,
    "has_clear_logo": True,
    "has_text_on_screen": False,
    "focus_region": [0.2, 0.2, 0.6, 0.6],
    "tag_confidence": 0.8,
}
V1_PROMPT = "Vai trò cố định: gắn tag footage.\nclip={{ clip_id }} dur={{ duration_sec }}\nroles={{ roles }}"

# Phản hồi S1 giả: chỉ có segments, không có words
S1_SEGMENTS = {"segments": [{"start": 0.0, "end": 2.0, "text": "gắn sò lạnh vào điện thoại"}], "text": "x"}


# ---------------------------------------------------------------- ffmpeg


def run_ffmpeg(args: list[str]) -> None:
    subprocess.run(["ffmpeg", "-y", "-v", "error", *args], check=True, capture_output=True)


def ffprobe_json(path: Path) -> dict[str, Any]:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    data: dict[str, Any] = json.loads(out)
    return data


def probe_dur(path: Path) -> float:
    return float(ffprobe_json(path)["format"]["duration"])


def stream_of(path: Path, kind: str) -> dict[str, Any]:
    for s in ffprobe_json(path)["streams"]:
        if s["codec_type"] == kind:
            out: dict[str, Any] = s
            return out
    raise AssertionError(f"không có luồng {kind} trong {path}")


def make_wav(
    path: Path, seconds: float = 2.0, *, freq: float = 440.0, amplitude: float = 0.3, rate: int = 24000
) -> Path:
    """Wav mono PCM16: sin `freq` Hz biên độ `amplitude` (0 → câm; 1.0 → chạm trần 0 dBFS)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    expr = f"aevalsrc={amplitude}*sin(2*PI*{freq}*t):d={seconds}:s={rate}"
    run_ffmpeg(["-f", "lavfi", "-i", expr, "-ac", "1", "-c:a", "pcm_s16le", str(path)])
    return path


def make_padded_wav(path: Path, lead: float, body: float, tail: float, *, rate: int = 24000) -> Path:
    """Wav: `lead` giây lặng + `body` giây sin + `tail` giây lặng."""
    path.parent.mkdir(parents=True, exist_ok=True)
    zero = f"aevalsrc=0:d=%s:s={rate}"
    sine = f"aevalsrc=0.3*sin(2*PI*440*t):d={body}:s={rate}"
    inputs = ["-f", "lavfi", "-i", zero % lead, "-f", "lavfi", "-i", sine, "-f", "lavfi", "-i", zero % tail]
    run_ffmpeg([*inputs, "-filter_complex", "[0][1][2]concat=n=3:v=0:a=1", "-ac", "1", "-c:a", "pcm_s16le", str(path)])
    return path


def make_video(
    path: Path,
    *,
    seconds: float = 4.0,
    size: tuple[int, int] = (360, 640),
    fps: int = 30,
    audio: bool = True,
    amplitude: float = 0.2,
    black: tuple[float, float] | None = None,
    static: bool = False,
) -> Path:
    """mp4 h264/yuv420p/aac. `black=(a, b)`: khung đen từ giây a đến b; `static`: hình đứng yên (freeze)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    w, h = size
    src = f"color=c=0x3060c0:s={w}x{h}:r={fps}:d={seconds}" if static else f"testsrc2=s={w}x{h}:r={fps}:d={seconds}"
    vf = "format=yuv420p"
    if black is not None:
        box = f"drawbox=x=0:y=0:w=iw:h=ih:color=black:t=fill:enable='between(t,{black[0]},{black[1]})'"
        vf = f"{box},format=yuv420p"
    cmd = ["-f", "lavfi", "-i", src]
    if audio:
        cmd += ["-f", "lavfi", "-i", f"aevalsrc={amplitude}*sin(2*PI*440*t):d={seconds}:s=24000"]
    cmd += ["-vf", vf, "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-r", str(fps)]
    if audio:
        cmd += ["-c:a", "aac", "-b:a", "128k"]
    cmd += ["-movflags", "+faststart", str(path)]
    run_ffmpeg(cmd)
    return path


def make_footage(
    path: Path, seconds: float = 3.0, size: tuple[int, int] = (480, 854), fps: int = 25, audio: bool = True
) -> Path:
    """Footage thô giả: testsrc2 (chuyển động liên tục), mặc định 480x854 25 fps có tiếng."""
    return make_video(path, seconds=seconds, size=size, fps=fps, audio=audio)


def make_multiscene_footage(
    path: Path, scene_secs: tuple[float, ...] = (3.0, 3.0, 3.0), size: tuple[int, int] = (320, 568), fps: int = 25
) -> Path:
    """Footage ghép nhiều cảnh khác hẳn nhau (testsrc2, smptebars, rgbtestsrc) để bộ lọc scene bắt được."""
    path.parent.mkdir(parents=True, exist_ok=True)
    w, h = size
    kinds = ["testsrc2", "smptebars", "rgbtestsrc", "testsrc"]
    cmd: list[str] = []
    for kind, sec in zip(kinds, scene_secs, strict=False):
        cmd += ["-f", "lavfi", "-i", f"{kind}=s={w}x{h}:r={fps}:d={sec}"]
    n = len(scene_secs)
    graph = "".join(f"[{i}:v]" for i in range(n)) + f"concat=n={n}:v=1:a=0[v]"
    cmd += ["-filter_complex", graph, "-map", "[v]", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p"]
    run_ffmpeg([*cmd, str(path)])
    return path


def make_ass(path: Path, text: str = "Phụ đề thử") -> Path:
    """ASS tối thiểu để renderer đốt vào hình (viết tay, không phụ thuộc subtitle_gen)."""
    path.write_text(
        "[Script Info]\nScriptType: v4.00+\nPlayResX: 360\nPlayResY: 640\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, "
        "MarginL, MarginR, MarginV, Encoding\n"
        "Style: Default,Arial,24,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,2,0,2,"
        "20,20,120,1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
        f"Dialogue: 0,0:00:00.00,0:00:03.00,Default,,0,0,0,,{text}\n",
        encoding="utf-8",
    )
    return path


# ---------------------------------------------------------------- cấu hình


def prod_cfg() -> dict[str, Any]:
    """Cấu hình production.yaml (copy sâu) chỉnh cho test: khung 360x640, ngưỡng chất lượng clip rộng,
    thời lượng campaign null. Ngưỡng khác giữ như yaml."""
    cfg: dict[str, Any] = yaml.safe_load((ROOT / "configs" / "production.yaml").read_text(encoding="utf-8"))
    cfg = copy.deepcopy(cfg)
    cfg["render"].update({"width": 360, "height": 640, "fps": 30})
    cfg["quality"]["default"] = {
        "blur_reject_below": 0.0,
        "blur_review_below": 0.0,
        "brightness_min": 0.0,
        "brightness_max": 255.0,
        "black_ratio_reject_above": 1.0,
    }
    cfg["campaign"]["duration_sec"] = {"min": None, "max": None}
    return cfg


def small_style() -> dict[str, Any]:
    """Style phụ đề nhỏ, an toàn ở cả khung thiết kế 1080x1920 lẫn khung test 360x640."""
    return {
        "font_name": "Arial",
        "font_size": 24,
        "primary_colour": "&H00FFFFFF",
        "highlight_colour": "&H0000E5FF",
        "outline_colour": "&H00000000",
        "outline": 2,
        "shadow": 0,
        "alignment": 2,
        "margin_l": 20,
        "margin_r": 20,
        "margin_v": 120,
        "max_words_per_cue": 5,
        "max_chars_per_line": 22,
        "safe_zone": {"left": 10, "right": 10, "top": 40, "bottom": 100},
    }


def default_style() -> dict[str, Any]:
    """Preset `default` của configs/subtitle_styles.yaml."""
    data = yaml.safe_load((ROOT / "configs" / "subtitle_styles.yaml").read_text(encoding="utf-8"))
    out: dict[str, Any] = copy.deepcopy(data["presets"]["default"])
    return out


# ---------------------------------------------------------------- DB


def db_with_product(path: str | Path = ":memory:", product_id: str = PILOT_PRODUCT) -> sqlite3.Connection:
    c = open_db(path)
    upsert_product(c, product_id=product_id, sku_code="K52", product_name="Sò lạnh quạt tản nhiệt K52")
    c.commit()
    return c


def insert_claim(
    conn: sqlite3.Connection,
    claim_id: str,
    *,
    product_id: str = PILOT_PRODUCT,
    claim_type: str = "thong_so",
    status: str = "verified",
    expires_at: str | None = None,
    value: str = "5000mAh",
) -> None:
    conn.execute(
        "INSERT INTO product_claims (claim_id, product_id, claim_type, claim_value, verification_status, expires_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (claim_id, product_id, claim_type, value, status, expires_at),
    )
    conn.commit()


def insert_asset(
    conn: sqlite3.Connection,
    asset_id: str,
    file_path: str | Path,
    *,
    rights: str = "owned",
    product_id: str | None = PILOT_PRODUCT,
) -> None:
    conn.execute(
        "INSERT INTO media_assets (asset_id, product_id, asset_type, file_path, rights_status) "
        "VALUES (?, ?, 'raw_footage', ?, ?)",
        (asset_id, product_id, str(file_path), rights),
    )
    conn.commit()


def insert_clip(
    conn: sqlite3.Connection,
    clip_id: str,
    asset_id: str,
    file_path: str | Path,
    *,
    roles: list[str] | None = None,
    start_ms: int = 0,
    end_ms: int = 3000,
    status: str = "usable",
    confidence: float | None = 0.8,
    usage: int = 0,
    active: int = 1,
    product_id: str | None = PILOT_PRODUCT,
) -> None:
    conn.execute(
        "INSERT INTO clips (clip_id, asset_id, product_id, file_path, start_ms, end_ms, duration_sec, width, height, "
        "fps, role_tags_json, tag_confidence, usage_count, review_status, is_active, audio_policy) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, 480, 854, 25, ?, ?, ?, ?, ?, 'mute_original')",
        (
            clip_id,
            asset_id,
            product_id,
            str(file_path),
            start_ms,
            end_ms,
            (end_ms - start_ms) / 1000.0,
            json.dumps(roles or []),
            confidence,
            usage,
            status,
            active,
        ),
    )
    conn.commit()


def clip_dict(conn: sqlite3.Connection, clip_id: str) -> dict[str, Any]:
    """Dict clip giống kết quả `retrieve_clips` (hàng clips + `role_tags` đã parse)."""
    row = conn.execute("SELECT * FROM clips WHERE clip_id = ?", (clip_id,)).fetchone()
    d = dict(row)
    d["role_tags"] = json.loads(d.get("role_tags_json") or "[]")
    return d


# ---------------------------------------------------------------- gateway giả


def write_fake(cfg: dict[str, Any], task_id: str, name: str, responses: list[Any]) -> None:
    d = Path(cfg["providers"]["fake"]["fixtures_dir"]) / task_id
    d.mkdir(parents=True, exist_ok=True)
    payload = {"_note": FAKE_NOTE, "responses": responses, "tokens_in": 10, "tokens_out": 5}
    (d / f"{name}.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def make_gateway(cfg: dict[str, Any], conn: sqlite3.Connection) -> tuple[ModelGateway, FakeProvider]:
    fake = FakeProvider(Path(cfg["providers"]["fake"]["fixtures_dir"]))
    return ModelGateway(load_models_config(cfg), conn, providers={"fake": fake}), fake


def use_v1_prompt(cfg: dict[str, Any], tmp_path: Path) -> None:
    """Đặt prompt V1 tạm dùng ba biến clip_id, duration_sec, roles (prompt thật prompts/V1/v1.md do code tạo)."""
    p = tmp_path / "prompts" / "V1" / "v1.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(V1_PROMPT, encoding="utf-8")
    cfg["tasks"]["V1"]["prompt"] = str(p)


# ---------------------------------------------------------------- edit plan


def edit_plan_dict(specs: list[dict[str, Any]], *, finalized: bool = True, genome_id: str = "g_t7") -> dict[str, Any]:
    """Dict `edit_plan.json` (EditPlan + slot_details) cho test preflight/renderer/finalize.

    spec: clip_id, text, claims (list), dur (giây thoại, mặc định 1.5), stretch (1.0), mode ("cut"),
    fallbacks (list), role.
    """
    slots: list[dict[str, Any]] = []
    details: list[dict[str, Any]] = []
    for i, s in enumerate(specs, start=1):
        block = "HOOK" if i == 1 else ("CTA" if i == len(specs) else "BODY")
        role = s.get("role", ROLES_3[min(i - 1, 2)])
        slots.append(
            {
                "slot_id": i,
                "module_block": block,
                "role": role,
                "visual_asset_ids": [],
                "clip_ids": [s["clip_id"]],
                "voiceover_vi": s.get("text", "Lời thoại thử"),
                "claim_refs": list(s.get("claims", [])),
            }
        )
        dur = float(s.get("dur", 1.5))
        stretch = float(s.get("stretch", 1.0))
        use = dur / stretch
        detail: dict[str, Any] = {
            "slot_id": i,
            "clip_id": s["clip_id"],
            "visual_action": "hành động thử",
            "voiceover_vi": s.get("text", "Lời thoại thử"),
            "claim_refs": list(s.get("claims", [])),
            "fallback_clip_ids": list(s.get("fallbacks", [])),
            "alignment_status": "ok" if finalized else None,
        }
        if finalized:
            detail.update(
                {
                    "audio_duration_sec": dur,
                    "clip_start_sec": 0.0,
                    "clip_end_sec": use,
                    "fit": {"mode": s.get("mode", "cut"), "stretch": stretch, "use_sec": use},
                }
            )
        details.append(detail)
    plan = EditPlan(
        genome_id=genome_id,
        variant_code="V_T7_01",
        product_id=PILOT_PRODUCT,
        pipeline_type="real_footage",
        blueprint_ids=["bp_t7"],
        title_internal="so lanh test",
        music_mood="upbeat",
        slots=slots,  # type: ignore[arg-type]
    ).model_dump()
    plan["slot_details"] = details
    return plan


# ---------------------------------------------------------------- footage giả cho index_asset


class FakeFootageTools:
    """FootageTools giả (không ffmpeg): thông số và mốc cảnh cố định, khung hình là ảnh nhiễu (nét)."""

    def __init__(self, duration: float = 9.0, starts: tuple[float, ...] = (0.0, 3.0, 6.0)) -> None:
        self.duration = duration
        self.starts = list(starts)
        self.calls: list[str] = []

    def probe(self, video: Path) -> dict[str, Any]:
        self.calls.append("probe")
        return {
            "duration": self.duration,
            "width": 320,
            "height": 568,
            "fps": 25.0,
            "codec": "h264",
            "has_audio": False,
            "rotation": 0,
        }

    def scene_starts(self, video: Path) -> list[float]:
        self.calls.append("scene_starts")
        return list(self.starts)

    def frames_at(self, video: Path, times: list[float], out_dir: Path) -> list[Path]:
        self.calls.append("frames_at")
        out_dir.mkdir(parents=True, exist_ok=True)
        rnd = random.Random(7)
        paths: list[Path] = []
        for i, _t in enumerate(times):
            img = Image.frombytes("L", (64, 64), rnd.randbytes(64 * 64)).convert("RGB")
            p = out_dir / f"f_{i:03d}.png"
            img.save(p)
            paths.append(p)
        return paths


# ---------------------------------------------------------------- bộ dữ liệu Pipeline A hoàn chỉnh

PLAN_SLOTS: list[dict[str, Any]] = [
    {
        "slot_id": 1,
        "module_block": "HOOK",
        "role": "hook_visual",
        "voiceover_vi": "Điện thoại nóng ran khi chơi game thì sao đây",
        "claim_refs": [],
    },
    {
        "slot_id": 2,
        "module_block": "BODY",
        "role": "demo_action",
        "voiceover_vi": "Pin 5000mAh dùng được cả ngày",
        "claim_refs": ["c_pin"],
        "caption_highlight": "5000mAh",
    },
    {
        "slot_id": 3,
        "module_block": "CTA",
        "role": "cta_product",
        "voiceover_vi": "Bấm vào giỏ hàng để mua ngay nhé",
        "claim_refs": [],
    },
]


def seed_pipeline_db(tmp_path: Path, db_path: str | Path = ":memory:") -> tuple[sqlite3.Connection, dict[str, Any]]:
    """DB có sản phẩm, 1 claim đã xác minh, 4 clip footage owned (1 clip dự phòng cho demo_action).

    Footage 3 giây, 480x854, 25 fps, có tiếng; mỗi clip dài 3 giây bắt đầu ở 0 ms.
    Trả (conn, plan_input) với plan_input là kwargs của plan_pipeline_a trừ conn/cfg/now/include_review.
    """
    conn = db_with_product(db_path)
    insert_claim(conn, "c_pin", claim_type="thong_so", status="verified")
    spec = [
        ("hook", ["hook_visual"], 0.9),
        ("demo", ["demo_action", "closeup_detail"], 0.9),
        ("demo_b", ["demo_action"], 0.6),
        ("cta", ["cta_product"], 0.8),
    ]
    for name, roles, conf in spec:
        f = make_footage(tmp_path / "footage" / f"{name}.mp4")
        insert_asset(conn, f"a_{name}", f, rights="owned")
        insert_clip(conn, f"c_{name}", f"a_{name}", f, roles=roles, confidence=conf)
    plan_input = {
        "genome_id": "g_t7_run",
        "variant_code": "V_T7_RUN",
        "product_id": PILOT_PRODUCT,
        "blueprint_ids": ["bp_t7"],
        "title_internal": "so lanh e2e",
        "music_mood": "upbeat",
        "slots": copy.deepcopy(PLAN_SLOTS),
    }
    return conn, plan_input
