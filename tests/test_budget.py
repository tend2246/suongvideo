"""T2: bộ đếm credit FastMoss (cost guard) và đối soát số dư.

Đặc tả: mục 22.8 (giá credit theo lệnh, credit đo 10/12/2026), 22.9, 22.12 (ngân sách ngày, ngưỡng 110%),
5.9 J0. Mã test mục 24: TREND-05.

Số liệu đối soát lấy từ báo cáo thử thật scripts/fastmoss_trial/out/2026-12-10/report.md mục 1–2:
14 lệnh, trừ 9 credit, số dư đợt 1 từ 100 còn 91.
Module được import trong fixture để mỗi test fail riêng khi code chưa có.
"""

from __future__ import annotations

import copy
import importlib
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
BUDGET_YAML = ROOT / "configs" / "budget.yaml"


@pytest.fixture
def credits() -> ModuleType:
    return importlib.import_module("src.discovery.credits")


@pytest.fixture
def cfg() -> dict[str, Any]:
    sources = importlib.import_module("src.discovery.sources")
    return copy.deepcopy(sources.fastmoss_cfg())


@pytest.fixture
def budget_cfg() -> dict[str, Any]:
    data = yaml.safe_load(BUDGET_YAML.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


@pytest.fixture
def ledger(credits: ModuleType, cfg: dict[str, Any], budget_cfg: dict[str, Any]) -> Any:
    return credits.CreditLedger(cfg, budget_cfg)


# Nhật ký 14 lệnh của báo cáo thử 10/12/2026 (mục 1): (khóa tool trong config, tham số chính, rỗng?)
TRIAL_LOG: list[tuple[str, dict[str, Any], bool]] = [
    ("product_rank", {"region": "VN", "date": "2026-12-09"}, False),  # 1
    ("product_detail", {"product_id": "1737844036294706622"}, False),  # 2
    ("product_video_list", {"product_id": "1737844036294706622", "time_range_days": 28}, False),  # 3
    ("product_video_list", {"product_id": "1737844036294706622", "time_range_days": -1}, True),  # 4 rỗng
    ("product_video_list", {"product_id": "1737844036294706622", "time_range_days": 90}, False),  # 5
    ("video_script", {"video_id": "7697260337912909077"}, True),  # 6 rỗng
    ("video_script", {"video_id": "7701304813820136722"}, True),  # 7 rỗng
    ("video_script", {"video_id": "7712067446730919176"}, True),  # 8 rỗng
    ("video_detail", {"video_id": "7697260337912909077"}, False),  # 9
    ("product_video_list", {"product_id": "1738815808165479478", "time_range_days": 28}, True),  # 10 rỗng
    ("video_search", {"region": "VN", "product_category_id": "24"}, False),  # 11
    ("video_script", {"video_id": "7711010958101056820"}, True),  # 12 rỗng
    ("video_search", {"region": "US", "product_category_id": "24"}, False),  # 13
    ("video_script", {"video_id": "7710815007264591118"}, True),  # 14 rỗng
]


def test_TREND_05_credit_of_from_config(ledger: Any, cfg: dict[str, Any]) -> None:
    """Mục 22.8, skill fastmoss-adapter quy tắc 2: credit từng tool đọc từ config, không hardcode."""
    for key, spec in cfg["tools"].items():
        assert ledger.credit_of(key) == spec["credit"]
    assert ledger.credit_of("video_detail") == 1  # đo 10/12/2026
    assert ledger.credit_of("category_match") == 0


def test_TREND_05_estimate(ledger: Any) -> None:
    """Mục 5.9 J0 bước 1: ước tính credit của lô = tổng credit từng lệnh.

    Probe 3 video: product_detail 1 + product_video_list 1 + video_detail × 3 = 5.
    """
    assert ledger.estimate(["product_detail", "product_video_list"] + ["video_detail"] * 3) == 5
    assert ledger.estimate([]) == 0


def test_TREND_05_record_trial_log(ledger: Any) -> None:
    """TREND-05, mục 22.8 (zero_result_free): dựng lại 14 lệnh của báo cáo thử.

    7 lệnh có dữ liệu (#1, 2, 3, 5, 9, 11, 13) × 1 = 7; 7 lệnh rỗng (5 video_script, 2 product_video_list) → 0.
    """
    recorded = [ledger.record(key, args, empty) for key, args, empty in TRIAL_LOG]
    assert recorded == [1, 1, 1, 0, 1, 0, 0, 0, 1, 0, 1, 0, 1, 0]
    assert ledger.total == 7
    assert len(ledger.entries) == 14
    assert [e["credit"] for e in ledger.entries] == recorded
    assert ledger.entries[0]["tool_key"] == "product_rank"


def test_TREND_05_reconcile_within_tolerance(ledger: Any) -> None:
    """TREND-05: số dư 100 → 91 (observed 9), ghi nhận 7 → lệch 2 ≤ dung sai 2 → ok.

    Báo cáo thử mục 2: phần lệch đến từ 2 lệnh product_video_list rỗng bị trừ (G3 chưa tách chắc).
    """
    for key, args, empty in TRIAL_LOG:
        ledger.record(key, args, empty)
    rep = ledger.reconcile(100, 91)
    assert rep["recorded"] == 7
    assert rep["observed"] == 9
    assert abs(rep["diff"]) == 2
    assert rep["ok"] is True


def test_TREND_05_reconcile_over_tolerance(ledger: Any) -> None:
    """TREND-05: lệch 3 (100 → 90, ghi nhận 7) > 2 → ok False."""
    for key, args, empty in TRIAL_LOG:
        ledger.record(key, args, empty)
    rep = ledger.reconcile(100, 90)
    assert rep["observed"] == 10
    assert abs(rep["diff"]) == 3
    assert rep["ok"] is False


def test_TREND_05_reconcile_tolerance_from_budget_cfg(
    credits: ModuleType, cfg: dict[str, Any], budget_cfg: dict[str, Any]
) -> None:
    """Skill cost-guard quy tắc 2: dung sai đọc từ budget_cfg rules.reconcile_tolerance (mặc định 2).

    Đặt dung sai 3 → ca lệch 3 thành ok.
    """
    bcfg = copy.deepcopy(budget_cfg)
    bcfg["rules"]["reconcile_tolerance"] = 3
    led = credits.CreditLedger(cfg, bcfg)
    for key, args, empty in TRIAL_LOG:
        led.record(key, args, empty)
    assert led.reconcile(100, 90)["ok"] is True


def test_TREND_05_record_empty_charged_when_not_free(
    credits: ModuleType, cfg: dict[str, Any], budget_cfg: dict[str, Any]
) -> None:
    """Mục 22.8: zero_result_free = false → lệnh rỗng vẫn ghi credit của tool."""
    c = copy.deepcopy(cfg)
    c["zero_result_free"] = False
    led = credits.CreditLedger(c, budget_cfg)
    assert led.record("product_video_list", {"time_range_days": -1}, True) == 1
    assert led.total == 1


def test_TREND_05_daily_budget_formula(credits: ModuleType) -> None:
    """Mục 22.12: ngan_sach_ngay = (gói còn lại + nạp còn lại − reserve_pct% × tổng) / số ngày còn lại.

    - Basic 500 credit, 0 nạp, 30 ngày, dự phòng 10%: (500 − 50) / 30 = 15,0.
    - Bản thử đợt 1 sau ngày thử: 91 credit, 0 nạp, 1 ngày: 91 − 9,1 = 81,9.
    - Pro 1.800 + nạp 300, 20 ngày: (2.100 − 210) / 20 = 94,5.
    """
    assert credits.daily_budget(500, 0, 30, 10) == pytest.approx(15.0)
    assert credits.daily_budget(91, 0, 1, 10) == pytest.approx(81.9)
    assert credits.daily_budget(1800, 300, 20, 10) == pytest.approx(94.5)


def test_TREND_05_check_max_credits_per_run(ledger: Any, credits: ModuleType, cfg: dict[str, Any]) -> None:
    """Mục 22.12, skill cost-guard quy tắc 3: ước tính > max_credits_per_run (100) → CreditLimitExceeded."""
    assert cfg["max_credits_per_run"] == 100
    ledger.check(100)
    with pytest.raises(credits.CreditLimitExceeded):
        ledger.check(101)


def test_TREND_05_check_over_daily_budget(ledger: Any, credits: ModuleType) -> None:
    """Mục 22.12: ước tính > over_budget_pct (110%) × ngân sách ngày → CreditLimitExceeded.

    Ngân sách ngày 81,9 (ví dụ bản thử) × 1,10 = 90,09 → 90 qua, 91 bị chặn.
    """
    ledger.check(90, daily_budget=81.9)
    with pytest.raises(credits.CreditLimitExceeded):
        ledger.check(91, daily_budget=81.9)
