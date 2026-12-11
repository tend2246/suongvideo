"""T10: shop và kênh (đặc tả mục 17.2, 17.3 điều 4, 17.5; B2 configs/channels.yaml; D-056).

Kênh do chuyên gia cấp; kênh thiếu dữ liệu bắt buộc bị bỏ qua kèm lý do, không đoán. `daily_post_cap` trong 1..15.
Dữ liệu giả (D-034) dựng trong test; DB trong bộ nhớ.
"""

from __future__ import annotations

import sqlite3
from typing import Any

import pytest
import yaml

from src.core.db import open_db
from src.publishing.channels import ImportResult, get_channel, import_channels, set_channel_warning
from tests.t10_helpers import ROOT, channel_dict, channels_data


@pytest.fixture
def conn() -> sqlite3.Connection:
    return open_db(":memory:")


def test_PUB_01_import_writes_shop_and_channel_with_json_fields(conn: sqlite3.Connection) -> None:
    """Mục 17.2: nạp shops và channels; post_window và category_names lưu JSON, đọc lại thành list."""
    res = import_channels(conn, channels_data(channel_dict("CH01"), channel_dict("CH02", post_window=["09:00-10:00"])))

    assert isinstance(res, ImportResult)
    assert res.imported == ["CH01", "CH02"] and res.skipped == []
    assert (
        conn.execute("SELECT shop_name, owner FROM shops WHERE shop_id = 'SHOP01'").fetchone()["shop_name"]
        == "Shop thử"
    )
    ch = get_channel(conn, "CH01")
    assert ch is not None
    assert ch["handle"] == "@ch01_test" and ch["main_category_id"] == "990728"
    assert ch["post_window"] == ["11:00-13:00", "19:00-22:00"]
    assert ch["category_names"] == ["Điện thoại & Phụ kiện"]
    assert ch["cart_enabled"] is True and ch["special_category_ok"] is False
    assert ch["daily_post_cap"] == 10 and ch["min_gap_minutes"] == 30 and ch["posting_route"] == "P1"
    assert ch["status"] == "active" and ch["warnings"] == []
    assert get_channel(conn, "CH02")["post_window"] == ["09:00-10:00"]  # type: ignore[index]


def test_PUB_01_get_channel_unknown_returns_none(conn: sqlite3.Connection) -> None:
    assert get_channel(conn, "KHONG_CO") is None


@pytest.mark.parametrize(
    ("over", "reason"),
    [
        ({"main_category_id": ""}, "empty_main_category"),
        ({"handle": ""}, "empty_handle"),
        ({"handle": "@"}, "empty_handle"),
        ({"daily_post_cap": 16}, "daily_post_cap_out_of_range"),
        ({"daily_post_cap": 0}, "daily_post_cap_out_of_range"),
        ({"posting_route": "P3"}, "bad_route"),
    ],
)
def test_PUB_01_import_skips_invalid_channel_with_reason(
    conn: sqlite3.Connection, over: dict[str, Any], reason: str
) -> None:
    """Kênh thiếu ngành, thiếu handle, vượt trần cứng 15 hoặc đường đăng lạ bị bỏ qua, ghi lý do, không vào DB."""
    res = import_channels(conn, channels_data(channel_dict("CH_OK"), channel_dict("CH_BAD", **over)))

    assert res.imported == ["CH_OK"]
    assert res.skipped == [("CH_BAD", reason)]
    assert get_channel(conn, "CH_BAD") is None
    assert conn.execute("SELECT COUNT(*) FROM channels").fetchone()[0] == 1


@pytest.mark.parametrize("cap", [1, 15])
def test_PUB_02_cap_boundaries_are_accepted(conn: sqlite3.Connection, cap: int) -> None:
    """Mục 17.5: daily_post_cap ≤ 15 (trần cứng) và ≥ 1; hai biên đều hợp lệ."""
    res = import_channels(conn, channels_data(channel_dict("CH_CAP", daily_post_cap=cap)))
    assert res.imported == ["CH_CAP"]
    assert get_channel(conn, "CH_CAP")["daily_post_cap"] == cap  # type: ignore[index]


def test_PUB_01_import_is_idempotent_and_updates(conn: sqlite3.Connection) -> None:
    """Nạp lại cùng channel_id thì cập nhật, không nhân đôi, không lỗi UNIQUE."""
    import_channels(conn, channels_data(channel_dict("CH01")))
    res = import_channels(conn, channels_data(channel_dict("CH01", handle="@doi_ten", cart_enabled=False)))

    assert res.imported == ["CH01"]
    assert conn.execute("SELECT COUNT(*) FROM channels").fetchone()[0] == 1
    ch = get_channel(conn, "CH01")
    assert ch is not None and ch["handle"] == "@doi_ten" and ch["cart_enabled"] is False


def test_PUB_01_template_channels_yaml_is_skipped_not_guessed(conn: sqlite3.Connection) -> None:
    """configs/channels.yaml hiện là mẫu trống (ngành, handle chưa điền): không nạp kênh nào, không đoán giá trị."""
    data = yaml.safe_load((ROOT / "configs" / "channels.yaml").read_text(encoding="utf-8"))
    res = import_channels(conn, data)

    assert res.imported == []
    assert {r for _, r in res.skipped} <= {"empty_main_category", "empty_handle"}
    assert conn.execute("SELECT COUNT(*) FROM channels").fetchone()[0] == 0


def test_PUB_01_warning_stops_channel_until_cleared(conn: sqlite3.Connection) -> None:
    """Mục 17.3 điều 4: cảnh cáo chưa xử lý → status warned; xóa cảnh cáo thì kênh nhận video lại."""
    import_channels(conn, channels_data(channel_dict("CH01")))

    set_channel_warning(conn, "CH01", "vi phạm bản quyền nhạc")
    ch = get_channel(conn, "CH01")
    assert ch is not None and ch["status"] == "warned" and ch["warnings"] == ["vi phạm bản quyền nhạc"]

    set_channel_warning(conn, "CH01", "thêm một cảnh cáo")
    assert len(get_channel(conn, "CH01")["warnings"]) == 2  # type: ignore[index]

    set_channel_warning(conn, "CH01", None)
    ch = get_channel(conn, "CH01")
    assert ch is not None and ch["status"] == "active" and ch["warnings"] == []
