"""T10: ghi nhận sau đăng, nối vết (đặc tả mục 17.8; PUB-04; D-049).

`posted` bắt buộc có `tiktok_video_id` và `posted_by` (người có vai operator hoặc poster); video bắt buộc nhãn AI
(`aigc_label_required`) mà người đăng chưa xác nhận đã bật nhãn thì bị từ chối (D-049).
`trace` nối tiktok_video_id <-> production_run <-> genome <-> blueprint <-> video gốc. Dữ liệu giả (D-034).
"""

from __future__ import annotations

import sqlite3
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from src.publishing.posting import PostingError, mark_failed, mark_posted, trace, withdraw
from tests.t10_helpers import (
    BP_ID,
    NOW,
    PILOT_PRODUCT,
    VID,
    add_blueprint,
    channel_dict,
    insert_item,
    iso,
    item_row,
    seed_t10,
    team_cfg,
)

OTHER_VID = "7703587829573635334"


@pytest.fixture
def conn(tmp_path: Path) -> sqlite3.Connection:
    return seed_t10(tmp_path, channels=[channel_dict("CH01")])


def post(conn: sqlite3.Connection, pid: str, **over: Any) -> None:
    kw: dict[str, Any] = {"tiktok_video_id": "7700000000000000001", "posted_by": "dung", "team_cfg": team_cfg()}
    kw.update(over)
    mark_posted(conn, pid, **kw)


def test_PUB_04_mark_posted_records_id_who_and_when(tmp_path: Path, conn: sqlite3.Connection) -> None:
    pid = insert_item(conn, tmp_path, "V_P1")
    post(conn, pid, posted_at=NOW)

    row = item_row(conn, pid)
    assert row["status"] == "posted" and row["tiktok_video_id"] == "7700000000000000001"
    assert row["posted_by"] == "dung" and row["posted_at"] == iso(NOW)
    assert row["aigc_label_confirmed"] == 0  # video không bắt buộc nhãn AI và người đăng không xác nhận


def test_PUB_04_posted_at_defaults_to_now_when_not_given(tmp_path: Path, conn: sqlite3.Connection) -> None:
    pid = insert_item(conn, tmp_path, "V_P_DEF")
    post(conn, pid)
    assert item_row(conn, pid)["posted_at"]


@pytest.mark.parametrize("who", ["phong", "chuyen_gia", "nguoi_la", ""])
def test_PUB_04_posted_by_must_be_operator_or_poster(tmp_path: Path, conn: sqlite3.Connection, who: str) -> None:
    """phong không có vai nào; chuyen_gia không có trong team; người lạ và rỗng đều bị từ chối, mục vẫn queued."""
    pid = insert_item(conn, tmp_path, "V_P_WHO")
    with pytest.raises(PostingError):
        post(conn, pid, posted_by=who)
    assert item_row(conn, pid)["status"] == "queued" and item_row(conn, pid)["tiktok_video_id"] is None


def test_PUB_04_poster_role_and_name_match_are_accepted(tmp_path: Path, conn: sqlite3.Connection) -> None:
    """Vai `poster` đủ quyền; khớp được theo id hoặc theo tên."""
    team = {"members": [{"id": "p1", "name": "Lan", "roles": ["poster"]}]}
    a = insert_item(conn, tmp_path, "V_P_A")
    b = insert_item(conn, tmp_path, "V_P_B")
    post(conn, a, posted_by="p1", team_cfg=team, tiktok_video_id="tt_a")
    post(conn, b, posted_by="Lan", team_cfg=team, tiktok_video_id="tt_b")
    assert item_row(conn, a)["status"] == item_row(conn, b)["status"] == "posted"


@pytest.mark.parametrize("empty", ["", "   "])
def test_PUB_04_tiktok_video_id_is_required(tmp_path: Path, conn: sqlite3.Connection, empty: str) -> None:
    pid = insert_item(conn, tmp_path, "V_P_NOID")
    with pytest.raises(PostingError):
        post(conn, pid, tiktok_video_id=empty)
    assert item_row(conn, pid)["status"] == "queued"


@pytest.mark.parametrize("status", ["posted", "failed", "withdrawn", "blocked_duplicate"])
def test_PUB_04_only_queued_items_can_be_marked_posted(tmp_path: Path, conn: sqlite3.Connection, status: str) -> None:
    pid = insert_item(conn, tmp_path, f"V_P_{status}", status=status)
    with pytest.raises(PostingError):
        post(conn, pid)
    assert item_row(conn, pid)["status"] == status


def test_PUB_04_unknown_publish_id_is_error(conn: sqlite3.Connection) -> None:
    with pytest.raises(ValueError):
        post(conn, "pub_khong_co")


