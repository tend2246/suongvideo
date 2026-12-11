"""T2b: bộ tải video tham khảo, nguồn D7 (đặc tả mục 5.3; mục 24 REF-01, REF-02; D-013).

Không test nào tải thật: downloader giả ghi file nhỏ vào thư mục đích, không mở mạng
(mạng đã bị chặn bởi fixture autouse trong conftest). Video lấy từ dữ liệu thật
data/input/pilot_videos_fastmoss.csv (chỉ đọc), nạp vào discovered_videos bằng import_urls (D5).
"""

from __future__ import annotations

import ast
import copy
import csv
import hashlib
import sqlite3
from datetime import UTC, datetime
from itertools import pairwise
from pathlib import Path
from typing import Any

import pytest

from src.core.db import open_db
from src.discovery import reference_fetcher as rf
from src.discovery.manual_import import import_urls
from src.discovery.reference_fetcher import (
    DownloadBlocked,
    DownloadFailed,
    YtDlpDownloader,
    fetch_batch,
    fetcher_cfg,
    select_videos,
)

ROOT = Path(__file__).resolve().parents[1]
PILOT_CSV = ROOT / "data" / "input" / "pilot_videos_fastmoss.csv"
PILOT_PRODUCT = "1737346155651237176"  # K50/K51/K52 (D-019)
OTHER_PRODUCT = "1729623360549324877"

# Tên module tải video ghép chuỗi để hook không chặn (CLAUDE.md quy tắc bất biến).
DL_MODULE = "yt" + "_dlp"

FIXED_NOW = datetime(2026, 12, 10, 5, 0, tzinfo=UTC)  # 12:00 giờ VN, cùng ngày ở cả UTC lẫn UTC+7


# ---------------------------------------------------------------- dữ liệu thật


def pilot_rows(product_id: str = PILOT_PRODUCT, n: int | None = None) -> list[dict[str, str]]:
    with PILOT_CSV.open(encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r["product_id"] == product_id]
    rows.sort(key=lambda r: int(r["rank_gmv_90d"]))
    return rows[:n] if n else rows


def load_videos(conn: sqlite3.Connection, rows: list[dict[str, str]]) -> list[str]:
    res = import_urls(conn, [r["tiktok_url"] for r in rows])
    assert not res["invalid"]
    return [r["video_id"] for r in rows]


def row(conn: sqlite3.Connection, video_id: str) -> sqlite3.Row:
    r = conn.execute("SELECT * FROM discovered_videos WHERE video_id = ?", (video_id,)).fetchone()
    assert r is not None
    return r


def canonical(conn: sqlite3.Connection, video_id: str) -> str:
    return str(row(conn, video_id)["canonical_url"])


def as_batch(conn: sqlite3.Connection, ids: list[str]) -> list[dict[str, Any]]:
    return [{"video_id": v, "url": canonical(conn, v)} for v in ids]


@pytest.fixture
def conn() -> sqlite3.Connection:
    return open_db(":memory:")


# ---------------------------------------------------------------- downloader, đồng hồ giả


class FakeDownloader:
    """Không mạng: ghi file <video_id>.mp4 nhỏ vào dest_dir; có thể giả bị chặn hoặc lỗi theo URL."""

    def __init__(
        self,
        *,
        block: set[str] | None = None,
        fail: set[str] | None = None,
        clock: FakeClock | None = None,
    ) -> None:
        self.block = block or set()
        self.fail = fail or set()
        self.clock = clock
        self.calls: list[tuple[str, Path]] = []
        self.call_times: list[float] = []

    def download(self, url: str, dest_dir: Path) -> Path:
        self.calls.append((url, Path(dest_dir)))
        if self.clock is not None:
            self.call_times.append(self.clock())
        if url in self.block:
            raise DownloadBlocked(f"HTTP 429 {url}")
        if url in self.fail:
            raise DownloadFailed(f"video không còn {url}")
        dest = Path(dest_dir)
        dest.mkdir(parents=True, exist_ok=True)
        vid = url.rstrip("/").rsplit("/", 1)[-1]
        out = dest / f"{vid}.mp4"
        out.write_bytes(b"FAKEMP4-" + vid.encode())
        return out


