"""Ước tính chi phí và trần của Pipeline B (đặc tả mục 13.6, 22.13; COST-01; D-011, D-012).

Mọi đơn giá, hệ số, trần và thứ tự hạ bậc đọc từ configs/production_cost.yaml; không hardcode.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import yaml

from src.adapters.tts_backend import estimate_tts_cost_vnd

REPO_ROOT = Path(__file__).resolve().parents[2]
_MODELS_YAML = REPO_ROOT / "configs" / "models.yaml"


@dataclass
class CostDecision:
    est_cost_vnd: float
    new_images: int
    steps: list[str] = field(default_factory=list)
    action: Literal["proceed", "switch_to_pipeline_a", "cancel"] = "proceed"
    reason: str | None = None
    label: str | None = None


def _image_cfg(cost_cfg: dict[str, Any]) -> dict[str, Any]:
    cfg: dict[str, Any] = cost_cfg["image_ai"]
    return cfg


def image_unit_vnd(cost_cfg: dict[str, Any], resolution: str = "1K") -> float:
    """Chi phí một ảnh Batch đã nhân hệ số làm lại (mục 22.13)."""
    img = _image_cfg(cost_cfg)
    model = img["gemini_3_1_flash_image"]
    usd = float(model["batch_usd_per_image"][resolution])
    return usd * float(img["regen_factor"]) * float(cost_cfg["fx"]["factor_vnd_per_usd"])


def raw_image_vnd(cost_cfg: dict[str, Any], resolution: str = "1K") -> float:
    """Giá thật một ảnh Batch đã tạo, chưa nhân hệ số làm lại (để so với ước tính khi báo cáo chi phí thật)."""
    model = _image_cfg(cost_cfg)["gemini_3_1_flash_image"]
    return float(model["batch_usd_per_image"][resolution]) * float(cost_cfg["fx"]["factor_vnd_per_usd"])


def _llm_api_vnd(cost_cfg: dict[str, Any]) -> float:
    """LLM gán API: số token ước tính × giá của `api_claude_haiku` trong configs/models.yaml (mục 22.8)."""
    models = yaml.safe_load(_MODELS_YAML.read_text(encoding="utf-8"))["models"]
    price = models["api_claude_haiku"]["price_usd_per_mtok"]
    tokens = cost_cfg["llm"]["api_tokens_per_video_estimate"]
    usd = (float(tokens["in"]) * float(price["in"]) + float(tokens["out"]) * float(price["out"])) / 1_000_000
    return usd * float(cost_cfg["fx"]["factor_vnd_per_usd"])


def estimate_genome_cost_vnd(
    *,
    new_images: int,
    tts_chars: int,
    cost_cfg: dict[str, Any],
    tts_used_chars_this_month: int = 0,
    llm_api: bool = False,
) -> float:
    total = new_images * image_unit_vnd(
        cost_cfg, str(_image_cfg(cost_cfg)["gemini_3_1_flash_image"]["default_resolution"])
    )
    total += estimate_tts_cost_vnd(tts_chars, cost_cfg, tts_used_chars_this_month)
    if llm_api:
        total += _llm_api_vnd(cost_cfg)
    return total


def apply_cost_cap(
    *,
    new_images: int,
    library_images_available: int,
    tts_chars: int,
    cost_cfg: dict[str, Any],
    has_footage: bool,
    tts_used_chars_this_month: int = 0,
    llm_api: bool = False,
) -> CostDecision:
    """Kiểm trần trước khi gọi model ảnh; vượt thì hạ bậc theo `degrade_order` (mục 22.13)."""
    cap = float(cost_cfg["cost_cap_vnd_per_video"])

    def est(n: int) -> float:
        return estimate_genome_cost_vnd(
            new_images=n,
            tts_chars=tts_chars,
            cost_cfg=cost_cfg,
            tts_used_chars_this_month=tts_used_chars_this_month,
            llm_api=llm_api,
        )

    n = new_images
    steps: list[str] = []
    cost = est(n)
    if cost <= cap:
        return CostDecision(cost, n, steps, "proceed")
    for step in cost_cfg["degrade_order"]:
        if step == "reduce_new_images":
            floor = max(0, new_images - library_images_available)
            reduced = False
            while n > floor and est(n) > cap:
                n -= 1
                reduced = True
            if reduced:
                steps.append(step)
        elif step == "drop_ai_video_hook":
            steps.append(step)  # B-ảnh không có video AI: ghi bước, không đổi chi phí
        elif step == "switch_to_pipeline_a":
            if has_footage:
                steps.append(step)
                return CostDecision(est(n), n, steps, "switch_to_pipeline_a")
        elif step == "cancel_cost_cap":
            steps.append(step)
            return CostDecision(est(n), n, steps, "cancel", reason="cost_cap", label="HUY")
        if est(n) <= cap:
            return CostDecision(est(n), n, steps, "proceed")
    return CostDecision(est(n), n, steps, "cancel", reason="cost_cap", label="HUY")