def test_PUB_04_tiktok_video_id_cannot_be_reused(tmp_path: Path, conn: sqlite3.Connection) -> None:
    first = insert_item(conn, tmp_path, "V_P_D1")
    second = insert_item(conn, tmp_path, "V_P_D2", source="src_other")
    post(conn, first, tiktok_video_id="tt_same")

    with pytest.raises(PostingError, match="duplicate_tiktok_video_id"):
        post(conn, second, tiktok_video_id="tt_same")
    assert item_row(conn, second)["status"] == "queued"


# ---------------------------------------------------------------- D-049: nhãn AI


def test_D_049_mark_posted_without_ai_label_confirmation_is_refused(tmp_path: Path, conn: sqlite3.Connection) -> None:
    """D-049, S-026: video ảnh AI (aigc_label_required) mà chưa xác nhận bật nhãn AI thì không ghi `posted`."""
    pid = insert_item(conn, tmp_path, "V_AI_NO", aigc=1)
    with pytest.raises(PostingError, match="aigc_label_missing"):
        post(conn, pid)

    row = item_row(conn, pid)
    assert row["status"] == "queued" and row["tiktok_video_id"] is None and row["aigc_label_confirmed"] == 0


def test_D_049_mark_posted_with_ai_label_confirmation_records_it(tmp_path: Path, conn: sqlite3.Connection) -> None:
    pid = insert_item(conn, tmp_path, "V_AI_YES", aigc=1)
    post(conn, pid, aigc_label_applied=True)

    row = item_row(conn, pid)
    assert row["status"] == "posted" and row["aigc_label_confirmed"] == 1


def test_D_049_label_confirmation_not_needed_when_not_required(tmp_path: Path, conn: sqlite3.Connection) -> None:
    pid = insert_item(conn, tmp_path, "V_NOAI", aigc=0)
    post(conn, pid, aigc_label_applied=False)
    assert item_row(conn, pid)["status"] == "posted"


# ---------------------------------------------------------------- đăng lỗi, rút bài


def test_PUB_04_mark_failed_from_queued_keeps_note(tmp_path: Path, conn: sqlite3.Connection) -> None:
    pid = insert_item(conn, tmp_path, "V_FAIL")
    mark_failed(conn, pid, "app báo lỗi tải lên")

    row = item_row(conn, pid)
    assert row["status"] == "failed" and row["block_reason"] == "app báo lỗi tải lên"


def test_PUB_04_mark_failed_only_from_queued(tmp_path: Path, conn: sqlite3.Connection) -> None:
    pid = insert_item(conn, tmp_path, "V_FAIL_POSTED", status="posted", tiktok_video_id="tt_x", posted_at=iso(NOW))
    with pytest.raises(ValueError):
        mark_failed(conn, pid, "không hợp lệ")
    assert item_row(conn, pid)["status"] == "posted"


@pytest.mark.parametrize("status", ["queued", "posted"])
def test_PUB_04_withdraw_from_queued_or_posted(tmp_path: Path, conn: sqlite3.Connection, status: str) -> None:
    pid = insert_item(conn, tmp_path, f"V_WD_{status}", status=status)
    withdraw(conn, pid, "gỡ vì claim sai")

    row = item_row(conn, pid)
    assert row["status"] == "withdrawn" and row["block_reason"] == "gỡ vì claim sai"


def test_PUB_04_withdraw_not_allowed_from_failed(tmp_path: Path, conn: sqlite3.Connection) -> None:
    pid = insert_item(conn, tmp_path, "V_WD_FAILED", status="failed")
    with pytest.raises(ValueError):
        withdraw(conn, pid)
    assert item_row(conn, pid)["status"] == "failed"


# ---------------------------------------------------------------- nối vết


def test_PUB_04_trace_links_tiktok_id_to_run_genome_blueprint_and_source(
    tmp_path: Path, conn: sqlite3.Connection
) -> None:
    """Mục 17.8: tiktok_video_id ↔ production_run_id ↔ genome_id ↔ seed_blueprint_ids ↔ source_video_ids."""
    add_blueprint(conn, "bp_b", [OTHER_VID])
    pid = insert_item(conn, tmp_path, "V_TRACE", seeds=[BP_ID, "bp_b"])
    post(conn, pid, tiktok_video_id="tt_trace", posted_at=NOW + timedelta(hours=1))
    run_id = conn.execute("SELECT run_id FROM production_runs WHERE variant_code = 'V_TRACE'").fetchone()[0]

    info = trace(conn, "tt_trace")

    assert info is not None
    assert info["tiktok_video_id"] == "tt_trace" and info["publish_id"] == pid
    assert info["production_run_id"] == run_id and info["genome_id"] == "g_V_TRACE"
    assert sorted(info["seed_blueprint_ids"]) == sorted([BP_ID, "bp_b"])
    assert sorted(info["source_video_ids"]) == sorted([VID, OTHER_VID])
    assert info["channel_id"] == "CH01" and info["product_id"] == PILOT_PRODUCT


def test_PUB_04_trace_unknown_tiktok_id_returns_none(conn: sqlite3.Connection) -> None:
    assert trace(conn, "tt_khong_co") is None
