"""T10: gói đăng P1 (đặc tả mục 17.4, 17.7; PUB-02, D-049).

Hệ thống chỉ xuất gói đăng; người đăng thao tác trong app. Gói là JSON đúng mẫu 17.7 kèm bản sao final.mp4.
Chỉ mục `queued` đã qua duyệt (khi bắt buộc) mới xuất được gói. Dữ liệu giả (D-034).
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

import pytest

from src.publishing.package import build_package
from tests.t10_helpers import (
    CTA_TXT,
    HOOK_TXT,
    PILOT_PRODUCT,
    PRODUCT_URL,
    channel_dict,
    insert_item,
    pub_cfg,
    seed_t10,
)

SPEC_KEYS = {
    "publish_id",
    "production_run_id",
    "channel_id",
    "product_id",
    "product_url",
    "video_file",
    "caption",
    "hashtags",
    "aigc_label_required",
    "music_source",
    "scheduled_at",
    "checklist",
    "approved_by",
    "status",
    "tiktok_video_id",
    "posted_at",
    "posted_by",
}


@pytest.fixture
def conn(tmp_path: Path) -> sqlite3.Connection:
    return seed_t10(tmp_path, channels=[channel_dict("CH01")])


def queued(conn: sqlite3.Connection, tmp_path: Path, variant: str = "V_PKG", **kw: Any) -> str:
    kw.setdefault("files", True)
    return insert_item(conn, tmp_path, variant, scheduled_at="2026-12-12 11:30:00", **kw)


def test_PUB_02_package_has_all_keys_of_spec_17_7(tmp_path: Path, conn: sqlite3.Connection) -> None:
    """Mục 17.7: gói có đủ khóa mẫu, giá trị lấy đúng từ DB và cấu hình; chưa đăng nên các trường sau đăng là null."""
    pid = queued(conn, tmp_path, aigc=1)
    out = tmp_path / "out"
    pkg = build_package(conn, pid, out, pub_cfg())

    assert set(pkg) == SPEC_KEYS
    run_id = conn.execute("SELECT run_id FROM production_runs WHERE variant_code = 'V_PKG'").fetchone()[0]
    assert pkg["publish_id"] == pid and pkg["production_run_id"] == run_id
    assert pkg["channel_id"] == "CH01" and pkg["product_id"] == PILOT_PRODUCT and pkg["product_url"] == PRODUCT_URL
    assert pkg["video_file"] == "final.mp4"
    assert HOOK_TXT in pkg["caption"] and CTA_TXT in pkg["caption"]
    assert pkg["aigc_label_required"] is True
    assert pkg["scheduled_at"] == "2026-12-12 11:30:00"
    assert pkg["approved_by"] == "dung" and pkg["status"] == "queued"
    assert pkg["tiktok_video_id"] is None and pkg["posted_at"] is None and pkg["posted_by"] is None


def test_PUB_02_package_writes_json_and_copies_video(tmp_path: Path, conn: sqlite3.Connection) -> None:
    pid = queued(conn, tmp_path)
    out = tmp_path / "out" / "nested"  # thư mục chưa có: được tạo
    pkg = build_package(conn, pid, out, pub_cfg())

    on_disk = json.loads((out / f"publish_{pid}.json").read_text(encoding="utf-8"))
    assert on_disk == pkg
    src = Path(conn.execute("SELECT output_mp4_path FROM production_runs").fetchone()[0])
    assert (out / "final.mp4").is_file() and (out / "final.mp4").stat().st_size == src.stat().st_size


def test_D_049_package_aigc_flag_is_bool_from_item(tmp_path: Path, conn: sqlite3.Connection) -> None:
    pkg_no = build_package(conn, queued(conn, tmp_path, "V_NOAI", aigc=0), tmp_path / "o1", pub_cfg())
    pkg_yes = build_package(conn, queued(conn, tmp_path, "V_AI", aigc=1), tmp_path / "o2", pub_cfg())
    assert pkg_no["aigc_label_required"] is False and pkg_yes["aigc_label_required"] is True


def test_PUB_02_package_hashtags_and_checklist_come_from_config(tmp_path: Path, conn: sqlite3.Connection) -> None:
    cfg = pub_cfg()
    cfg["package"]["hashtags_default"] = ["#solanh", "#phukiendienthoai"]
    cfg["package"]["checklist"] = ["bước một", "bước hai"]
    pkg = build_package(conn, queued(conn, tmp_path), tmp_path / "out", cfg)

    assert pkg["hashtags"] == ["#solanh", "#phukiendienthoai"]
    assert pkg["checklist"] == ["bước một", "bước hai"]


def test_PUB_02_package_checklist_default_mentions_ai_label_and_claim_check(
    tmp_path: Path, conn: sqlite3.Connection
) -> None:
    """Danh sách kiểm mặc định của configs/publishing.yaml giữ nguyên ba việc của mẫu 17.7."""
    pkg = build_package(conn, queued(conn, tmp_path), tmp_path / "out", pub_cfg())
    joined = " ".join(pkg["checklist"])
    assert "giỏ" in joined and "nhãn AI" in joined and "claim_ref" in joined


def test_PUB_02_package_music_source_default_and_from_manifest(tmp_path: Path, conn: sqlite3.Connection) -> None:
    """music_source thuộc cfg package.music_sources; manifest không nói gì thì dùng mặc định `none`."""
    cfg = pub_cfg()
    default_pkg = build_package(conn, queued(conn, tmp_path, "V_MUS0"), tmp_path / "o0", cfg)
    assert default_pkg["music_source"] == cfg["package"]["music_source_default"] == "none"

    pid = queued(conn, tmp_path, "V_MUS1", manifest={"music_source": "original"})
    assert build_package(conn, pid, tmp_path / "o1", cfg)["music_source"] == "original"


@pytest.mark.parametrize("status", ["posted", "failed", "withdrawn", "blocked_duplicate"])
def test_PUB_02_only_queued_items_can_be_packaged(tmp_path: Path, conn: sqlite3.Connection, status: str) -> None:
    pid = queued(conn, tmp_path, f"V_{status}", status=status)
    with pytest.raises(ValueError):
        build_package(conn, pid, tmp_path / "out", pub_cfg())
    assert not (tmp_path / "out" / f"publish_{pid}.json").exists()


def test_APPR_01_package_refused_when_required_approval_is_missing(tmp_path: Path, conn: sqlite3.Connection) -> None:
    """Mục 16.6: video đầu tiên của blueprint bắt buộc có approved_by; thiếu thì không xuất gói."""
    pid = queued(conn, tmp_path, "V_NOAPPR", approved_by=None, item_approved_by=None)
    with pytest.raises(ValueError):
        build_package(conn, pid, tmp_path / "out", pub_cfg())


def test_PUB_02_package_unknown_publish_id_raises(tmp_path: Path, conn: sqlite3.Connection) -> None:
    with pytest.raises((ValueError, KeyError)):
        build_package(conn, "pub_khong_co", tmp_path / "out", pub_cfg())
