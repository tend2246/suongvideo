"""`assets fetch`: tải video của kênh đã được chủ kênh đồng ý làm footage (D-060). Downloader giả, không mạng."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import pytest

from src.assets import channel_fetch
from src.assets.cli import add_parser
from src.core.db import open_db
from src.discovery import reference_fetcher as rf

V1_ID, V2_ID = "7691614911352343815", "7703587829573635334"


def url(vid: str, user: str = "kenhmau") -> str:
    return f"https://www.tiktok.com/@{user}/video/{vid}"


class FakeDownloader:
    def __init__(self, error: Exception | None = None) -> None:
        self.urls: list[str] = []
        self.error = error

    def download(self, url: str, dest_dir: Path) -> Path:
        self.urls.append(url)
        if self.error is not None:
            raise self.error
        dest_dir.mkdir(parents=True, exist_ok=True)
        path = dest_dir / f"{url.rsplit('/', 1)[-1]}.mp4"
        path.write_bytes(b"gia")
        return path


class Env:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.csv = root / "links.csv"
        self.db = root / "tainghe.db"
        self.assets = root / "assets"
        self.indexed: list[str] = []
        self.links(url(V1_ID), url(V2_ID))

    def links(self, *urls: str) -> None:
        self.csv.write_text("tiktok_url\n" + "\n".join(urls) + "\n", encoding="utf-8")

    def run(self, downloader: FakeDownloader, *extra: str, permission: str = "Zalo 16/12, chủ kênh đồng ý") -> int:
        parser = argparse.ArgumentParser()
        add_parser(parser.add_subparsers())
        args = parser.parse_args(
            ["assets", "fetch", "--csv", str(self.csv), "--channel", "@kenhmau", "--permission", permission,
             "--product-id", "tainghe", "--db", str(self.db), "--assets-dir", str(self.assets), *extra]
        )  # fmt: skip

        def indexer(conn: Any, asset_id: str, allow_trial: bool) -> int:
            self.indexed.append(asset_id)
            return 1

        return channel_fetch.cmd_fetch(args, downloader=downloader, indexer=indexer, sleep=lambda _: None)


@pytest.fixture
def env(tmp_path: Path) -> Env:
    return Env(tmp_path)


def test_without_live_nothing_is_downloaded_or_written(env: Env) -> None:
    dl = FakeDownloader()
    assert env.run(dl) == 0
    assert dl.urls == [] and not env.assets.exists() and not env.db.exists()


def test_link_from_another_channel_stops_the_whole_batch(env: Env) -> None:
    env.links(url(V1_ID), url(V2_ID, user="nguoikhac"))
    dl = FakeDownloader()
    assert env.run(dl, "--live") == 2
    assert dl.urls == []


def test_permission_evidence_is_required(env: Env) -> None:
    dl = FakeDownloader()
    assert env.run(dl, "--live", permission="   ") == 2
    assert dl.urls == []


def test_live_registers_licensed_assets_outside_reference_cache(env: Env) -> None:
    assert env.run(FakeDownloader(), "--live") == 0
    conn = open_db(env.db)
    rows = conn.execute("SELECT * FROM media_assets ORDER BY file_path").fetchall()
    assert len(rows) == 2 and sorted(env.indexed) == sorted(r["asset_id"] for r in rows)
    for row in rows:
        assert row["rights_status"] == "licensed" and row["owner"] == "@kenhmau"
        assert "Zalo 16/12" in row["permission_reference"]
        assert row["product_id"] == "tainghe"
        assert "reference_cache" not in row["file_path"]
        assert Path(row["file_path"]).is_relative_to(env.assets.resolve())
        assert json.loads(row["allowed_usage_json"]) == ["organic_video"]
    # video footage không được lẫn vào danh sách video tham khảo của DB chính
    assert conn.execute("SELECT COUNT(*) FROM discovered_videos").fetchone()[0] == 0
    conn.close()


def test_rerun_does_not_download_again_but_indexes_again(env: Env) -> None:
    env.run(FakeDownloader(), "--live")
    env.indexed.clear()
    dl = FakeDownloader()
    assert env.run(dl, "--live") == 0
    assert dl.urls == [] and len(env.indexed) == 2


def test_block_stops_the_batch(env: Env) -> None:
    dl = FakeDownloader(rf.DownloadBlocked("429"))
    assert env.run(dl, "--live") == 1
    assert len(dl.urls) == 1


def test_daily_cap_is_shared_with_reference_downloads(env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = {**rf.fetcher_cfg(), "max_videos_per_day": 2}
    monkeypatch.setattr(rf, "fetcher_cfg", lambda: cfg)
    conn = open_db(env.db)
    conn.execute(
        "INSERT INTO discovered_videos (video_id, canonical_url, provider_name, download_status, media_fetched_at) "
        "VALUES ('1', ?, 'manual_urls', 'fetched', strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))",
        (url("1"),),
    )
    conn.commit()
    conn.close()
    dl = FakeDownloader()
    env.run(dl, "--live")
    assert len(dl.urls) == 1


def test_indexing_always_uses_the_face_filter(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, Any] = {}

    def fake_index(conn: Any, asset_id: str, gateway: Any, cfg: Any, **kwargs: Any) -> list[str]:
        seen.update(kwargs)
        return ["c1"]

    monkeypatch.setattr(channel_fetch, "index_asset", fake_index)
    conn = open_db(":memory:")
    assert channel_fetch.index_without_faces(conn, "A-1", allow_trial=True) == 1
    assert seen == {"reject_faces": True}
    conn.close()


# ---------------------------------------------------------------- tách tải (máy người dùng) và lọc (Colab), D-062


def test_download_only_neither_registers_nor_indexes(env: Env) -> None:
    dl = FakeDownloader()
    assert env.run(dl, "--live", "--download-only") == 0
    assert len(dl.urls) == 2 and env.indexed == [] and not env.db.exists()


def test_index_only_uses_downloaded_files_without_downloading(env: Env) -> None:
    env.run(FakeDownloader(), "--live", "--download-only")
    env.csv.unlink()
    dl = FakeDownloader()
    assert env.run(dl, "--live", "--index-only") == 0
    assert dl.urls == [] and len(env.indexed) == 2


def test_index_only_without_downloads_stops(env: Env) -> None:
    assert env.run(FakeDownloader(), "--live", "--index-only") == 2
    assert env.indexed == []


def test_index_only_refuses_files_from_another_channel(env: Env) -> None:
    env.run(FakeDownloader(), "--live", "--download-only")
    conn = open_db(env.assets / "tainghe" / "kenhmau" / channel_fetch.LEDGER_NAME)
    conn.execute("UPDATE discovered_videos SET canonical_url = ? WHERE video_id = ?", (url(V2_ID, "nguoikhac"), V2_ID))
    conn.commit()
    conn.close()
    assert env.run(FakeDownloader(), "--live", "--index-only") == 2
    assert env.indexed == []


def test_index_only_needs_live_for_the_real_model(env: Env) -> None:
    env.run(FakeDownloader(), "--live", "--download-only")
    assert env.run(FakeDownloader(), "--index-only") == 0
    assert env.indexed == []
