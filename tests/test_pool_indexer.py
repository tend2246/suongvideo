"""T7: nạp footage vào pool – quyền, cắt clip, chất lượng, tag V1, truy xuất clip (đặc tả mục 9.1–9.3; V1).

- Model: ModelGateway provider `fake`; phản hồi V1 giả đặt trong tmp_path, có trường `_note` ghi rõ dữ liệu giả (D-034).
- Footage: sinh bằng ffmpeg lavfi trong tmp_path; phần lớn test dùng FootageTools giả (không ffmpeg) cho nhanh,
  một test dùng FfmpegFootageTools thật.
"""

from __future__ import annotations

import itertools
import json
import random
import sqlite3
from pathlib import Path
from typing import Any

import pytest
from PIL import Image, ImageFilter
from pydantic import ValidationError

from src.assets.clip_retriever import retrieve_clips
from src.assets.pool_indexer import (
    ROLE_TAXONOMY,
    FfmpegFootageTools,
    RightsError,
    RightsInfo,
    V1Tag,
    index_asset,
    plan_segments,
    quality_decision,
    register_asset,
    variance_of_laplacian,
)
from tests.t7_helpers import (
    PILOT_PRODUCT,
    V1_OK,
    FakeFootageTools,
    db_with_product,
    insert_asset,
    insert_clip,
    make_gateway,
    make_multiscene_footage,
    prod_cfg,
    use_v1_prompt,
    write_fake,
)

CLIPS_CFG = {"target_min_sec": 2.5, "target_max_sec": 7.0, "min_keep_sec": 1.8}
FULL_PROFILE = {
    "blur_reject_below": 50.0,
    "blur_review_below": 100.0,
    "brightness_min": 30.0,  # thang 0–255
    "brightness_max": 230.0,
    "black_ratio_reject_above": 0.5,
}


def rights(**over: Any) -> RightsInfo:
    base: dict[str, Any] = {
        "source_type": "self_shot",
        "owner": "Dũng",
        "license_type": "owned",
        "permission_reference": "tự quay 11/12/2026",
        "captured_at": "2026-12-11",
        "allowed_usage": ["organic_video"],
        "rights_status": "owned",
        "shop_id": None,
    }
    base.update(over)
    return RightsInfo(**base)


@pytest.fixture
def conn() -> sqlite3.Connection:
    return db_with_product()


@pytest.fixture
def footage(tmp_path: Path) -> Path:
    p = tmp_path / "raw" / "k52_demo.mp4"
    p.parent.mkdir()
    p.write_bytes(b"fake footage bytes")  # FakeFootageTools không đọc nội dung
    return p


def assert_segments(actual: list[tuple[float, float]], expected: list[tuple[float, float]]) -> None:
    assert len(actual) == len(expected), actual
    for (a0, a1), (e0, e1) in zip(actual, expected, strict=True):
        assert a0 == pytest.approx(e0, abs=1e-6) and a1 == pytest.approx(e1, abs=1e-6), actual


# ---------------------------------------------------------------- taxonomy, RightsInfo, V1Tag


def test_role_taxonomy_has_18_tags_of_section_9_2() -> None:
    assert len(ROLE_TAXONOMY) == 18
    assert {"hook_visual", "hook_pain", "demo_action", "proof_visual", "cta_product", "closeup_detail"} <= ROLE_TAXONOMY


def test_rights_info_valid_and_shop_owned_needs_shop_id() -> None:
    assert rights().rights_status == "owned"
    with pytest.raises(ValidationError):
        rights(rights_status="shop_owned", shop_id=None)
    assert rights(rights_status="shop_owned", shop_id="shop_1").shop_id == "shop_1"


@pytest.mark.parametrize("field", ["source_type", "owner", "license_type", "permission_reference", "captured_at"])
def test_rights_info_required_strings_not_empty(field: str) -> None:
    with pytest.raises(ValidationError):
        rights(**{field: ""})


def test_rights_info_rejects_empty_usage_and_unknown_status() -> None:
    with pytest.raises(ValidationError):
        rights(allowed_usage=[])
    with pytest.raises(ValidationError):
        rights(rights_status="bogus")


