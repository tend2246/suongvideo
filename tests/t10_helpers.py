"""Helper dùng chung cho test T10 (Publishing: kênh, khớp kênh, kiểm trùng lặp, hàng chờ, gói đăng, ghi nhận).

Mọi dữ liệu ở đây là DỮ LIỆU GIẢ (D-034): embedder giả (túi từ, véc-tơ tính được bằng tay), media sinh trong tmp_path
bằng ffmpeg lavfi, lời thoại video gốc lấy từ `tests/j8a_fake_data.py`. Không gọi mạng, không gọi model thật,
không ghi vào tests/fixtures hay tests/golden. Dùng lại `tests/t7_helpers.py`, `tests/t9_helpers.py`,
`tests/j8a_fake_data.py` (không sửa). File này không import module `src.publishing` khi nạp,
để lỗi import nằm ở file test.

Khóa cấu hình GIẢ ĐỊNH (đọc từ configs/publishing.yaml thật): `duplicate.text_similarity_max`,
`duplicate.phash_hamming_max`, `duplicate.own_text_similarity_max`, `duplicate.own_avg_hash_hamming_max`,
`duplicate.same_source_per_channel.{max,days}`, `queue.schedule_horizon_days`, `package.music_sources`,
`package.music_source_default`, `package.hashtags_default`, `package.checklist`.
Giờ trong test dùng datetime NAIVE (không múi giờ), khớp chuỗi `YYYY-MM-DD HH:MM:SS` trong DB.
"""

from __future__ import annotations

import copy
import json
import math
import re
import sqlite3
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from src.analysis.media_tools import FfmpegMediaTools
from src.assets.pool_indexer import load_analysis_cfg
from src.evaluation.j8b import persist_profile
from tests.j8a_fake_data import PHASHES, SEGMENTS, VID, seed_video
from tests.j8a_fake_data import PILOT_PRODUCT as J8A_PRODUCT
from tests.t7_helpers import (
    PILOT_PRODUCT,
    edit_plan_dict,
    insert_asset,
    insert_clip,
    run_ffmpeg,
)
from tests.t9_helpers import (
    BODY_TXT,
    BP_ID,
    CTA_TXT,
    HOOK_TXT,
    blueprint_obj,
    insert_run,
    own_profile,
    seed_t9,
    store_blueprint,
    team_cfg,
)

__all__ = [
    "BODY_TXT",
    "BP_ID",
    "CATEGORY_NAME",
    "CATEGORY_PATH",
    "CTA_TXT",
    "HOOK_TXT",
    "NOW",
    "PHASHES",
    "PILOT_PRODUCT",
    "PRODUCT_URL",
    "SEGMENTS",
    "VID",
    "BrokenEmbedder",
    "FakeEmbedder",
    "add_blueprint",
    "add_reference_clip",
    "channel_dict",
    "channels_data",
    "cosine",
    "insert_item",
    "iso",
    "item_row",
    "make_kind_video",
    "make_run",
    "mark_special",
    "media_tools",
    "pub_cfg",
    "seed_t10",
    "set_source",
    "source_texts",
    "team_cfg",
    "video_phashes",
]

assert J8A_PRODUCT == PILOT_PRODUCT

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 11, 12, 0, 0)
CATEGORY_NAME = "Điện thoại & Phụ kiện"
CATEGORY_PATH = [CATEGORY_NAME, "Phụ kiện điện thoại", "Sò lạnh"]
PRODUCT_URL = "https://shop.tiktok.com/view/product/1737346155651237176"
PROFILE_ID = "t9_prof"

# Loại video lavfi khác hẳn nhau: khoảng cách Hamming pHash giữa từng cặp đo thực tế ≥ 22 (> 8 và > 4).
KINDS = {
    "testsrc2": "testsrc2",
    "smptebars": "smptebars",
    "rgbtestsrc": "rgbtestsrc",
    "testsrc": "testsrc",
    "mandelbrot": "mandelbrot",
}


# ---------------------------------------------------------------- cấu hình


def pub_cfg() -> dict[str, Any]:
    """configs/publishing.yaml thật (copy sâu, test chỉnh thoải mái). Đọc thẳng yaml, không qua src.publishing."""
    data = yaml.safe_load((ROOT / "configs" / "publishing.yaml").read_text(encoding="utf-8"))
    return copy.deepcopy(data)  # type: ignore[no-any-return]


def iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M:%S")


# ---------------------------------------------------------------- embedder giả


def cosine(a: list[float], b: list[float]) -> float:
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(x * x for x in b))
    return sum(x * y for x, y in zip(a, b, strict=True)) / (na * nb) if na and nb else 0.0


