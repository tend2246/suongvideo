"""Đọc configs/evaluation.yaml (J8a, chống chép, source guard)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from src.discovery.sources import REPO_ROOT

DEFAULT_EVAL_CONFIG = REPO_ROOT / "configs" / "evaluation.yaml"


def load_eval_config(path: Path = DEFAULT_EVAL_CONFIG) -> dict[str, Any]:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or "j8a" not in data:
        raise ValueError(f"{path}: cần mapping có khối j8a")
    return data
