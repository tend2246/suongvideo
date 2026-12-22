"""Nạp cấu hình sản xuất Pipeline A (configs/production.yaml, personas, production_cost.yaml)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
CONFIGS = REPO_ROOT / "configs"


def _load(path: Path) -> dict[str, Any]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path} không phải mapping yaml")
    return data


def load_production_config(path: Path = CONFIGS / "production.yaml") -> dict[str, Any]:
    return _load(path)


def load_persona(name: str = "default") -> dict[str, Any]:
    return _load(CONFIGS / "personas" / f"{name}.yaml")


def load_cost_config(path: Path = CONFIGS / "production_cost.yaml") -> dict[str, Any]:
    return _load(path)


def font_problem(cfg: dict[str, Any]) -> str | None:
    """Thiếu file font phụ đề thì trả lời báo lỗi; chạy thật phải dừng (D-042), không để libass tự thay font."""
    path = REPO_ROOT / cfg["fonts"]["dir"] / cfg["fonts"]["default_font_file"]
    return None if path.is_file() else f"thiếu font phụ đề {path}; đặt file vào đó rồi chạy lại (D-042)."


def load_pipeline_b_config(path: Path = CONFIGS / "pipeline_b.yaml") -> dict[str, Any]:
    """configs/pipeline_b.yaml làm phẳng: `generate.*`, `motion.*`, `image.resolution` về một dict cho Pipeline B."""
    raw = _load(path)
    flat: dict[str, Any] = {**raw.get("generate", {}), **raw.get("motion", {})}
    flat["resolution"] = raw["image"]["resolution"]
    flat["prompt_version"] = raw.get("prompt_version", "v1")
    return flat


def load_image_config(path: Path = CONFIGS / "pipeline_b.yaml") -> dict[str, Any]:
    cfg: dict[str, Any] = _load(path)["image"]
    return cfg
