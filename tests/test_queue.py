"""T10: hàng chờ đăng, hạn mức, giãn cách, ưu tiên (đặc tả mục 17.5, 16.6; PUB-02, PUB-03, APPR-01; D-049).

`enqueue` chỉ nhận video DANG đã qua duyệt khi bắt buộc và khớp kênh, kiểm trùng lặp rồi mới ghi `queued`
(hoặc `blocked_duplicate`). `schedule` xếp `scheduled_at` trong khung giờ, <= daily_post_cap bài mỗi ngày,
giãn cách >= min_gap_minutes, không hai bài cùng video gốc liền kề; ưu tiên video đầu tiên của mỗi blueprint, rồi CQI.
Dữ liệu giả (D-034); giờ dùng datetime naive.
"""

from __future__ import annotations

import itertools
import json
import re
import shutil
import sqlite3
from collections.abc import Iterator
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from src.core.db import connect
from src.production.approval import approve_run, reject_run
from src.publishing.queue import EnqueueResult, enqueue, schedule
from tests.t10_helpers import (
    BODY_TXT,
    CTA_TXT,
    HOOK_TXT,
    NOW,
    PHASHES,
    SEGMENTS,
    VID,
    FakeEmbedder,
    add_blueprint,
    add_reference_clip,
    channel_dict,
    insert_item,
    iso,
    item_row,
    make_run,
    mark_special,
    media_tools,
    pub_cfg,
    seed_t10,
    set_source,
    source_texts,
    team_cfg,
)

TS_FORMAT = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$")