class FakeEmbedder:
    """Embedder giả `Callable[[list[str]], list[list[float]]]`.

    - Văn bản có trong `table` (khóa viết thường, bỏ khoảng trắng đầu/cuối) → véc-tơ cho sẵn (tính tay).
    - Còn lại → véc-tơ túi từ 512 chiều (mỗi từ khác nhau một chiều, theo thứ tự gặp). Cùng văn bản ⇒ cùng véc-tơ
      (cosine = 1); hai văn bản không chung từ ⇒ cosine = 0; cùng bộ từ dù ghép/tách câu thế nào ⇒ cùng véc-tơ.
    Ghi `calls` để kiểm số lần gọi.
    """

    DIM = 512

    def __init__(self, table: dict[str, list[float]] | None = None) -> None:
        self.table = {k.strip().lower(): v for k, v in (table or {}).items()}
        self.vocab: dict[str, int] = {}
        self.calls: list[list[str]] = []

    def _bow(self, text: str) -> list[float]:
        vec = [0.0] * self.DIM
        for w in re.findall(r"\w+", text.lower()):
            idx = self.vocab.setdefault(w, len(self.vocab))
            vec[idx] += 1.0
        return vec

    def __call__(self, texts: list[str]) -> list[list[float]]:
        self.calls.append(list(texts))
        return [self.table.get(t.strip().lower()) or self._bow(t) for t in texts]


class BrokenEmbedder:
    """Embedder luôn ném lỗi (mô phỏng model E1 chưa chạy)."""

    def __call__(self, texts: list[str]) -> list[list[float]]:
        raise RuntimeError("embedder không khả dụng (giả)")


# ---------------------------------------------------------------- media


def media_tools() -> FfmpegMediaTools:
    return FfmpegMediaTools(load_analysis_cfg())


