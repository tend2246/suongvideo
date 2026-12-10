"""T2: adapter FastMoss – chuẩn hóa phản hồi, provider có cache và đếm credit, source probe.

Đặc tả: mục 5.2 (provider, khối fastmoss_mcp), 5.5 (metadata chuẩn hóa), 5.6 (snapshot),
5.9 (J2A kỳ 90 ngày, J2B bước 1 và 3), 21 nhóm 19 (`source probe`), 22.8–22.9 (credit).
Mã test mục 24: DISC-05, DISC-06, DISC-07, TREND-06, SRC-01.

Dữ liệu nguồn: phản hồi thật trong tests/fixtures/fastmoss/2026-12-10/ (chỉ đọc).
Không gọi FastMoss CLI thật: runner giả trả nội dung fixture. Mạng bị chặn ở conftest.
Module được import trong fixture để mỗi test fail riêng khi code chưa có.
"""

from __future__ import annotations

import copy
import csv
import importlib
import json
import subprocess
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests" / "fixtures" / "fastmoss" / "2026-12-10"
BUDGET_YAML = ROOT / "configs" / "budget.yaml"

F01_RANK = "01_product_rank_top_selling_VN_day_2026-12-09.json"
F02_DETAIL = "02_product_detail_info_1737844036294706622.json"
F03_LIST = "03_product_video_list_1737844036294706622_28d_gmv_top3.json"
F05_LIST_EMPTY = "05_product_video_list_1738815808165479478_28d_gmv.json"
F07_VDETAIL = "07_video_detail_analysis_7697260337912909077.json"
F08_SEARCH = "08_video_search_VN_cat24_28d_units_top2.json"

ENSURE_PID = "1737844036294706622"  # LON ENSURE GOLD HƯƠNG VANI 800G
EARPHONE_PID = "1738815808165479478"  # tai nghe, danh sách video 28 ngày rỗng (fixture 05)
OBSERVED_AT = "2026-12-10T08:00:00Z"
T0 = datetime(2026, 12, 10, 8, 0, tzinfo=UTC)


def load_fixture(name: str) -> Any:
    return json.loads((FIX / name).read_text(encoding="utf-8"))


# ---------------------------------------------------------------- fixture module (import muộn)


@pytest.fixture
def sources() -> ModuleType:
    return importlib.import_module("src.discovery.sources")


@pytest.fixture
def nz() -> ModuleType:
    return importlib.import_module("src.discovery.normalizer")


@pytest.fixture
def credits() -> ModuleType:
    return importlib.import_module("src.discovery.credits")


@pytest.fixture
def fm() -> ModuleType:
    return importlib.import_module("src.discovery.providers.fastmoss")


@pytest.fixture
def probe() -> ModuleType:
    return importlib.import_module("src.discovery.probe")


@pytest.fixture
def cfg(sources: ModuleType) -> dict[str, Any]:
    """Khối fastmoss_mcp thật trong configs/discovery_sources.yaml (copy sâu)."""
    return copy.deepcopy(sources.fastmoss_cfg())


