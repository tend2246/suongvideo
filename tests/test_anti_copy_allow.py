"""D-036 (trả lời S-015): ngưỡng chép 8 âm tiết, cụm được phép thay bằng ký hiệu trước khi so.

Áp cho cả anti_copy (EVAL-09, J8a/storyboard draft) và source_guard của Model Gateway (REF-06).
Cụm được phép: tên sản phẩm, tên danh mục trong DB + configs/evaluation.yaml anti_copy.allow_phrases.

Tên sản phẩm/danh mục: dữ liệu THẬT từ data/input/pilot_products_fastmoss.csv (K50/K51/K52, D-019).
Lời thoại nguồn, phản hồi L2: DỮ LIỆU GIẢ (D-025) dựng trong test.
"""

from __future__ import annotations

import copy
import json
import sqlite3
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel

from src.core.db import open_db
from src.evaluation.anti_copy import allow_from_config, allowed_phrases, scrub_features, verbatim_overlaps
from src.evaluation.eval_config import load_eval_config
from src.evaluation.storyboard_draft import draft_storyboard
from src.models.config import load_models_config
from src.models.gateway import ModelGateway, SourceTextLeak, load_source_guard
from src.models.providers.fake import FakeProvider
from tests.j8a_fake_data import L2_OPERATOR_FEATURES, OPERATOR_NOTES, PILOT_PRODUCT, VID, l2_response, seed_video
from tests.test_reference_analyzer import make_gateway, write_responses

# data/input/pilot_products_fastmoss.csv: title_ngan và category_l3_name của 1737346155651237176 (thật)
PRODUCT_TITLE = "Quạt tản nhiệt điện thoại sò lạnh từ tính K50/K51/K52/K56/K62"
CATEGORY_NAME = "Cables, Chargers & Adapters"

# Lời thoại nguồn – dữ liệu giả (D-025): có tên sản phẩm + một câu 12 âm tiết không chứa cụm được phép
SRC_SEGMENTS: list[dict[str, Any]] = [
    {"start": 0.0, "end": 4.0, "text": f"{PRODUCT_TITLE} đây mọi người ơi"},
    {"start": 4.0, "end": 9.0, "text": "quạt tản nhiệt điện thoại sò lạnh này mát cực luôn"},
    {"start": 9.0, "end": 15.0, "text": "bấm vào giỏ hàng bên dưới để mua ngay nha mọi người"},
]
EIGHT_COPIED = "bấm vào giỏ hàng bên dưới để mua"  # 8 âm tiết liên tiếp của SRC_SEGMENTS[2]
SEVEN_COPIED = "bấm vào giỏ hàng bên dưới để xem"  # chỉ 7 âm tiết đầu trùng


def seed_product(conn: sqlite3.Connection) -> None:
    conn.execute(
        "INSERT INTO products (product_id, sku_code, product_name, category_path_json, product_profile_json) "
        "VALUES (?, ?, ?, ?, ?)",
        (PILOT_PRODUCT, "K50", PRODUCT_TITLE, json.dumps([CATEGORY_NAME]), "{}"),
    )
    conn.commit()


@pytest.fixture
def conn() -> sqlite3.Connection:
    c = open_db(":memory:")
    seed_product(c)
    seed_video(c, VID, download_status="deleted", segments=SRC_SEGMENTS)
    return c


# ================================================================ cấu hình


def test_D036_config_threshold_8_and_allow_phrases() -> None:
    cfg = load_eval_config()
    assert cfg["anti_copy"]["max_verbatim_words"] == 8
    assert cfg["source_guard"]["min_words"] == 8
    assert cfg["anti_copy"]["allow_phrases"] == [
        "quạt tản nhiệt điện thoại",
        "tản nhiệt điện thoại",
        "sò lạnh",
        "chơi game",
    ]
    # source_guard dùng chung danh sách cụm được phép
    guard = load_source_guard()
    assert guard is not None
    assert guard["allow_phrases"] == cfg["anti_copy"]["allow_phrases"]


def test_D036_allowed_phrases_include_product_and_category_from_db(conn: sqlite3.Connection) -> None:
    phrases = allowed_phrases(conn, ["sò lạnh"])
    assert "sò lạnh" in phrases
    assert PRODUCT_TITLE in phrases
    assert CATEGORY_NAME in phrases


# ================================================================ anti_copy (EVAL-09)


def test_D036_product_name_alone_not_copy() -> None:
    """Tên sản phẩm 7 âm tiết ("quạt tản nhiệt điện thoại sò lạnh") + vài âm tiết chung không bị coi là chép."""
    sources = [s["text"] for s in SRC_SEGMENTS]
    allow = allow_from_config(None, load_eval_config())
    text = "Kẹp quạt tản nhiệt điện thoại sò lạnh này vào lưng máy"
    # không thay cụm được phép: 9 âm tiết trùng → bị bắt (lý do của D-036)
    assert verbatim_overlaps(text, sources, 8)
    assert verbatim_overlaps(text, sources, 8, allow) == []


