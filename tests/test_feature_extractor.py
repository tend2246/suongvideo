"""T4 – J8a: trích đặc trưng nội dung, storyboard từ file, đường dự phòng của người vận hành
(đặc tả mục 7.3, 5.8, 8.1, 11.9 tác vụ L2; mục 24 PILOT-03, EVAL-09; D-014, D-025).

- Model: ModelGateway + provider `fake` (phản hồi trong tmp_path), không gọi model thật.
- Prompt L2 đặt `None` trong đa số test → gateway gửi JSON toàn bộ biến code truyền vào L2,
  nhờ đó test đọc được `mode`, lời thoại, cảnh V3 từ `fake.calls[-1].prompt`.
- Video: video_id/metadata thật (data/input/pilot_videos_fastmoss.csv). Lời thoại, cảnh V3, phản hồi L2:
  dữ liệu giả (D-025), xem tests/j8a_fake_data.py.
"""

from __future__ import annotations

import copy
import json
import re
import sqlite3
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from src.core.db import open_db
from src.evaluation.anti_copy import scrub_features, verbatim_overlaps
from src.evaluation.eval_config import load_eval_config
from src.evaluation.feature_extractor import extract_features, storyboard_inputs, storyboard_ready
from src.evaluation.schemas import J8aFeatures, L2Output
from src.models.task_registry import TASK_SCHEMAS
from tests.j8a_fake_data import (
    ANALYSIS,
    ANALYSIS_OLD,
    HOOK_COPIED,
    L2_MEDIA_FEATURES,
    L2_META_FEATURES,
    PHASHES,
    PILOT_PRODUCT,
    SCHEMA_VERSION,
    SEGMENTS,
    SEGMENTS_NO_TS,
    V3_SCENES,
    VID,
    VID2,
    Y_CHINH_SHORT_OVERLAP,
    add_analysis,
    features_rows,
    l2_response,
    seed_media_video,
    seed_video,
)
from tests.test_reference_analyzer import make_gateway, write_responses

SOURCES = [s["text"] for s in SEGMENTS]
MIN_WORDS = 8  # configs/evaluation.yaml anti_copy.max_verbatim_words (D-036)


@pytest.fixture
def conn() -> sqlite3.Connection:
    return open_db(":memory:")


@pytest.fixture
def eval_cfg() -> dict[str, Any]:
    return load_eval_config()


@pytest.fixture
def l2_cfg(fake_cfg: dict[str, Any]) -> dict[str, Any]:
    """fake_cfg với L2 không có file prompt: prompt = JSON các biến code truyền vào (để kiểm biến)."""
    fake_cfg["tasks"]["L2"]["prompt"] = None
    return fake_cfg


@pytest.fixture
def sb_dir(tmp_path: Path) -> Path:
    d = tmp_path / "storyboards"
    d.mkdir()
    return d


def l2_vars(fake: Any) -> dict[str, Any]:
    """Biến của lệnh gọi L2 gần nhất (prompt None → gateway gửi JSON biến)."""
    calls = [c for c in fake.calls if c.task_id == "L2"]
    assert calls, "không có lệnh gọi L2"
    data = json.loads(calls[-1].prompt)
    assert isinstance(data, dict)
    return data


