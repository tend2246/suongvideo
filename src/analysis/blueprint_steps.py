"""Danh mục bước của blueprint (`configs/blueprint_steps.yaml`; mục 8.2, D-084)."""

from __future__ import annotations

import re
import unicodedata
from functools import cache
from typing import Any

import yaml

from src.models.config import REPO_ROOT

PATH = REPO_ROOT / "configs" / "blueprint_steps.yaml"


@cache
def load_steps() -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load(PATH.read_text(encoding="utf-8"))
    return data


def plain(code: str) -> str:
    """`Vấn đề` → `van_de`: model có lúc viết mã có dấu hoặc có khoảng trắng."""
    text = unicodedata.normalize("NFD", code.lower().replace("đ", "d"))
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "_", text).strip("_")


def known_step(code: str) -> str:
    """Mã trong danh mục, `mo_dau`, `keu_goi`, hoặc giữ nguyên mã lạ."""
    cfg, name = load_steps(), plain(code)
    if name in cfg["steps"]:
        return name
    if name in cfg["cta"]["ten_khac"]:
        return "keu_goi"
    if name in ("hook", "mo_dau"):
        return "mo_dau"
    return next((k for k, s in cfg["steps"].items() if name in s.get("ten_khac", [])), name)


def step_menu() -> list[dict[str, str]]:
    """Danh sách bước cho prompt L5."""
    return [{"ma": k, "ten": s["ten"], "viec": s["viec"]} for k, s in load_steps()["steps"].items()]


__all__ = ["known_step", "load_steps", "plain", "step_menu"]