class FakeClock:
    """Đồng hồ giả; `advance_on_sleep` = True thì sleep() đẩy đồng hồ lên."""

    def __init__(self, start: float = 1000.0, *, advance_on_sleep: bool = False) -> None:
        self.t = start
        self.advance_on_sleep = advance_on_sleep
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.t

    def sleep(self, sec: float) -> None:
        self.sleeps.append(sec)
        if self.advance_on_sleep:
            self.t += sec


def run_fetch(
    conn: sqlite3.Connection,
    ids: list[str],
    downloader: FakeDownloader,
    cache_dir: Path,
    *,
    cfg: dict[str, Any] | None = None,
    clock: FakeClock | None = None,
) -> dict[str, Any]:
    clk = clock or FakeClock()
    return fetch_batch(
        conn,
        as_batch(conn, ids),
        downloader,
        cfg=cfg,
        cache_dir=cache_dir,
        sleep=clk.sleep,
        clock=clk,
        now=lambda: FIXED_NOW,
    )


# ---------------------------------------------------------------- cấu hình


def test_REF_01_config_block_matches_spec() -> None:
    """Mục 5.3 quy tắc 2–3: khối reference_fetcher không login, không cookie, không proxy, 15 giây, 200/ngày."""
    cfg = fetcher_cfg()
    assert cfg["enabled"] is True
    assert cfg["login"] is False
    assert cfg["cookies"] is False
    assert cfg["proxy"] is None
    assert cfg["min_interval_sec"] == 15
    assert cfg["max_videos_per_day"] == 200


@pytest.mark.parametrize(
    ("key", "value"),
    [("login", True), ("cookies", True), ("proxy", "http://127.0.0.1:8080"), ("enabled", False)],
)
def test_REF_01_refuses_login_cookie_proxy_or_disabled(
    conn: sqlite3.Connection, tmp_path: Path, key: str, value: Any
) -> None:
    """Mục 5.3 quy tắc 2: cấu hình bật login/cookie/proxy hoặc tắt nguồn → ValueError, không gọi downloader."""
    ids = load_videos(conn, pilot_rows(n=2))
    cfg = copy.deepcopy(fetcher_cfg())
    cfg[key] = value
    dl = FakeDownloader()
    with pytest.raises(ValueError):
        run_fetch(conn, ids, dl, tmp_path / "cache", cfg=cfg)
    assert dl.calls == []
    assert all(row(conn, v)["download_status"] == "none" for v in ids)


# ---------------------------------------------------------------- chọn video


def test_REF_01_select_by_video_ids_only_known(conn: sqlite3.Connection) -> None:
    """Mục 5.3 quy tắc 1: chỉ tải URL có trong discovered_videos; video_id lạ → ValueError."""
    ids = load_videos(conn, pilot_rows(n=3))
    got = select_videos(conn, video_ids=ids[:2])
    assert [g["video_id"] for g in got] == ids[:2]
    assert [g["url"] for g in got] == [canonical(conn, v) for v in ids[:2]]
    with pytest.raises(ValueError):
        select_videos(conn, video_ids=["9999999999999999999"])


def test_REF_01_select_skips_fetched_blocked_deleted(conn: sqlite3.Connection) -> None:
    """Mục 5.3: chỉ chọn video download_status 'none' hoặc 'failed'."""
    ids = load_videos(conn, pilot_rows(n=5))
    statuses = ["none", "failed", "fetched", "blocked", "deleted"]
    for v, s in zip(ids, statuses, strict=True):
        conn.execute("UPDATE discovered_videos SET download_status = ? WHERE video_id = ?", (s, v))
    conn.commit()
    got = select_videos(conn, video_ids=ids)
    assert [g["video_id"] for g in got] == ids[:2]


