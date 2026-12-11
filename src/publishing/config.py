"""Nạp cấu hình Publishing (configs/publishing.yaml, configs/channels.yaml, configs/team.yaml)."""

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


def load_publishing_config(path: Path = CONFIGS / "publishing.yaml") -> dict[str, Any]:
    return _load(path)


def load_channels_file(path: Path = CONFIGS / "channels.yaml") -> dict[str, Any]:
    return _load(path)


def load_team_config(path: Path = CONFIGS / "team.yaml") -> dict[str, Any]:
    return _load(path)
