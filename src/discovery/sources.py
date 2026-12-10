"""Đọc configs/discovery_sources.yaml (mục 5.2): năng lực, credit, kỳ, đơn vị giá của từng nguồn."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SOURCES_YAML = REPO_ROOT / "configs" / "discovery_sources.yaml"
DEFAULT_BUDGET_YAML = REPO_ROOT / "configs" / "budget.yaml"


def _load_yaml(path: Path) -> dict[str, Any]:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path}: cần một mapping YAML")
    return data


def load_sources(path: Path = DEFAULT_SOURCES_YAML) -> dict[str, Any]:
    """Toàn bộ YAML nguồn dữ liệu."""
    return _load_yaml(path)


def fastmoss_cfg(path: Path = DEFAULT_SOURCES_YAML) -> dict[str, Any]:
    """Khối fastmoss_mcp (nguồn D1)."""
    block = load_sources(path).get("fastmoss_mcp")
    if not isinstance(block, dict):
        raise ValueError(f"{path}: thiếu khối fastmoss_mcp")
    return block


def load_budget(path: Path = DEFAULT_BUDGET_YAML) -> dict[str, Any]:
    """configs/budget.yaml (mục 22.12)."""
    return _load_yaml(path)
