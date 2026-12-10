"""T2: nhập URL tay, khử trùng, snapshot chỉ số và tốc độ tăng.

Đặc tả: mục 5.5 (metadata), 5.6 (snapshot J5, quy tắc 6), 5.7 (khử trùng, source_paths, first_seen_at),
5.9 J2E (nhập URL tay). Mã test mục 24: DISC-02, DISC-03, DISC-04, DISC-07, TREND-06.

Dữ liệu: URL thật trong data/input/pilot_videos_fastmoss.csv (chỉ đọc); phản hồi FastMoss thật trong
tests/fixtures/fastmoss/2026-12-10/. DB là SQLite :memory: đã áp migration.
Module được import trong fixture để mỗi test fail riêng khi code chưa có.
"""

from __future__ import annotations

import copy
import csv
import importlib
import json
import sqlite3
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from src.core import db

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests" / "fixtures" / "fastmoss" / "2026-12-10"
PILOT_CSV = ROOT / "data" / "input" / "pilot_videos_fastmoss.csv"

F03_LIST = "03_product_video_list_1737844036294706622_28d_gmv_top3.json"
F07_VDETAIL = "07_video_detail_analysis_7697260337912909077.json"
OBS_1 = "2026-12-10T08:00:00Z"
OBS_2 = "2026-12-11T08:00:00Z"


def load_fixture(name: str) -> Any:
    return json.loads((FIX / name).read_text(encoding="utf-8"))


def pilot_rows() -> list[dict[str, str]]:
    with PILOT_CSV.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def count(x: Any) -> int:
    """Kết quả import_urls có thể là số hoặc danh sách."""
    return x if isinstance(x, int) else len(x)


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    c = db.open_db(":memory:")
    yield c
    c.close()


@pytest.fixture
def manual() -> ModuleType:
    return importlib.import_module("src.discovery.manual_import")


@pytest.fixture
def dedup() -> ModuleType:
    return importlib.import_module("src.discovery.deduplicator")


@pytest.fixture
def metrics() -> ModuleType:
    return importlib.import_module("src.discovery.metrics")


@pytest.fixture
def nz() -> ModuleType:
    return importlib.import_module("src.discovery.normalizer")


@pytest.fixture
def cfg() -> dict[str, Any]:
    sources = importlib.import_module("src.discovery.sources")
    return copy.deepcopy(sources.fastmoss_cfg())