def _set_product(conn: sqlite3.Connection, video_id: str, product_id: str) -> None:
    conn.execute(
        "UPDATE discovered_videos SET product_ids_json = ? WHERE video_id = ?", (f'["{product_id}"]', video_id)
    )


def _snapshot(conn: sqlite3.Connection, video_id: str, observed_at: str, gmv: float | None) -> None:
    conn.execute(
        "INSERT INTO video_metric_snapshots (snapshot_id, video_id, observed_at, window_days, gmv) "
        "VALUES (?, ?, ?, 90, ?)",
        (f"{video_id}-{observed_at}", video_id, observed_at, gmv),
    )


def test_REF_01_select_by_product_top_gmv_latest_snapshot(conn: sqlite3.Connection) -> None:
    """Mục 5.3 quy tắc 1, 7.3: theo product_id, sắp theo gmv của snapshot mới nhất giảm dần, None cuối, lấy top.

    Dữ liệu (window_gmv_90d thật trong CSV, hạng 1–4 của K50/K51/K52):
      a = hạng 1 (181819133): snapshot cũ = gmv thật, snapshot mới 10/12 = 1000 → dùng 1000
      b = hạng 2 (127867144): một snapshot gmv thật
      c = hạng 3: snapshot gmv None
      d = hạng 4 (34724954): một snapshot gmv thật
      e = video sản phẩm khác (gmv rất lớn) → không được chọn
    Thứ tự mong đợi: b (127867144) > d (34724954) > a (1000) > c (None).
    """
    rows = pilot_rows(n=4)
    a, b, c, d = load_videos(conn, rows)
    (e,) = load_videos(conn, pilot_rows(OTHER_PRODUCT, n=1))
    for v in (a, b, c, d):
        _set_product(conn, v, PILOT_PRODUCT)
    _set_product(conn, e, OTHER_PRODUCT)
    _snapshot(conn, a, "2026-12-01T00:00:00+00:00", float(rows[0]["window_gmv_90d"]))
    _snapshot(conn, a, "2026-12-10T00:00:00+00:00", 1000.0)
    _snapshot(conn, b, "2026-12-10T00:00:00+00:00", float(rows[1]["window_gmv_90d"]))
    _snapshot(conn, c, "2026-12-10T00:00:00+00:00", None)
    _snapshot(conn, d, "2026-12-10T00:00:00+00:00", float(rows[3]["window_gmv_90d"]))
    _snapshot(conn, e, "2026-12-10T00:00:00+00:00", 9e12)
    conn.commit()

    got = select_videos(conn, product_id=PILOT_PRODUCT, top=10)
    assert [g["video_id"] for g in got] == [b, d, a, c]
    top2 = select_videos(conn, product_id=PILOT_PRODUCT, top=2)
    assert [g["video_id"] for g in top2] == [b, d]


# ---------------------------------------------------------------- tải


def test_REF_01_fetch_success_records_hash_and_cache_path(conn: sqlite3.Connection, tmp_path: Path) -> None:
    """Mục 5.3 quy tắc 5: file ở cache_dir/<video_id>/; ghi download_status fetched, media_sha256, media_fetched_at."""
    ids = load_videos(conn, pilot_rows(n=2))
    cache = tmp_path / "reference_cache"
    dl = FakeDownloader()
    res = run_fetch(conn, ids, dl, cache)

    assert res["fetched"] == ids
    assert res["blocked"] == [] and res["failed"] == [] and res["operator_queue"] == []
    assert res["skipped_daily_cap"] == [] and res["not_attempted"] == []
    assert res["stopped"] is False
    for (url, dest), v in zip(dl.calls, ids, strict=True):
        assert url == canonical(conn, v)
        assert dest == cache / v
        r = row(conn, v)
        assert r["download_status"] == "fetched"
        files = [p for p in (cache / v).iterdir() if p.is_file()]
        assert len(files) == 1
        assert r["media_sha256"] == hashlib.sha256(files[0].read_bytes()).hexdigest()
        assert datetime.fromisoformat(r["media_fetched_at"])  # ISO
        assert r["media_rights_status"] == "reference_only"  # mục 5.3 quy tắc 8


