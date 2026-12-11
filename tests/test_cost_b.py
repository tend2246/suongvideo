"""T8 COST-01: trần chi phí Pipeline B (đặc tả mục 13.6, 22.13; D-011, D-012; mục 24 COST-01).

Số tính tay với configs/production_cost.yaml:
  1 ảnh 1K Batch = 0,034 USD x regen_factor 1,3 x 27.068 đ/USD = 1.196,4 đ
  3 ảnh = 3.589,2 đ (dưới trần 5.000đ); 4 ảnh = 4.785,6 đ (dưới trần); 5 ảnh = 5.982,0 đ (vượt trần)
  TTS 450 ký tự nằm trong 1 triệu ký tự miễn phí/tháng = 0đ.
"""

from __future__ import annotations

import copy
from typing import Any

import pytest

from src.production.cost_b import apply_cost_cap, estimate_genome_cost_vnd
from tests.t8_helpers import cost_cfg

ONE_IMAGE = 0.034 * 1.3 * 27068  # = 1.196,4 đ


def test_COST_01_estimate_three_images_450_chars() -> None:
    est = estimate_genome_cost_vnd(new_images=3, tts_chars=450, cost_cfg=cost_cfg())
    assert est == pytest.approx(3 * ONE_IMAGE, abs=1.0)
    assert est == pytest.approx(3589.2, abs=1.0)


def test_COST_01_estimate_zero_images_is_zero() -> None:
    assert estimate_genome_cost_vnd(new_images=0, tts_chars=450, cost_cfg=cost_cfg()) == 0.0


def test_COST_01_estimate_tts_over_free_quota_adds_cost() -> None:
    # Đã dùng 1.000.000 ký tự, thêm 1.000.000 ký tự: 1 triệu ký tự tính phí = 30 USD x 27.068 = 812.040đ
    est = estimate_genome_cost_vnd(
        new_images=0, tts_chars=1_000_000, cost_cfg=cost_cfg(), tts_used_chars_this_month=1_000_000
    )
    assert est == pytest.approx(30 * 27068, abs=1.0)


def test_COST_01_estimate_llm_api_adds_cost() -> None:
    base = estimate_genome_cost_vnd(new_images=3, tts_chars=450, cost_cfg=cost_cfg())
    with_llm = estimate_genome_cost_vnd(new_images=3, tts_chars=450, cost_cfg=cost_cfg(), llm_api=True)
    assert with_llm > base


def test_COST_01_estimate_reads_resolution_price_from_config() -> None:
    """Đơn giá đọc từ configs, không hardcode: đổi giá 1K thì chi phí đổi theo."""
    cfg = cost_cfg()
    cfg["image_ai"]["gemini_3_1_flash_image"]["batch_usd_per_image"]["1K"] = 0.068
    est = estimate_genome_cost_vnd(new_images=3, tts_chars=450, cost_cfg=cfg)
    assert est == pytest.approx(2 * 3589.2, abs=2.0)


def test_COST_01_under_cap_proceeds_without_steps() -> None:
    d = apply_cost_cap(new_images=3, library_images_available=0, tts_chars=450, cost_cfg=cost_cfg(), has_footage=False)
    assert d.action == "proceed" and d.steps == []
    assert d.new_images == 3
    assert d.est_cost_vnd == pytest.approx(3589.2, abs=1.0)
    assert d.reason is None and d.label is None


def test_COST_01_over_cap_reduces_new_images_with_library() -> None:
    # 6 ảnh mới = 7.178,4đ > 5.000đ. Giảm từng ảnh (thay bằng ảnh thư viện): 5 ảnh = 5.982đ vẫn vượt,
    # 4 ảnh = 4.785,6đ đạt → dừng ở 4 ảnh, dùng 2 ảnh thư viện.
    d = apply_cost_cap(new_images=6, library_images_available=3, tts_chars=450, cost_cfg=cost_cfg(), has_footage=False)
    assert d.action == "proceed"
    assert d.new_images == 4
    assert d.est_cost_vnd == pytest.approx(4 * ONE_IMAGE, abs=1.0)
    assert d.steps == ["reduce_new_images"]


def test_COST_01_reduce_limited_by_library_images_available() -> None:
    # 6 ảnh, thư viện chỉ có 1: chỉ giảm được xuống 5 (5.982đ vẫn vượt) → hạ tiếp bậc sau; không có footage → HUY
    d = apply_cost_cap(new_images=6, library_images_available=1, tts_chars=450, cost_cfg=cost_cfg(), has_footage=False)
    assert d.action == "cancel"
    assert d.steps[0] == "reduce_new_images"


def test_COST_01_cancel_when_still_over_cap_and_no_footage() -> None:
    d = apply_cost_cap(new_images=7, library_images_available=0, tts_chars=450, cost_cfg=cost_cfg(), has_footage=False)
    assert d.action == "cancel"
    assert d.reason == "cost_cap" and d.label == "HUY"
    assert d.steps[-1] == "cancel_cost_cap"
    assert "switch_to_pipeline_a" not in d.steps  # không có footage thì không chuyển Pipeline A


def test_COST_01_switch_to_pipeline_a_when_footage_exists() -> None:
    d = apply_cost_cap(new_images=7, library_images_available=0, tts_chars=450, cost_cfg=cost_cfg(), has_footage=True)
    assert d.action == "switch_to_pipeline_a"
    assert d.steps[-1] == "switch_to_pipeline_a"
    assert d.label != "HUY"


def test_COST_01_steps_follow_degrade_order_from_config() -> None:
    cfg = cost_cfg()
    order: list[str] = cfg["degrade_order"]
    d = apply_cost_cap(new_images=7, library_images_available=2, tts_chars=450, cost_cfg=cfg, has_footage=True)
    positions = [order.index(s) for s in d.steps]
    assert positions == sorted(positions) and len(set(positions)) == len(positions)


def test_COST_01_cap_read_from_config_not_hardcoded() -> None:
    cfg: dict[str, Any] = copy.deepcopy(cost_cfg())
    cfg["cost_cap_vnd_per_video"] = 2000  # 3 ảnh = 3.589đ vượt; còn 1 ảnh = 1.196đ đạt
    d = apply_cost_cap(new_images=3, library_images_available=2, tts_chars=450, cost_cfg=cfg, has_footage=False)
    assert d.action == "proceed" and d.new_images == 1 and d.steps == ["reduce_new_images"]
    cfg["cost_cap_vnd_per_video"] = 10000
    d2 = apply_cost_cap(new_images=7, library_images_available=0, tts_chars=450, cost_cfg=cfg, has_footage=False)
    assert d2.action == "proceed" and d2.steps == []  # 7 ảnh = 8.374,8đ < 10.000đ
