"""T4 – các điểm sửa sau kiểm tra tuân thủ và đặc tả (REF-06, EVAL-09, PILOT-03, mục 5.3 quy tắc 6).

Dữ liệu lời thoại, cảnh và phản hồi L2 là DỮ LIỆU GIẢ (D-025), dùng chung từ tests/j8a_fake_data.py.
"""

from __future__ import annotations

import copy
import sqlite3
from pathlib import Path
from typing import Any

import pytest

from src.core.db import open_db
from src.evaluation.eval_config import load_eval_config
from src.evaluation.feature_extractor import extract_features, storyboard_inputs, transcript_texts
from src.models.config import load_models_config
from src.models.gateway import ConfigError, ModelGateway
from tests.j8a_fake_data import (
    ANALYSIS,
    L2_MEDIA_FEATURES,
    PHASHES,
    SEGMENTS,
    VID,
    l2_response,
    seed_media_video,
    seed_video,
)
from tests.test_reference_analyzer import make_gateway, write_responses


@pytest.fixture
def conn() -> sqlite3.Connection:
    return open_db(":memory:")


@pytest.fixture
def l2_cfg(fake_cfg: dict[str, Any]) -> dict[str, Any]:
    fake_cfg["tasks"]["L2"]["prompt"] = None
    return fake_cfg


def test_REF_06_schema_error_log_has_no_model_output(
    conn: sqlite3.Connection, l2_cfg: dict[str, Any], tmp_path: Path
) -> None:
    """D-014, REF-06: L2 trả trường thừa chứa lời thoại nguồn → model_calls.error chỉ ghi vị trí và loại lỗi,
    không ghi giá trị đầu ra (Pydantic input_value)."""
    seed_media_video(conn)
    secret = SEGMENTS[0]["text"]
    bad = {"features": {**copy.deepcopy(L2_MEDIA_FEATURES), "loi_thoai": secret}}  # dữ liệu giả (D-025)
    write_responses(l2_cfg, "L2", VID, [bad])
    gw, _ = make_gateway(l2_cfg, conn)
    res = extract_features(
        conn,
        gw,
        VID,
        sample_role="product_lookup",
        product_context=None,
        cfg=load_eval_config(),
        storyboard_dir=tmp_path,
    )
    assert res["status"] == "failed"
    errors = [r["error"] for r in conn.execute("SELECT error FROM model_calls WHERE task_id = 'L2'").fetchall()]
    assert errors and all(e and e.startswith("Sai schema") for e in errors)
    assert all(secret not in e for e in errors)
    assert any("loi_thoai" in e for e in errors)  # vẫn biết trường nào sai


def test_REF_06_missing_source_guard_config_fails_closed(
    conn: sqlite3.Connection, fake_cfg: dict[str, Any], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """REF-06: thiếu khối source_guard trong configs/evaluation.yaml → không dựng được gateway (fail-closed)."""
    import src.models.gateway as gwmod

    monkeypatch.setattr(gwmod, "load_source_guard", lambda: None)
    with pytest.raises(ConfigError):
        ModelGateway(load_models_config(fake_cfg), conn)


def test_PILOT_03_silent_video_with_scenes_is_media(
    conn: sqlite3.Connection, l2_cfg: dict[str, Any], tmp_path: Path
) -> None:
    """Mục 7.3: video không lời (S1 trả danh sách rỗng) nhưng có cảnh V3 mốc giây → đường media,
    không chuyển người vận hành."""
    seed_video(conn, VID, download_status="deleted", segments=[], phashes=PHASHES, analysis=ANALYSIS)
    assert storyboard_inputs(conn, VID)["transcript_has_timestamps"] is True
    write_responses(l2_cfg, "L2", VID, [l2_response(L2_MEDIA_FEATURES)])
    gw, _ = make_gateway(l2_cfg, conn)
    res = extract_features(
        conn,
        gw,
        VID,
        sample_role="product_lookup",
        product_context=None,
        cfg=load_eval_config(),
        storyboard_dir=tmp_path,
    )
    assert res["status"] == "done"
    assert res["features"]["storyboard_source"] == "media"
    assert not (tmp_path / f"{VID}.task.json").exists()


def test_EVAL_09_caption_is_copy_source(conn: sqlite3.Connection) -> None:
    """EVAL-09: caption của video gốc cũng là nguồn so chép (cùng lời thoại S1)."""
    seed_media_video(conn)
    caption = conn.execute("SELECT caption FROM discovered_videos WHERE video_id = ?", (VID,)).fetchone()[0]
    sources = transcript_texts(conn, VID)
    assert caption in sources
    assert SEGMENTS[0]["text"] in sources


def test_EVAL_09_returned_flags_have_no_source_text(
    conn: sqlite3.Connection, l2_cfg: dict[str, Any], tmp_path: Path
) -> None:
    """REF-06: cờ trả về cho bên gọi chỉ có tên trường và lý do, không có đoạn trùng (lời thoại nguồn)."""
    seed_media_video(conn)
    write_responses(l2_cfg, "L2", VID, [l2_response(L2_MEDIA_FEATURES)])
    gw, _ = make_gateway(l2_cfg, conn)
    res = extract_features(
        conn,
        gw,
        VID,
        sample_role="product_lookup",
        product_context=None,
        cfg=load_eval_config(),
        storyboard_dir=tmp_path,
    )
    assert res["flags"]
    assert all(set(f) == {"field", "reason"} for f in res["flags"])
