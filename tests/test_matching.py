"""T10: khớp kênh - sản phẩm (đặc tả mục 17.3; PUB-01; D-056).

Khớp theo tên danh mục chuẩn hóa (hạ chữ thường, bỏ dấu, gộp khoảng trắng): kênh nhận khi có ít nhất một tên danh mục
của sản phẩm nằm trong `category_names` của kênh. Kênh chỉ nhận khi đang hoạt động, không cảnh cáo, bật giỏ hàng;
ngành T4 = dac_biet chỉ lên kênh có `special_category_ok`. Dữ liệu giả (D-034).
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from src.publishing.channels import get_channel, set_channel_warning
from src.publishing.matching import eligible_channels, match_channel, normalize_name, product_category_names
from tests.t10_helpers import PILOT_PRODUCT, channel_dict, seed_t10


@pytest.fixture
def conn(tmp_path: Path) -> sqlite3.Connection:
    return seed_t10(
        tmp_path,
        channels=[
            channel_dict("CH_OK"),
            channel_dict("CH_PAUSED", status="paused"),
            channel_dict("CH_NOCART", cart_enabled=False),
            channel_dict("CH_OTHER", category_names=["Thời trang nữ"]),
            channel_dict("CH_SPECIAL", special_category_ok=True),
        ],
    )


def channel(conn: sqlite3.Connection, channel_id: str) -> dict[str, object]:
    ch = get_channel(conn, channel_id)
    assert ch is not None
    return ch


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Điện thoại & Phụ kiện", "dien thoai phu kien"),  # bỏ dấu, bỏ "&", gộp hai khoảng trắng
        ("  Sò   Lạnh!  ", "so lanh"),
        ("ĐỒ GIA DỤNG", "do gia dung"),  # đ → d, chữ hoa → thường
        ("Phụ kiện 2024", "phu kien 2024"),  # giữ chữ số
        ("", ""),
    ],
)
def test_PUB_01_normalize_name(raw: str, expected: str) -> None:
    assert normalize_name(raw) == expected


def test_PUB_01_product_category_names_from_list_of_strings(conn: sqlite3.Connection) -> None:
    assert product_category_names(conn, PILOT_PRODUCT) == ["dien thoai phu kien", "phu kien dien thoai", "so lanh"]


def test_PUB_01_product_category_names_from_list_of_dicts(conn: sqlite3.Connection) -> None:
    """category_path_json có thể là list dict với khóa name hoặc category_name."""
    path = [{"name": "Điện thoại & Phụ kiện", "id": "1"}, {"category_name": "Sò lạnh", "id": "2"}]
    conn.execute("UPDATE products SET category_path_json = ? WHERE product_id = ?", (json.dumps(path), PILOT_PRODUCT))
    assert product_category_names(conn, PILOT_PRODUCT) == ["dien thoai phu kien", "so lanh"]


@pytest.mark.parametrize("raw", [None, "[]"])
def test_PUB_01_product_without_category_has_no_names(conn: sqlite3.Connection, raw: str | None) -> None:
    conn.execute("UPDATE products SET category_path_json = ? WHERE product_id = ?", (raw, PILOT_PRODUCT))
    assert product_category_names(conn, PILOT_PRODUCT) == []


def test_PUB_01_matching_channel_is_valid_even_with_different_case_and_accents(conn: sqlite3.Connection) -> None:
    """Tên kênh khai viết hoa, thiếu dấu vẫn khớp tên danh mục sản phẩm sau chuẩn hóa."""
    conn.execute("UPDATE channels SET category_names_json = ? WHERE channel_id = 'CH_OK'", (json.dumps(["SO LANH"]),))
    assert match_channel(conn, product_id=PILOT_PRODUCT, t4="thuong", channel=channel(conn, "CH_OK")) == []


def test_PUB_01_inactive_channel(conn: sqlite3.Connection) -> None:
    reasons = match_channel(conn, product_id=PILOT_PRODUCT, t4="thuong", channel=channel(conn, "CH_PAUSED"))
    assert reasons == ["channel_inactive"]


def test_PUB_01_cart_disabled(conn: sqlite3.Connection) -> None:
    """Mục 17.3: chỉ kênh đã bật giỏ hàng nhận video gắn giỏ."""
    reasons = match_channel(conn, product_id=PILOT_PRODUCT, t4="thuong", channel=channel(conn, "CH_NOCART"))
    assert reasons == ["cart_disabled"]


def test_PUB_01_category_mismatch(conn: sqlite3.Connection) -> None:
    reasons = match_channel(conn, product_id=PILOT_PRODUCT, t4="thuong", channel=channel(conn, "CH_OTHER"))
    assert reasons == ["category_mismatch"]


def test_PUB_01_category_unknown_when_product_has_no_category(conn: sqlite3.Connection) -> None:
    """Sản phẩm thiếu tên danh mục: không đoán, báo category_unknown (khác category_mismatch)."""
    conn.execute("UPDATE products SET category_path_json = NULL WHERE product_id = ?", (PILOT_PRODUCT,))
    reasons = match_channel(conn, product_id=PILOT_PRODUCT, t4="thuong", channel=channel(conn, "CH_OK"))
    assert reasons == ["category_unknown"]


def test_PUB_01_warned_channel_stops_receiving(conn: sqlite3.Connection) -> None:
    """Mục 17.3 điều 4: kênh có cảnh cáo chưa xử lý dừng nhận video (không báo thành channel_inactive)."""
    set_channel_warning(conn, "CH_OK", "cảnh cáo thử")
    reasons = match_channel(conn, product_id=PILOT_PRODUCT, t4="thuong", channel=channel(conn, "CH_OK"))
    assert reasons == ["channel_warned"]
    set_channel_warning(conn, "CH_OK", None)
    assert match_channel(conn, product_id=PILOT_PRODUCT, t4="thuong", channel=channel(conn, "CH_OK")) == []


def test_PUB_01_special_category_needs_special_channel(conn: sqlite3.Connection) -> None:
    """Sản phẩm T4 = dac_biet chỉ lên kênh được đánh dấu special_category_ok."""
    plain = match_channel(conn, product_id=PILOT_PRODUCT, t4="dac_biet", channel=channel(conn, "CH_OK"))
    special = match_channel(conn, product_id=PILOT_PRODUCT, t4="dac_biet", channel=channel(conn, "CH_SPECIAL"))
    assert plain == ["special_category_not_allowed"]
    assert special == []


def test_PUB_01_several_reasons_are_all_reported(conn: sqlite3.Connection) -> None:
    conn.execute("UPDATE channels SET cart_enabled = 0, status = 'paused' WHERE channel_id = 'CH_OTHER'")
    reasons = match_channel(conn, product_id=PILOT_PRODUCT, t4="thuong", channel=channel(conn, "CH_OTHER"))
    assert set(reasons) == {"channel_inactive", "cart_disabled", "category_mismatch"}


def test_PUB_01_eligible_channels_lists_only_valid_ones(conn: sqlite3.Connection) -> None:
    assert sorted(eligible_channels(conn, product_id=PILOT_PRODUCT, t4="thuong")) == ["CH_OK", "CH_SPECIAL"]
    assert eligible_channels(conn, product_id=PILOT_PRODUCT, t4="dac_biet") == ["CH_SPECIAL"]
