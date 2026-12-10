"""T2b: rights guard chặn tài nguyên tham khảo khỏi production (đặc tả mục 5.3 quy tắc 5, 8; 9.3; 16.4 hai dòng
cuối; mục 24 REF-04; D-002).

Edit plan dựng bằng hợp đồng src.core.schemas.EditPlan (mục 19.4, 3 slot); media_assets/clips chèn thẳng vào
DB `:memory:`. Không đọc file thật nào trong data/reference_cache/.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

import pytest

from src.core.db import open_db
from src.core.schemas import PRODUCTION_RIGHTS, EditPlan
from src.qa.rights_guard import check_edit_plan

PILOT_PRODUCT = "1737346155651237176"
REF_VIDEO = "7691614911352343815"  # video tham khảo thật hạng 1 của K50/K51/K52 (pilot_videos_fastmoss.csv)


@pytest.fixture
def conn() -> sqlite3.Connection:
    c = open_db(":memory:")
    assets = [
        ("a_owned", "owned", "assets/products/k52/hero.jpg"),
        ("a_shop", "shop_owned", "assets/products/k52/shop_01.jpg"),
        ("a_licensed", "licensed", "assets/stock/fan_closeup.mp4"),
        ("a_ref", "reference_only", f"assets/reference/{REF_VIDEO}.jpg"),
        ("a_pending", "permission_pending", "assets/products/k52/pending.jpg"),
    ]
    for asset_id, rights, path in assets:
        c.execute(
            "INSERT INTO media_assets (asset_id, asset_type, file_path, rights_status) VALUES (?, 'image', ?, ?)",
            (asset_id, path, rights),
        )
    for clip_id, asset_id in [("c_owned", "a_owned"), ("c_ref", "a_ref")]:
        c.execute(
            "INSERT INTO clips (clip_id, asset_id, file_path, start_ms, end_ms, duration_sec) "
            "VALUES (?, ?, ?, 0, 2000, 2.0)",
            (clip_id, asset_id, f"assets/clips/{clip_id}.mp4"),
        )
    c.commit()
    return c


def make_plan(**slot_overrides: Any) -> EditPlan:
    """Edit plan hợp lệ 3 slot, chỉ dùng asset owned/shop_owned/licensed và clip của asset owned."""
    slots: list[dict[str, Any]] = [
        {
            "slot_id": 1,
            "module_block": "HOOK",
            "role": "hook",
            "visual_asset_ids": ["a_owned"],
            "clip_ids": ["c_owned"],
            "voiceover_vi": "Điện thoại nóng ran khi chơi game?",
        },
        {
            "slot_id": 2,
            "module_block": "BODY",
            "role": "demo",
            "visual_asset_ids": ["a_shop", "a_licensed"],
            "voiceover_vi": "Gắn sò lạnh, máy mát hẳn.",
        },
        {
            "slot_id": 3,
            "module_block": "CTA",
            "role": "cta",
            "visual_asset_ids": ["a_owned"],
            "voiceover_vi": "Bấm giỏ hàng bên dưới.",
        },
    ]
    for key, value in slot_overrides.items():
        idx, field = key.split("__", 1)
        slots[int(idx.removeprefix("s")) - 1][field] = value
    return EditPlan(
        genome_id="g_test_001",
        variant_code="V01",
        product_id=PILOT_PRODUCT,
        pipeline_type="real_footage",
        blueprint_ids=["bp_001"],
        title_internal="so lanh test",
        music_mood="upbeat",
        slots=slots,
    )


def test_REF_04_production_rights_constant() -> None:
    """Mục 5.8, 9.3: chỉ owned, licensed, shop_owned vào production pool."""
    assert frozenset({"owned", "licensed", "shop_owned"}) == PRODUCTION_RIGHTS


def test_REF_04_clean_plan_passes(conn: sqlite3.Connection, tmp_path: Path) -> None:
    """Mục 16.4: edit plan chỉ dùng asset có quyền production → pass, không vi phạm."""
    res = check_edit_plan(conn, make_plan(), cache_dir=tmp_path / "reference_cache")
    assert res["status"] == "pass"
    assert res["violations"] == []


def test_REF_04_accepts_plan_as_dict(conn: sqlite3.Connection, tmp_path: Path) -> None:
    """check_edit_plan nhận cả dict (model_dump) lẫn EditPlan."""
    res = check_edit_plan(conn, make_plan().model_dump(), cache_dir=tmp_path / "reference_cache")
    assert res["status"] == "pass"


def test_REF_04_blocks_reference_only_asset(conn: sqlite3.Connection, tmp_path: Path) -> None:
    """Mục 24 REF-04, 16.4: asset nguồn reference_only → block; vi phạm nêu rõ reference_only."""
    plan = make_plan(s2__visual_asset_ids=["a_shop", "a_ref"])
    res = check_edit_plan(conn, plan, cache_dir=tmp_path / "reference_cache")
    assert res["status"] == "block"
    assert any("reference_only" in v and "a_ref" in v for v in res["violations"])


def test_REF_04_blocks_clip_of_reference_only_asset(conn: sqlite3.Connection, tmp_path: Path) -> None:
    """Mục 16.4: clip cắt từ asset reference_only → block."""
    plan = make_plan(s1__clip_ids=["c_ref"])
    res = check_edit_plan(conn, plan, cache_dir=tmp_path / "reference_cache")
    assert res["status"] == "block"
    assert any("c_ref" in v for v in res["violations"])
    assert any("reference_only" in v for v in res["violations"])


def test_REF_04_blocks_non_production_rights(conn: sqlite3.Connection, tmp_path: Path) -> None:
    """Mục 9.3: asset permission_pending (không thuộc PRODUCTION_RIGHTS) → block."""
    plan = make_plan(s3__visual_asset_ids=["a_pending"])
    res = check_edit_plan(conn, plan, cache_dir=tmp_path / "reference_cache")
    assert res["status"] == "block"
    assert any("a_pending" in v for v in res["violations"])


@pytest.mark.parametrize(("field", "value"), [("visual_asset_ids", ["a_khong_co"]), ("clip_ids", ["c_khong_co"])])
def test_REF_04_blocks_unknown_asset_or_clip(
    conn: sqlite3.Connection, tmp_path: Path, field: str, value: list[str]
) -> None:
    """Mục 16.4: asset/clip không có trong DB → không xác minh được quyền → block."""
    res = check_edit_plan(conn, make_plan(**{f"s2__{field}": value}), cache_dir=tmp_path / "reference_cache")
    assert res["status"] == "block"
    assert any(value[0] in v for v in res["violations"])


def test_REF_04_blocks_relative_reference_cache_path(conn: sqlite3.Connection, tmp_path: Path) -> None:
    """Mục 24 REF-04, 16.4 dòng cuối: chuỗi bất kỳ trong plan chứa 'data/reference_cache/' → block."""
    plan = make_plan(s2__caption_highlight=f"data/reference_cache/{REF_VIDEO}/{REF_VIDEO}.mp4")
    res = check_edit_plan(conn, plan, cache_dir=tmp_path / "reference_cache")
    assert res["status"] == "block"
    assert any("reference_cache" in v for v in res["violations"])


def test_REF_04_blocks_absolute_cache_dir_path_nested(conn: sqlite3.Connection, tmp_path: Path) -> None:
    """Mục 16.4: đường dẫn tuyệt đối dưới cache_dir, nằm sâu trong plan (dict lồng), cũng bị chặn."""
    cache = tmp_path / "cache_khac_ten"
    plan = make_plan().model_dump()
    plan["slots"][0]["sfx"] = {"anchor_text": str(cache / REF_VIDEO / "frame_001.jpg"), "sfx_id": "none"}
    res = check_edit_plan(conn, plan, cache_dir=cache)
    assert res["status"] == "block"
    assert res["violations"]
