"""Chạy thử không mạng cho `pipeline run --dry-run` (D-034): provider `fake`, downloader giả, TTS giả.

MỌI THỨ Ở ĐÂY LÀ DỮ LIỆU GIẢ để chạy thử luồng; không thay cho dữ liệu thật và không bao giờ ghi vào factory.db thật:
- phản hồi model đọc từ tests/dry_run/model_responses/ (mỗi file ghi rõ là giả);
- video "tải về" là video lavfi do ffmpeg dựng, không phải video của ai;
- thư viện footage là clip lavfi gắn `owned` chỉ trong DB chạy thử;
- người duyệt mô phỏng `dry_run_simulator` chỉ tồn tại trong cấu hình đội của lần chạy thử.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import subprocess
from pathlib import Path
from typing import Any

from src.adapters.tts_backend import FakeTTSBackend
from src.analysis.media_tools import FfmpegMediaTools
from src.core.db import open_db
from src.discovery import reference_fetcher as rf
from src.discovery.product_store import load_pilot_products
from src.discovery.run_manager import DEFAULT_DATA_DIR
from src.models.config import ModelsConfig, load_models_config
from src.models.gateway import ModelGateway
from src.pilot.env import PipelineEnv

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RESPONSES = REPO_ROOT / "tests" / "dry_run" / "model_responses"
SIMULATOR = "dry_run_simulator"
FAKE_NOTE = "DỮ LIỆU GIẢ cho chạy thử (D-034), không phải dữ liệu thật"

# Thư viện footage giả: (tên, vai trò, độ tin cậy). Đủ vai trò mà blueprint một-một của pilot cần.
FAKE_CLIPS: list[tuple[str, list[str], float]] = [
    ("hook", ["hook_visual"], 0.9),
    ("demo", ["demo_action", "closeup_detail"], 0.9),
    ("demo_b", ["demo_action", "closeup_detail"], 0.6),
    ("demo_c", ["demo_action"], 0.6),
    ("cta", ["cta_product"], 0.8),
]


def lavfi_video(
    path: Path, seconds: float = 12.0, *, size: str = "480x854", audio: bool = True, source: str = "testsrc2"
) -> Path:
    """Video thử: nền đổi màu mỗi 3 giây (để bộ tách cảnh có mốc) kèm tiếng sin."""
    path.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"{source}=size={size}:rate=25:duration={seconds}"]
    if audio:
        cmd += ["-f", "lavfi", "-i", f"sine=frequency=330:duration={seconds}:sample_rate=16000"]
    cmd += ["-vf", "hue=h=t*60", "-pix_fmt", "yuv420p", "-c:v", "libx264", "-preset", "ultrafast"]
    if audio:
        cmd += ["-c:a", "aac", "-shortest"]
    subprocess.run([*cmd, str(path)], check=True, capture_output=True)
    return path


class FakeDownloader:
    """Downloader giả: ghi một video lavfi vào `dest_dir`. Không mạng. `fail_ids` mô phỏng video bị chặn."""

    def __init__(self, seconds: float = 9.0, blocked_ids: set[str] | None = None) -> None:
        self.seconds = seconds
        self.blocked_ids = blocked_ids or set()
        self.urls: list[str] = []

    def download(self, url: str, dest_dir: Path) -> Path:
        self.urls.append(url)
        m = re.search(r"(\d{6,})", url)
        vid = m.group(1) if m else "fake"
        if vid in self.blocked_ids:
            raise rf.DownloadBlocked(f"HTTP 403 (giả) cho {vid}")
        # nền khác với clip footage giả (testsrc2) để mã băm khung hình của video "gốc" không trùng video thành phẩm
        return lavfi_video(Path(dest_dir) / f"{vid}.mp4", self.seconds, source="rgbtestsrc")


def fake_gateway(conn: Any, responses_dir: Path) -> ModelGateway:
    """Gateway mọi tác vụ trỏ model `fake_text`; phản hồi đọc từ `responses_dir/<TASK>/default.json`."""
    config = load_models_config()
    data = config.model_dump()
    for task in data["tasks"]:
        data["tasks"][task]["model"] = "fake_text"
        data["tasks"][task]["fallback"] = []
    data["providers"]["fake"]["fixtures_dir"] = str(Path(responses_dir))
    return ModelGateway(ModelsConfig.model_validate(data), conn)


def seed_fake_pool(conn: Any, root: Path, product_id: str) -> list[str]:
    """Clip footage giả gắn `owned` cho sản phẩm (chỉ trong DB chạy thử). Trả danh sách clip_id."""
    ids: list[str] = []
    for name, roles, conf in FAKE_CLIPS:
        f = lavfi_video(root / "fake_footage" / f"{name}.mp4", 4.0)
        asset_id, clip_id = f"fake_a_{name}", f"fake_c_{name}"
        conn.execute(
            "INSERT OR REPLACE INTO media_assets (asset_id, product_id, asset_type, file_path, rights_status) "
            "VALUES (?, ?, 'raw_footage', ?, 'owned')",
            (asset_id, product_id, str(f)),
        )
        conn.execute(
            "INSERT OR REPLACE INTO clips (clip_id, asset_id, product_id, file_path, start_ms, end_ms, duration_sec, "
            "width, height, fps, role_tags_json, tag_confidence, usage_count, review_status, is_active, audio_policy) "
            "VALUES (?, ?, ?, ?, 0, 4000, 4.0, 480, 854, 25, ?, ?, 0, 'usable', 1, 'mute_original')",
            (clip_id, asset_id, product_id, str(f), json.dumps(roles), conf),
        )
        ids.append(clip_id)
    conn.commit()
    return ids


def seed_fake_claims(conn: Any, product_id: str) -> None:
    """Claim giả đã xác minh cho chạy thử (không phải thông số thật của sản phẩm)."""
    conn.execute(
        "INSERT OR REPLACE INTO product_claims (claim_id, product_id, claim_type, claim_value, verification_status) "
        "VALUES ('fake_claim_cong_dung', ?, 'cong_dung', ?, 'verified')",
        (product_id, f"[GIẢ] {FAKE_NOTE}"),
    )
    conn.commit()


def bow_embedder(texts: list[str], dims: int = 64) -> list[list[float]]:
    """Embedding giả dạng túi từ (băm từ vào `dims` chiều, chuẩn hóa): hai câu giống nhau cho cosine cao,
    câu khác nhau cho cosine thấp. Chỉ để chạy thử; chạy thật dùng E1 qua Model Gateway."""
    out: list[list[float]] = []
    for text in texts:
        vec = [0.0] * dims
        for word in re.findall(r"\w+", text.lower()):
            vec[int(hashlib.sha256(word.encode("utf-8")).hexdigest(), 16) % dims] += 1.0
        norm = math.sqrt(sum(x * x for x in vec)) or 1.0
        out.append([x / norm for x in vec])
    return out


def seed_fake_channel(conn: Any, product_id: str, channel_id: str = "CH_DRY") -> str:
    """Kênh giả khớp danh mục của sản phẩm (D-056: khớp theo tên danh mục)."""
    from src.publishing.channels import import_channels

    row = conn.execute("SELECT category_path_json FROM products WHERE product_id = ?", (product_id,)).fetchone()
    names = json.loads(row["category_path_json"] or "[]") if row else []
    data = {
        "shops": [{"shop_id": "SHOP_DRY", "name": "Shop giả (chạy thử)", "owner": SIMULATOR, "main_category_id": "0",
                   "status": "active"}],
        "channels": [{
            "channel_id": channel_id, "shop_id": "SHOP_DRY", "handle": "@kenh_gia_chay_thu", "main_category_id": "0",
            "category_level": 1, "cart_enabled": True, "special_category_ok": False, "daily_post_cap": 10,
            "min_gap_minutes": 30, "post_window": ["11:00-13:00", "19:00-22:00"], "category_names": names,
            "posting_route": "P1", "status": "active",
        }],
    }  # fmt: skip
    import_channels(conn, data)
    return channel_id


def dry_run_team() -> dict[str, Any]:
    """Cấu hình đội chỉ dùng trong chạy thử: người duyệt mô phỏng, KHÔNG thay người thật."""
    return {
        "members": [{"id": SIMULATOR, "name": "Người duyệt mô phỏng (chạy thử)", "roles": ["reviewer", "operator"]}],
        "approval": {
            "blueprint": 100,
            "first_video_per_blueprint": 100,
            "random_sample_pct": 10,
            "special_category_pct": 100,
        },
    }


def build_dry_run_env(
    work_dir: Path,
    *,
    product_id: str,
    data_dir: Path = DEFAULT_DATA_DIR,
    responses_dir: Path = DEFAULT_RESPONSES,
    **over: Any,
) -> PipelineEnv:
    """Môi trường chạy thử: DB riêng trong `work_dir`, gateway fake, downloader giả, TTS giả, duyệt mô phỏng,
    kèm thư viện footage, claim và kênh GIẢ cho `product_id` (chỉ trong DB chạy thử)."""
    work_dir = Path(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    conn = open_db(work_dir / "factory.db")
    cfg = rf.fetcher_cfg()
    load_pilot_products(conn, Path(data_dir) / "pilot_products_fastmoss.csv", only={product_id})
    seed_fake_claims(conn, product_id)
    seed_fake_pool(conn, work_dir, product_id)
    seed_fake_channel(conn, product_id)
    env = PipelineEnv(
        conn=conn,
        gateway=fake_gateway(conn, responses_dir),
        downloader=FakeDownloader(),
        media=FfmpegMediaTools(cfg["analysis"]),
        tts=FakeTTSBackend(work_dir / "tts"),
        voice_id="fake-voice",
        embedder=bow_embedder,
        team_cfg=dry_run_team(),
        work_dir=work_dir,
        cache_dir=work_dir / "reference_cache",
        data_dir=Path(data_dir),
        live=False,
        simulate_approval=True,
        approver=SIMULATOR,
        no_sleep=True,
        storyboard_dir=work_dir / "storyboards",
    )
    for key, value in over.items():
        setattr(env, key, value)
    return env


__all__ = [
    "FakeDownloader",
    "bow_embedder",
    "build_dry_run_env",
    "dry_run_team",
    "fake_gateway",
    "lavfi_video",
    "load_pilot_products",
    "seed_fake_channel",
    "seed_fake_claims",
    "seed_fake_pool",
]