@pytest.fixture(scope="module")
def template_db(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Dựng DB mẫu (sản phẩm, clip owned, blueprint, kênh) MỘT lần cho cả module; chỉ đọc sau khi dựng.

    Mỗi test lấy bản sao riêng của file DB (fixture `conn`): không dùng chung trạng thái, không phụ thuộc thứ tự.
    Clip mẫu nằm cạnh DB mẫu và chỉ được đọc; file test tự tạo (video chạy, clip tham chiếu) nằm ở `tmp_path`."""
    base = tmp_path_factory.mktemp("t10_template")
    db_file = base / "template.db"
    seeded = seed_t10(
        base,
        db_path=db_file,
        channels=[
            channel_dict("CH01"),
            channel_dict("CH_OTHER", category_names=["Thời trang nữ"]),
            channel_dict("CH_SPECIAL", special_category_ok=True),
        ],
    )
    seeded.commit()
    seeded.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    seeded.close()
    return db_file


@pytest.fixture
def conn(tmp_path: Path, template_db: Path) -> Iterator[sqlite3.Connection]:
    db_file = tmp_path / "test.db"
    shutil.copyfile(template_db, db_file)
    connection = connect(db_file)
    yield connection
    connection.close()


def do_enqueue(
    conn: sqlite3.Connection, variant: str, channel_id: str = "CH01", *, embedder: Any = "default"
) -> EnqueueResult:
    return enqueue(
        conn,
        variant_code=variant,
        channel_id=channel_id,
        embedder=FakeEmbedder() if embedder == "default" else embedder,
        media=media_tools(),
        team_cfg=team_cfg(),
        cfg=pub_cfg(),
        now=NOW,
    )


def count_items(conn: sqlite3.Connection) -> int:
    return int(conn.execute("SELECT COUNT(*) FROM publish_items").fetchone()[0])


# ---------------------------------------------------------------- vào hàng chờ


def test_PUB_02_clean_approved_dang_video_is_queued_with_full_record(tmp_path: Path, conn: sqlite3.Connection) -> None:
    """Mục 17.5: video DANG đã duyệt, khớp kênh, sạch trùng lặp → publish_items `queued` đủ trường."""
    make_run(conn, tmp_path, "V_OK")
    res = do_enqueue(conn, "V_OK")

    assert isinstance(res, EnqueueResult)
    assert res.status == "queued" and res.reason is None and res.publish_id
    assert res.report is not None and res.report.status == "clean"
    row = item_row(conn, "V_OK")
    assert row["publish_id"] == res.publish_id
    assert row["status"] == "queued" and row["channel_id"] == "CH01" and row["scheduled_at"] is None
    assert row["approved_by"] == "dung" and row["source_video_id"] == VID
    assert row["created_at"] == iso(NOW)
    # caption = lời slot đầu + lời slot cuối (không có lời slot giữa)
    assert HOOK_TXT in row["caption"] and CTA_TXT in row["caption"] and BODY_TXT not in row["caption"]
    dup = json.loads(row["duplicate_check_json"])
    assert dup["status"] == "clean"
    assert dup["fingerprint"]["lines"] == [HOOK_TXT, BODY_TXT, CTA_TXT] and dup["fingerprint"]["phashes"]
    prod = conn.execute("SELECT product_id FROM production_runs WHERE variant_code = 'V_OK'").fetchone()
    assert row["product_id"] == prod["product_id"]


@pytest.mark.parametrize("label", ["SUA", "HUY", None])
def test_PUB_02_only_dang_label_enters_queue(tmp_path: Path, conn: sqlite3.Connection, label: str | None) -> None:
    """EVAL-07: chỉ nhãn DANG vào hàng chờ; SUA, HUY, chưa có nhãn bị từ chối, không ghi publish_items."""
    make_run(conn, tmp_path, "V_LABEL", label=label)
    res = do_enqueue(conn, "V_LABEL")

    assert (res.status, res.reason, res.publish_id) == ("refused", "not_dang", None)
    assert count_items(conn) == 0


def test_APPR_01_unapproved_video_is_refused_and_enters_after_approval(
    tmp_path: Path, conn: sqlite3.Connection
) -> None:
    """APPR-01 (mục 16.6): video đầu tiên của blueprint cần người duyệt; chưa duyệt thì không vào hàng chờ,
    duyệt xong (approve_run) thì vào được."""
    make_run(conn, tmp_path, "V_NEEDREVIEW", approved_by=None)
    refused = do_enqueue(conn, "V_NEEDREVIEW")
    assert (refused.status, refused.reason) == ("refused", "not_approved")
    assert count_items(conn) == 0

    approve_run(conn, "V_NEEDREVIEW", "dung", team_cfg())
    queued = do_enqueue(conn, "V_NEEDREVIEW")
    assert queued.status == "queued"
    assert item_row(conn, "V_NEEDREVIEW")["approved_by"] == "dung"


def test_APPR_01_rejected_video_never_enters_queue(tmp_path: Path, conn: sqlite3.Connection) -> None:
    make_run(conn, tmp_path, "V_REJECTED", approved_by=None)
    reject_run(conn, "V_REJECTED", "dung", team_cfg(), note="hình mờ")
    res = do_enqueue(conn, "V_REJECTED")

    assert (res.status, res.reason) == ("refused", "not_approved")
    assert count_items(conn) == 0


def test_PUB_02_unknown_run_and_channel_are_refused(tmp_path: Path, conn: sqlite3.Connection) -> None:
    make_run(conn, tmp_path, "V_KNOWN")
    assert (do_enqueue(conn, "V_KHONG_CO").status, do_enqueue(conn, "V_KHONG_CO").reason) == (
        "refused",
        "run_not_found",
    )
    res = do_enqueue(conn, "V_KNOWN", "CH_KHONG_CO")
    assert (res.status, res.reason) == ("refused", "channel_not_found")
    assert count_items(conn) == 0


def test_PUB_01_channel_mismatch_is_refused_with_reason_code(tmp_path: Path, conn: sqlite3.Connection) -> None:
    """Mục 17.3: kênh khác ngành bị từ chối, lý do `channel_mismatch:<mã>`; không thể đổi kênh để lách chỗ khác."""
    make_run(conn, tmp_path, "V_WRONGCH")
    res = do_enqueue(conn, "V_WRONGCH", "CH_OTHER")

    assert res.status == "refused" and res.reason == "channel_mismatch:category_mismatch"
    assert count_items(conn) == 0


def test_PUB_01_special_category_video_only_goes_to_special_channel(tmp_path: Path, conn: sqlite3.Connection) -> None:
    """T4 lấy từ hồ sơ đánh giá của run: dac_biet → kênh thường bị từ chối, kênh special_category_ok nhận."""
    make_run(conn, tmp_path, "V_SPECIAL")
    mark_special(conn, "V_SPECIAL")

    plain = do_enqueue(conn, "V_SPECIAL", "CH01")
    assert plain.status == "refused" and plain.reason == "channel_mismatch:special_category_not_allowed"
    assert do_enqueue(conn, "V_SPECIAL", "CH_SPECIAL").status == "queued"


def test_APPR_01_special_category_needs_human_approval_even_if_not_first(
    tmp_path: Path, conn: sqlite3.Connection
) -> None:
    """Ngành đặc biệt duyệt 100%: không có approved_by thì không vào hàng chờ."""
    make_run(conn, tmp_path, "V_SP_FIRST", created_at="2026-12-10 09:00:00")
    make_run(conn, tmp_path, "V_SP_NEXT", approved_by=None, created_at="2026-12-10 10:00:00")
    mark_special(conn, "V_SP_NEXT")

    res = do_enqueue(conn, "V_SP_NEXT", "CH_SPECIAL")
    assert (res.status, res.reason) == ("refused", "not_approved")


def test_PUB_02_same_video_cannot_be_queued_twice(tmp_path: Path, conn: sqlite3.Connection) -> None:
    """UNIQUE production_run_id: lần hai bị từ chối `already_queued`, không nhân đôi."""
    make_run(conn, tmp_path, "V_TWICE")
    assert do_enqueue(conn, "V_TWICE").status == "queued"
    again = do_enqueue(conn, "V_TWICE")

    assert (again.status, again.reason) == ("refused", "already_queued")
    assert count_items(conn) == 1


# ---------------------------------------------------------------- D-049: nhãn AI


@pytest.mark.parametrize(
    ("disclosure", "manifest", "expected"),
    [
        (False, None, 0),
        (True, None, 1),  # edit_plan.disclosure_required (video ảnh AI, D-049)
        (False, {"aigc_label_required": True}, 1),  # manifest.aigc_label_required
        (False, {"aigc_label_required": False}, 0),
    ],
)
def test_D_049_aigc_label_required_follows_edit_plan_and_manifest(
    tmp_path: Path, conn: sqlite3.Connection, disclosure: bool, manifest: dict[str, Any] | None, expected: int
) -> None:
    make_run(conn, tmp_path, "V_AIGC", disclosure=disclosure, manifest=manifest)
    assert do_enqueue(conn, "V_AIGC").status == "queued"
    row = item_row(conn, "V_AIGC")
    assert row["aigc_label_required"] == expected
    assert row["aigc_label_confirmed"] == 0


# ---------------------------------------------------------------- bị chặn trùng lặp


def test_PUB_03_reference_only_asset_goes_to_blocked_duplicate(tmp_path: Path, conn: sqlite3.Connection) -> None:
    """Mục 17.6: asset reference_only → `blocked_duplicate` (publish_items vẫn ghi để truy vết), không `queued`."""
    clip = add_reference_clip(conn, tmp_path, rights="reference_only", rel_path="data/reference_cache/x/ref.mp4")
    make_run(conn, tmp_path, "V_BLOCKREF", last_clip=clip)
    res = do_enqueue(conn, "V_BLOCKREF")

    assert res.status == "blocked_duplicate" and res.publish_id
    assert res.report is not None and res.report.blocked
    row = item_row(conn, "V_BLOCKREF")
    assert row["status"] == "blocked_duplicate" and row["block_reason"] == "reference_only_asset"
    assert json.loads(row["duplicate_check_json"])["reasons"] == ["reference_only_asset"]


def test_REF_05_text_copied_from_source_is_blocked_duplicate(tmp_path: Path, conn: sqlite3.Connection) -> None:
    make_run(conn, tmp_path, "V_BLOCKTXT", texts=source_texts())
    res = do_enqueue(conn, "V_BLOCKTXT")

    assert res.status == "blocked_duplicate"
    row = item_row(conn, "V_BLOCKTXT")
    assert row["status"] == "blocked_duplicate" and row["block_reason"] == "source_text_similar"


def test_PUB_03_unverifiable_video_is_blocked_not_queued(tmp_path: Path, conn: sqlite3.Connection) -> None:
    """Không so được (thiếu transcript và pHash của video gốc) cũng không vào hàng chờ."""
    set_source(conn, segments=None, phashes=None)
    make_run(conn, tmp_path, "V_UNVER")
    res = do_enqueue(conn, "V_UNVER")

    assert res.status == "blocked_duplicate"
    assert item_row(conn, "V_UNVER")["status"] == "blocked_duplicate"
    assert res.report is not None and res.report.status == "unverified"


def test_PUB_03_no_embedder_blocks_instead_of_skipping_check(tmp_path: Path, conn: sqlite3.Connection) -> None:
    make_run(conn, tmp_path, "V_NOEMB")
    res = do_enqueue(conn, "V_NOEMB", embedder=None)

    assert res.status == "blocked_duplicate"
    assert item_row(conn, "V_NOEMB")["block_reason"] == "embedder_unavailable"


def test_PUB_03_blocked_item_can_be_enqueued_again_after_fix(tmp_path: Path, conn: sqlite3.Connection) -> None:
    """Mục cũ `blocked_duplicate` được cập nhật lại khi gọi lần nữa (cùng production_run_id, không `already_queued`)."""
    set_source(conn, segments=None, phashes=PHASHES)
    make_run(conn, tmp_path, "V_FIXED")
    assert do_enqueue(conn, "V_FIXED").status == "blocked_duplicate"
    first_id = item_row(conn, "V_FIXED")["publish_id"]

    set_source(conn, segments=SEGMENTS, phashes=PHASHES)  # đã có lời thoại gốc để so
    res = do_enqueue(conn, "V_FIXED")

    assert res.status == "queued"
    assert count_items(conn) == 1
    row = item_row(conn, "V_FIXED")
    assert row["publish_id"] == first_id and row["status"] == "queued" and row["block_reason"] is None


@pytest.mark.parametrize("dead", ["failed", "withdrawn"])
def test_PUB_03_failed_or_withdrawn_item_can_be_requeued(tmp_path: Path, conn: sqlite3.Connection, dead: str) -> None:
    run = make_run(conn, tmp_path, f"V_{dead.upper()}")
    insert_item_for_run = conn.execute(
        "INSERT INTO publish_items (publish_id, production_run_id, channel_id, product_id, status) "
        "SELECT ?, run_id, 'CH01', product_id, ? FROM production_runs WHERE run_id = ?",
        (f"pub_{dead}", dead, run["run_id"]),
    )
    assert insert_item_for_run.rowcount == 1
    conn.commit()

    assert do_enqueue(conn, f"V_{dead.upper()}").status == "queued"
    assert count_items(conn) == 1


# ---------------------------------------------------------------- xếp lịch


def sched_conn(tmp_path: Path, **ch: Any) -> sqlite3.Connection:
    """DB có một kênh CH01 với tham số `ch` (mặc định cap 3, giãn cách 45 phút, khung 11:00-13:00)."""
    base: dict[str, Any] = {"daily_post_cap": 3, "min_gap_minutes": 45, "post_window": ["11:00-13:00"]}
    base.update(ch)
    return seed_t10(tmp_path, channels=[channel_dict("CH01", **base)])


def add_queued(
    conn: sqlite3.Connection, tmp_path: Path, names: list[str], *, channel_id: str = "CH01", **kw: Any
) -> dict[str, str]:
    """Mỗi tên một mục queued, nguồn riêng (`src_<tên>`), tạo cách nhau 1 phút. Trả {tên: publish_id}."""
    out: dict[str, str] = {}
    for i, name in enumerate(names):
        stamp = f"2026-12-10 10:{i:02d}:00"
        out[name] = insert_item(
            conn, tmp_path, f"V_{name}", channel_id, source=f"src_{name}", item_created_at=stamp, created_at=stamp, **kw
        )
    return out


def scheduled(conn: sqlite3.Connection, channel_id: str = "CH01") -> dict[str, datetime]:
    rows = conn.execute(
        "SELECT publish_id, scheduled_at FROM publish_items WHERE channel_id = ? AND scheduled_at IS NOT NULL",
        (channel_id,),
    ).fetchall()
    for r in rows:
        assert TS_FORMAT.match(r["scheduled_at"]), r["scheduled_at"]
    return {r["publish_id"]: datetime.fromisoformat(r["scheduled_at"]) for r in rows}


START = datetime(2026, 12, 12)


def test_PUB_02_schedule_respects_window_cap_and_gap(tmp_path: Path) -> None:
    """Mục 17.5: 7 bài, cap 3 bài/ngày, giãn cách 45 phút, khung 11:00-13:00 → 3 ngày (3 + 3 + 1)."""
    conn = sched_conn(tmp_path)
    ids = add_queued(conn, tmp_path, [f"P{i}" for i in range(7)])
    result = schedule(conn, channel_id="CH01", start=START, cfg=pub_cfg(), now=NOW)

    got = scheduled(conn)
    assert len(result) == 7 and set(got) == set(ids.values())
    assert {pid: dt for pid, dt in result} == got  # giá trị trả về khớp DB
    per_day: dict[Any, list[datetime]] = {}
    for dt in got.values():
        per_day.setdefault(dt.date(), []).append(dt)
        assert dt >= START
        assert datetime.combine(dt.date(), datetime.min.time()).replace(hour=11) <= dt  # trong khung 11:00-13:00
        assert dt <= datetime.combine(dt.date(), datetime.min.time()).replace(hour=13)
    assert sorted(len(v) for v in per_day.values()) == [1, 3, 3]
    for times in per_day.values():
        times.sort()
        assert all((b - a) >= timedelta(minutes=45) for a, b in itertools.pairwise(times))


def test_PUB_02_schedule_uses_any_window_of_the_channel(tmp_path: Path) -> None:
    """Hai khung giờ: mỗi bài nằm trong một trong hai khung."""
    conn = sched_conn(tmp_path, daily_post_cap=10, min_gap_minutes=30, post_window=["11:00-12:00", "19:00-20:00"])
    add_queued(conn, tmp_path, [f"W{i}" for i in range(5)])
    schedule(conn, channel_id="CH01", start=START, cfg=pub_cfg(), now=NOW)

    for dt in scheduled(conn).values():
        hm = dt.hour * 60 + dt.minute
        assert 11 * 60 <= hm <= 12 * 60 or 19 * 60 <= hm <= 20 * 60


def test_PUB_02_schedule_counts_items_already_scheduled_that_day(tmp_path: Path) -> None:
    """Hạn mức ngày tính cả bài đã lên lịch/đã đăng cùng ngày; giãn cách tính từ bài đó."""
    conn = sched_conn(tmp_path, daily_post_cap=2)
    insert_item(
        conn, tmp_path, "V_EARLIER", status="posted", scheduled_at="2026-12-12 11:00:00",
        posted_at="2026-12-12 11:00:00", tiktok_video_id="tt_earlier", source="src_earlier",
    )  # fmt: skip
    add_queued(conn, tmp_path, ["N0", "N1", "N2"])
    schedule(conn, channel_id="CH01", start=START, cfg=pub_cfg(), now=NOW)

    new = {pid: dt for pid, dt in scheduled(conn).items() if pid != "pub_V_EARLIER"}
    assert len(new) == 3
    day1 = [dt for dt in new.values() if dt.date() == START.date()]
    assert len(day1) == 1  # 1 bài đã có + 1 bài mới = cap 2
    assert day1[0] >= datetime(2026, 12, 12, 11, 45)  # cách bài đã đăng lúc 11:00 ít nhất 45 phút


def test_PUB_02_priority_first_video_of_each_blueprint_then_cqi(tmp_path: Path) -> None:
    """Thứ tự ưu tiên: video đầu tiên của mỗi blueprint trước (A1 .6 và B1 .9 → B1 rồi A1), sau đó theo CQI
    giảm dần (B2 .99, A2 .95), dù A2 và B2 có CQI cao hơn A1."""
    conn = sched_conn(tmp_path, daily_post_cap=10, min_gap_minutes=30)
    add_blueprint(conn, "bp_b", ["7703587829573635334"])
    spec = [("A1", "bp_t9", 0.6), ("A2", "bp_t9", 0.95), ("B1", "bp_b", 0.9), ("B2", "bp_b", 0.99)]
    for i, (name, bp, cqi) in enumerate(spec):
        stamp = f"2026-12-10 10:{i:02d}:00"
        insert_item(
            conn, tmp_path, f"V_{name}", source=f"src_{name}", item_created_at=stamp, created_at=stamp,
            seeds=[bp], cqi=cqi,
        )  # fmt: skip
    schedule(conn, channel_id="CH01", start=START, cfg=pub_cfg(), now=NOW)

    got = scheduled(conn)
    order = [pid.removeprefix("pub_V_") for pid, _ in sorted(got.items(), key=lambda kv: kv[1])]
    assert order == ["B2", "A2", "B1", "A1"]  # 17.5: CQI cao hơn trước


def test_PUB_02_same_source_videos_are_never_adjacent(tmp_path: Path) -> None:
    """Mục 17.5: không đăng 2 video cùng video gốc liên tiếp (A1, A2 cùng nguồn; B khác nguồn xen giữa)."""
    conn = sched_conn(tmp_path, daily_post_cap=10, min_gap_minutes=30)
    for i, (name, src, cqi) in enumerate([("A1", "src_X", 0.9), ("A2", "src_X", 0.8), ("B1", "src_Y", 0.1)]):
        stamp = f"2026-12-10 10:{i:02d}:00"
        insert_item(
            conn, tmp_path, f"V_{name}", source=src, item_created_at=stamp, created_at=stamp, cqi=cqi,
        )  # fmt: skip
    schedule(conn, channel_id="CH01", start=START, cfg=pub_cfg(), now=NOW)

    got = scheduled(conn)
    assert len(got) == 3
    sources = [
        conn.execute("SELECT source_video_id FROM publish_items WHERE publish_id = ?", (pid,)).fetchone()[0]
        for pid, _ in sorted(got.items(), key=lambda kv: kv[1])
    ]
    assert all(a != b for a, b in itertools.pairwise(sources)), sources


def test_PUB_02_horizon_limits_how_far_ahead_to_schedule(tmp_path: Path) -> None:
    """schedule_horizon_days đọc từ config: 1 ngày, cap 1 → chỉ xếp 1 bài, các bài còn lại chưa xếp."""
    conn = sched_conn(tmp_path, daily_post_cap=1)
    ids = add_queued(conn, tmp_path, ["H0", "H1", "H2"])
    cfg = pub_cfg()
    cfg["queue"]["schedule_horizon_days"] = 1
    result = schedule(conn, channel_id="CH01", start=START, cfg=cfg, now=NOW)

    assert len(result) == 1
    assert len(scheduled(conn)) == 1
    unscheduled = conn.execute("SELECT COUNT(*) FROM publish_items WHERE scheduled_at IS NULL").fetchone()[0]
    assert unscheduled == 2 and len(ids) == 3


def test_PUB_02_schedule_leaves_other_items_untouched(tmp_path: Path) -> None:
    """Không đổi bài đã có lịch, bài của kênh khác, bài không còn `queued`."""
    conn = seed_t10(tmp_path, channels=[channel_dict("CH01"), channel_dict("CH02")])
    keep = insert_item(conn, tmp_path, "V_KEEP", scheduled_at="2026-12-20 19:30:00", source="src_keep")
    other = insert_item(conn, tmp_path, "V_OTHERCH", "CH02", source="src_o")
    blocked = insert_item(conn, tmp_path, "V_BLK", status="blocked_duplicate", source="src_b")
    fresh = insert_item(conn, tmp_path, "V_FRESH", source="src_f")
    result = schedule(conn, channel_id="CH01", start=START, cfg=pub_cfg(), now=NOW)

    assert [pid for pid, _ in result] == [fresh]
    sched = {
        r["publish_id"]: r["scheduled_at"] for r in conn.execute("SELECT publish_id, scheduled_at FROM publish_items")
    }
    assert sched[keep] == "2026-12-20 19:30:00"
    assert sched[other] is None and sched[blocked] is None


def test_PUB_02_schedule_with_empty_queue_returns_empty_list(tmp_path: Path) -> None:
    conn = sched_conn(tmp_path)
    assert schedule(conn, channel_id="CH01", start=START, cfg=pub_cfg(), now=NOW) == []