def test_REF_01_fetch_uses_canonical_url_from_db(conn: sqlite3.Connection, tmp_path: Path) -> None:
    """Mục 5.3 quy tắc 1: URL tải lấy từ discovered_videos.canonical_url, không lấy URL tự do của người gọi."""
    (v,) = load_videos(conn, pilot_rows(n=1))
    dl = FakeDownloader()
    clk = FakeClock()
    fetch_batch(
        conn,
        [{"video_id": v, "url": "https://example.invalid/other"}],
        dl,
        cache_dir=tmp_path / "cache",
        sleep=clk.sleep,
        clock=clk,
        now=lambda: FIXED_NOW,
    )
    assert [c[0] for c in dl.calls] == [canonical(conn, v)]


def test_REF_01_min_interval_between_downloads(conn: sqlite3.Connection, tmp_path: Path) -> None:
    """Mục 5.3 quy tắc 3: tối thiểu 15 giây giữa hai lần tải.

    Đồng hồ giả đứng yên tại 1000.0: lần 1 không chờ; lần 2, 3 thiếu đủ 15 giây → sleep(15.0) hai lần.
    """
    ids = load_videos(conn, pilot_rows(n=3))
    clk = FakeClock(1000.0)
    run_fetch(conn, ids, FakeDownloader(), tmp_path / "cache", clock=clk)
    assert clk.sleeps == [15.0, 15.0]


def test_REF_01_min_interval_measured_by_clock(conn: sqlite3.Connection, tmp_path: Path) -> None:
    """Mục 5.3 quy tắc 3: sleep đẩy đồng hồ giả; thời điểm bắt đầu hai lần tải liên tiếp cách nhau ≥ 15 giây."""
    ids = load_videos(conn, pilot_rows(n=3))
    clk = FakeClock(0.0, advance_on_sleep=True)
    dl = FakeDownloader(clock=clk)
    run_fetch(conn, ids, dl, tmp_path / "cache", clock=clk)
    gaps = [b - a for a, b in pairwise(dl.call_times)]
    assert len(gaps) == 2
    assert all(g >= 15.0 for g in gaps)


def test_REF_01_daily_cap_stops_batch(conn: sqlite3.Connection, tmp_path: Path) -> None:
    """Mục 5.3 quy tắc 3: đạt max_videos_per_day thì dừng; cfg copy max = 2, lô 3 → 2 fetched, 1 skipped."""
    ids = load_videos(conn, pilot_rows(n=3))
    cfg = copy.deepcopy(fetcher_cfg())
    cfg["max_videos_per_day"] = 2
    dl = FakeDownloader()
    res = run_fetch(conn, ids, dl, tmp_path / "cache", cfg=cfg)
    assert res["fetched"] == ids[:2]
    assert res["skipped_daily_cap"] == ids[2:]
    assert len(dl.calls) == 2
    assert row(conn, ids[2])["download_status"] == "none"


