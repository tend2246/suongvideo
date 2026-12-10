"""Đọc configs/trend_scoring.yaml (tham số J1–J7, có phiên bản; mục 5.7, 6.3–6.5)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from src.discovery.sources import REPO_ROOT

DEFAULT_TREND_SCORING = REPO_ROOT / "configs" / "trend_scoring.yaml"


def load_trend_scoring(path: Path = DEFAULT_TREND_SCORING) -> dict[str, Any]:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or "version" not in data:
        raise ValueError(f"{path}: cần mapping có khóa version")
    return data