def video_rows(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute("SELECT * FROM discovered_videos").fetchall()


# ================================================================ DISC-02


def test_DISC_02_normalize_tiktok_url_variants(manual: ModuleType) -> None:
    """DISC-02, mục 5.7 bước 1: chuẩn hóa canonical URL từ URL thật của pilot (dòng 1 CSV).

    Các biến thể (query, http, không www, m.tiktok.com, dấu / cuối, fragment) đều ra cùng canonical.
    """
    row = pilot_rows()[0]
    url, vid = row["tiktok_url"], row["video_id"]
    assert url == "https://www.tiktok.com/@tonychungne/video/7691614911352343815"
    variants = [
        url,
        url + "?is_from_webapp=1&sender_device=pc",
        url + "/",
        url + "#comments",
        url.replace("https://", "http://"),
        url.replace("www.tiktok.com", "tiktok.com"),
        url.replace("www.tiktok.com", "m.tiktok.com"),
        "  " + url + "/?lang=vi  ",
    ]
    for v in variants:
        assert manual.normalize_tiktok_url(v) == (url, vid), v


def test_DISC_02_normalize_rejects_invalid(manual: ModuleType) -> None:
    """DISC-02: URL không phải video TikTok hoặc link rút gọn (cần mở mạng để giải) → ValueError.

    Link rút gọn và chuỗi rác là dữ liệu dựng cho test logic; link shop lấy dạng từ fixture 02 detail_url.
    """
    bad = [
        "https://vm.tiktok.com/ZSabcdef/",
        "https://vt.tiktok.com/ZSabcdef/",
        "https://shop.tiktok.com/view/product/1737844036294706622?region=VN",
        "https://www.tiktok.com/@tonychungne",
        "https://www.youtube.com/watch?v=7691614911352343815",
        "không phải url",
        "",
    ]
    for u in bad:
        with pytest.raises(ValueError):
            manual.normalize_tiktok_url(u)


def test_DISC_02_import_creates_records(manual: ModuleType, conn: sqlite3.Connection) -> None:
    """DISC-02, mục 5.5, 5.8, J2E: nhập 100 URL pilot → 100 dòng discovered_videos, nguồn manual_urls,
    source_paths có "manual", media_rights_status reference_only."""
    rows = pilot_rows()
    res = manual.import_urls(conn, [r["tiktok_url"] for r in rows])
    assert count(res["created"]) == 100
    assert count(res["duplicates"]) == 0
    assert count(res["invalid"]) == 0
    stored = {r["video_id"]: r for r in video_rows(conn)}
    assert set(stored) == {r["video_id"] for r in rows}
    r0 = stored[rows[0]["video_id"]]
    assert r0["canonical_url"] == rows[0]["tiktok_url"]
    assert r0["provider_name"] == "manual_urls"
    assert "manual" in json.loads(r0["source_paths_json"])
    assert r0["media_rights_status"] == "reference_only"
    assert r0["download_status"] == "none"


def test_DISC_02_import_no_duplicates(manual: ModuleType, conn: sqlite3.Connection) -> None:
    """DISC-02: biến thể của cùng URL và lần nhập lại không tạo dòng mới; URL lỗi được đếm riêng."""
    rows = pilot_rows()[:3]
    url0 = rows[0]["tiktok_url"]
    batch = [
        url0,
        url0 + "?is_from_webapp=1&sender_device=pc",
        url0.replace("www.tiktok.com", "m.tiktok.com") + "/",
        rows[1]["tiktok_url"],
        "https://vm.tiktok.com/ZSabcdef/",
    ]
    res = manual.import_urls(conn, batch)
    assert count(res["created"]) == 2
    assert count(res["duplicates"]) == 2
    assert count(res["invalid"]) == 1
    res2 = manual.import_urls(conn, [r["tiktok_url"] for r in rows])
    assert count(res2["created"]) == 1  # chỉ dòng 3 là mới
    assert count(res2["duplicates"]) == 2
    assert len(video_rows(conn)) == 3


# ================================================================ DISC-03


def _record_03(nz: ModuleType, cfg: dict[str, Any]) -> dict[str, Any]:
    """video_record thật của video đầu fixture 03 (7707542750127754502)."""
    rec, _ = nz.normalize_product_video_list(load_fixture(F03_LIST), cfg, OBS_1)[0]
    assert rec["video_id"] == "7707542750127754502"
    return dict(rec)


def test_DISC_03_upsert_merges_source_paths(
    dedup: ModuleType, nz: ModuleType, cfg: dict[str, Any], conn: sqlite3.Connection
) -> None:
    """DISC-03, mục 5.7: cùng video_id không tạo dòng mới; gộp source_paths, không lặp.

    Fixture 07 là video khác (7697260337912909077 không có trong 03), nên dùng cùng video của fixture 03
    hai lần với đường thu thập khác (dữ liệu dựng cho test logic: lần 2 đổi source_paths thành ["category"]).
    """
    rec = _record_03(nz, cfg)
    assert dedup.upsert_video(conn, rec) is True
    rec2 = dict(rec, source_paths=["category"])
    assert dedup.upsert_video(conn, rec2) is False
    rec3 = dict(rec, source_paths=["product"])
    assert dedup.upsert_video(conn, rec3) is False
    rows = video_rows(conn)
    assert len(rows) == 1
    paths = json.loads(rows[0]["source_paths_json"])
    assert sorted(paths) == ["category", "product"]


def test_DISC_03_upsert_keeps_first_seen_and_values(
    dedup: ModuleType, nz: ModuleType, cfg: dict[str, Any], conn: sqlite3.Connection
) -> None:
    """DISC-03, mục 5.5, 5.7: giữ first_seen_at cũ, có last_seen_at; không ghi đè giá trị có sẵn bằng None.

    Dữ liệu dựng cho test logic: bản ghi lần 2 có caption, duration_sec, creator_id = None.
    """
    rec = _record_03(nz, cfg)
    dedup.upsert_video(conn, rec)
    first = video_rows(conn)[0]["first_seen_at"]
    assert first is not None
    rec2 = dict(rec, source_paths=["manual"], caption=None, duration_sec=None, creator_id=None)
    dedup.upsert_video(conn, rec2)
    row = video_rows(conn)[0]
    assert row["first_seen_at"] == first
    assert row["last_seen_at"] is not None
    assert row["caption"] == rec["caption"]
    assert row["duration_sec"] == 6
    assert row["creator_id"] == "7155362822413845506"
    assert row["canonical_url"] == "https://www.tiktok.com/@abbott.ensuregold.vn/video/7707542750127754502"


def test_DISC_03_manual_then_fastmoss_same_video(
    dedup: ModuleType, manual: ModuleType, nz: ModuleType, cfg: dict[str, Any], conn: sqlite3.Connection
) -> None:
    """DISC-03: URL nhập tay (D5) và bản ghi FastMoss (D1) của cùng video → 1 dòng, source_paths có cả hai.

    URL tay lấy từ tiktok_url thật của video 1 fixture 03.
    """
    url = load_fixture(F03_LIST)["videos"][0]["video_meta"]["tiktok_url"]
    manual.import_urls(conn, [url + "?is_from_webapp=1"])
    assert dedup.upsert_video(conn, _record_03(nz, cfg)) is False
    rows = video_rows(conn)
    assert len(rows) == 1
    assert sorted(json.loads(rows[0]["source_paths_json"])) == ["manual", "product"]


# ================================================================ DISC-04, TREND-06 (DB)


def _snap_03(nz: ModuleType, cfg: dict[str, Any], observed_at: str) -> dict[str, Any]:
    _, snap = nz.normalize_product_video_list(load_fixture(F03_LIST), cfg, observed_at, raw_ref="raw/03.json")[0]
    return dict(snap)


def test_DISC_04_snapshots_append_not_overwrite(
    dedup: ModuleType, metrics: ModuleType, nz: ModuleType, cfg: dict[str, Any], conn: sqlite3.Connection
) -> None:
    """DISC-04, mục 5.6: mỗi lần đo tạo một snapshot; không ghi đè số liệu cũ.

    Lần 1: snapshot thật fixture 03 (gmv 944.353.828). Lần 2: dữ liệu dựng cho test logic,
    observed_at sau 24 giờ, gmv 950.000.000.
    """
    dedup.upsert_video(conn, _record_03(nz, cfg))
    s1 = _snap_03(nz, cfg, OBS_1)
    s2 = dict(_snap_03(nz, cfg, OBS_2), gmv=950_000_000)
    id1 = metrics.save_snapshot(conn, s1)
    id2 = metrics.save_snapshot(conn, s2)
    assert id1 != id2
    snaps = metrics.list_snapshots(conn, "7707542750127754502")
    assert len(snaps) == 2
    assert [s["observed_at"] for s in snaps] == [OBS_1, OBS_2]
    assert snaps[0]["gmv"] == 944353828
    assert snaps[1]["gmv"] == 950_000_000
    assert snaps[0]["units_sold"] == 817
    n = conn.execute("SELECT COUNT(*) FROM video_metric_snapshots").fetchone()[0]
    assert n == 2


def test_DISC_04_same_snapshot_twice_two_rows(
    dedup: ModuleType, metrics: ModuleType, nz: ModuleType, cfg: dict[str, Any], conn: sqlite3.Connection
) -> None:
    """DISC-04: save_snapshot luôn INSERT, kể cả khi nội dung trùng (gộp lần đo là việc của distinct_measurements)."""
    dedup.upsert_video(conn, _record_03(nz, cfg))
    s = _snap_03(nz, cfg, OBS_1)
    metrics.save_snapshot(conn, s)
    metrics.save_snapshot(conn, s)
    assert len(metrics.list_snapshots(conn, "7707542750127754502")) == 2


def test_TREND_06_snapshot_nulls_persisted(
    dedup: ModuleType, metrics: ModuleType, nz: ModuleType, cfg: dict[str, Any], conn: sqlite3.Connection
) -> None:
    """TREND-06, mục 5.6 quy tắc 5: saves, followers, orders thiếu ở nguồn → NULL trong DB, không phải 0."""
    dedup.upsert_video(conn, _record_03(nz, cfg))
    metrics.save_snapshot(conn, _snap_03(nz, cfg, OBS_1))
    s = metrics.list_snapshots(conn, "7707542750127754502")[0]
    assert s["saves"] is None
    assert s["followers"] is None
    assert s["orders"] is None
    assert s["source_updated_at"] is None
    assert s["views"] == 7800000


def test_DISC_04_snapshot_keeps_source_updated_at_and_units(
    dedup: ModuleType, metrics: ModuleType, nz: ModuleType, cfg: dict[str, Any], conn: sqlite3.Connection
) -> None:
    """DISC-04, mục 5.6: lưu source_updated_at (updated_at_ts 1795519491) và units_sold (28) của fixture 07."""
    rec, snap = nz.normalize_video_detail(load_fixture(F07_VDETAIL), cfg, OBS_1)
    dedup.upsert_video(conn, rec)
    metrics.save_snapshot(conn, snap)
    s = metrics.list_snapshots(conn, "7697260337912909077")[0]
    assert s["source_updated_at"] == 1795519491
    assert s["units_sold"] == 28
    assert s["gmv"] == 33885831
    assert s["saves"] == 91


# ================================================================ DISC-07 tốc độ tăng


def _snap_07(nz: ModuleType, cfg: dict[str, Any], observed_at: str) -> dict[str, Any]:
    _, snap = nz.normalize_video_detail(load_fixture(F07_VDETAIL), cfg, observed_at)
    return dict(snap)


def test_DISC_07_same_source_updated_at_no_velocity(nz: ModuleType, cfg: dict[str, Any], metrics: ModuleType) -> None:
    """DISC-07, mục 5.6 quy tắc 6: hai snapshot cùng source_updated_at là một lần đo, không có tốc độ tăng.

    Snapshot thật fixture 07 (updated_at_ts 1795519491) đo hai lần, cách 24 giờ (observed_at dựng cho test).
    """
    snaps = [_snap_07(nz, cfg, OBS_1), _snap_07(nz, cfg, OBS_2)]
    assert len(metrics.distinct_measurements(snaps)) == 1
    assert metrics.distinct_measurements(snaps)[0]["observed_at"] == OBS_1  # giữ lần đầu
    assert metrics.velocity(snaps) is None
    assert metrics.velocity(snaps, field="views") is None


def test_DISC_07_velocity_uses_source_updated_at(nz: ModuleType, cfg: dict[str, Any], metrics: ModuleType) -> None:
    """DISC-07, mục 5.6: tốc độ = Δgmv / Δngày theo source_updated_at khi có.

    Dữ liệu dựng cho test logic: thêm lần đo 3 có source_updated_at = 1795519491 + 86.400 (1 ngày),
    gmv = 33.885.831 + 1.000.000. Hai lần đo khác nhau cuối: lần 1 (gộp 1, 2) và lần 3
    → 1.000.000 / 1 ngày = 1.000.000/ngày, dù observed_at cách 2 ngày.
    """
    s1 = _snap_07(nz, cfg, OBS_1)
    s2 = _snap_07(nz, cfg, OBS_2)
    s3 = dict(
        _snap_07(nz, cfg, "2026-12-12T08:00:00Z"),
        source_updated_at=1795519491 + 86400,
        gmv=33885831 + 1_000_000,
    )
    assert len(metrics.distinct_measurements([s1, s2, s3])) == 2
    assert metrics.velocity([s1, s2, s3]) == pytest.approx(1_000_000)


def test_DISC_07_velocity_falls_back_to_observed_at(nz: ModuleType, cfg: dict[str, Any], metrics: ModuleType) -> None:
    """Mục 5.6: nguồn không có source_updated_at (product_video_list) → Δ ngày theo observed_at.

    Lần 1: snapshot thật fixture 03 video 1 (gmv 944.353.828), observed 2026-12-10T08:00Z.
    Lần 2 (dựng cho test logic): observed 2026-12-10T20:00Z (0,5 ngày), gmv 944.853.828 (+500.000)
    → 500.000 / 0,5 = 1.000.000/ngày. Chỉ một lần đo → None.
    """
    _, s1 = nz.normalize_product_video_list(load_fixture(F03_LIST), cfg, OBS_1)[0]
    s2 = dict(s1, observed_at="2026-12-10T20:00:00Z", gmv=944853828)
    assert len(metrics.distinct_measurements([s1, s2])) == 2
    assert metrics.velocity([s1, s2]) == pytest.approx(1_000_000)
    assert metrics.velocity([s1]) is None
    assert metrics.velocity([]) is None