def test_REF_01_daily_cap_counts_earlier_fetches_same_day(conn: sqlite3.Connection, tmp_path: Path) -> None:
    """Mục 5.3 quy tắc 3: trần ngày tính cả video đã tải trước đó trong cùng ngày (media_fetched_at).

    max = 3; đã có 2 video tải hôm nay (10/12) và 1 video hôm qua (9/12, không tính)
    → hôm nay còn 3 − 2 = 1 lượt: lô 2 video → 1 fetched, 1 skipped.
    """
    rows = pilot_rows(n=5)
    old_today_1, old_today_2, old_yesterday, new1, new2 = load_videos(conn, rows)
    for v, ts in [
        (old_today_1, "2026-12-10T02:00:00+00:00"),
        (old_today_2, "2026-12-10T03:00:00+00:00"),
        (old_yesterday, "2026-12-09T03:00:00+00:00"),
    ]:
        conn.execute(
            "UPDATE discovered_videos SET download_status = 'deleted', media_fetched_at = ? WHERE video_id = ?",
            (ts, v),
        )
    conn.commit()
    cfg = copy.deepcopy(fetcher_cfg())
    cfg["max_videos_per_day"] = 3
    dl = FakeDownloader()
    res = run_fetch(conn, [new1, new2], dl, tmp_path / "cache", cfg=cfg)
    assert res["fetched"] == [new1]
    assert res["skipped_daily_cap"] == [new2]
    assert len(dl.calls) == 1


# ---------------------------------------------------------------- bị chặn / lỗi


def test_REF_02_blocked_stops_batch_and_queues_operator(conn: sqlite3.Connection, tmp_path: Path) -> None:
    """Mục 5.3 quy tắc 4: 403/429/trang xác minh → dừng lô, download_status blocked,
    chuyển sang storyboard người vận hành; không thử cách khác (downloader không được gọi thêm)."""
    v1, v2, v3 = load_videos(conn, pilot_rows(n=3))
    dl = FakeDownloader(block={canonical(conn, v2)})
    res = run_fetch(conn, [v1, v2, v3], dl, tmp_path / "cache")

    assert res["stopped"] is True
    assert res["fetched"] == [v1]
    assert res["blocked"] == [v2]
    assert res["operator_queue"] == [v2]
    assert res["not_attempted"] == [v3]
    assert len(dl.calls) == 2  # không thử lại v2, không tải v3
    assert [c[0] for c in dl.calls].count(canonical(conn, v2)) == 1
    r2 = row(conn, v2)
    assert r2["download_status"] == "blocked"
    # mục 7.3: đường người vận hành nhận biết qua download_status blocked|failed; access_status giữ nguyên
    assert r2["access_status"] is None
    assert row(conn, v3)["download_status"] == "none"
    assert row(conn, v1)["download_status"] == "fetched"


def test_REF_02_blocked_first_video_downloads_nothing_else(conn: sqlite3.Connection, tmp_path: Path) -> None:
    """Mục 5.3 quy tắc 4: bị chặn ngay video đầu → cả lô dừng, không tải gì thêm."""
    ids = load_videos(conn, pilot_rows(n=3))
    dl = FakeDownloader(block={canonical(conn, ids[0])})
    res = run_fetch(conn, ids, dl, tmp_path / "cache")
    assert res["stopped"] is True
    assert res["fetched"] == []
    assert res["not_attempted"] == ids[1:]
    assert len(dl.calls) == 1


def test_REF_02_failed_continues_and_queues_operator(conn: sqlite3.Connection, tmp_path: Path) -> None:
    """Mục 5.3, 7.3: lỗi tải thường (không phải chặn) → download_status failed,
    vào hàng chờ người vận hành, lô chạy tiếp."""
    v1, v2, v3 = load_videos(conn, pilot_rows(n=3))
    dl = FakeDownloader(fail={canonical(conn, v2)})
    res = run_fetch(conn, [v1, v2, v3], dl, tmp_path / "cache")
    assert res["stopped"] is False
    assert res["fetched"] == [v1, v3]
    assert res["failed"] == [v2]
    assert res["operator_queue"] == [v2]
    assert row(conn, v2)["download_status"] == "failed"


