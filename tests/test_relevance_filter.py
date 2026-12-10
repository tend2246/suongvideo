"""RANK-02 (relevance class theo đường thu thập) và J4 lọc cứng (đặc tả mục 6.2, 6.3; D-021, D-022).

Dữ liệu thật: data/input/pilot_videos_fastmoss.csv qua collector.load_pilot_videos.
Tuổi video tính tay với now = 2026-12-10T12:00Z (epoch 1796904000):
- lớn nhất 89,81 ngày (7684318107594280212) → không video nào > 90 ngày (pilot giữ cả 100, D-021);
- 10 video ≤ 14 ngày (tuổi 2,30; 5,46; 11,10 ×3; 11,83; 12,02; 12,92 ×3), video thứ 11 đã 14,83 ngày
  → chế độ A với W_days = 14 giữ 10, loại 90 với lý do `age_gt_W`.
"""

from __future__ import annotations

import copy
import importlib
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
VIDEOS_CSV = ROOT / "data" / "input" / "pilot_videos_fastmoss.csv"
TARGET_PID = "1737346155651237176"
OTHER_PID = "1735193489607722441"  # K5 PT Store, sản phẩm tương đương do người dùng chọn (D-022)
NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
NOW_EPOCH = 1796904000
OBSERVED_AT = "2026-12-10T12:00:00Z"
DAY = 86400


def _mod(name: str) -> ModuleType:
    return importlib.import_module(name)


def _pairs() -> list[tuple[dict[str, Any], dict[str, Any]]]:
    return _mod("src.discovery.collector").load_pilot_videos(VIDEOS_CSV, TARGET_PID, OBSERVED_AT)


def _items() -> list[dict[str, Any]]:
    return [{"record": rec, "snapshot": snap} for rec, snap in _pairs()]


def _cfg() -> dict[str, Any]:
    return _mod("src.discovery.scoring_config").load_trend_scoring()


def _profile() -> dict[str, Any]:
    return _mod("src.discovery.category_profiler").load_category_profile("990728")


def _rec(**kw: Any) -> dict[str, Any]:
    """Record dựng cho test logic phân lớp (không phải dữ liệu nguồn)."""
    base: dict[str, Any] = {
        "video_id": "V_TEST",
        "product_ids": [],
        "is_equivalent": False,
        "source_paths": [],
        "category_id": None,
    }
    base.update(kw)
    return base


# ------------------------------------------------------------------ RANK-02 (mục 6.2)


def test_RANK_02_direct_match_when_product_ids_contain_target() -> None:
    """RANK-02, mục 6.2: product_ids chứa product_id đang xét (J2A) → direct_match."""
    rr = _mod("src.discovery.relevance_ranker")
    cls, _score = rr.classify_relevance(_rec(product_ids=[TARGET_PID], source_paths=["product"]), TARGET_PID)
    assert cls == "direct_match"


def test_RANK_02_equivalent_match_when_is_equivalent() -> None:
    """RANK-02, mục 6.2, D-022: video của sản phẩm tương đương (is_equivalent True) → equivalent_match."""
    rr = _mod("src.discovery.relevance_ranker")
    rec = _rec(product_ids=[OTHER_PID], is_equivalent=True, source_paths=["product"])
    cls, _score = rr.classify_relevance(rec, TARGET_PID)
    assert cls == "equivalent_match"


def test_RANK_02_category_match_from_j2b() -> None:
    """RANK-02, mục 6.2: video từ J2B (source_paths chứa "category") → category_match."""
    rr = _mod("src.discovery.relevance_ranker")
    rec = _rec(product_ids=["999"], source_paths=["category"], category_id="990728")
    cls, _score = rr.classify_relevance(rec, TARGET_PID)
    assert cls == "category_match"


def test_RANK_02_format_match_without_relevance_score() -> None:
    """RANK-02, mục 6.2: J2C/J2E khác danh mục, chưa có relevance_score → format_match, score None
    (không đoán điểm)."""
    rr = _mod("src.discovery.relevance_ranker")
    for path in ("keyword", "manual"):
        rec = _rec(product_ids=["999"], source_paths=[path], category_id="111111")
        assert rr.classify_relevance(rec, TARGET_PID) == ("format_match", None)