def norm(text: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", text.lower()).split())


def has_copied_ngram(blob: str, min_words: int = MIN_WORDS) -> bool:
    """Tính tay: blob có chứa chuỗi ≥ min_words từ liên tiếp của lời thoại nguồn không."""
    b = f" {norm(blob)} "
    for src in SOURCES:
        words = norm(src).split()
        for i in range(len(words) - min_words + 1):
            if " " + " ".join(words[i : i + min_words]) + " " in b:
                return True
    return False


def run_media(
    conn: sqlite3.Connection, cfg: dict[str, Any], eval_cfg: dict[str, Any], sb_dir: Path, *, vid: str = VID
) -> tuple[dict[str, Any], Any, Any]:
    seed_media_video(conn, vid)
    write_responses(cfg, "L2", vid, [l2_response(L2_MEDIA_FEATURES)])  # dữ liệu giả (D-025)
    gw, fake = make_gateway(cfg, conn)
    res = extract_features(
        conn,
        gw,
        vid,
        sample_role="product_lookup",
        product_context={"product_id": PILOT_PRODUCT},
        cfg=eval_cfg,
        storyboard_dir=sb_dir,
    )
    return res, gw, fake


# ================================================================ cấu hình, schema


def test_J8a_eval_config_values() -> None:
    """Mục 7.3, EVAL-09, REF-06: configs/evaluation.yaml có schema_version j8a-v1, trần confidence 0,5,
    ngưỡng chép 8 âm tiết (D-036), source_guard cho L5/L6/L7/L9."""
    cfg = load_eval_config()
    assert cfg["j8a"]["schema_version"] == "j8a-v1"
    assert cfg["j8a"]["metadata_only_confidence_max"] == 0.5
    assert cfg["anti_copy"]["max_verbatim_words"] == 8
    assert cfg["source_guard"]["tasks"] == ["L5", "L6", "L7", "L9"]
    assert cfg["source_guard"]["min_words"] == 8


def test_J8a_schema_accepts_spec_example_and_registers_L2() -> None:
    """Mục 7.3: phản hồi đủ trường schema j8a-v1 hợp lệ; L2Output đăng ký vào task_registry (mục 11.9)."""
    out = L2Output.model_validate(l2_response(L2_MEDIA_FEATURES))
    assert out.features.hook_type == "neu_van_de"
    assert out.eval is None
    J8aFeatures.model_validate(L2_META_FEATURES)  # mọi trường nội dung cho phép null
    assert TASK_SCHEMAS.get("L2") is L2Output


@pytest.mark.parametrize(
    ("path", "bad"),
    [
        (("hook_type",), "cau_hoi_mo"),
        (("format",), "vlog"),
        (("kieu_loi",), "hat"),
        (("cta_type",), "manh"),
        (("storyboard_source",), "fastmoss"),
        (("sample_role",), "winner"),
        (("storyboard", 0, "loai_canh"), "xa"),
        (("storyboard", 0, "kieu_chu"), "chu_chay"),
        (("storyboard", 0, "chuyen_canh"), "mo_dan"),
        (("storyboard", 0, "nhip_nhac"), "rat_nhanh"),
        (("kich_ban_dien_giai", 0, "phan"), "mo_bai"),
        (("claims", 0, "claim_type"), "cam_ket"),
    ],
)
def test_J8a_schema_rejects_enum_outside_spec(path: tuple[Any, ...], bad: str) -> None:
    """Mục 7.3: enum hook_type, format, kieu_loi, cta_type, loai_canh, kieu_chu, chuyen_canh, nhip_nhac,
    phan, claim_type, storyboard_source, sample_role chỉ nhận giá trị trong đặc tả."""
    data = copy.deepcopy(L2_MEDIA_FEATURES)
    target: Any = data
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = bad
    with pytest.raises(ValidationError):
        J8aFeatures.model_validate(data)


def test_J8a_schema_forbids_extra_fields() -> None:
    """Mục 7.3: schema j8a-v1 cố định (extra = forbid) – ví dụ trường lời thoại nguyên văn không được lọt vào."""
    with pytest.raises(ValidationError):
        J8aFeatures.model_validate({**L2_MEDIA_FEATURES, "transcript_text": "x"})
    sb = copy.deepcopy(L2_MEDIA_FEATURES)
    sb["storyboard"][0]["loi_thoai"] = "x"
    with pytest.raises(ValidationError):
        J8aFeatures.model_validate(sb)


# ================================================================ storyboard_inputs


def test_J8a_storyboard_inputs_media(conn: sqlite3.Connection) -> None:
    """Mục 7.3 Đầu vào: lời thoại có mốc giây (S1), cảnh V3 của video_analyses mới nhất, metadata D1."""
    seed_media_video(conn)
    add_analysis(conn, VID, ANALYSIS_OLD, created_at="2026-12-09 05:00:00")  # cũ hơn, phải bỏ qua

    inp = storyboard_inputs(conn, VID)

    assert inp["transcript_segments"] == SEGMENTS
    assert inp["transcript_has_timestamps"] is True
    # cảnh V3 của bản mới nhất (code có thể gắn thêm mốc t của khung hình): so các trường V3
    assert [{k: sc.get(k) for k in V3_SCENES[0]} for sc in inp["scenes"]] == V3_SCENES
    assert inp["so_canh"] == 3
    assert inp["asl_giay"] == pytest.approx(20.333)
    assert inp["keyframe_count"] == len(PHASHES)  # 4 khung hình đại diện
    assert inp["download_status"] == "deleted"
    md = inp["metadata"]
    assert md["caption"].startswith("Quạt Tản Nhiệt Điện Thoại Sò Lạnh")  # caption_text trong CSV thật
    assert md["duration_sec"] == 61
    assert PILOT_PRODUCT in md["product_ids"]
    assert md["posted_at"] is not None


def test_PILOT_03_storyboard_inputs_blocked_has_no_timestamps(conn: sqlite3.Connection) -> None:
    """Mục 7.3, PILOT-03: download blocked → không lời thoại, không cảnh, transcript_has_timestamps False."""
    seed_video(conn, VID, download_status="blocked")
    inp = storyboard_inputs(conn, VID)
    assert inp["transcript_segments"] is None
    assert inp["transcript_has_timestamps"] is False
    assert inp["scenes"] is None
    assert inp["download_status"] == "blocked"


def test_PILOT_03_storyboard_inputs_transcript_without_start_end(conn: sqlite3.Connection) -> None:
    """PILOT-03: lời thoại có chữ nhưng segment thiếu start/end → transcript_has_timestamps False."""
    seed_video(conn, VID, download_status="deleted", segments=SEGMENTS_NO_TS, analysis=ANALYSIS)
    inp = storyboard_inputs(conn, VID)
    assert inp["transcript_segments"] == SEGMENTS_NO_TS
    assert inp["transcript_has_timestamps"] is False

    # một segment có start/end là chuỗi, không phải số → vẫn False
    mixed = copy.deepcopy(SEGMENTS)
    mixed[1]["start"] = "3.2"
    conn.execute("UPDATE discovered_videos SET transcript_text = ? WHERE video_id = ?", (json.dumps(mixed), VID))
    conn.commit()
    assert storyboard_inputs(conn, VID)["transcript_has_timestamps"] is False


# ================================================================ đường media (storyboard_source = media)


def test_J8a_media_path_calls_L2_with_transcript_and_scenes(
    conn: sqlite3.Connection, l2_cfg: dict[str, Any], eval_cfg: dict[str, Any], sb_dir: Path
) -> None:
    """Mục 7.3, 11.9 L2: có lời thoại mốc giây + cảnh V3 → một lệnh L2 (subject_ref = video_id), mode media;
    L2 được đọc lời thoại (chỉ L5/L6/L7/L9 bị cấm, mục 5.8)."""
    res, _gw, fake = run_media(conn, l2_cfg, eval_cfg, sb_dir)

    assert res["status"] == "done"
    l2_calls = [c for c in fake.calls if c.task_id == "L2"]
    assert len(l2_calls) == 1
    assert l2_calls[0].subject_ref == VID
    prompt = l2_calls[0].prompt
    for seg in SEGMENTS:
        assert seg["text"] in prompt
    for sc in V3_SCENES:
        assert sc["mo_ta"] in prompt
    assert l2_vars(fake)["mode"] == "media"
    assert not (sb_dir / f"{VID}.task.json").exists()


def test_J8a_media_path_overrides_deterministic_fields(
    conn: sqlite3.Connection, l2_cfg: dict[str, Any], eval_cfg: dict[str, Any], sb_dir: Path
) -> None:
    """Mục 7.3, 8.1 Pass 3: so_canh, asl_giay, do_dai_giay, keyframe_count lấy từ phân tích chứ không từ model
    (model trả so_canh 7, asl 1.0, dài 99 giây); video_id, sample_role, storyboard_source = media,
    transcript_has_timestamps = True do code ghi."""
    res, _, _ = run_media(conn, l2_cfg, eval_cfg, sb_dir)
    f = res["features"]

    assert f["video_id"] == VID
    assert f["schema_version"] == SCHEMA_VERSION
    assert f["sample_role"] == "product_lookup"  # model trả "control"
    assert f["storyboard_source"] == "media"  # model trả "operator"
    assert f["transcript_has_timestamps"] is True  # model trả False
    assert f["so_canh"] == 3  # ANALYSIS.so_canh, không phải 7
    assert f["asl_giay"] == pytest.approx(20.333)  # 61 / 3, không phải 1.0
    assert f["do_dai_giay"] == pytest.approx(61.0)  # không phải 99
    assert f["keyframe_count"] == 4  # 4 khung hình, không phải 0
    # trường nội dung do model trả giữ nguyên
    assert f["hook_type"] == "neu_van_de"
    assert f["format"] == "demo_dung_thu"
    assert f["confidence"] == pytest.approx(0.8)


def test_J8a_media_path_writes_video_features(
    conn: sqlite3.Connection, l2_cfg: dict[str, Any], eval_cfg: dict[str, Any], sb_dir: Path
) -> None:
    """Mục 7.3 Đầu ra, 18.1: một dòng video_features (video_id, j8a-v1) với features_json, confidence, model_ref."""
    res, _, _ = run_media(conn, l2_cfg, eval_cfg, sb_dir)
    rows = features_rows(conn, VID)
    assert len(rows) == 1
    r = rows[0]
    assert r["schema_version"] == SCHEMA_VERSION
    assert r["sample_role"] == "product_lookup"
    assert r["confidence"] == pytest.approx(0.8)
    assert r["model_ref"]
    stored = json.loads(r["features_json"])
    assert stored["storyboard_source"] == "media"
    assert stored["so_canh"] == 3
    assert stored["video_id"] == VID
    assert stored == res["features"]
    assert storyboard_ready(conn, VID) is True


def test_J8a_cache_second_run_no_model_call(
    conn: sqlite3.Connection, l2_cfg: dict[str, Any], eval_cfg: dict[str, Any], sb_dir: Path
) -> None:
    """Mục 7.3: không phân tích lại video đã có đặc trưng – cache theo video_id + schema_version."""
    _, gw, fake = run_media(conn, l2_cfg, eval_cfg, sb_dir)
    n_calls = len(fake.calls)
    n_log = len(gw.calls_log)

    res2 = extract_features(
        conn, gw, VID, sample_role="product_lookup", product_context=None, cfg=eval_cfg, storyboard_dir=sb_dir
    )

    assert res2["status"] == "cached"
    assert len(fake.calls) == n_calls
    assert len(gw.calls_log) == n_log
    assert res2["features"] is not None and res2["features"]["video_id"] == VID
    assert len(features_rows(conn, VID)) == 1


def test_J8a_invalid_L2_output_is_failed(
    conn: sqlite3.Connection, l2_cfg: dict[str, Any], eval_cfg: dict[str, Any], sb_dir: Path
) -> None:
    """Mục 11.9 bước 6–7: L2 trả enum sai mọi lần (hook_type ngoài đặc tả) → gateway failed →
    status "failed", features None, không ghi video_features."""
    seed_media_video(conn)
    bad = copy.deepcopy(L2_MEDIA_FEATURES)
    bad["hook_type"] = "khong_co_trong_dac_ta"  # dữ liệu giả (D-025)
    write_responses(l2_cfg, "L2", VID, [l2_response(bad)])
    gw, _fake = make_gateway(l2_cfg, conn)

    res = extract_features(
        conn, gw, VID, sample_role="product_lookup", product_context=None, cfg=eval_cfg, storyboard_dir=sb_dir
    )

    assert res["status"] == "failed"
    assert res["features"] is None
    assert features_rows(conn, VID) == []
    assert storyboard_ready(conn, VID) is False
    assert {e["status"] for e in gw.calls_log if e["task_id"] == "L2"} == {"failed"}


def test_J8a_real_prompt_L2_renders_transcript_and_scenes(
    conn: sqlite3.Connection, fake_cfg: dict[str, Any], eval_cfg: dict[str, Any], sb_dir: Path
) -> None:
    """T4 ghi chú: prompts/L2/v1.md theo schema J8a; đầu vào là lời thoại S1 + mô tả cảnh V3 + metadata."""
    fake_cfg["tasks"]["L2"]["prompt"] = "prompts/L2/v1.md"  # file thật của repo (gốc repo)
    res, _, fake = run_media(conn, fake_cfg, eval_cfg, sb_dir)
    assert res["status"] == "done"
    prompt = [c for c in fake.calls if c.task_id == "L2"][-1].prompt
    assert SEGMENTS[0]["text"] in prompt
    assert V3_SCENES[1]["mo_ta"] in prompt
    assert "hook_dien_giai" in prompt  # prompt mô tả schema j8a-v1


# ================================================================ EVAL-09: không chép nguyên văn


def test_EVAL_09_verbatim_overlaps_threshold() -> None:
    """EVAL-09, configs anti_copy.max_verbatim_words = 8 (D-036): chuỗi ≥ 8 âm tiết liên tiếp trùng lời thoại
    → bị bắt; 7 → không. So sau khi hạ chữ thường, bỏ dấu câu; giữ dấu tiếng Việt."""
    # 8 âm tiết liên tiếp của SEGMENTS[2]: "bấm vào giỏ hàng bên dưới để mua"
    eight = verbatim_overlaps("Video nói bấm vào giỏ hàng bên dưới để mua nhé", SOURCES, MIN_WORDS)
    assert eight
    assert all(len(g.split()) >= MIN_WORDS for g in eight)
    assert any("bấm vào giỏ hàng bên dưới để mua" in g for g in eight)
    # 7 âm tiết: "bấm vào giỏ hàng bên dưới để" (âm tiết kế tiếp khác) → không tính
    assert verbatim_overlaps("Video nói bấm vào giỏ hàng bên dưới để xem", SOURCES, MIN_WORDS) == []
    # khác hoa/thường và dấu câu vẫn là chép
    assert verbatim_overlaps("TRỜI NÓNG, chơi game... điện thoại nóng ran!", SOURCES, MIN_WORDS)
    # bỏ dấu tiếng Việt thì không còn là cùng chữ (giữ dấu khi so)
    assert verbatim_overlaps("troi nong choi game dien thoai nong ran ca", SOURCES, MIN_WORDS) == []


def test_EVAL_09_scrub_features_nulls_copied_fields() -> None:
    """EVAL-09, mục 5.8: trường mô tả chép ≥ 8 âm tiết lời thoại nguồn → None + flag {field, ngram};
    diễn giải trùng < 8 âm tiết giữ nguyên."""
    feats = copy.deepcopy(L2_MEDIA_FEATURES)
    clean, flags = scrub_features(feats, SOURCES, MIN_WORDS)

    assert clean["hook_dien_giai"] is None
    assert clean["storyboard"][1]["hanh_dong"] is None
    assert clean["kich_ban_dien_giai"][0]["y_chinh"] == Y_CHINH_SHORT_OVERLAP
    assert clean["storyboard"][0]["hanh_dong"] == L2_MEDIA_FEATURES["storyboard"][0]["hanh_dong"]
    assert clean["claims"][0]["tom_luoc"] == "Làm mát máy nhanh"
    assert clean["nhac_mood"] == "sôi động"
    fields = {f["field"] for f in flags}
    assert fields == {"hook_dien_giai", "storyboard[1].hanh_dong"}
    for f in flags:
        assert isinstance(f["ngram"], str) and len(f["ngram"].split()) >= MIN_WORDS
    # không sửa dict đầu vào ngoài ý muốn: phần không chép giữ nguyên thời điểm
    assert clean["storyboard"][1]["tu_giay"] == 3.2 and clean["storyboard"][1]["den_giay"] == 9.0


@pytest.mark.parametrize(
    "path",
    [
        ("nhac_mood",),
        ("storyboard", 2, "chu_tren_man_hinh"),
        ("kich_ban_dien_giai", 2, "y_chinh"),
        ("claims", 0, "tom_luoc"),
    ],
)
def test_EVAL_09_scrub_covers_all_descriptive_fields(path: tuple[Any, ...]) -> None:
    """EVAL-09: kiểm cả nhac_mood, storyboard[].chu_tren_man_hinh, kich_ban_dien_giai[].y_chinh, claims[].tom_luoc."""
    feats = copy.deepcopy(L2_MEDIA_FEATURES)
    target: Any = feats
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = "bấm vào giỏ hàng bên dưới để mua ngay"  # 9 từ của SEGMENTS[2]
    clean, flags = scrub_features(feats, SOURCES, MIN_WORDS)
    got: Any = clean
    for key in path:
        got = got[key]
    assert got is None
    field = path[0] if len(path) == 1 else f"{path[0]}[{path[1]}].{path[2]}"
    assert field in {f["field"] for f in flags}


def test_EVAL_09_media_features_no_copied_text_and_timestamps(
    conn: sqlite3.Connection, l2_cfg: dict[str, Any], eval_cfg: dict[str, Any], sb_dir: Path
) -> None:
    """EVAL-09: sau J8a, features_json không chứa chuỗi ≥ 8 âm tiết của lời thoại nguồn; trường chép → null + flag;
    mọi cảnh storyboard và đoạn kịch bản có mốc giây (tu_giay ≤ den_giay)."""
    res, _, _ = run_media(conn, l2_cfg, eval_cfg, sb_dir)
    f = res["features"]

    assert f["hook_dien_giai"] is None  # HOOK_COPIED chép 10 từ
    assert f["storyboard"][1]["hanh_dong"] is None
    assert f["kich_ban_dien_giai"][0]["y_chinh"] == Y_CHINH_SHORT_OVERLAP  # trùng 4 từ, giữ
    assert {fl["field"] for fl in res["flags"]} >= {"hook_dien_giai", "storyboard[1].hanh_dong"}

    stored = features_rows(conn, VID)[0]["features_json"]
    assert not has_copied_ngram(stored)
    assert HOOK_COPIED not in stored
    for item in f["storyboard"] + f["kich_ban_dien_giai"]:
        assert isinstance(item["tu_giay"], (int, float))
        assert isinstance(item["den_giay"], (int, float))
        assert item["tu_giay"] <= item["den_giay"]


# ================================================================ PILOT-03: không có mốc giây


@pytest.mark.parametrize("status", ["blocked", "failed"])
def test_PILOT_03_no_download_goes_to_operator(
    conn: sqlite3.Connection,
    l2_cfg: dict[str, Any],
    eval_cfg: dict[str, Any],
    sb_dir: Path,
    status: str,
) -> None:
    """PILOT-03, mục 7.3 Lỗi & fallback: download blocked|failed, chưa có storyboard người vận hành →
    ghi <vid>.task.json (video_id, canonical_url, reason), L2 mode metadata_only, status waiting_operator,
    không ghi video_features; blueprint chờ (storyboard_ready False)."""
    row = seed_video(conn, VID, download_status=status)
    write_responses(l2_cfg, "L2", VID, [l2_response(L2_META_FEATURES)])  # dữ liệu giả (D-025)
    gw, fake = make_gateway(l2_cfg, conn)

    res = extract_features(
        conn, gw, VID, sample_role="product_lookup", product_context=None, cfg=eval_cfg, storyboard_dir=sb_dir
    )

    assert res["status"] == "waiting_operator"
    task = json.loads((sb_dir / f"{VID}.task.json").read_text(encoding="utf-8"))
    assert task["video_id"] == VID
    assert task["canonical_url"] == row["canonical_url"]
    assert task["reason"]
    assert l2_vars(fake)["mode"] == "metadata_only"
    assert features_rows(conn, VID) == []
    assert storyboard_ready(conn, VID) is False


def test_PILOT_03_metadata_only_confidence_capped(
    conn: sqlite3.Connection, l2_cfg: dict[str, Any], eval_cfg: dict[str, Any], sb_dir: Path
) -> None:
    """Mục 7.3: chỉ phân tích metadata + ảnh bìa → confidence ≤ 0,5 (model trả 0,9 → cắt xuống)."""
    seed_video(conn, VID, download_status="blocked")
    write_responses(l2_cfg, "L2", VID, [l2_response(L2_META_FEATURES)])  # confidence 0.9, dữ liệu giả (D-025)
    gw, _ = make_gateway(l2_cfg, conn)

    res = extract_features(
        conn, gw, VID, sample_role="product_lookup", product_context=None, cfg=eval_cfg, storyboard_dir=sb_dir
    )

    assert res["features"] is not None
    assert res["features"]["confidence"] <= eval_cfg["j8a"]["metadata_only_confidence_max"]
    assert res["features"]["transcript_has_timestamps"] is False


def test_PILOT_03_transcript_without_timestamps_goes_to_operator(
    conn: sqlite3.Connection, l2_cfg: dict[str, Any], eval_cfg: dict[str, Any], sb_dir: Path
) -> None:
    """PILOT-03: nguồn không có mốc thời gian (segment thiếu start/end) dù đã tải và có cảnh V3 →
    chuyển người vận hành, không ghi video_features."""
    seed_video(conn, VID, download_status="deleted", segments=SEGMENTS_NO_TS, phashes=PHASHES, analysis=ANALYSIS)
    write_responses(l2_cfg, "L2", VID, [l2_response(L2_META_FEATURES)])
    gw, fake = make_gateway(l2_cfg, conn)

    res = extract_features(
        conn, gw, VID, sample_role="product_lookup", product_context=None, cfg=eval_cfg, storyboard_dir=sb_dir
    )

    assert res["status"] == "waiting_operator"
    assert (sb_dir / f"{VID}.task.json").is_file()
    assert l2_vars(fake)["mode"] == "metadata_only"
    assert features_rows(conn, VID) == []
    assert storyboard_ready(conn, VID) is False


def test_PILOT_03_timestamps_without_v3_scenes_goes_to_operator(
    conn: sqlite3.Connection, l2_cfg: dict[str, Any], eval_cfg: dict[str, Any], sb_dir: Path
) -> None:
    """Quy tắc (b)/(d) của T4: đường media cần cả lời thoại có mốc giây và cảnh V3; thiếu cảnh (không có
    video_analyses) → còn lại → người vận hành."""
    seed_video(conn, VID, download_status="deleted", segments=SEGMENTS, phashes=PHASHES, analysis=None)
    write_responses(l2_cfg, "L2", VID, [l2_response(L2_META_FEATURES)])
    gw, _ = make_gateway(l2_cfg, conn)

    res = extract_features(
        conn, gw, VID, sample_role="product_lookup", product_context=None, cfg=eval_cfg, storyboard_dir=sb_dir
    )

    assert res["status"] == "waiting_operator"
    assert features_rows(conn, VID) == []


def test_PILOT_03_approved_operator_storyboard_used_without_L2(
    conn: sqlite3.Connection, l2_cfg: dict[str, Any], eval_cfg: dict[str, Any], sb_dir: Path
) -> None:
    """Mục 7.3: có <vid>.approved.json → dùng bản đã duyệt, storyboard_source operator, không gọi L2;
    ghi video_features; storyboard_ready True (blueprint được chạy)."""
    seed_video(conn, VID, download_status="blocked")
    approved = {
        **copy.deepcopy(L2_MEDIA_FEATURES),
        "hook_dien_giai": "Mở bằng nỗi khổ máy nóng khi chơi game",
        "storyboard_source": "operator",
        "trang_thai": "approved",
        "nguoi_duyet": "Dung",
        "ngay_duyet": "2026-12-11T09:00:00+07:00",
    }
    approved["storyboard"][1]["hanh_dong"] = "Kẹp quạt vào lưng máy"
    # bản duyệt của người vận hành – dữ liệu giả (D-025)
    (sb_dir / f"{VID}.approved.json").write_text(json.dumps(approved, ensure_ascii=False), encoding="utf-8")
    gw, fake = make_gateway(l2_cfg, conn)

    res = extract_features(
        conn, gw, VID, sample_role="product_lookup", product_context=None, cfg=eval_cfg, storyboard_dir=sb_dir
    )

    assert res["status"] == "done"
    assert res["features"]["storyboard_source"] == "operator"
    assert res["features"]["video_id"] == VID
    assert [c for c in fake.calls if c.task_id == "L2"] == []
    rows = features_rows(conn, VID)
    assert len(rows) == 1
    assert json.loads(rows[0]["features_json"])["storyboard_source"] == "operator"
    assert storyboard_ready(conn, VID) is True


def test_PILOT_03_storyboard_ready_false_when_storyboard_empty(conn: sqlite3.Connection) -> None:
    """PILOT-03: video_features có storyboard rỗng (hoặc chưa có dòng) → blueprint chờ."""
    seed_video(conn, VID2, download_status="blocked")
    assert storyboard_ready(conn, VID2) is False
    empty = {**copy.deepcopy(L2_MEDIA_FEATURES), "video_id": VID2, "storyboard_source": "operator", "storyboard": []}
    conn.execute(
        "INSERT INTO video_features (video_id, schema_version, sample_role, features_json, confidence) "
        "VALUES (?, ?, ?, ?, ?)",
        (VID2, SCHEMA_VERSION, "product_lookup", json.dumps(empty, ensure_ascii=False), 0.6),
    )
    conn.commit()
    assert storyboard_ready(conn, VID2) is False


def test_J8a_media_path_returns_eval_block(
    conn: sqlite3.Connection, l2_cfg: dict[str, Any], eval_cfg: dict[str, Any], sb_dir: Path
) -> None:
    """T12: đường media trả thêm khóa "eval" (khối J8b của L2) để `pipeline run` chấm; dữ liệu giả (D-025)."""
    seed_media_video(conn)
    block = {
        "scores": {"A-1": {"score": 2, "evidence": "0–3s: mô tả cảnh mở đầu bằng lời của mình", "by": "llm"}},
        "deductions": [],
    }
    write_responses(l2_cfg, "L2", VID, [{"features": copy.deepcopy(L2_MEDIA_FEATURES), "eval": block}])
    gw, _fake = make_gateway(l2_cfg, conn)
    res = extract_features(
        conn, gw, VID, sample_role="product_lookup", product_context=None, cfg=eval_cfg, storyboard_dir=sb_dir
    )
    assert res["status"] == "done"
    assert res["eval"] is not None
    assert res["eval"]["scores"]["A-1"]["score"] == 2