def make_kind_video(path: Path, kind: str = "smptebars", *, seconds: float = 1.5, crf: int | None = None) -> Path:
    """mp4 h264 nhỏ (180x320) từ nguồn lavfi `kind` (xem KINDS). Cùng `kind` ⇒ cùng hình (kể cả mã hóa lại với
    `crf` khác, pHash lệch ≤ 4); khác `kind` ⇒ hình khác hẳn (Hamming lớn)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    src = f"{KINDS[kind]}=s=180x320:r=25:d={seconds}" if kind != "mandelbrot" else "mandelbrot=s=180x320:r=25"
    args = ["-f", "lavfi", "-i", src, "-t", str(seconds), "-c:v", "libx264", "-preset", "ultrafast"]
    if crf is not None:
        args += ["-crf", str(crf)]
    run_ffmpeg([*args, "-pix_fmt", "yuv420p", str(path)])
    return path


def video_phashes(video: Path, work_dir: Path) -> list[dict[str, Any]]:
    """`frame_phashes_json` của một video thử: chính `FfmpegMediaTools.phash` trên khung hình trích từ video."""
    media = media_tools()
    frames = media.extract_frames(video, work_dir, 3)
    return [{"t": f["t"], "phash": media.phash(f["path"])} for f in frames]


# ---------------------------------------------------------------- kênh


def channel_dict(channel_id: str = "CH01", **over: Any) -> dict[str, Any]:
    """Một kênh theo cấu trúc configs/channels.yaml, đủ dữ liệu để nạp được."""
    ch: dict[str, Any] = {
        "channel_id": channel_id,
        "shop_id": "SHOP01",
        "handle": f"@{channel_id.lower()}_test",
        "main_category_id": "990728",
        "category_level": 1,
        "cart_enabled": True,
        "special_category_ok": False,
        "daily_post_cap": 10,
        "min_gap_minutes": 30,
        "post_window": ["11:00-13:00", "19:00-22:00"],
        "category_names": [CATEGORY_NAME],
        "posting_route": "P1",
        "status": "active",
    }
    ch.update(over)
    return ch


def channels_data(*channels: dict[str, Any]) -> dict[str, Any]:
    return {
        "shops": [{"shop_id": "SHOP01", "name": "Shop thử", "owner": "dung", "main_category_id": "990728",
                   "status": "active"}],
        "channels": list(channels) or [channel_dict()],
    }  # fmt: skip


# ---------------------------------------------------------------- DB


def seed_t10(
    tmp_path: Path,
    *,
    db_path: str | Path = ":memory:",
    channels: list[dict[str, Any]] | None = None,
    segments: list[dict[str, Any]] | None = SEGMENTS,
    phashes: list[dict[str, Any]] | None = PHASHES,
    keep_caption: bool = False,
    category_path: list[Any] | None = None,
) -> sqlite3.Connection:
    """DB của `seed_t9` (sản phẩm, claim, clip owned c_hook/c_demo/c_cta, blueprint đã duyệt BP_ID có video gốc VID)
    thêm: danh mục và URL sản phẩm, video gốc VID (lời thoại SEGMENTS, pHash PHASHES giả; caption xóa trừ khi
    `keep_caption`), kênh đã nạp (mặc định một kênh CH01 khớp sản phẩm). Nạp kênh bằng `import_channels`."""
    from src.publishing.channels import import_channels

    conn = seed_t9(tmp_path, approved=True, db_path=db_path)
    conn.execute(
        "UPDATE products SET category_path_json = ?, source_url = ? WHERE product_id = ?",
        (json.dumps(CATEGORY_PATH if category_path is None else category_path, ensure_ascii=False), PRODUCT_URL,
         PILOT_PRODUCT),
    )  # fmt: skip
    seed_video(conn, VID, segments=segments, phashes=phashes)
    if not keep_caption:
        conn.execute("UPDATE discovered_videos SET caption = NULL WHERE video_id = ?", (VID,))
    conn.commit()
    import_channels(conn, channels_data(*(channels or [channel_dict()])))
    return conn


def set_source(
    conn: sqlite3.Connection,
    *,
    segments: list[dict[str, Any]] | None,
    phashes: list[dict[str, Any]] | None,
    video_id: str = VID,
) -> None:
    """Đặt lại lời thoại và pHash của video gốc (None = thiếu dữ liệu để so)."""
    conn.execute(
        "UPDATE discovered_videos SET transcript_text = ?, frame_phashes_json = ? WHERE video_id = ?",
        (
            None if segments is None else json.dumps(segments, ensure_ascii=False),
            None if phashes is None else json.dumps(phashes),
            video_id,
        ),
    )
    conn.commit()


def source_texts() -> list[str]:
    """Các câu lời thoại gốc (SEGMENTS) để dựng video mới "chép" lời."""
    return [s["text"] for s in SEGMENTS]


def add_blueprint(conn: sqlite3.Connection, blueprint_id: str, source_video_ids: list[str]) -> None:
    """Blueprint đã duyệt thứ hai (để có hai blueprint khác nhau cho thứ tự ưu tiên)."""
    base = blueprint_obj().source_eval[0].model_dump()
    source_eval = [{**base, "video_id": vid} for vid in source_video_ids]
    store_blueprint(
        conn, blueprint_obj(blueprint_id=blueprint_id, source_video_ids=source_video_ids, source_eval=source_eval)
    )


def add_reference_clip(
    conn: sqlite3.Connection, tmp_path: Path, *, rights: str, rel_path: str, clip_id: str = "c_ref"
) -> str:
    """Clip có asset nguồn `rights` ở đường dẫn `rel_path` (có thể chứa data/reference_cache). Trả clip_id."""
    path = tmp_path / rel_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\x00")
    insert_asset(conn, f"a_{clip_id}", path, rights=rights)
    insert_clip(conn, clip_id, f"a_{clip_id}", path, roles=["demo_action"])
    return clip_id


def make_run(
    conn: sqlite3.Connection,
    tmp_path: Path,
    variant: str,
    *,
    texts: list[str] | None = None,
    kind: str = "smptebars",
    crf: int | None = None,
    label: str | None = "DANG",
    approved_by: str | None = "dung",
    created_at: str = "2026-12-10 10:00:00",
    seeds: list[str] | None = None,
    cqi: float | None = 0.8,
    disclosure: bool = False,
    manifest: dict[str, Any] | None = None,
    last_clip: str | None = None,
    profile: str | None = None,
    files: bool = True,
) -> dict[str, Any]:
    """production_runs `variant` (genome seed theo `seeds`) cùng final.mp4 (lavfi), edit_plan.json, manifest.json.

    Mỗi câu trong `texts` là lời một slot; slot dùng clip c_hook, c_demo, c_cta (lặp lại nếu nhiều slot), slot cuối
    dùng `last_clip` nếu có. `approved_by` đã đặt thì `review_status = approved` (đã duyệt người).
    Trả {run_id, video, plan_path, edit_plan}."""
    texts = texts if texts is not None else [HOOK_TXT, BODY_TXT, CTA_TXT]
    texts = [*texts, *([""] * (3 - len(texts)))]  # EditPlan cần >= 3 slot; slot rỗng không có lời (bị bỏ khi so)
    base_clips = ["c_hook", "c_demo", "c_cta"]
    clips = [base_clips[i % 3] for i in range(len(texts))]
    if last_clip:
        clips[-1] = last_clip
    plan = edit_plan_dict(
        [{"clip_id": c, "text": t} for c, t in zip(clips, texts, strict=True)], genome_id=f"g_{variant}"
    )
    plan["variant_code"] = variant
    plan["disclosure_required"] = disclosure
    run_dir = tmp_path / "runs" / variant
    run_dir.mkdir(parents=True, exist_ok=True)
    plan_path = run_dir / "edit_plan.json"
    plan_path.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    man_path = run_dir / "manifest.json"
    man_path.write_text(
        json.dumps(manifest or {"_note": "DỮ LIỆU GIẢ T10 (D-034)"}, ensure_ascii=False), encoding="utf-8"
    )
    video = make_kind_video(run_dir / "final.mp4", kind, crf=crf) if files else run_dir / "final.mp4"

    run_id = insert_run(
        conn, variant, seeds=seeds, label=label, created_at=created_at, approved_by=approved_by,
        review_status="approved" if approved_by else None,
    )  # fmt: skip
    conn.execute(
        "UPDATE production_runs SET output_mp4_path = ?, edit_plan_path = ?, manifest_path = ?, cqi = ?, "
        "profile_id = ?, profile_version = ? WHERE run_id = ?",
        (str(video), str(plan_path), str(man_path), cqi, profile or PROFILE_ID, own_profile().version, run_id),
    )
    conn.commit()
    return {"run_id": run_id, "video": video, "plan_path": plan_path, "edit_plan": plan}


def insert_item(
    conn: sqlite3.Connection,
    tmp_path: Path,
    variant: str,
    channel_id: str = "CH01",
    *,
    status: str = "queued",
    source: str | None = VID,
    item_created_at: str = "2026-12-10 10:00:00",
    scheduled_at: str | None = None,
    posted_at: str | None = None,
    tiktok_video_id: str | None = None,
    aigc: int = 0,
    fingerprint: dict[str, Any] | None = None,
    item_approved_by: str | None = "dung",
    **run_kwargs: Any,
) -> str:
    """Chèn thẳng một publish_items (bỏ qua enqueue) kèm production_run. Trả publish_id (`pub_<variant>`).
    `run_kwargs` chuyển cho `make_run` (mặc định không tạo video: `files=False`)."""
    run_kwargs.setdefault("files", False)
    run = make_run(conn, tmp_path, variant, **run_kwargs)
    pid = f"pub_{variant}"
    dup = json.dumps({"fingerprint": fingerprint}) if fingerprint is not None else None
    conn.execute(
        "INSERT INTO publish_items (publish_id, production_run_id, channel_id, product_id, status, scheduled_at, "
        "posted_at, tiktok_video_id, aigc_label_required, duplicate_check_json, approved_by, source_video_id, "
        "caption, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (pid, run["run_id"], channel_id, PILOT_PRODUCT, status, scheduled_at, posted_at, tiktok_video_id, aigc, dup,
         item_approved_by, source, f"{HOOK_TXT} {CTA_TXT}", item_created_at),
    )  # fmt: skip
    conn.commit()
    return pid


def item_row(conn: sqlite3.Connection, key: str) -> sqlite3.Row:
    """Hàng publish_items theo publish_id hoặc theo variant_code của run."""
    row = conn.execute(
        "SELECT p.* FROM publish_items p JOIN production_runs r ON r.run_id = p.production_run_id "
        "WHERE p.publish_id = ? OR r.variant_code = ?",
        (key, key),
    ).fetchone()
    assert row is not None, f"không có publish_items cho {key}"
    return row


def mark_special(conn: sqlite3.Connection, variant: str, profile_id: str = "t10_special") -> None:
    """Đánh dấu video ngành đặc biệt: lưu hồ sơ đánh giá có T4 = dac_biet, gán vào production_runs.profile_id và
    ghi một phiếu chấm `video_evals` (T4 của video lấy từ phiếu đã chấm, như `stored_review_reasons`)."""
    p = own_profile(profile_id=profile_id)
    p = p.model_copy(update={"axes": p.axes.model_copy(update={"T4": "dac_biet"})})
    persist_profile(conn, p)
    run = conn.execute("SELECT run_id, genome_id FROM production_runs WHERE variant_code = ?", (variant,)).fetchone()
    conn.execute("UPDATE production_runs SET profile_id = ?, profile_version = ? WHERE run_id = ?",
                 (profile_id, p.version, run["run_id"]))  # fmt: skip
    conn.execute(
        "INSERT INTO video_evals (eval_id, subject_type, genome_id, production_run_id, profile_id, profile_version, "
        "profile_status, gates_json, scores_json, cqi_completeness, eval_label) "
        "VALUES (?, 'own', ?, ?, ?, ?, ?, '{}', '{}', 1.0, 'DANG')",
        (f"ev_{variant}", run["genome_id"], run["run_id"], profile_id, p.version, p.status),
    )
    conn.commit()


# kiểu callable dùng ở chú thích test
EmbedderFn = Callable[[list[str]], list[list[float]]]