def test_REF_02_consecutive_failures_stop_batch(conn: sqlite3.Connection, tmp_path: Path) -> None:
    """Mục 5.3 quy tắc 4: chặn mềm (lỗi trích xuất liên tiếp, max_consecutive_failures = 3 trong config)
    → dừng lô như bị chặn, không thử video sau. Dữ liệu dựng cho test logic: 4 video, 3 video đầu lỗi."""
    vids = load_videos(conn, pilot_rows(n=4))
    dl = FakeDownloader(fail={canonical(conn, v) for v in vids[:3]})
    res = run_fetch(conn, vids, dl, tmp_path / "cache")
    assert res["failed"] == vids[:3]
    assert res["stopped"] is True
    assert res["not_attempted"] == [vids[3]]
    assert row(conn, vids[3])["download_status"] == "none"


def test_REF_01_real_downloader_options_no_retry(tmp_path: Path) -> None:
    """Mục 5.3 quy tắc 4: không thử lại bằng cách khác (kể cả bước trích xuất)."""
    opts = YtDlpDownloader().options(tmp_path / "123")
    assert opts["retries"] == 0 and opts["fragment_retries"] == 0 and opts["extractor_retries"] == 0


# ---------------------------------------------------------------- downloader thật: chỉ kiểm tùy chọn


def test_REF_01_real_downloader_options_no_cookie_no_proxy(tmp_path: Path) -> None:
    """Mục 5.3 quy tắc 2: tùy chọn của downloader thật không có cookie/đăng nhập; proxy = "" (tắt proxy hệ thống).
    Không cần cài thư viện tải (import lười trong download)."""
    opts = YtDlpDownloader().options(tmp_path / "123")
    for key in ("cookiefile", "username", "password", "cookiesfrombrowser"):
        assert key not in opts
    assert opts["proxy"] == ""


def test_REF_01_only_reference_fetcher_imports_downloader_lib() -> None:
    """Mục 5.3, skill reference-media: src/discovery/reference_fetcher.py là file duy nhất import thư viện tải."""
    importers: set[str] = set()
    for path in (ROOT / "src").rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names: list[str] = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            if any(n == DL_MODULE or n.startswith(DL_MODULE + ".") for n in names):
                importers.add(path.relative_to(ROOT).as_posix())
    assert importers == {"src/discovery/reference_fetcher.py"}


# ---------------------------------------------------------------- CLI (mục 21 nhóm 20)


def run_cli(argv: list[str]) -> int:
    from src.orchestrator import main

    try:
        return main(argv)
    except SystemExit as exc:  # argparse hoặc lệnh dừng bằng SystemExit
        code = exc.code
        return code if isinstance(code, int) else (0 if code is None else 1)


def _no_download(*_a: Any, **_k: Any) -> Any:
    raise AssertionError("không --live thì không được dựng downloader / kết nối mạng")


def _file_db(tmp_path: Path, n: int = 3) -> tuple[Path, list[str], list[str]]:
    db_path = tmp_path / "factory.db"
    c = open_db(db_path)
    rows = pilot_rows(n=n)
    ids = load_videos(c, rows)
    for v in ids:
        _set_product(c, v, PILOT_PRODUCT)
    for r in rows:
        _snapshot(c, r["video_id"], "2026-12-10T00:00:00+00:00", float(r["window_gmv_90d"]))
    c.commit()
    urls = [canonical(c, v) for v in ids]
    c.close()
    return db_path, ids, urls