@pytest.fixture
def budget_cfg() -> dict[str, Any]:
    data = yaml.safe_load(BUDGET_YAML.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def tool_name(cfg: dict[str, Any], key: str) -> str:
    """Tên tool thật đọc từ config (không hardcode trong test)."""
    return str(cfg["tools"][key]["tool"])


class FakeRunner:
    """Runner giả thay FastMoss CLI: ghi lại (tool, args), trả nội dung fixture theo tên tool."""

    def __init__(self, responses: dict[str, Any]) -> None:
        self.responses = responses
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def __call__(self, tool: str, args: dict[str, Any]) -> Any:
        self.calls.append((tool, dict(args)))
        resp = self.responses[tool]
        if callable(resp):
            resp = resp(args)
        return copy.deepcopy(resp)


class Clock:
    def __init__(self, start: datetime) -> None:
        self.t = start

    def __call__(self) -> datetime:
        return self.t


def balance_seq(values: list[int]) -> Callable[[], int]:
    """balance_reader giả: trả lần lượt các giá trị, hết thì giữ giá trị cuối."""
    seq = list(values)

    def read() -> int:
        return seq.pop(0) if len(seq) > 1 else seq[0]

    return read


def make_provider(
    fm: ModuleType,
    credits: ModuleType,
    cfg: dict[str, Any],
    budget_cfg: dict[str, Any],
    runner: FakeRunner,
    raw_dir: Path,
    *,
    balances: list[int] | None = None,
    clock: Clock | None = None,
) -> Any:
    ledger = credits.CreditLedger(cfg, budget_cfg)
    return fm.FastMossProvider(
        cfg,
        runner,
        raw_dir,
        ledger,
        balance_reader=balance_seq(balances) if balances else None,
        now=clock or Clock(T0),
        sleep=lambda _s: None,  # không chờ thật khi giãn cách theo rate_limit_per_min
    )


def by_vid(pairs: list[tuple[dict[str, Any], dict[str, Any]]]) -> dict[str, tuple[dict[str, Any], dict[str, Any]]]:
    return {rec["video_id"]: (rec, snap) for rec, snap in pairs}


# ================================================================ sources


def test_DISC_07_sources_config_block(sources: ModuleType) -> None:
    """Mục 5.2: load_sources() trả toàn bộ YAML; fastmoss_cfg() trả khối fastmoss_mcp."""
    allcfg = sources.load_sources()
    assert "fastmoss_mcp" in allcfg and "reference_fetcher" in allcfg
    cfg = sources.fastmoss_cfg()
    assert cfg["period_days_allowed"] == [7, 14, 28, 90]
    assert cfg["pilot_period_days"] == 90
    assert cfg["tools"]["product_video_list"]["tool"] == "product_video_list"


# ================================================================ ép kiểu (skill quy tắc 15)


def test_DISC_05_coerce_numbers_and_epoch(nz: ModuleType) -> None:
    """Mục 5.5, skill fastmoss-adapter quy tắc 15: số dạng chuỗi, mili giây, rỗng → None."""
    assert nz.to_int("0") == 0
    assert nz.to_int("65") == 65  # category_sales_rank "65" trong fixture 02
    assert nz.to_int(14478) == 14478
    assert nz.to_int(None) is None
    assert nz.to_int("") is None
    assert nz.to_float("700.0000") == pytest.approx(700.0)
    assert nz.to_float(8.5) == pytest.approx(8.5)
    assert nz.to_float(None) is None
    assert nz.to_float("") is None
    # published_at fixture 03 = 1794552146 (giây); dạng mili giây 1794552146000 > 10^12 → chia 1000
    assert nz.to_epoch_seconds(1794552146) == 1794552146
    assert nz.to_epoch_seconds(1794552146000) == 1794552146
    assert nz.to_epoch_seconds("1795519491") == 1795519491  # updated_at_ts fixture 07
    assert nz.to_epoch_seconds(None) is None


# ================================================================ DISC-05 giá


def test_DISC_05_parse_price_display(nz: ModuleType) -> None:
    """DISC-05, mục 5.5: price_display là chuẩn, đổi ra đồng (min, max)."""
    assert nz.parse_price_display("1.143.072 ₫") == (1143072, 1143072)  # fixture 01, 07
    assert nz.parse_price_display("₫1143072.00") == (1143072, 1143072)  # fixture 02 floor_price_display
    assert nz.parse_price_display("29.999 ₫  -  89.999 ₫") == (29999, 89999)  # fixture 08
    assert nz.parse_price_display("1.250.000 ₫  -  2.250.000 ₫") == (1250000, 2250000)  # fixture 01
    assert nz.parse_price_display("999.999 ₫") == (999999, 999999)  # fixture 01
    assert nz.parse_price_display(None) == (None, None)


def test_DISC_05_numeric_price_unit_per_tool(nz: ModuleType, cfg: dict[str, Any]) -> None:
    """DISC-05, mục 5.2 price_unit: product_detail_info theo đồng, các tool còn lại theo nghìn đồng."""
    # fixture 02: floor_price 1143072 (đồng) ×1
    assert nz.numeric_price_to_vnd(1143072, "product_detail_info", cfg) == pytest.approx(1143072)
    # fixture 08: current_price 30 (nghìn đồng) ×1000 = 30.000
    assert nz.numeric_price_to_vnd(30, "video_search", cfg) == pytest.approx(30000)
    # fixture 01: floor_price 798.89 ×1000 = 798.890
    assert nz.numeric_price_to_vnd(798.89, "product_rank_top_selling", cfg) == pytest.approx(798890)
    # fixture 07: current_price 1.14 ×1000 = 1.140 (xem test dưới: giá số ≥ 1 triệu bị hỏng ở nguồn)
    assert nz.numeric_price_to_vnd(1.14, "video_detail_analysis", cfg) == pytest.approx(1140)
    assert nz.numeric_price_to_vnd(None, "video_search", cfg) is None


def test_DISC_05_rank_price_matches_display(nz: ModuleType, cfg: dict[str, Any]) -> None:
    """DISC-05 với fixture 01 (product_rank_top_selling).

    Kiểm thật trong fixture: giá số là price_display đọc sai dấu chấm phân cách nghìn rồi làm tròn 2 số lẻ:
    - Giá < 1 triệu: "798.888 ₫" → 798.89 nghìn → 798.890 đ, lệch ≤ 5 đ (làm tròn 0,005 nghìn).
    - Giá ≥ 1 triệu: "1.143.072 ₫" → 1.14 (đọc thành 1,143 nghìn) → 1.140 đ, sai hẳn.
    Vì vậy giá chuẩn hóa phải lấy theo price_display.
    """
    resp = load_fixture(F01_RANK)
    products = {p["product_id"]: p for p in nz.normalize_rank_products(resp, cfg)}
    assert len(products) == 10
    for raw in resp["list"]:
        p = products[str(raw["product_id"])]
        lo, hi = nz.parse_price_display(raw["price_display"])
        assert (p["price_min_vnd"], p["price_max_vnd"]) == (lo, hi)
        assert lo is not None
        if lo < 1_000_000:
            num = nz.numeric_price_to_vnd(raw["floor_price"], "product_rank_top_selling", cfg)
            assert abs(num - lo) <= 5, raw["product_id"]

    # Ensure: floor_price 1.14 → 1.140 đ nhưng price_display 1.143.072 ₫
    assert products[ENSURE_PID]["price_min_vnd"] == 1143072
    assert products[ENSURE_PID]["price_max_vnd"] == 1143072
    # Tai nghe: ceiling_price = 0, floor_price 1.25; price_display "1.250.000 ₫  -  2.250.000 ₫"
    assert products[EARPHONE_PID]["price_min_vnd"] == 1250000
    assert products[EARPHONE_PID]["price_max_vnd"] == 2250000
    # Check List ô tô: ceiling_price 999 > floor_price 1.28; price_display "1.279.999 ₫"
    assert products["1737883992089134318"]["price_min_vnd"] == 1279999
    assert products["1737883992089134318"]["price_max_vnd"] == 1279999


def test_DISC_05_rank_product_fields(nz: ModuleType, cfg: dict[str, Any]) -> None:
    """Mục 5.5: ID dạng chuỗi, danh mục cấp 3, chỉ số kỳ của fixture 01 (sản phẩm Ensure, hạng 4)."""
    products = {p["product_id"]: p for p in nz.normalize_rank_products(load_fixture(F01_RANK), cfg)}
    p = products[ENSURE_PID]
    assert isinstance(p["product_id"], str)
    assert p["title"] == "LON ENSURE GOLD HƯƠNG VANI 800G"
    assert p["category_l3_id"] == "820624"
    assert p["category_l3_name"] == "Powdered Milk"
    assert p["commission_rate_percent"] == 0
    assert p["period_gmv"] == 3722930443
    assert p["period_units_sold"] == 3229


def test_DISC_05_product_detail_price_in_dong(nz: ModuleType, cfg: dict[str, Any]) -> None:
    """DISC-05 với fixture 02 (product_detail_info): giá theo đồng, khớp floor/ceiling_price_display."""
    d = nz.normalize_product_detail(load_fixture(F02_DETAIL), cfg)
    assert d["product_id"] == ENSURE_PID
    assert d["title"] == "LON ENSURE GOLD HƯƠNG VANI 800G"
    # floor_price_display "₫1143072.00" = floor_price 1143072 (đồng)
    assert d["price_min_vnd"] == 1143072
    assert d["price_max_vnd"] == 1143072
    assert (d["category_l1_id"], d["category_l2_id"], d["category_l3_id"]) == ("24", "809744", "820624")
    assert d["shop_id"] == "7494933176765089214"
    assert d["total_units_sold"] == 14478
    assert d["total_gmv"] == 17573358498
    assert d["orders"] is None  # Q-001: FastMoss không có số đơn


def test_DISC_05_video_search_linked_price(nz: ModuleType, cfg: dict[str, Any]) -> None:
    """DISC-05 với fixture 08 (video_search): giá sản phẩm gắn kèm theo price_display.

    current_price 30 (nghìn) → 30.000 đ, lệch 1 đ so với 29.999 ₫ (min của price_display).
    """
    pairs = by_vid(nz.normalize_video_search(load_fixture(F08_SEARCH), cfg, OBSERVED_AT))
    rec, _ = pairs["7708683912628718855"]
    assert rec["linked_prices"] == [{"price_min_vnd": 29999, "price_max_vnd": 89999}]
    num = nz.numeric_price_to_vnd(30, "video_search", cfg)
    assert abs(num - 29999) <= 5


def test_DISC_05_video_detail_linked_price(nz: ModuleType, cfg: dict[str, Any]) -> None:
    """DISC-05 với fixture 07 (video_detail_analysis): current_price 1.14 hỏng, giá lấy từ price_display."""
    rec, _ = nz.normalize_video_detail(load_fixture(F07_VDETAIL), cfg, OBSERVED_AT)
    assert rec["linked_prices"] == [{"price_min_vnd": 1143072, "price_max_vnd": 1143072}]


def test_DISC_05_product_video_list_has_no_price(nz: ModuleType, cfg: dict[str, Any]) -> None:
    """DISC-05 với fixture 03: product_video_list không trả giá → linked_prices rỗng, không bịa giá."""
    pairs = nz.normalize_product_video_list(load_fixture(F03_LIST), cfg, OBSERVED_AT)
    for rec, _ in pairs:
        assert rec["linked_prices"] == []


# ================================================================ DISC-06 hàng quà tặng


def _all_strings(obj: Any) -> list[str]:
    if isinstance(obj, str):
        return [obj]
    if isinstance(obj, dict):
        return [s for v in obj.values() for s in _all_strings(v)]
    if isinstance(obj, list):
        return [s for v in obj for s in _all_strings(v)]
    return []


def test_DISC_06_gift_rules_in_config(cfg: dict[str, Any]) -> None:
    """Mục 5.9 J2B bước 3: từ khóa và danh mục đọc từ cfg["gift_rules"], không hardcode."""
    strings = {s.lower() for s in _all_strings(cfg["gift_rules"])}
    for kw in ["quà tặng", "không bán", "thư cảm ơn", "tri ân"]:
        assert kw in strings
    assert "gifts & wrapping" in strings


def test_DISC_06_rank_fixture_flags_exactly_8(nz: ModuleType, cfg: dict[str, Any]) -> None:
    """DISC-06: fixture bảng xếp hạng ngày 10/12/2026 → đúng 8 sản phẩm nghi_qua_tang.

    Tính tay từ fixture 01:
    1736041611861002235 "QUÀ TẶNG KHÔNG BÁN"                       → True (từ khóa)
    1738227849494693751 "QUÀ TẶNG KHÔNG BÁN"                       → True (từ khóa)
    1738815808165479478 tai nghe, 0%, 1.250.000 (đuôi 0000)          → False
    1737844036294706622 Ensure, 0%, 1.143.072 (đuôi 3072)            → False
    1736368019482117486 "TẶNG TRI ÂN" (hoa hồng 8,5%)                → True (từ khóa "tri ân")
    1738165235958842657 "thư cảm ơn"                                 → True (từ khóa)
    1738835657210890128 "thư cảm ơn", danh mục Gifts & Wrapping      → True
    1737883992089134318 "Check List...", 0%, 1.279.999 (đuôi 9999)   → True (luật giá)
    1737956336268248961 "[Quà tặng]"                                 → True (từ khóa)
    1735805029101831718 "QUÀ TẶNG KHÔNG BÁN"                       → True (từ khóa)
    """
    products = nz.normalize_rank_products(load_fixture(F01_RANK), cfg)
    flagged = {p["product_id"] for p in products if p["nghi_qua_tang"] is True}
    not_flagged = {p["product_id"] for p in products if p["nghi_qua_tang"] is False}
    assert len(flagged) == 8
    assert not_flagged == {EARPHONE_PID, ENSURE_PID}


def _rank_raw(pid: str) -> dict[str, Any]:
    for p in load_fixture(F01_RANK)["list"]:
        if p["product_id"] == pid:
            return copy.deepcopy(p)
    raise KeyError(pid)


def test_DISC_06_gift_rule_price_needs_zero_commission(nz: ModuleType, cfg: dict[str, Any]) -> None:
    """Mục 5.9 J2B bước 3: luật giá đuôi 8888/9999 chỉ áp khi hoa hồng 0%.

    Sản phẩm thật 1737883992089134318 (0%, 1.279.999) → True.
    Bản dựng cho test logic: cùng sản phẩm, hoa hồng 5% → False (không có từ khóa, danh mục thường).
    """
    raw = _rank_raw("1737883992089134318")
    assert nz.is_gift_suspect(raw, cfg) is True
    raw["commission_rate_percent"] = 5
    assert nz.is_gift_suspect(raw, cfg) is False


def test_DISC_06_gift_rule_category_alone(nz: ModuleType, cfg: dict[str, Any]) -> None:
    """Mục 5.9: danh mục cấp 3 Gifts & Wrapping tự đủ để đánh dấu.

    Bản dựng cho test logic: sản phẩm 1738835657210890128 đổi tên trung tính, hoa hồng 10% → vẫn True.
    """
    raw = _rank_raw("1738835657210890128")
    raw["title"] = "Hộp giấy"
    raw["commission_rate_percent"] = 10
    assert nz.is_gift_suspect(raw, cfg) is True


def test_DISC_06_gift_keyword_case_insensitive(nz: ModuleType, cfg: dict[str, Any]) -> None:
    """Mục 5.9: từ khóa không phân biệt hoa thường; "TRI ÂN" in hoa vẫn khớp dù hoa hồng 8,5%."""
    raw = _rank_raw("1736368019482117486")
    assert raw["commission_rate_percent"] == 8.5
    assert nz.is_gift_suspect(raw, cfg) is True
    # Sản phẩm thật không có dấu hiệu
    assert nz.is_gift_suspect(_rank_raw(ENSURE_PID), cfg) is False


# ================================================================ video record + snapshot


def test_TREND_06_product_video_list_snapshot_nulls(nz: ModuleType, cfg: dict[str, Any]) -> None:
    """TREND-06, mục 5.5, 5.6: snapshot từ fixture 03; trường nguồn không có là None, không phải 0.

    Video 1 (7707542750127754502): window_gmv 944.353.828, window_units_sold 817, play 7.800.000,
    like 9.031, comment 13, share 483, is_ad true → ad_gmv = gmv. Không có saves, followers, updated_at_ts.
    """
    pairs = by_vid(nz.normalize_product_video_list(load_fixture(F03_LIST), cfg, OBSERVED_AT, raw_ref="raw/03.json"))
    assert list(pairs) == ["7707542750127754502", "7707540006432247041", "7715409538006011143"]
    _, s = pairs["7707542750127754502"]
    assert s["video_id"] == "7707542750127754502"
    assert s["observed_at"] == OBSERVED_AT
    assert s["window_days"] == 28
    assert s["gmv"] == 944353828
    assert s["units_sold"] == 817
    assert s["views"] == 7800000
    assert s["likes"] == 9031
    assert s["comments"] == 13
    assert s["shares"] == 483
    assert s["saves"] is None
    assert s["followers"] is None
    assert s["orders"] is None  # Q-001
    assert s["ad_flag"] is True
    assert s["ad_gmv"] == 944353828
    assert s["provider"] == "fastmoss_mcp"
    assert s["call_type"] == "list"
    assert s["raw_ref"] == "raw/03.json"
    assert s["source_updated_at"] is None


def test_TREND_06_zero_is_kept_and_ad_gmv_zero(nz: ModuleType, cfg: dict[str, Any]) -> None:
    """TREND-06: video 3 của fixture 03 có comment_count 0 (giữ 0, không thành None); is_ad false → ad_gmv 0."""
    pairs = by_vid(nz.normalize_product_video_list(load_fixture(F03_LIST), cfg, OBSERVED_AT))
    _, s = pairs["7715409538006011143"]
    assert s["comments"] == 0
    assert s["gmv"] == 5780342
    assert s["ad_flag"] is False
    assert s["ad_gmv"] == 0


def test_TREND_06_completeness(nz: ModuleType, cfg: dict[str, Any]) -> None:
    """TREND-06: completeness phản ánh đúng tỷ lệ trường có dữ liệu.

    Mặc định 8 trường gmv, units_sold, views, likes, comments, shares, saves, followers.
    - Fixture 03 (product_video_list): thiếu saves, followers → 6/8 = 0,75 (comments = 0 vẫn tính là có).
    - Fixture 08 (video_search): đủ 8/8 = 1,0.
    - Fixture 07 (video_detail_analysis): đủ 8/8 = 1,0.
    - fields = ["gmv", "saves"] với fixture 03 → 1/2 = 0,5.
    """
    for _, s in nz.normalize_product_video_list(load_fixture(F03_LIST), cfg, OBSERVED_AT):
        assert nz.completeness(s) == pytest.approx(0.75)
        assert nz.completeness(s) < 1
    _, s03 = nz.normalize_product_video_list(load_fixture(F03_LIST), cfg, OBSERVED_AT)[0]
    assert nz.completeness(s03, ["gmv", "saves"]) == pytest.approx(0.5)
    for _, s in nz.normalize_video_search(load_fixture(F08_SEARCH), cfg, OBSERVED_AT):
        assert nz.completeness(s) == pytest.approx(1.0)
    _, s07 = nz.normalize_video_detail(load_fixture(F07_VDETAIL), cfg, OBSERVED_AT)
    assert nz.completeness(s07) == pytest.approx(1.0)


def test_TREND_06_product_video_list_record(nz: ModuleType, cfg: dict[str, Any]) -> None:
    """Mục 5.5: video_record từ fixture 03 (video 1)."""
    pairs = by_vid(nz.normalize_product_video_list(load_fixture(F03_LIST), cfg, OBSERVED_AT))
    r, _ = pairs["7707542750127754502"]
    assert r["video_id"] == "7707542750127754502"
    assert r["canonical_url"] == "https://www.tiktok.com/@abbott.ensuregold.vn/video/7707542750127754502"
    assert r["provider_name"] == "fastmoss_mcp"
    assert r["creator_id"] == "7155362822413845506"
    assert r["follower_count"] is None
    assert r["product_ids"] == [ENSURE_PID]
    assert r["duration_sec"] == 6
    assert r["posted_at"] == 1794552146
    assert r["region"] == "VN"
    assert r["is_ad"] is True
    assert r["source_updated_at"] is None
    assert r["source_paths"] == ["product"]
    assert r["media_rights_status"] == "reference_only"
    assert r["download_status"] == "none"
    assert r["caption"].startswith("VÌ SAO NHỮNG VẬN ĐỘNG")
    tags = {t.lower() for t in r["hashtags"]}
    assert {"ensuregold", "congthuctacdongkep", "tangcuongsuckhoe", "vuisongmoingay"} <= tags
    assert all(not t.startswith("#") for t in r["hashtags"])


def test_TREND_06_video_search_record_and_snapshot(nz: ModuleType, cfg: dict[str, Any]) -> None:
    """Mục 5.5, 5.6, J2B bước 1: fixture 08 (video_search), video 1.

    gmv/units lấy từ commerce_metrics của video (220.846.190 / 6.830), không lấy của linked_products
    (229.995.885 / 7.135). saves = favorite_count 370, followers = follower_count 712.011.
    """
    pairs = by_vid(nz.normalize_video_search(load_fixture(F08_SEARCH), cfg, OBSERVED_AT))
    r, s = pairs["7708683912628718855"]
    assert r["canonical_url"] == "https://www.tiktok.com/@vodoanduybest7530/video/7708683912628718855"
    assert r["creator_id"] == "7335264043839603714"
    assert r["follower_count"] == 712011
    assert r["product_ids"] == ["1733996674084144480"]
    assert r["duration_sec"] == 39
    assert r["posted_at"] == 1794817849
    assert r["source_paths"] == ["category"]
    assert r["is_ad"] is True
    assert s["gmv"] == 220846190
    assert s["units_sold"] == 6830
    assert s["views"] == 2500000
    assert s["likes"] == 5609
    assert s["comments"] == 73
    assert s["shares"] == 1521
    assert s["saves"] == 370
    assert s["followers"] == 712011
    assert s["orders"] is None
    assert s["ad_gmv"] == 220846190
    assert s["call_type"] == "rank"

    r2, s2 = pairs["7711010958101056820"]
    assert {t.lower() for t in r2["hashtags"]} == {"hoanganhpanda", "learnontiktok", "ancungtiktok"}
    assert s2["ad_flag"] is False
    assert s2["ad_gmv"] == 0
    # video_search không có shop_id → is_brand_official chưa xác định (None), không ghi False
    assert r2["is_brand_official"] is None


def test_TREND_06_video_search_category_filter(nz: ModuleType, cfg: dict[str, Any]) -> None:
    """Mục 5.9 J2B bước 1 (G28): chỉ giữ video có linked_products thuộc danh mục.

    Cả hai video fixture 08 gắn sản phẩm category_id 24 → giữ 2 với "24"; danh mục khác → 0.
    """
    resp = load_fixture(F08_SEARCH)
    assert len(nz.normalize_video_search(resp, cfg, OBSERVED_AT, category_id="24")) == 2
    assert nz.normalize_video_search(resp, cfg, OBSERVED_AT, category_id="820624") == []


def test_TREND_06_video_detail_record_and_snapshot(nz: ModuleType, cfg: dict[str, Any]) -> None:
    """Mục 5.5, 5.6: fixture 07 (video_detail_analysis); source_updated_at = updated_at_ts (G5)."""
    r, s = nz.normalize_video_detail(load_fixture(F07_VDETAIL), cfg, OBSERVED_AT, raw_ref="raw/07.json")
    assert r["video_id"] == "7697260337912909077"
    assert r["canonical_url"] == "https://www.tiktok.com/@vandaily0204/video/7697260337912909077"
    assert r["creator_id"] == "7408545723468137477"
    assert r["follower_count"] == 122470
    assert r["product_ids"] == [ENSURE_PID]
    assert r["duration_sec"] == 38
    assert r["posted_at"] == 1792158084
    assert r["source_updated_at"] == 1795519491
    # mục 5.5: source_paths chỉ gồm product | category | keyword | carrier | manual; chi tiết không thêm đường
    assert r["source_paths"] == []
    assert r["is_ad"] is True
    assert s["gmv"] == 33885831  # linked_products.summary.video_attributed_gmv
    assert s["units_sold"] == 28
    assert s["views"] == 224400
    assert s["likes"] == 561
    assert s["comments"] == 41
    assert s["shares"] == 27
    assert s["saves"] == 91  # favorite_count
    assert s["followers"] == 122470
    assert s["orders"] is None
    assert s["source_updated_at"] == 1795519491
    assert s["call_type"] == "detail"
    assert s["raw_ref"] == "raw/07.json"


def test_DISC_07_window_gmv_equals_detail_gmv(nz: ModuleType, cfg: dict[str, Any]) -> None:
    """D-017 (Q-003): window_gmv kỳ 90 ngày của video 7697260337912909077 trong video_lists_summary.csv
    (33.885.831) bằng gmv chuẩn hóa từ video_detail_analysis (fixture 07)."""
    with (FIX / "video_lists_summary.csv").open(encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r["window_days"] == "90" and r["video_id"] == "7697260337912909077"]
    assert len(rows) == 1
    _, s = nz.normalize_video_detail(load_fixture(F07_VDETAIL), cfg, OBSERVED_AT)
    assert s["gmv"] == int(rows[0]["window_gmv"])


# ---------------------------------------------------------------- is_brand_official


def test_TREND_06_brand_official_by_shop_name_token(nz: ModuleType, cfg: dict[str, Any]) -> None:
    """Mục 5.4 (biến thể pilot), 5.5: is_brand_official.

    Fixture 03 + tên shop từ fixture 02 "Gian Hàng Ensure Chính Hãng":
    - abbott.ensuregold.vn chứa token "ensure" → True (2 video đầu).
    - taphoanhamoday không chứa token nào → False.
    """
    shop_name = load_fixture(F02_DETAIL)["shop"]["shop_name"]
    pairs = by_vid(nz.normalize_product_video_list(load_fixture(F03_LIST), cfg, OBSERVED_AT, shop_name=shop_name))
    assert pairs["7707542750127754502"][0]["is_brand_official"] is True
    assert pairs["7707540006432247041"][0]["is_brand_official"] is True
    assert pairs["7715409538006011143"][0]["is_brand_official"] is False


def test_TREND_06_brand_official_rules(nz: ModuleType, cfg: dict[str, Any]) -> None:
    """Mục 5.5: luật nhận diện is_brand_official; từ chung đọc từ cfg["brand_official"]["stopwords"].

    - Fixture 07: creator vandaily0204, uid 7408545723468137477 ≠ seller_id 7494933176765089214 → False.
    - Dựng cho test logic: creator_uid trùng shop_id → True.
    - Dựng cho test logic: handle "chinhhang.gianhang" chỉ chứa từ chung ("chinh", "hang", "gian") → False.
    """
    shop_id = "7494933176765089214"
    shop_name = "Gian Hàng Ensure Chính Hãng"
    assert (
        nz.is_brand_official(
            creator_uid="7408545723468137477",
            creator_handle="vandaily0204",
            shop_id=shop_id,
            shop_name=shop_name,
            cfg=cfg,
        )
        is False
    )
    assert (
        nz.is_brand_official(creator_uid=shop_id, creator_handle="bat_ky", shop_id=shop_id, shop_name=None, cfg=cfg)
        is True
    )
    stop = {s.lower() for s in cfg["brand_official"]["stopwords"]}
    assert {"gian", "hang", "chinh"} <= stop
    assert (
        nz.is_brand_official(
            creator_uid="1", creator_handle="chinhhang.gianhang", shop_id=shop_id, shop_name=shop_name, cfg=cfg
        )
        is False
    )


# ================================================================ provider: cache, credit, kỳ


def _responses(cfg: dict[str, Any], **overrides: Any) -> dict[str, Any]:
    base = {
        tool_name(cfg, "product_detail"): load_fixture(F02_DETAIL),
        tool_name(cfg, "product_video_list"): load_fixture(F03_LIST),
        tool_name(cfg, "product_rank"): load_fixture(F01_RANK),
        tool_name(cfg, "video_search"): load_fixture(F08_SEARCH),
        tool_name(cfg, "video_detail"): load_fixture(F07_VDETAIL),
    }
    for key, value in overrides.items():
        base[tool_name(cfg, key)] = value
    return base


def test_DISC_07_list_product_videos_uses_period_90(
    fm: ModuleType, credits: ModuleType, cfg: dict[str, Any], budget_cfg: dict[str, Any], tmp_path: Path
) -> None:
    """DISC-07, mục 5.4, 5.9 J2A: J2A pilot gọi product_video_list với time_range_days = 90."""
    runner = FakeRunner(_responses(cfg))
    prov = make_provider(fm, credits, cfg, budget_cfg, runner, tmp_path / "raw")
    resp, raw_path = prov.list_product_videos(ENSURE_PID, cfg["pilot_period_days"])
    assert resp == load_fixture(F03_LIST)
    assert Path(raw_path).exists()
    assert len(runner.calls) == 1
    tool, args = runner.calls[0]
    assert tool == tool_name(cfg, "product_video_list")
    assert args["product_id"] == ENSURE_PID
    assert args["time_range_days"] == 90
    assert args["page"] == 1
    assert args["pagesize"] == cfg["page_size_max"]


def test_DISC_07_round_period(
    fm: ModuleType, credits: ModuleType, cfg: dict[str, Any], budget_cfg: dict[str, Any], tmp_path: Path
) -> None:
    """DISC-07, mục 5.9 J2A bước 1: kỳ làm tròn lên mức gần nhất trong [7, 14, 28, 90]; -1, 0 → ValueError."""
    prov = make_provider(fm, credits, cfg, budget_cfg, FakeRunner({}), tmp_path / "raw")
    assert prov.round_period(30) == 90
    assert prov.round_period(20) == 28
    assert prov.round_period(7) == 7
    assert prov.round_period(1) == 7
    assert prov.round_period(28) == 28
    assert prov.round_period(365) == 90
    for bad in (-1, 0):
        with pytest.raises(ValueError):
            prov.round_period(bad)


def test_DISC_07_cumulative_period_rejected_without_call(
    fm: ModuleType, credits: ModuleType, cfg: dict[str, Any], budget_cfg: dict[str, Any], tmp_path: Path
) -> None:
    """Fixture 04: time_range_days = -1 trả rỗng nhưng có thể tốn credit → adapter từ chối trước khi gọi."""
    runner = FakeRunner(_responses(cfg))
    prov = make_provider(fm, credits, cfg, budget_cfg, runner, tmp_path / "raw")
    with pytest.raises(ValueError):
        prov.list_product_videos(ENSURE_PID, -1)
    assert runner.calls == []


def test_DISC_07_raw_response_saved_with_meta(
    fm: ModuleType, credits: ModuleType, cfg: dict[str, Any], budget_cfg: dict[str, Any], tmp_path: Path
) -> None:
    """Mục 5.5 source_payload_path, skill quy tắc 5: phản hồi thô lưu kèm meta tool, args, called_at, credit."""
    raw_dir = tmp_path / "raw"
    runner = FakeRunner(_responses(cfg))
    prov = make_provider(fm, credits, cfg, budget_cfg, runner, raw_dir)
    resp, raw_path = prov.product_detail(ENSURE_PID)
    assert resp == load_fixture(F02_DETAIL)
    p = Path(raw_path)
    assert p.exists() and raw_dir in p.parents
    saved = json.loads(p.read_text(encoding="utf-8"))
    assert saved["response"] == load_fixture(F02_DETAIL)
    meta = saved["meta"]
    assert meta["tool"] == tool_name(cfg, "product_detail")
    assert meta["args"]["product_id"] == ENSURE_PID
    assert meta["called_at"]
    assert meta["credit"] == cfg["tools"]["product_detail"]["credit"]  # 1


def test_DISC_07_cache_within_update_interval(
    fm: ModuleType, credits: ModuleType, cfg: dict[str, Any], budget_cfg: dict[str, Any], tmp_path: Path
) -> None:
    """Mục 5.6 quy tắc 3, skill quy tắc 6: không gọi lại cùng tool + tham số trong update_interval_hours (24).

    - Lần 1: gọi runner, ghi 1 credit.
    - Lần 2 sau 1 giờ: đọc phản hồi thô đã lưu, 0 credit.
    - Lần 3 sau 25 giờ (> 24): gọi lại, tổng 2 credit.
    """
    clock = Clock(T0)
    runner = FakeRunner(_responses(cfg))
    prov = make_provider(fm, credits, cfg, budget_cfg, runner, tmp_path / "raw", clock=clock)
    r1, _ = prov.get_video_detail("7697260337912909077")
    clock.t = T0 + timedelta(hours=1)
    r2, _ = prov.get_video_detail("7697260337912909077")
    assert r2 == r1
    assert len(runner.calls) == 1
    assert prov.ledger.total == 1
    clock.t = T0 + timedelta(hours=cfg["update_interval_hours"] + 1)
    prov.get_video_detail("7697260337912909077")
    assert len(runner.calls) == 2
    assert prov.ledger.total == 2


def test_DISC_07_cache_survives_new_provider(
    fm: ModuleType, credits: ModuleType, cfg: dict[str, Any], budget_cfg: dict[str, Any], tmp_path: Path
) -> None:
    """Skill quy tắc 5: đọc lại phản hồi thô đã lưu, không gọi lại (provider mới cùng raw_dir)."""
    raw_dir = tmp_path / "raw"
    runner1 = FakeRunner(_responses(cfg))
    make_provider(fm, credits, cfg, budget_cfg, runner1, raw_dir).product_detail(ENSURE_PID)
    runner2 = FakeRunner(_responses(cfg))
    prov2 = make_provider(fm, credits, cfg, budget_cfg, runner2, raw_dir, clock=Clock(T0 + timedelta(hours=2)))
    resp, _ = prov2.product_detail(ENSURE_PID)
    assert resp == load_fixture(F02_DETAIL)
    assert runner2.calls == []
    assert prov2.ledger.total == 0


def test_DISC_07_different_args_not_cached(
    fm: ModuleType, credits: ModuleType, cfg: dict[str, Any], budget_cfg: dict[str, Any], tmp_path: Path
) -> None:
    """Cache theo tool + tham số: kỳ 28 và kỳ 90 là hai lệnh khác nhau."""
    runner = FakeRunner(_responses(cfg))
    prov = make_provider(fm, credits, cfg, budget_cfg, runner, tmp_path / "raw")
    prov.list_product_videos(ENSURE_PID, 28)
    prov.list_product_videos(ENSURE_PID, 90)
    assert [a["time_range_days"] for _, a in runner.calls] == [28, 90]


def test_TREND_05_provider_checks_credit_before_call(
    fm: ModuleType, credits: ModuleType, cfg: dict[str, Any], budget_cfg: dict[str, Any], tmp_path: Path
) -> None:
    """Mục 22.12, skill cost-guard quy tắc 3: ước tính vượt max_credits_per_run → dừng, không gọi runner."""
    cfg["max_credits_per_run"] = 0
    runner = FakeRunner(_responses(cfg))
    prov = make_provider(fm, credits, cfg, budget_cfg, runner, tmp_path / "raw")
    with pytest.raises(credits.CreditLimitExceeded):
        prov.product_detail(ENSURE_PID)
    assert runner.calls == []
    assert prov.ledger.total == 0
    assert not list(tmp_path.glob("raw/**/*.json"))


def test_TREND_05_empty_list_records_zero_credit(
    fm: ModuleType, credits: ModuleType, cfg: dict[str, Any], budget_cfg: dict[str, Any], tmp_path: Path
) -> None:
    """Mục 22.8, zero_result_free: fixture 05 (danh sách rỗng) ghi 0 credit; lệnh có dữ liệu ghi 1."""
    responses = _responses(cfg, product_video_list=lambda a: load_fixture(F05_LIST_EMPTY))
    runner = FakeRunner(responses)
    prov = make_provider(fm, credits, cfg, budget_cfg, runner, tmp_path / "raw")
    prov.list_product_videos(EARPHONE_PID, 28)
    assert prov.ledger.total == 0
    prov.product_detail(ENSURE_PID)
    assert prov.ledger.total == 1
    assert len(runner.calls) == 2


def test_DISC_07_rank_and_search_methods(
    fm: ModuleType, credits: ModuleType, cfg: dict[str, Any], budget_cfg: dict[str, Any], tmp_path: Path
) -> None:
    """Mục 5.2: rank_products_by_category → product_rank_top_selling; rank_videos_by_category → video_search;
    get_video_detail → video_detail_analysis. Tên tool đọc từ config."""
    runner = FakeRunner(_responses(cfg))
    prov = make_provider(fm, credits, cfg, budget_cfg, runner, tmp_path / "raw")
    resp, _ = prov.rank_products_by_category("24", "VN", "2026-12-09")
    assert resp == load_fixture(F01_RANK)
    resp, _ = prov.rank_videos_by_category("24", "VN", 28)
    assert resp == load_fixture(F08_SEARCH)
    resp, _ = prov.get_video_detail("7697260337912909077")
    assert resp == load_fixture(F07_VDETAIL)
    tools = [t for t, _ in runner.calls]
    assert tools == [tool_name(cfg, "product_rank"), tool_name(cfg, "video_search"), tool_name(cfg, "video_detail")]
    assert runner.calls[2][1]["video_id"] == "7697260337912909077"
    assert prov.ledger.total == 3


def test_TREND_05_credit_balance_reader(
    fm: ModuleType, credits: ModuleType, cfg: dict[str, Any], budget_cfg: dict[str, Any], tmp_path: Path
) -> None:
    """Mục 5.2 credit_balance(): đọc qua balance_reader (0 credit); không có reader → None."""
    prov = make_provider(fm, credits, cfg, budget_cfg, FakeRunner({}), tmp_path / "raw", balances=[91])
    assert prov.credit_balance() == 91
    prov2 = make_provider(fm, credits, cfg, budget_cfg, FakeRunner({}), tmp_path / "raw2")
    assert prov2.credit_balance() is None


# ================================================================ SRC-01 source probe


def _tool_matches(cfg: dict[str, Any], value: str, key: str) -> bool:
    """Báo cáo probe có thể ghi khóa config hoặc tên tool thật."""
    return value in (key, tool_name(cfg, key))


def test_SRC_01_probe_saves_raw_and_reconciles(
    fm: ModuleType,
    credits: ModuleType,
    probe: ModuleType,
    cfg: dict[str, Any],
    budget_cfg: dict[str, Any],
    tmp_path: Path,
) -> None:
    """SRC-01, mục 21 nhóm 19: probe gọi product_detail → product_video_list (kỳ 90) → video_detail × 3.

    Runner giả: chi tiết video luôn trả fixture 07 (đủ cho kiểm luồng). 5 lệnh có dữ liệu × 1 credit = 5.
    Số dư giả 100 → 95: observed 5, recorded 5, diff 0 → ok.
    """
    out = tmp_path / "probe"
    runner = FakeRunner(_responses(cfg))
    prov = make_provider(fm, credits, cfg, budget_cfg, runner, out / "raw", balances=[100, 95])
    report = probe.run_probe(prov, ENSURE_PID, 3, out)

    calls = report["calls"]
    assert len(calls) == 5
    assert _tool_matches(cfg, calls[0]["tool"], "product_detail")
    assert _tool_matches(cfg, calls[1]["tool"], "product_video_list")
    assert all(_tool_matches(cfg, c["tool"], "video_detail") for c in calls[2:])
    assert calls[1]["args"]["time_range_days"] == 90
    # 3 video đầu của fixture 03, đúng thứ tự
    assert [c["args"]["video_id"] for c in calls[2:]] == [
        "7707542750127754502",
        "7707540006432247041",
        "7715409538006011143",
    ]
    for c in calls:
        assert c["empty"] is False
        assert c["credit_recorded"] == 1
        assert Path(c["raw_path"]).exists()
    assert report["credits_before"] == 100
    assert report["credits_after"] == 95
    assert report["credits_recorded"] == 5
    assert report["reconcile"]["ok"] is True
    saved = json.loads((out / "probe_report.json").read_text(encoding="utf-8"))
    assert saved["credits_recorded"] == 5


def test_SRC_01_probe_empty_list_zero_credit(
    fm: ModuleType,
    credits: ModuleType,
    probe: ModuleType,
    cfg: dict[str, Any],
    budget_cfg: dict[str, Any],
    tmp_path: Path,
) -> None:
    """SRC-01: lệnh rỗng ghi 0 credit. Danh sách video rỗng (fixture 05) → không gọi chi tiết video.

    Dựng cho test logic: product_detail trả fixture 02 (sản phẩm khác) vì không có fixture chi tiết tai nghe.
    Ghi nhận: 1 (chi tiết) + 0 (danh sách rỗng) = 1. Số dư giả 100 → 99 → diff 0.
    """
    out = tmp_path / "probe"
    runner = FakeRunner(_responses(cfg, product_video_list=load_fixture(F05_LIST_EMPTY)))
    prov = make_provider(fm, credits, cfg, budget_cfg, runner, out / "raw", balances=[100, 99])
    report = probe.run_probe(prov, EARPHONE_PID, 3, out)
    calls = report["calls"]
    assert len(calls) == 2
    assert calls[1]["empty"] is True
    assert calls[1]["credit_recorded"] == 0
    assert Path(calls[1]["raw_path"]).exists()
    assert report["credits_recorded"] == 1
    assert report["reconcile"]["ok"] is True
    assert (out / "probe_report.json").exists()


def test_SRC_01_probe_fewer_videos_than_requested(
    fm: ModuleType,
    credits: ModuleType,
    probe: ModuleType,
    cfg: dict[str, Any],
    budget_cfg: dict[str, Any],
    tmp_path: Path,
) -> None:
    """SRC-01: yêu cầu 5 video nhưng fixture 03 chỉ có 3 bản ghi → 3 lệnh chi tiết (tổng 5 lệnh)."""
    out = tmp_path / "probe"
    runner = FakeRunner(_responses(cfg))
    prov = make_provider(fm, credits, cfg, budget_cfg, runner, out / "raw", balances=[100, 95])
    report = probe.run_probe(prov, ENSURE_PID, 5, out)
    assert len(report["calls"]) == 5
    assert report["credits_recorded"] == 5


def test_SRC_01_cli_probe_without_live_does_not_call(
    fm: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """SRC-01, mục 21 nhóm 19, quy tắc dry-run mặc định: không có --live chỉ in kế hoạch và ước tính credit.

    Runner mặc định của module (`cli_runner`) và subprocess bị thay bằng hàm báo lỗi để chắc không gọi CLI.
    """

    def boom(*_a: Any, **_k: Any) -> Any:
        raise AssertionError("không được gọi FastMoss khi không có --live")

    monkeypatch.setattr(fm, "cli_runner", boom)
    monkeypatch.setattr(subprocess, "run", boom)
    monkeypatch.setattr(subprocess, "Popen", boom)
    orchestrator = importlib.import_module("src.orchestrator")
    out = tmp_path / "probe"
    code = orchestrator.main(
        [
            "source",
            "probe",
            "--provider",
            "fastmoss_mcp",
            "--product-id",
            ENSURE_PID,
            "--videos",
            "3",
            "--out",
            str(out),
        ]
    )
    assert code == 0
    printed = capsys.readouterr().out
    assert "ước tính" in printed.lower()
    assert not (out / "probe_report.json").exists()


def test_SRC_01_cli_live_blocked_without_terms_review(
    fm: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """Mục 5.1: `terms_reviewed_at` bắt buộc điền trước khi bật nguồn → `--live` dừng, không gọi CLI."""

    def boom(*_a: Any, **_k: Any) -> Any:
        raise AssertionError("không được gọi FastMoss")

    monkeypatch.setattr(fm, "cli_runner", boom)
    monkeypatch.setattr(fm, "whoami_balance", boom)
    monkeypatch.setattr(subprocess, "run", boom)
    src_cli = importlib.import_module("src.discovery.cli")
    real = src_cli.fastmoss_cfg

    def cfg_no_terms() -> dict[str, Any]:
        c = copy.deepcopy(real())
        c["terms_reviewed_at"] = None
        return c

    monkeypatch.setattr(src_cli, "fastmoss_cfg", cfg_no_terms)
    orchestrator = importlib.import_module("src.orchestrator")
    code = orchestrator.main(["source", "probe", "--product-id", ENSURE_PID, "--out", str(tmp_path), "--live"])
    assert code == 2
    assert "terms_reviewed_at" in capsys.readouterr().out


def test_DISC_07_build_payload_nested_per_schema(fm: ModuleType, cfg: dict[str, Any]) -> None:
    """Tham số phẳng → payload lồng theo cfg["args"] (schema MCP: filter.*, orderby, page, pagesize)."""
    payload = fm.build_payload(
        cfg,
        "product_video_list",
        {"product_id": ENSURE_PID, "time_range_days": 90, "orderby": [{"field": "gmv"}], "page": 1, "pagesize": 10},
    )
    assert payload == {
        "filter": {"product_id": ENSURE_PID, "time_range_days": 90},
        "orderby": [{"field": "gmv"}],
        "page": 1,
        "pagesize": 10,
    }
    assert fm.build_payload(cfg, "video_detail", {"video_id": "1"}) == {"filter": {"video_id": "1"}}


def test_TREND_05_retry_records_failed_attempt(
    fm: ModuleType, credits: ModuleType, cfg: dict[str, Any], budget_cfg: dict[str, Any], tmp_path: Path
) -> None:
    """Mục 5.9 lỗi & fallback + cost guard: lần thử lỗi vẫn ghi credit (thận trọng); thử lại sau backoff.

    Dữ liệu dựng cho test logic: lần 1 runner báo lỗi, lần 2 trả fixture 02 → ghi 1 (lỗi) + 1 = 2 credit.
    """
    attempts: list[int] = []

    def flaky(_args: dict[str, Any]) -> Any:
        attempts.append(1)
        if len(attempts) == 1:
            raise fm.FastMossError("lỗi tạm")
        return load_fixture(F02_DETAIL)

    runner = FakeRunner(_responses(cfg, product_detail=flaky))
    ledger = credits.CreditLedger(cfg, budget_cfg)
    slept: list[float] = []
    prov = fm.FastMossProvider(cfg, runner, tmp_path / "raw", ledger, now=Clock(T0), sleep=slept.append)
    resp, _ = prov.product_detail(ENSURE_PID)
    assert resp == load_fixture(F02_DETAIL)
    assert len(attempts) == 2
    assert slept[0] == 1.0  # backoff lần 1; phần sau là giãn cách theo rate_limit_per_min
    assert all(0 < x <= 60 / cfg["rate_limit_per_min"] for x in slept[1:])
    assert ledger.total == 2
    assert [e["failed"] for e in ledger.entries] == [True, False]