def test_D036_eight_syllables_copied_still_caught_seven_not() -> None:
    sources = [s["text"] for s in SRC_SEGMENTS]
    allow = allow_from_config(None, load_eval_config())
    assert verbatim_overlaps(f"CTA: {EIGHT_COPIED} nhé", sources, 8, allow)
    assert verbatim_overlaps(f"CTA: {SEVEN_COPIED} nhé", sources, 8, allow) == []


def test_D036_scrub_keeps_description_with_product_title_from_db(conn: sqlite3.Connection) -> None:
    """Mô tả có nguyên tên sản phẩm trong DB (14 âm tiết, có cả trong lời thoại) → không bị xóa,
    kể cả khi allow_phrases trong config rỗng (tên lấy từ DB)."""
    cfg = copy.deepcopy(load_eval_config())
    cfg["anti_copy"]["allow_phrases"] = []
    sources = [s["text"] for s in SRC_SEGMENTS]
    feats = copy.deepcopy(L2_OPERATOR_FEATURES)
    feats["hook_dien_giai"] = f"Giới thiệu {PRODUCT_TITLE} cho game thủ"
    feats["storyboard"][1]["hanh_dong"] = f"Gắn {EIGHT_COPIED}"

    clean, flags = scrub_features(feats, sources, 8, allow_from_config(conn, cfg))

    assert clean["hook_dien_giai"] == feats["hook_dien_giai"]
    assert clean["storyboard"][1]["hanh_dong"] is None
    assert {f["field"] for f in flags} == {"storyboard[1].hanh_dong"}


def test_D036_storyboard_draft_keeps_product_name_drops_copied_sentence(
    conn: sqlite3.Connection, fake_cfg: dict[str, Any], tmp_path: Path
) -> None:
    """Đường người vận hành (storyboard draft): mô tả có tên sản phẩm giữ nguyên; câu 8 âm tiết chép → null."""
    fake_cfg["tasks"]["L2"]["prompt"] = None
    feats = copy.deepcopy(L2_OPERATOR_FEATURES)
    feats["hook_dien_giai"] = "Mở bằng quạt tản nhiệt điện thoại sò lạnh này mát cực"
    feats["storyboard"][1]["hanh_dong"] = EIGHT_COPIED
    write_responses(fake_cfg, "L2", VID, [l2_response(feats)])
    gw, _ = make_gateway(fake_cfg, conn)

    draft = draft_storyboard(
        conn,
        gw,
        VID,
        notes_text=OPERATOR_NOTES,
        audio_path=None,
        storyboard_dir=tmp_path,
        cfg=load_eval_config(),
    )

    assert draft["hook_dien_giai"] == feats["hook_dien_giai"]
    assert draft["storyboard"][1]["hanh_dong"] is None
    assert [f["field"] for f in draft["review_flags"]] == ["storyboard[1].hanh_dong"]


# ================================================================ source_guard (REF-06)


class _Out(BaseModel):
    ok: bool


def guarded(fake_cfg: dict[str, Any], conn: sqlite3.Connection) -> tuple[ModelGateway, FakeProvider]:
    fake = FakeProvider(Path(fake_cfg["providers"]["fake"]["fixtures_dir"]))
    gw = ModelGateway(load_models_config(fake_cfg), conn, providers={"fake": fake}, source_guard=load_source_guard())
    return gw, fake


def test_D036_L5_prompt_with_product_name_not_blocked(fake_cfg: dict[str, Any], conn: sqlite3.Connection) -> None:
    write_responses(fake_cfg, "L5", "default", [{"ok": True}, {"ok": True}])
    gw, fake = guarded(fake_cfg, conn)

    res = gw.json("L5", _Out, {"text": f"Sản phẩm: {PRODUCT_TITLE} đây mọi người ơi"})
    assert res.status == "ok"
    res = gw.json("L5", _Out, {"text": "Hook: quạt tản nhiệt điện thoại sò lạnh này giúp máy mát"})
    assert res.status == "ok"
    assert len(fake.calls) == 2


def test_D036_L5_prompt_with_eight_copied_syllables_blocked(fake_cfg: dict[str, Any], conn: sqlite3.Connection) -> None:
    write_responses(fake_cfg, "L5", "default", [{"ok": True}])
    gw, fake = guarded(fake_cfg, conn)

    with pytest.raises(SourceTextLeak):
        gw.json("L5", _Out, {"text": f"{PRODUCT_TITLE}. CTA: {EIGHT_COPIED}"})
    assert fake.calls == []
    assert str(gw.calls_log[-1]["error"]).startswith("blocked_source_text")

    res = gw.json("L5", _Out, {"text": f"CTA: {SEVEN_COPIED}"})
    assert res.status == "ok"