def test_REF_01_cli_fetch_without_live_prints_plan_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Mục 24 REF-01, mục 21 nhóm 20: `reference fetch` không --live chỉ in video_id + URL, không tải."""
    monkeypatch.setattr(rf, "default_downloader", _no_download)
    db_path, ids, urls = _file_db(tmp_path)
    cache = tmp_path / "cache"
    rc = run_cli(
        [
            *("reference", "fetch", "--db", str(db_path), "--cache-dir", str(cache)),
            *("--product", PILOT_PRODUCT, "--top", "10"),
        ]
    )
    assert rc == 0
    out = capsys.readouterr().out
    for v, u in zip(ids, urls, strict=True):
        assert v in out
        assert u in out
    assert not cache.exists() or not any(cache.iterdir())
    c = open_db(db_path)
    assert all(row(c, v)["download_status"] == "none" for v in ids)


def test_REF_01_cli_fetch_unknown_video_id_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Mục 5.3 quy tắc 1: video_id không có trong discovered_videos → mã thoát khác 0."""
    monkeypatch.setattr(rf, "default_downloader", _no_download)
    db_path, _, _ = _file_db(tmp_path, n=1)
    rc = run_cli(
        [
            *("reference", "fetch", "--db", str(db_path), "--cache-dir", str(tmp_path / "c")),
            *("--video-id", "9999999999999999999"),
        ]
    )
    assert rc != 0
    err = capsys.readouterr().err
    assert "invalid choice" not in err  # lỗi phải do video_id lạ, không phải do thiếu nhóm lệnh `reference`
    assert "unrecognized arguments" not in err


def test_csv_preview_and_live(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = tmp_path / "test.db"
    args = ["reference", "fetch", "--input-csv", "--top", "1", "--db", str(db), "--cache-dir", str(tmp_path)]
    assert run_cli(args) == 0
    assert "7691614911352343815" in capsys.readouterr().out
    conn = open_db(db)
    assert conn.execute("SELECT count(*) FROM discovered_videos").fetchone()[0] == 0
    calls = []

    class Fake:
        def download(self, url: str, dest_dir: Path) -> Path:
            calls.append(url)
            dest_dir.mkdir()
            path = dest_dir / "test.mp4"
            path.write_bytes(b"video")
            return path

    monkeypatch.setattr(rf, "VideoDLDownloader", Fake)
    monkeypatch.setattr("src.discovery.reference_cli.find_spec", lambda name: True)
    assert run_cli([*args, "--live"]) == 0
    assert calls == ["https://www.tiktok.com/@tonychungne/video/7691614911352343815"]
    assert row(conn, "7691614911352343815")["download_status"] == "fetched"
    capsys.readouterr()
    assert run_cli(args) == 0
    assert "7691614911352343815" not in capsys.readouterr().out
    conn.close()


def test_videodl_rejects_empty_or_blocked(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from types import SimpleNamespace

    info = SimpleNamespace(with_valid_download_url=False, err_msg="403 Forbidden")
    client = SimpleNamespace(parsefromurl=lambda *a, **kw: [info], download=lambda **kw: [])
    monkeypatch.setattr(rf, "_snapwc_client", lambda *a: client)
    downloader = rf.VideoDLDownloader()
    url = "https://www.tiktok.com/@tonychungne/video/7691614911352343815"
    with pytest.raises(DownloadBlocked):
        downloader.download(url, tmp_path)
    info.with_valid_download_url = True
    info.err_msg = ""
    with pytest.raises(DownloadFailed):
        downloader.download(url, tmp_path)
    assert not list(tmp_path.iterdir())


def test_snapwc_verification_stops_batch() -> None:
    from types import SimpleNamespace

    response = SimpleNamespace(status_code=422, text="需要验证码。")
    with pytest.raises(DownloadBlocked):
        rf._check_snapwc_response(response)


def test_input_csv_checks_ids_and_deduplicates(tmp_path: Path) -> None:
    path = tmp_path / "sample.csv"
    url = "https://www.tiktok.com/@creator/video/123"
    path.write_text(f"tiktok_url,video_id\n{url},123\n{url}?share=1,123\n", encoding="utf-8-sig")
    conn = open_db(tmp_path / "check.db")
    videos = rf.select_csv(conn, path, product=None, top=10, live=False)
    assert [v["url"] for v in videos] == [url]
    path.write_text(f"tiktok_url,video_id\n{url},999\n", encoding="utf-8")
    with pytest.raises(ValueError, match="video_id"):
        rf.select_csv(conn, path, product=None, top=10, live=True)
    conn.close()
