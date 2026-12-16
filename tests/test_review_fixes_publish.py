"""Test hồi quy cho đợt review 16/12/2026: duyệt trước hàng chờ, chống lách chặn trùng, gói đăng.

Dữ liệu giả (D-034).
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

import pytest

from src.production import make_video as mv
from src.production.approval import approve_run, ready_for_queue
from src.publishing.package import PublishError, build_package
from src.publishing.posting import mark_failed, mark_posted, withdraw
from src.publishing.queue import EnqueueResult, enqueue
from tests.t9_helpers import insert_run, install_fakes, seed_t9
from tests.t10_helpers import (
    NOW,
    PHASHES,
    SEGMENTS,
    VID,
    FakeEmbedder,
    channel_dict,
    insert_item,
    item_row,
    make_run,
    media_tools,
    pub_cfg,
    seed_t10,
    set_source,
    team_cfg,
)
from tests.test_make_video import GOOD_L8
from tests.test_make_video import run as run_make

# ---------------------------------------------------------------- cờ cần duyệt của guard và của QA


def test_APPR_01_guard_review_flag_survives_until_queue(fake_cfg: dict[str, Any], tmp_path: Path) -> None:
    conn = seed_t9(tmp_path)
    insert_run(conn, "V_PRIOR", created_at="2026-12-10 10:00:00", label="DANG", approved_by="dung")
    gw, _ = install_fakes(fake_cfg, conn, l8=[GOOD_L8], l10=[{"violations": [], "review_required": True}])
    res, _ = run_make(conn, gw, tmp_path)
    assert res.status == "DANG" and res.approval_required is True
    assert ready_for_queue(conn, "V_T9_MK", t4="thuong", team_cfg=team_cfg(0)) is False
    approve_run(conn, "V_T9_MK", "dung", team_cfg())
    assert ready_for_queue(conn, "V_T9_MK", t4="thuong", team_cfg=team_cfg(0)) is True


def test_APPR_01_qa_review_makes_make_video_require_approval(
    fake_cfg: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    conn = seed_t9(tmp_path)
    insert_run(conn, "V_PRIOR", created_at="2026-12-10 10:00:00", label="DANG", approved_by="dung")
    real = mv.run_pipeline_a

    def with_warning(c: sqlite3.Connection, **kw: Any) -> dict[str, Any]:
        out = real(c, **kw)
        c.execute("UPDATE production_runs SET qa_status = 'review' WHERE variant_code = 'V_T9_MK'")
        c.commit()
        return {**out, "status": "needs_review", "qa": {"status": "review"}}

    monkeypatch.setattr(mv, "run_pipeline_a", with_warning)
    gw, _ = install_fakes(fake_cfg, conn, l8=[GOOD_L8])
    res, _ = run_make(conn, gw, tmp_path)
    assert res.status == "DANG" and res.approval_required is True


@pytest.mark.parametrize(
    ("qa", "before", "after"), [("review", False, True), ("fail", False, False), ("pass", True, True)]
)
def test_APPR_01_qa_status_gates_the_queue(tmp_path: Path, qa: str, before: bool, after: bool) -> None:
    conn = seed_t9(tmp_path, approved=False)
    insert_run(conn, "V_OLD", created_at="2026-12-09 10:00:00", label="DANG", approved_by="dung")
    insert_run(conn, "V_QA", created_at="2026-12-10 10:00:00", label="DANG")
    conn.execute("UPDATE production_runs SET qa_status = ? WHERE variant_code = 'V_QA'", (qa,))
    conn.commit()
    assert ready_for_queue(conn, "V_QA", t4="thuong", team_cfg=team_cfg(0)) is before
    approve_run(conn, "V_QA", "dung", team_cfg())
    assert ready_for_queue(conn, "V_QA", t4="thuong", team_cfg=team_cfg(0)) is after


# ---------------------------------------------------------------- blocked_duplicate không đổi kênh để lách


@pytest.fixture
def conn(tmp_path: Path) -> sqlite3.Connection:
    return seed_t10(tmp_path, channels=[channel_dict("CH01"), channel_dict("CH02")])


def _enqueue(conn: sqlite3.Connection, variant: str, channel: str = "CH01") -> EnqueueResult:
    return enqueue(
        conn,
        variant_code=variant,
        channel_id=channel,
        embedder=FakeEmbedder(),
        media=media_tools(),
        team_cfg=team_cfg(),
        cfg=pub_cfg(),
        now=NOW,
    )


@pytest.mark.parametrize("channel", ["CH01", "CH02"])
def test_PUB_03_hard_blocked_video_cannot_be_enqueued_again(
    tmp_path: Path, conn: sqlite3.Connection, channel: str
) -> None:
    for i in range(3):
        insert_item(conn, tmp_path, f"V_FULL{i}", "CH01", source=VID, item_created_at="2026-12-10 10:00:00")
    make_run(conn, tmp_path, "V_LACH")
    first = _enqueue(conn, "V_LACH")
    assert (first.status, first.reason) == ("blocked_duplicate", "same_source_channel_limit")

    again = _enqueue(conn, "V_LACH", channel)
    assert again.status == "refused" and again.reason == "blocked_duplicate_final"
    row = item_row(conn, "V_LACH")
    assert (row["status"], row["channel_id"]) == ("blocked_duplicate", "CH01")


def test_PUB_03_unverified_block_can_only_retry_on_the_same_channel(tmp_path: Path, conn: sqlite3.Connection) -> None:
    set_source(conn, segments=None, phashes=PHASHES)
    make_run(conn, tmp_path, "V_UNV")
    assert _enqueue(conn, "V_UNV").status == "blocked_duplicate"
    set_source(conn, segments=SEGMENTS, phashes=PHASHES)

    other = _enqueue(conn, "V_UNV", "CH02")
    assert (other.status, other.reason) == ("refused", "blocked_duplicate_other_channel")
    assert _enqueue(conn, "V_UNV").status == "queued"


def test_PUB_04_withdrawn_after_posting_keeps_its_history(tmp_path: Path, conn: sqlite3.Connection) -> None:
    make_run(conn, tmp_path, "V_POSTED")
    pid = _enqueue(conn, "V_POSTED").publish_id
    assert pid
    mark_posted(conn, pid, tiktok_video_id="tt_1", posted_by="dung", team_cfg=team_cfg())
    withdraw(conn, pid, "gỡ")

    again = _enqueue(conn, "V_POSTED")
    assert (again.status, again.reason) == ("refused", "already_posted")
    row = item_row(conn, "V_POSTED")
    assert (row["status"], row["tiktok_video_id"]) == ("withdrawn", "tt_1")


# ---------------------------------------------------------------- hai video giống nhau cùng nằm trong hàng chờ


def _two_queued(conn: sqlite3.Connection, tmp_path: Path, second_kind: str = "smptebars") -> tuple[str, str]:
    make_run(conn, tmp_path, "V_TWIN_A")
    make_run(conn, tmp_path, "V_TWIN_B", kind=second_kind, created_at="2026-12-10 11:00:00")
    a, b = _enqueue(conn, "V_TWIN_A"), _enqueue(conn, "V_TWIN_B")
    assert (a.status, b.status) == ("queued", "queued") and a.publish_id and b.publish_id
    return a.publish_id, b.publish_id


@pytest.mark.parametrize("newer_first", [False, True])
def test_PUB_03_only_one_of_two_similar_queued_videos_can_be_packaged(
    tmp_path: Path, conn: sqlite3.Connection, newer_first: bool
) -> None:
    a, b = _two_queued(conn, tmp_path)
    first, second = (b, a) if newer_first else (a, b)
    build_package(conn, first, tmp_path / "o1", pub_cfg())
    with pytest.raises(PublishError, match="own_video_similar"):
        build_package(conn, second, tmp_path / "o2", pub_cfg())
    assert not (tmp_path / "o2").exists()
    build_package(conn, first, tmp_path / "o1", pub_cfg())  # xuất lại chính nó vẫn được


def test_PUB_03_similar_sibling_posted_without_package_blocks_export(tmp_path: Path, conn: sqlite3.Connection) -> None:
    a, b = _two_queued(conn, tmp_path)
    mark_posted(conn, a, tiktok_video_id="tt_a", posted_by="dung", team_cfg=team_cfg())
    with pytest.raises(PublishError, match="own_video_similar"):
        build_package(conn, b, tmp_path / "o2", pub_cfg())


def test_PUB_03_similar_sibling_that_failed_no_longer_blocks(tmp_path: Path, conn: sqlite3.Connection) -> None:
    a, b = _two_queued(conn, tmp_path)
    build_package(conn, a, tmp_path / "o1", pub_cfg())
    mark_failed(conn, a, "lỗi mạng")
    build_package(conn, b, tmp_path / "o2", pub_cfg())


def test_PUB_03_different_queued_videos_can_both_be_packaged(tmp_path: Path, conn: sqlite3.Connection) -> None:
    a, b = _two_queued(conn, tmp_path, second_kind="rgbtestsrc")
    build_package(conn, a, tmp_path / "o1", pub_cfg())
    build_package(conn, b, tmp_path / "o2", pub_cfg())