def test_RANK_02_irrelevant_when_low_relevance_score() -> None:
    """RANK-02, mục 6.2: J2C/J2E khác danh mục và relevance_score thấp hơn ngưỡng → irrelevant;
    điểm cao → format_match.

    Đặc tả 6.2/6.9 không cho giá trị ngưỡng; configs/trend_scoring.yaml chưa có khóa. Test truyền ngưỡng dựng
    `relevance.irrelevant_below = 0.5` để kiểm logic, không giả định giá trị thật."""
    rr = _mod("src.discovery.relevance_ranker")
    cfg = copy.deepcopy(_cfg())
    cfg["relevance"] = {"irrelevant_below": 0.5}
    low = _rec(product_ids=["999"], source_paths=["keyword"], category_id="111111", relevance_score=0.01)
    cls, score = rr.classify_relevance(low, TARGET_PID, cfg)
    assert cls == "irrelevant"
    assert score == 0.01
    high = _rec(product_ids=["999"], source_paths=["manual"], category_id="111111", relevance_score=0.95)
    assert rr.classify_relevance(high, TARGET_PID, cfg)[0] == "format_match"


def test_RANK_02_no_threshold_in_config_never_guesses_irrelevant() -> None:
    """RANK-02, quy tắc không hardcode ngưỡng: config chưa có ngưỡng irrelevant → không tự loại,
    trả format_match kèm score gốc."""
    rr = _mod("src.discovery.relevance_ranker")
    cfg = copy.deepcopy(_cfg())
    cfg.pop("relevance", None)
    low = _rec(product_ids=["999"], source_paths=["keyword"], category_id="111111", relevance_score=0.01)
    assert rr.classify_relevance(low, TARGET_PID, cfg) == ("format_match", 0.01)


def test_RANK_02_path_takes_precedence_over_score() -> None:
    """RANK-02, mục 6.2 "gán class theo đường thu thập trước, rồi mới dùng điểm": direct_match dù score thấp."""
    rr = _mod("src.discovery.relevance_ranker")
    rec = _rec(product_ids=[TARGET_PID], source_paths=["product", "keyword"], relevance_score=0.01)
    assert rr.classify_relevance(rec, TARGET_PID)[0] == "direct_match"


def test_RANK_02_pilot_videos_40_direct_60_equivalent() -> None:
    """RANK-02, D-022 trên CSV thật: 40 video của K50 → direct_match, 60 video của 6 sản phẩm khác
    → equivalent_match; không có lớp nào khác."""
    rr = _mod("src.discovery.relevance_ranker")
    classes = [rr.classify_relevance(rec, TARGET_PID)[0] for rec, _ in _pairs()]
    assert classes.count("direct_match") == 40
    assert classes.count("equivalent_match") == 60
    assert len(classes) == 100


# ------------------------------------------------------------------ J4 (mục 6.3)


