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
