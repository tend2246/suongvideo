"""Helper dùng chung cho test T8 (Pipeline B bậc B-ảnh, Character Bible).

Mọi ảnh/video sinh trong tmp_path (PIL, ffmpeg lavfi); không ghi vào tests/fixtures hay tests/golden; không gọi mạng.
Phản hồi V2 giả ghi vào thư mục của provider `fake` (tmp_path), mỗi file có `_note` nói rõ là dữ liệu giả (D-034).
Dùng lại `tests/t7_helpers.py` (không sửa). File này không import module T8 chưa có.
"""

from __future__ import annotations

import copy
import json
import sqlite3
from pathlib import Path
from typing import Any

import yaml
from PIL import Image

from tests.t7_helpers import PILOT_PRODUCT, db_with_product, insert_claim, write_fake

ROOT = Path(__file__).resolve().parents[1]
CHARACTER_ID = "char_t8"

# Phản hồi V2 giả (mục 7.5 G-7 + VisualTruthGuard 13.4)
V2_OK: dict[str, Any] = {
    "g7_violations": [],
    "g7_suspect": False,
    "fidelity_issues": [],
    "fidelity_ok": True,
    "character_match": "dong_nhat",
    "confidence": 0.9,
}
V2_G7_VIOLATION: dict[str, Any] = {**V2_OK, "g7_violations": ["khoa_than_qua_muc"]}
V2_G7_SUSPECT: dict[str, Any] = {**V2_OK, "g7_suspect": True, "confidence": 0.5}
V2_FIDELITY_BAD: dict[str, Any] = {**V2_OK, "fidelity_ok": False, "fidelity_issues": ["sai_mau_san_pham"]}
V2_CHARACTER_DIFF: dict[str, Any] = {**V2_OK, "character_match": "khac"}
V2_CHARACTER_UNSURE: dict[str, Any] = {**V2_OK, "character_match": "khong_chac"}

# Prompt V2 giả không có biến (gateway dùng StrictUndefined; biến thừa trong `variables` không sao)
V2_PROMPT = "Vai trò cố định: kiểm cổng G-7 và độ trung thực sản phẩm."


# ---------------------------------------------------------------- ảnh, cấu hình


def make_png(path: Path, color: tuple[int, int, int] = (200, 100, 50), size: tuple[int, int] = (64, 96)) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color).save(path)
    return path


def cost_cfg() -> dict[str, Any]:
    """configs/production_cost.yaml thật (copy sâu)."""
    data = yaml.safe_load((ROOT / "configs" / "production_cost.yaml").read_text(encoding="utf-8"))
    return copy.deepcopy(data)


def motion_cfg() -> dict[str, Any]:
    """Cấu hình chuyển động cho render_motion_clip (khung nhỏ 360x640, 25 fps)."""
    return {
        "motions": {
            "zoom_in": {"kind": "zoom_in", "zoom_end": 1.15},
            "pan_left": {"kind": "pan_left"},
        },
        "width": 360,
        "height": 640,
        "fps": 25,
    }


def cfg_b() -> dict[str, Any]:
    """Cấu hình Pipeline B cho test: tối đa 3 ảnh mới, tạo lại tối đa 1 lần, poll không chờ."""
    return {
        "max_new_images_per_video": 3,
        "max_regen_per_image": 1,
        "poll_interval_sec": 0,
        "poll_timeout_sec": 5,
        "resolution": "1K",
        "prompt_version": "v1",
        "motion_clip_duration_sec": 6.0,  # giả định của test: clip chuyển động dài đủ cho thoại ~3 giây/slot
        **motion_cfg(),
    }


# ---------------------------------------------------------------- Character Bible


def bible_dict(base_dir: Path, *, character_id: str = CHARACTER_ID, n_refs: int = 2) -> dict[str, Any]:
    """Dict Character Bible hợp lệ; tạo sẵn ảnh tham chiếu trong base_dir/char_refs/ (đường dẫn tương đối)."""
    refs: list[str] = []
    for i in range(n_refs):
        rel = f"char_refs/ref_{i}.png"
        make_png(base_dir / rel, color=(30 + i * 40, 60, 120))
        refs.append(rel)
    return {
        "character_id": character_id,
        "character_name": "Linh (nhân vật thử)",
        "identity_version": 1,
        "rights_status": "owned",
        "muc_hap_dan": "vua_phai",
        "apparent_age_adult": True,
        "visual_identity": {"khuon_mat": "trái xoan", "toc": "dài, nâu hạt dẻ"},
        "voice_identity": {"voice_id": "voice-test"},
        "personality": {"xung_ho": "mình - bạn"},
        "behavior": {"cu_chi": "tự nhiên"},
        "wardrobe": {"style": "mặc ra phố"},
        "environment": {"anh_sang": "cửa sổ ban ngày"},
        "reference_assets": refs,
        "wardrobes": ["w1", "w2"],
        "poses": ["p1", "p2"],
        "motions": ["zoom_in", "pan_left"],
        "scenes": ["s1", "s2"],
        "cameras": ["c1"],
    }


def genes(**over: str) -> dict[str, str]:
    base = {"scene_id": "s1", "pose_id": "p1", "wardrobe_id": "w1", "motion_id": "zoom_in", "camera_id": "c1"}
    base.update(over)
    return base