def _log_by_id(log: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {e["video_id"]: e for e in log}


def test_J4_pilot_keeps_all_100() -> None:
    """Mục 6.3, D-021: chế độ pilot dùng W = j4_filter.pilot_age_days = 90; mọi video ≤ 89,81 ngày → giữ 100.
    CSV không có vùng → cảnh báo region_unknown, không loại; eval profile chưa có (T5) →
    cảnh báo product_gate_pending, không loại."""
    hf = _mod("src.discovery.hard_filter")
    kept, log = hf.hard_filter(_items(), mode="pilot", profile=_profile(), cfg_trend=_cfg(), now=NOW)
    assert len(kept) == 100
    assert len(log) == 100
    for e in log:
        assert e["kept"] is True
        assert e["reasons"] == []
        assert "region_unknown" in e["warnings"]
        assert "product_gate_pending" in e["warnings"]


def test_J4_mode_A_drops_older_than_W_days() -> None:
    """Mục 6.3 "tuổi ≤ W", 4.6 W_days = 14 của hồ sơ 990728: chế độ A giữ 10 video, loại 90 với age_gt_W."""
    hf = _mod("src.discovery.hard_filter")
    prof = _profile()
    assert prof["W_days"] == 14
    kept, log = hf.hard_filter(_items(), mode="A", profile=prof, cfg_trend=_cfg(), now=NOW)
    assert len(kept) == 10
    for item in kept:
        age_days = (NOW_EPOCH - item["record"]["posted_at"]) / DAY
        assert age_days <= 14
    dropped = [e for e in log if not e["kept"]]
    assert len(dropped) == 90
    assert all("age_gt_W" in e["reasons"] for e in dropped)


def test_J4_drops_video_without_product() -> None:
    """Mục 6.3 "có gắn sản phẩm": product_ids rỗng → loại, lý do no_product."""
    hf = _mod("src.discovery.hard_filter")
    items = _items()[:2]
    items[0] = copy.deepcopy(items[0])
    items[0]["record"]["product_ids"] = []
    vid = items[0]["record"]["video_id"]
    kept, log = hf.hard_filter(items, mode="pilot", profile=_profile(), cfg_trend=_cfg(), now=NOW)
    assert vid not in {k["record"]["video_id"] for k in kept}
    entry = _log_by_id(log)[vid]
    assert entry["kept"] is False
    assert "no_product" in entry["reasons"]
    assert len(kept) == 1


def test_J4_drops_slideshow_and_live_clip_keeps_unknown() -> None:
    """Mục 6.3 "không phải slideshow ảnh, không phải đoạn cắt livestream": cờ True → loại; None → không loại."""
    hf = _mod("src.discovery.hard_filter")
    items = copy.deepcopy(_items()[:3])
    items[0]["record"]["is_slideshow"] = True
    items[1]["record"]["is_live_clip"] = True
    items[2]["record"]["is_slideshow"] = None
    items[2]["record"]["is_live_clip"] = None
    kept, log = hf.hard_filter(items, mode="pilot", profile=_profile(), cfg_trend=_cfg(), now=NOW)
    by = _log_by_id(log)
    assert by[items[0]["record"]["video_id"]]["kept"] is False
    assert by[items[0]["record"]["video_id"]]["reasons"]
    assert by[items[1]["record"]["video_id"]]["kept"] is False
    assert by[items[1]["record"]["video_id"]]["reasons"]
    assert by[items[2]["record"]["video_id"]]["kept"] is True
    assert [k["record"]["video_id"] for k in kept] == [items[2]["record"]["video_id"]]


def test_J4_age_unknown_warns_not_drops() -> None:
    """Mục 6.3, quy tắc không đoán: posted_at None → cảnh báo age_unknown, không loại."""
    hf = _mod("src.discovery.hard_filter")
    items = copy.deepcopy(_items()[:1])
    items[0]["record"]["posted_at"] = None
    kept, log = hf.hard_filter(items, mode="A", profile=_profile(), cfg_trend=_cfg(), now=NOW)
    assert len(kept) == 1
    assert log[0]["kept"] is True
    assert "age_unknown" in log[0]["warnings"]


def test_J4_sales_data_rule() -> None:
    """Mục 6.3 "có số liệu doanh số hoặc có ≥ 2 lần đo view" (j4_filter.min_view_snapshots = 2):
    - gmv 0 (video 7684318107594280212 thật) → có số liệu, giữ;
    - gmv và units_sold None, 1 lần đo view → loại no_sales_data;
    - gmv và units_sold None, 2 lần đo view → giữ."""
    hf = _mod("src.discovery.hard_filter")
    by = {it["record"]["video_id"]: it for it in _items()}
    zero = copy.deepcopy(by["7684318107594280212"])
    assert zero["snapshot"]["gmv"] == 0
    no_sales_1 = copy.deepcopy(by["7691614911352343815"])
    no_sales_1["snapshot"]["gmv"] = None
    no_sales_1["snapshot"]["units_sold"] = None
    no_sales_2 = copy.deepcopy(by["7710975887725825300"])
    no_sales_2["snapshot"]["gmv"] = None
    no_sales_2["snapshot"]["units_sold"] = None
    kept, log = hf.hard_filter(
        [zero, no_sales_1, no_sales_2],
        mode="pilot",
        profile=_profile(),
        cfg_trend=_cfg(),
        now=NOW,
        n_view_snapshots={"7691614911352343815": 1, "7710975887725825300": 2},
    )
    lb = _log_by_id(log)
    assert lb["7684318107594280212"]["kept"] is True
    assert lb["7691614911352343815"]["kept"] is False
    assert "no_sales_data" in lb["7691614911352343815"]["reasons"]
    assert lb["7710975887725825300"]["kept"] is True
    assert {k["record"]["video_id"] for k in kept} == {"7684318107594280212", "7710975887725825300"}


def test_J4_region_vn_kept_other_region_dropped() -> None:
    """Mục 6.3 "vùng VN" (j4_filter.region): region "VN" giữ, không cảnh báo vùng; region khác → loại."""
    hf = _mod("src.discovery.hard_filter")
    items = copy.deepcopy(_items()[:2])
    items[0]["record"]["region"] = "VN"
    items[1]["record"]["region"] = "TH"
    kept, log = hf.hard_filter(items, mode="pilot", profile=_profile(), cfg_trend=_cfg(), now=NOW)
    lb = _log_by_id(log)
    vn, th = items[0]["record"]["video_id"], items[1]["record"]["video_id"]
    assert lb[vn]["kept"] is True
    assert "region_unknown" not in lb[vn]["warnings"]
    assert lb[th]["kept"] is False
    assert lb[th]["reasons"]
    assert len(kept) == 1


def test_J4_brand_official_not_dropped() -> None:
    """Mục 5.4, Q-008 chưa trả lời: is_brand_official chỉ là nhãn, J4 không loại 8 video brand official."""
    hf = _mod("src.discovery.hard_filter")
    items = [it for it in _items() if it["record"]["is_brand_official"] is True]
    assert len(items) == 8
    kept, _log = hf.hard_filter(items, mode="pilot", profile=_profile(), cfg_trend=_cfg(), now=NOW)
    assert len(kept) == 8
