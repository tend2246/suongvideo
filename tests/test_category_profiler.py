"""J1 – hồ sơ danh mục và product context (đặc tả mục 4.6; D-018, D-019).

Dữ liệu thật: configs/category_profiles/990728.yaml, data/input/pilot_products.csv,
data/input/pilot_products_fastmoss.csv. Không gọi mạng.
"""

from __future__ import annotations

import csv
import importlib
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "input"
TARGET_PID = "1737346155651237176"  # K50/K51/K52 IMENSO, sản phẩm gắn giỏ duy nhất (D-019)


def _cp() -> ModuleType:
    return importlib.import_module("src.discovery.category_profiler")


def _cfg() -> dict[str, Any]:
    mod = importlib.import_module("src.discovery.scoring_config")
    return mod.load_trend_scoring()


def _rows(name: str) -> list[dict[str, str]]:
    with (DATA / name).open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def test_J1_load_trend_scoring_reads_config() -> None:
    """Mục 4.6, 6.3; configs/trend_scoring.yaml: có version và các khối j1–j5 (không hardcode ngưỡng)."""
    cfg = _cfg()
    assert cfg["version"] == "2026-12-11.1"
    assert cfg["j1_product"]["price_band_min_sample"] == 10
    assert cfg["j3_reup"]["min_conditions"] == 2
    assert cfg["j4_filter"]["pilot_age_days"] == 90
    assert cfg["j5_metrics"]["reach_min_followers"] == 1000


def test_J1_load_category_profile_990728() -> None:
    """Mục 4.6 bước 4: đọc hồ sơ danh mục pilot 990728 (D-018); trả khối `category_profile`."""
    prof = _cp().load_category_profile("990728")
    assert prof["category_id"] == "990728"
    assert prof["category_level"] == 3
    assert prof["W_days"] == 14
    assert prof["metric_chinh"] == "GMV"
    assert prof["axes"] == {"T1": "cao", "T2": "ly_tinh", "T3": "nhin_la_biet", "T4": "thuong"}
    assert prof["eval_profile_id"] == "dien_tu"
    assert prof["eval_profile_status"] == "preset"


def test_J1_load_category_profile_missing_raises(tmp_path: Path) -> None:
    """Mục 4.6 bước 4: danh mục chưa có file hồ sơ → FileNotFoundError (không tự tạo giá trị)."""
    with pytest.raises(FileNotFoundError):
        _cp().load_category_profile("000000", root=tmp_path)


def test_J1_price_band_none_when_peer_below_min_sample() -> None:
    """Mục 4.6 bước 3 + j1_product.price_band_min_sample = 10: 7 sản phẩm pilot làm nhóm so sánh
    (< 10) → price_band = None, không ước đoán."""
    peers = [float(r["gia_tu_dong"]) for r in _rows("pilot_products_fastmoss.csv")]
    assert len(peers) == 7
    assert _cp().price_band(99000.0, peers, _cfg()) is None


def test_J1_price_band_none_when_price_none() -> None:
    """Mục 4.6 bước 3: thiếu giá sản phẩm → None (số liệu thiếu để null)."""
    peers = [float(x * 100_000) for x in range(1, 13)]
    assert _cp().price_band(None, peers, _cfg()) is None


def test_J1_price_band_percentiles() -> None:
    """Mục 4.6 bước 3: phân vị giá trong danh mục → P0-33 | P33-66 | P66-100.

    Nhóm so sánh dựng 12 giá 100.000 … 1.200.000đ (≥ 10 mẫu). Tính tay tỉ lệ peer có giá nhỏ hơn:
    - 150.000đ: 1/12 ≈ 0,08 → P0-33
    - 650.000đ: 6/12 = 0,50 → P33-66
    - 1.250.000đ: 12/12 = 1,00 → P66-100
    """
    peers = [float(x * 100_000) for x in range(1, 13)]
    cfg = _cfg()
    cp = _cp()
    assert cp.price_band(150_000.0, peers, cfg) == "P0-33"
    assert cp.price_band(650_000.0, peers, cfg) == "P33-66"
    assert cp.price_band(1_250_000.0, peers, cfg) == "P66-100"


def test_J1_build_product_context_K50() -> None:
    """Mục 4.6 đầu ra `product_context.json`; D-019: K50 với 7 sản phẩm pilot làm peer.

    Giá trị lấy từ CSV thật:
    - pilot_products_fastmoss.csv: gia_tu_dong 99000, gia_den_dong 169000, category_l3_id 601937
    - pilot_products.csv: T1 cao, T2 ly_tinh, T3 nhin_la_biet, T4 thuong, has_footage no, shop_owned no
    - category_id lấy từ hồ sơ 990728 (dùng chung cho pilot), price_band None vì 7 < 10 peer.
    """
    prod = next(r for r in _rows("pilot_products.csv") if r["product_id"] == TARGET_PID)
    fm_rows = _rows("pilot_products_fastmoss.csv")
    fm = next(r for r in fm_rows if r["product_id"] == TARGET_PID)
    peers = [float(r["gia_tu_dong"]) for r in fm_rows]
    cp = _cp()
    prof = cp.load_category_profile("990728")
    ctx = cp.build_product_context(prod, fm, prof, peers, _cfg())
    assert ctx["product_id"] == TARGET_PID
    assert ctx["category_id"] == "990728"
    assert ctx["category_level"] == 3
    assert str(ctx["product_category_l3_id"]) == "601937"
    assert ctx["price_min_vnd"] == 99000
    assert ctx["price_max_vnd"] == 169000
    assert ctx["price_band"] is None
    assert ctx["axes"] == {"T1": "cao", "T2": "ly_tinh", "T3": "nhin_la_biet", "T4": "thuong"}
    # has_footage/shop_owned = "no" trong CSV; chấp nhận giữ chuỗi gốc hoặc ép bool False
    assert ctx["has_footage"] in ("no", False)
    assert ctx["shop_owned"] in ("no", False)
    assert ctx["eval_profile_id"] == "dien_tu"
    assert ctx["eval_profile_status"] == "preset"


def test_J1_build_product_context_without_fastmoss_row() -> None:
    """Mục 4.6, quy tắc số liệu thiếu để null: không có dòng FastMoss → giá và danh mục cấp 3 nguồn = None."""
    prod = next(r for r in _rows("pilot_products.csv") if r["product_id"] == TARGET_PID)
    cp = _cp()
    prof = cp.load_category_profile("990728")
    ctx = cp.build_product_context(prod, None, prof, [], _cfg())
    assert ctx["price_min_vnd"] is None
    assert ctx["price_max_vnd"] is None
    assert ctx["product_category_l3_id"] is None
    assert ctx["price_band"] is None
