"""Đổi link rút gọn vt.tiktok.com trong CSV footage thành link đầy đủ. Resolver giả, không mạng."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.assets import short_links as sl
from src.discovery.reference_fetcher import DownloadBlocked

FULL_1 = "https://www.tiktok.com/@kenhmau/video/7691614911352343815"
FULL_2 = "https://www.tiktok.com/@kenhmau/video/7703587829573635334"


def write(path: Path, *urls: str) -> Path:
    path.write_text("tiktok_url\n" + "\n".join(urls) + "\n", encoding="utf-8")
    return path


def lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines()


def test_short_links_are_replaced_by_canonical_urls(tmp_path: Path) -> None:
    csv = write(tmp_path / "l.csv", "https://vt.tiktok.com/ZSa/", FULL_2)
    asked: list[str] = []
    waits: list[float] = []

    def resolver(url: str) -> str:
        asked.append(url)
        return FULL_1 + "?_r=1&_t=abc"

    sl.resolve_csv(csv, resolver, interval=15, sleep=waits.append)
    assert asked == ["https://vt.tiktok.com/ZSa/"] and waits == []
    assert lines(csv) == ["tiktok_url", FULL_1, FULL_2]


def test_requests_are_spaced(tmp_path: Path) -> None:
    csv = write(tmp_path / "l.csv", "https://vt.tiktok.com/ZSa/", "https://vt.tiktok.com/ZSb/")
    waits: list[float] = []
    sl.resolve_csv(csv, lambda u: FULL_1 if "ZSa" in u else FULL_2, interval=15, sleep=waits.append)
    assert waits == [15]


def test_link_that_is_not_a_video_is_dropped_and_reported(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    csv = write(tmp_path / "l.csv", "https://vt.tiktok.com/ZSa/", FULL_2)
    sl.resolve_csv(csv, lambda _: "https://www.tiktok.com/@kenhmau/photo/123", interval=0, sleep=lambda _: None)
    assert lines(csv) == ["tiktok_url", FULL_2]
    assert "ZSa" in capsys.readouterr().out


def test_block_stops_and_keeps_what_was_already_resolved(tmp_path: Path) -> None:
    csv = write(tmp_path / "l.csv", "https://vt.tiktok.com/ZSa/", "https://vt.tiktok.com/ZSb/")

    def resolver(url: str) -> str:
        if "ZSb" in url:
            raise DownloadBlocked("429")
        return FULL_1

    with pytest.raises(ValueError, match="chặn"):
        sl.resolve_csv(csv, resolver, interval=0, sleep=lambda _: None)
    assert lines(csv) == ["tiktok_url", FULL_1, "https://vt.tiktok.com/ZSb/"]


def test_csv_without_short_links_is_untouched(tmp_path: Path) -> None:
    csv = write(tmp_path / "l.csv", FULL_1)
    before = csv.read_bytes()

    def resolver(_: str) -> str:
        raise AssertionError("không được gọi mạng")

    sl.resolve_csv(csv, resolver, interval=0, sleep=lambda _: None)
    assert csv.read_bytes() == before