# ---------------------------------------------------------------- DB cho Pipeline B


def insert_product_image(
    conn: sqlite3.Connection,
    asset_id: str,
    file_path: str | Path,
    *,
    rights: str = "owned",
    product_id: str = PILOT_PRODUCT,
    source_type: str | None = "self_shot",
    asset_type: str = "product_image",
) -> None:
    conn.execute(
        "INSERT INTO media_assets (asset_id, product_id, asset_type, file_path, source_type, rights_status) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (asset_id, product_id, asset_type, str(file_path), source_type, rights),
    )
    conn.commit()


def insert_library_image(
    conn: sqlite3.Connection,
    asset_id: str,
    file_path: str | Path,
    *,
    character_id: str = CHARACTER_ID,
    identity_version: int = 1,
    scene_id: str = "s1",
    pose_id: str = "p1",
    wardrobe_id: str = "w1",
    review_status: str = "approved",
    product_id: str = PILOT_PRODUCT,
) -> None:
    """Ảnh AI đã có trong thư viện của sản phẩm (D-046): dùng lại, không tạo mới."""
    meta = {
        "model_version": "fake-image-1",
        "seed": 7,
        "prompt_version": "v1",
        "reference_asset_ids": [],
        "character_id": character_id,
        "identity_version": identity_version,
        "scene_id": scene_id,
        "pose_id": pose_id,
        "wardrobe_id": wardrobe_id,
        "review_status": review_status,
    }
    conn.execute(
        "INSERT INTO media_assets (asset_id, product_id, asset_type, file_path, source_type, rights_status, "
        "metadata_json) VALUES (?, ?, 'ai_image', ?, 'ai_generated', 'owned', ?)",
        (asset_id, product_id, str(file_path), json.dumps(meta)),
    )
    conn.commit()


def seed_b(tmp_path: Path, *, n_product_images: int = 2, approve: bool = True) -> tuple[sqlite3.Connection, Path]:
    """DB có sản phẩm, claim c_pin đã xác minh, `n_product_images` ảnh sản phẩm owned, nhân vật đã đăng ký.

    Trả (conn, base_dir). Import module T8 ở trong hàm để lỗi import nằm ở test, không ở lúc nạp helper.
    """
    from src.production.character import CharacterBible, approve_character, register_character

    conn = db_with_product(":memory:")
    insert_claim(conn, "c_pin", claim_type="thong_so", status="verified")
    for i in range(n_product_images):
        f = make_png(tmp_path / "product" / f"p{i}.png", color=(20, 200 - 30 * i, 90))
        insert_product_image(conn, f"img_prod_{i}", f)
    base_dir = tmp_path / "character"
    register_character(conn, CharacterBible.model_validate(bible_dict(base_dir)), base_dir=base_dir)
    if approve:
        approve_character(conn, CHARACTER_ID, "Dũng")
    return conn, base_dir


def make_shots(n: int = 3) -> list[dict[str, Any]]:
    """`n` shot (tối đa 3), mỗi shot khác scene/pose để không trùng ảnh thư viện."""
    roles = ["hook_visual", "demo_action", "cta_product"]
    scenes = ["s1", "s2", "s1"]
    poses = ["p1", "p2", "p2"]
    motions = ["zoom_in", "pan_left", "zoom_in"]
    return [
        {
            "shot_id": f"shot_{i + 1}",
            "role": roles[i],
            "scene_id": scenes[i],
            "pose_id": poses[i],
            "wardrobe_id": "w1",
            "motion_id": motions[i],
            "camera_id": "c1",
            "render_style_id": "natural",
            "action_vi": f"Nhân vật cầm sò lạnh, cảnh {i + 1}",
        }
        for i in range(n)
    ]


# ---------------------------------------------------------------- gateway giả cho V2


def v2_gateway(
    fake_cfg: dict[str, Any],
    conn: sqlite3.Connection,
    responses: list[dict[str, Any]],
    *,
    qualified: bool = False,
) -> Any:
    """Gateway với V2 trả lần lượt `responses` (hết thì lặp phần tử cuối). `qualified=True` thêm dòng kiểm định
    đã duyệt để `effective_status("V2") == "qualified"` (mục 11.10). Trả (gateway, fake_provider)."""
    from tests.t7_helpers import make_gateway

    p = Path(fake_cfg["tasks"]["V2"]["prompt"])
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(V2_PROMPT, encoding="utf-8")
    write_fake(fake_cfg, "V2", "default", responses)
    write_fake(fake_cfg, "S1", "default", [{"segments": [{"start": 0.0, "end": 2.0, "text": "gắn sò lạnh"}]}])
    if qualified:
        fake_cfg["models"]["fake_text"]["digest"] = "d1"
        fake_cfg["tasks"]["V2"]["status"] = "qualified"
        conn.execute(
            "INSERT INTO model_qualifications (qualification_id, task_id, model_key, model_ref, prompt_version, "
            "golden_set, metrics_json, passed, approved_by) "
            "VALUES ('q_v2_t8', 'V2', 'fake_text', 'fake/fake@d1', 'v1', 'tests/golden/V2/', '{}', 1, 'Dũng')"
        )
        conn.commit()
    return make_gateway(fake_cfg, conn)


def v2_calls(fake: Any) -> int:
    return sum(1 for c in fake.calls if c.task_id == "V2")