def v1_payload(**over: Any) -> dict[str, Any]:
    return {**V1_OK, **over}


def test_v1tag_valid() -> None:
    tag = V1Tag(**v1_payload())
    assert tag.role_tags == ["demo_action", "closeup_detail"] and tag.tag_confidence == 0.8
    assert V1Tag(**v1_payload(focus_region=None)).focus_region is None


@pytest.mark.parametrize(
    "over",
    [
        {"role_tags": ["demo_action", "khong_co_trong_taxonomy"]},
        {"tag_confidence": 1.5},
        {"tag_confidence": -0.1},
        {"them_truong_la": 1},
    ],
    ids=["bad_role", "conf_high", "conf_low", "extra_field"],
)
def test_v1tag_rejects_invalid(over: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        V1Tag(**v1_payload(**over))


# ---------------------------------------------------------------- register_asset (mục 9.3)


def test_register_asset_writes_rights_and_is_idempotent(conn: sqlite3.Connection, footage: Path) -> None:
    aid = register_asset(conn, footage, PILOT_PRODUCT, rights())
    row = conn.execute("SELECT * FROM media_assets WHERE asset_id = ?", (aid,)).fetchone()
    assert row["rights_status"] == "owned" and row["product_id"] == PILOT_PRODUCT
    assert row["owner"] == "Dũng" and row["source_type"] == "self_shot"
    assert row["license_type"] == "owned" and row["permission_reference"] == "tự quay 11/12/2026"
    assert json.loads(row["allowed_usage_json"]) == ["organic_video"]
    assert Path(row["file_path"]).resolve() == footage.resolve()
    assert register_asset(conn, footage, PILOT_PRODUCT, rights()) == aid
    assert conn.execute("SELECT COUNT(*) FROM media_assets").fetchone()[0] == 1


def test_register_asset_shop_owned_keeps_shop_id(conn: sqlite3.Connection, footage: Path) -> None:
    aid = register_asset(conn, footage, PILOT_PRODUCT, rights(rights_status="shop_owned", shop_id="shop_1"))
    row = conn.execute("SELECT rights_status, shop_id FROM media_assets WHERE asset_id = ?", (aid,)).fetchone()
    assert (row["rights_status"], row["shop_id"]) == ("shop_owned", "shop_1")


@pytest.mark.parametrize("status", ["reference_only", "permission_pending", "restricted"])
def test_register_asset_rejects_non_production_rights(conn: sqlite3.Connection, footage: Path, status: str) -> None:
    """Mục 9.3, 5.8: chỉ owned/licensed/shop_owned vào pool; reference_only không bao giờ."""
    with pytest.raises(RightsError):
        register_asset(conn, footage, PILOT_PRODUCT, rights(rights_status=status))
    assert conn.execute("SELECT COUNT(*) FROM media_assets").fetchone()[0] == 0


def test_register_asset_rejects_file_in_reference_cache(conn: sqlite3.Connection, tmp_path: Path) -> None:
    p = tmp_path / "data" / "reference_cache" / "7691614911352343815" / "video.mp4"
    p.parent.mkdir(parents=True)
    p.write_bytes(b"x")
    with pytest.raises(RightsError):
        register_asset(conn, p, PILOT_PRODUCT, rights())
    assert conn.execute("SELECT COUNT(*) FROM media_assets").fetchone()[0] == 0


def test_register_asset_rejects_missing_file(conn: sqlite3.Connection, tmp_path: Path) -> None:
    with pytest.raises(RightsError):
        register_asset(conn, tmp_path / "khong_co.mp4", PILOT_PRODUCT, rights())


# ---------------------------------------------------------------- plan_segments (mục 9.1 bước 2)


def test_plan_segments_cuts_at_scenes() -> None:
    expected = [(0.0, 4.0), (4.0, 10.0)]
    assert_segments(plan_segments(10.0, [4.0], CLIPS_CFG), expected)
    assert_segments(plan_segments(10.0, [0.0, 4.0], CLIPS_CFG), expected)  # có hay không mốc 0 đều được


def test_plan_segments_splits_long_scene_evenly() -> None:
    out = plan_segments(20.0, [], CLIPS_CFG)  # ceil(20/7) = 3 phần
    assert len(out) == 3
    assert all(e - s == pytest.approx(20.0 / 3) for s, e in out)


def test_plan_segments_merges_short_scene_into_previous() -> None:
    # cảnh (5,6) dài 1,0 < 1,8 → gộp vào cảnh trước
    assert_segments(plan_segments(10.0, [0.0, 5.0, 6.0], CLIPS_CFG), [(0.0, 6.0), (6.0, 10.0)])


def test_plan_segments_merges_short_first_scene_into_next() -> None:
    assert_segments(plan_segments(10.0, [0.0, 1.0, 6.0], CLIPS_CFG), [(0.0, 6.0), (6.0, 10.0)])


@pytest.mark.parametrize("starts", [[], [3.0], [0.0, 3.0, 6.0], [0.0, 2.0, 2.5, 8.0]])
def test_plan_segments_cover_whole_video(starts: list[float]) -> None:
    out = plan_segments(9.0, starts, CLIPS_CFG)
    assert out[0][0] == pytest.approx(0.0) and out[-1][1] == pytest.approx(9.0)
    for (_, e), (s, _) in itertools.pairwise(out):
        assert e == pytest.approx(s)
    assert all(e > s for s, e in out)


# ---------------------------------------------------------------- chất lượng (mục 9.1 bước 3)


def noise_image(seed: int = 3) -> Image.Image:
    return Image.frombytes("L", (64, 64), random.Random(seed).randbytes(64 * 64))


def test_variance_of_laplacian_sharp_gt_blurred() -> None:
    sharp = noise_image()
    blurred = sharp.filter(ImageFilter.GaussianBlur(2))
    assert variance_of_laplacian(sharp) > variance_of_laplacian(blurred) > 0.0
    assert variance_of_laplacian(Image.new("L", (64, 64), 128)) == pytest.approx(0.0)


@pytest.mark.parametrize(
    ("metrics", "expected"),
    [
        ({"blur": 200.0, "brightness": 120.0, "black_ratio": 0.0}, "usable"),
        ({"blur": 80.0, "brightness": 120.0, "black_ratio": 0.0}, "review"),
        ({"blur": 30.0, "brightness": 120.0, "black_ratio": 0.0}, "reject"),
        ({"blur": 200.0, "brightness": 10.0, "black_ratio": 0.0}, "reject"),
        ({"blur": 200.0, "brightness": 250.0, "black_ratio": 0.0}, "reject"),
        ({"blur": 200.0, "brightness": 120.0, "black_ratio": 0.8}, "reject"),
    ],
    ids=["usable", "blur_review", "blur_reject", "too_dark", "too_bright", "mostly_black"],
)
def test_quality_decision_by_profile(metrics: dict[str, float], expected: str) -> None:
    assert quality_decision(metrics, FULL_PROFILE) == expected


def test_quality_decision_null_thresholds_means_review() -> None:
    """S-023: ngưỡng chưa chốt (null) thì không tự quyết, trả `review`."""
    profile = dict.fromkeys(FULL_PROFILE)
    assert quality_decision({"blur": 500.0, "brightness": 120.0, "black_ratio": 0.0}, profile) == "review"
    assert quality_decision({"blur": 1.0, "brightness": 1.0, "black_ratio": 1.0}, profile) == "review"


# ---------------------------------------------------------------- index_asset


@pytest.fixture
def v1_cfg(fake_cfg: dict[str, Any], tmp_path: Path) -> dict[str, Any]:
    use_v1_prompt(fake_cfg, tmp_path)
    write_fake(fake_cfg, "V1", "default", [V1_OK])
    return fake_cfg


def setup_asset(conn: sqlite3.Connection, footage: Path) -> str:
    return register_asset(conn, footage, PILOT_PRODUCT, rights())


def clip_rows(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute("SELECT * FROM clips ORDER BY start_ms").fetchall()


def test_index_asset_creates_tagged_clips(conn: sqlite3.Connection, footage: Path, v1_cfg: dict[str, Any]) -> None:
    aid = setup_asset(conn, footage)
    gw, fake = make_gateway(v1_cfg, conn)
    tools = FakeFootageTools()
    ids = index_asset(conn, aid, gw, prod_cfg(), tools=tools)

    rows = clip_rows(conn)
    assert len(ids) == 3 and set(ids) == {r["clip_id"] for r in rows}
    assert [(r["start_ms"], r["end_ms"]) for r in rows] == [(0, 3000), (3000, 6000), (6000, 9000)]
    for r in rows:
        assert Path(r["file_path"]).resolve() == footage.resolve()
        assert r["asset_id"] == aid and r["product_id"] == PILOT_PRODUCT
        assert r["review_status"] == "usable"
        assert r["audio_policy"] == "mute_original"
        assert json.loads(r["role_tags_json"]) == V1_OK["role_tags"]
        assert r["tag_confidence"] == pytest.approx(0.8)
        assert r["duration_sec"] == pytest.approx(3.0)
    # mỗi clip một lần gọi V1 với một contact sheet (mục 9.1 bước 4)
    assert len(fake.calls) == 3 and all(len(c.images) == 1 for c in fake.calls)
    assert all("demo_action" in c.prompt for c in fake.calls)  # biến `roles` là taxonomy


def test_index_asset_is_idempotent(conn: sqlite3.Connection, footage: Path, v1_cfg: dict[str, Any]) -> None:
    aid = setup_asset(conn, footage)
    gw, _ = make_gateway(v1_cfg, conn)
    first = index_asset(conn, aid, gw, prod_cfg(), tools=FakeFootageTools())
    second = index_asset(conn, aid, gw, prod_cfg(), tools=FakeFootageTools())
    assert sorted(first) == sorted(second)
    assert conn.execute("SELECT COUNT(*) FROM clips").fetchone()[0] == 3


def test_index_asset_null_quality_thresholds_give_review(
    conn: sqlite3.Connection, footage: Path, v1_cfg: dict[str, Any]
) -> None:
    cfg = prod_cfg()
    cfg["quality"]["default"] = dict.fromkeys(cfg["quality"]["default"])
    aid = setup_asset(conn, footage)
    gw, _ = make_gateway(v1_cfg, conn)
    index_asset(conn, aid, gw, cfg, tools=FakeFootageTools())
    assert {r["review_status"] for r in clip_rows(conn)} == {"review"}


def test_index_asset_reject_by_quality_is_not_retrievable(
    conn: sqlite3.Connection, footage: Path, v1_cfg: dict[str, Any]
) -> None:
    cfg = prod_cfg()
    cfg["quality"]["default"]["blur_reject_below"] = 1e12  # mọi clip đều "quá mờ"
    aid = setup_asset(conn, footage)
    gw, _ = make_gateway(v1_cfg, conn)
    index_asset(conn, aid, gw, cfg, tools=FakeFootageTools())
    assert {r["review_status"] for r in clip_rows(conn)} == {"reject"}
    assert retrieve_clips(conn, PILOT_PRODUCT, "demo_action", include_review=True) == []


def test_index_asset_v1_failure_keeps_clip_for_review_without_tags(
    conn: sqlite3.Connection, footage: Path, fake_cfg: dict[str, Any], tmp_path: Path
) -> None:
    use_v1_prompt(fake_cfg, tmp_path)
    write_fake(fake_cfg, "V1", "default", ["không phải JSON"])
    aid = setup_asset(conn, footage)
    gw, _ = make_gateway(fake_cfg, conn)
    ids = index_asset(conn, aid, gw, prod_cfg(), tools=FakeFootageTools())
    assert len(ids) == 3
    for r in clip_rows(conn):
        assert r["review_status"] == "review"
        assert not json.loads(r["role_tags_json"] or "[]")
    assert retrieve_clips(conn, PILOT_PRODUCT, "demo_action") == []


def test_index_asset_with_real_ffmpeg_tools(conn: sqlite3.Connection, tmp_path: Path, v1_cfg: dict[str, Any]) -> None:
    """Footage lavfi 3 cảnh × 3 giây ghép bằng ffmpeg; FfmpegFootageTools thật tìm ra 3 clip phủ kín video."""
    video = make_multiscene_footage(tmp_path / "raw" / "scenes.mp4", (3.0, 3.0, 3.0))
    aid = setup_asset(conn, video)
    gw, _ = make_gateway(v1_cfg, conn)
    tools = FfmpegFootageTools({"scene_threshold": 0.3, "audio_sample_rate": 16000})
    ids = index_asset(conn, aid, gw, prod_cfg(), tools=tools)
    rows = clip_rows(conn)
    assert len(ids) == 3
    assert rows[0]["start_ms"] == 0
    for a, b in itertools.pairwise(rows):
        assert a["end_ms"] == pytest.approx(b["start_ms"], abs=50)
    assert rows[-1]["end_ms"] == pytest.approx(9000, abs=300)


# ---------------------------------------------------------------- clip_retriever


@pytest.fixture
def pool(conn: sqlite3.Connection, tmp_path: Path) -> sqlite3.Connection:
    insert_asset(conn, "a_owned", tmp_path / "o.mp4", rights="owned")
    insert_asset(conn, "a_shop", tmp_path / "s.mp4", rights="shop_owned")
    insert_asset(conn, "a_lic", tmp_path / "l.mp4", rights="licensed")
    insert_asset(conn, "a_ref", tmp_path / "r.mp4", rights="reference_only")
    insert_asset(conn, "a_pend", tmp_path / "p.mp4", rights="permission_pending")
    insert_asset(conn, "a_cache", tmp_path / "data" / "reference_cache" / "x" / "c.mp4", rights="owned")
    insert_asset(conn, "a_other", tmp_path / "x.mp4", rights="owned")
    conn.execute(
        "INSERT INTO products (product_id, sku_code, product_name, product_profile_json) VALUES ('P2','S','n','{}')"
    )
    d = ["demo_action"]
    insert_clip(conn, "c_best", "a_owned", tmp_path / "o.mp4", roles=d, confidence=0.9)
    insert_clip(
        conn, "c_shop", "a_shop", tmp_path / "s.mp4", roles=[*d, "hook_visual"], confidence=0.7, status="approved"
    )
    insert_clip(conn, "c_review", "a_lic", tmp_path / "l.mp4", roles=d, confidence=0.95, status="review")
    insert_clip(conn, "c_ref", "a_ref", tmp_path / "r.mp4", roles=d, confidence=0.99)
    insert_clip(conn, "c_pend", "a_pend", tmp_path / "p.mp4", roles=d, confidence=0.99)
    insert_clip(conn, "c_off", "a_owned", tmp_path / "o.mp4", roles=d, confidence=0.99, active=0)
    insert_clip(conn, "c_role", "a_owned", tmp_path / "o.mp4", roles=["cta_product"], confidence=0.99)
    insert_clip(conn, "c_cache", "a_cache", tmp_path / "data" / "reference_cache" / "x" / "c.mp4", roles=d)
    insert_clip(conn, "c_p2", "a_other", tmp_path / "x.mp4", roles=d, confidence=0.99, product_id="P2")
    return conn


def ids_of(clips: list[dict[str, Any]]) -> list[str]:
    return [c["clip_id"] for c in clips]


def test_retrieve_clips_filters_rights_status_role_and_activity(pool: sqlite3.Connection) -> None:
    got = retrieve_clips(pool, PILOT_PRODUCT, "demo_action")
    assert ids_of(got) == ["c_best", "c_shop"]  # xếp theo tag_confidence giảm
    assert got[0]["role_tags"] == ["demo_action"] and isinstance(got[1]["role_tags"], list)


def test_retrieve_clips_never_returns_reference_only_or_cache(pool: sqlite3.Connection) -> None:
    got = ids_of(retrieve_clips(pool, PILOT_PRODUCT, "demo_action", include_review=True, limit=50))
    assert not {"c_ref", "c_pend", "c_cache", "c_off", "c_role", "c_p2"} & set(got)


def test_retrieve_clips_include_review(pool: sqlite3.Connection) -> None:
    got = ids_of(retrieve_clips(pool, PILOT_PRODUCT, "demo_action", include_review=True))
    assert got == ["c_review", "c_best", "c_shop"]


def test_retrieve_clips_exclude_and_limit(pool: sqlite3.Connection) -> None:
    assert ids_of(retrieve_clips(pool, PILOT_PRODUCT, "demo_action", exclude={"c_best"})) == ["c_shop"]
    assert ids_of(retrieve_clips(pool, PILOT_PRODUCT, "demo_action", limit=1)) == ["c_best"]


def test_retrieve_clips_ties_prefer_less_used(pool: sqlite3.Connection, tmp_path: Path) -> None:
    insert_clip(pool, "c_tie_used", "a_owned", tmp_path / "o.mp4", roles=["closeup_detail"], confidence=0.5, usage=3)
    insert_clip(pool, "c_tie_new", "a_owned", tmp_path / "o.mp4", roles=["closeup_detail"], confidence=0.5, usage=0)
    assert ids_of(retrieve_clips(pool, PILOT_PRODUCT, "closeup_detail")) == ["c_tie_new", "c_tie_used"]


def test_retrieve_clips_no_match_returns_empty(pool: sqlite3.Connection) -> None:
    assert retrieve_clips(pool, PILOT_PRODUCT, "unboxing") == []


# ---------------------------------------------------------------- bộ lọc mặt người (--no-face)


def index_with(
    conn: sqlite3.Connection, footage: Path, cfg: dict[str, Any], tmp_path: Path, v1: Any, **kwargs: Any
) -> list[str]:
    use_v1_prompt(cfg, tmp_path)
    write_fake(cfg, "V1", "default", [v1])
    gw, _ = make_gateway(cfg, conn)
    return index_asset(conn, setup_asset(conn, footage), gw, prod_cfg(), tools=FakeFootageTools(), **kwargs)


def test_no_face_rejects_clips_with_a_face(
    conn: sqlite3.Connection, footage: Path, fake_cfg: dict[str, Any], tmp_path: Path
) -> None:
    ids = index_with(conn, footage, fake_cfg, tmp_path, v1_payload(has_human_face=True), reject_faces=True)
    assert len(ids) == 3
    assert {r["review_status"] for r in clip_rows(conn)} == {"reject"}
    assert retrieve_clips(conn, PILOT_PRODUCT, "demo_action", include_review=True) == []


def test_no_face_keeps_clips_without_a_face(
    conn: sqlite3.Connection, footage: Path, fake_cfg: dict[str, Any], tmp_path: Path
) -> None:
    index_with(conn, footage, fake_cfg, tmp_path, V1_OK, reject_faces=True)
    assert {r["review_status"] for r in clip_rows(conn)} == {"usable"}


def test_face_clips_stay_usable_without_the_filter(
    conn: sqlite3.Connection, footage: Path, fake_cfg: dict[str, Any], tmp_path: Path
) -> None:
    index_with(conn, footage, fake_cfg, tmp_path, v1_payload(has_human_face=True))
    assert {r["review_status"] for r in clip_rows(conn)} == {"usable"}


def test_no_face_does_not_admit_clips_that_could_not_be_checked(
    conn: sqlite3.Connection, footage: Path, fake_cfg: dict[str, Any], tmp_path: Path
) -> None:
    """V1 lỗi thì chưa biết có mặt hay không: không ghi clip, để lần chạy sau kiểm lại."""
    ids = index_with(conn, footage, fake_cfg, tmp_path, "không phải JSON", reject_faces=True)
    assert ids == [] and clip_rows(conn) == []


def test_no_face_applies_to_clips_indexed_earlier(
    conn: sqlite3.Connection, footage: Path, fake_cfg: dict[str, Any], tmp_path: Path
) -> None:
    face = v1_payload(has_human_face=True)
    index_with(conn, footage, fake_cfg, tmp_path, face)
    ids = index_with(conn, footage, fake_cfg, tmp_path, face, reject_faces=True)
    assert len(ids) == 3
    assert {r["review_status"] for r in clip_rows(conn)} == {"reject"}


def test_assets_index_cli_has_no_face_flag() -> None:
    import argparse

    from src.assets.cli import add_parser

    parser = argparse.ArgumentParser()
    add_parser(parser.add_subparsers())
    base = ["assets", "index", "--product-id", "p", "--file", "f.mp4", "--rights-file", "r.json"]
    assert parser.parse_args([*base, "--no-face"]).no_face is True
    assert parser.parse_args(base).no_face is False
