"""Dựng `eval_profile` từ hồ sơ mẫu và 5 trục (đặc tả mục 7.2, 7.7, 7.8, 7.13; EVAL-03).

File dữ liệu: configs/eval_presets/_core.yaml (16 tiêu chí, hệ số trục) và <mã>.yaml (7 hồ sơ mẫu, D-030).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from src.core.schemas import CategoryAxes, CriterionSpec, EvalProfile, ProfileStatus

PRESETS_DIR = Path(__file__).resolve().parents[2] / "configs" / "eval_presets"
PRESET_CODES = ("thoi_trang", "lam_dep", "dien_tu", "nha_cua", "thuc_pham", "tpbvsk", "me_be")


def _read(path: Path) -> dict[str, Any]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path}: cần mapping")
    return data


def load_core(presets_dir: Path = PRESETS_DIR) -> dict[str, Any]:
    return _read(Path(presets_dir) / "_core.yaml")


def load_preset(code: str, presets_dir: Path = PRESETS_DIR) -> dict[str, Any]:
    """Mã lạ → KeyError."""
    if code not in PRESET_CODES:
        raise KeyError(f"hồ sơ mẫu lạ: {code}")
    return _read(Path(presets_dir) / f"{code}.yaml")


def build_eval_profile(
    preset_code: str,
    *,
    profile_id: str,
    category_id: str | None = None,
    t5: str | None = None,
    t4: str | None = None,
    version: str | None = None,
    status: ProfileStatus = "preset",
    presets_dir: Path = PRESETS_DIR,
) -> EvalProfile:
    """Nhân lần lượt hệ số 5 trục vào trọng số lõi, giới hạn [0,5; 5]; α = nhỏ nhất trong các trục có quy định
    (mặc định 0,4); ghi mức từng trục vào `axes`; `weight_prior` giữ trọng số mặc định chưa nhân;
    `gates` = G-1…G-7 + mã cổng ngành của hồ sơ mẫu; `cqi_threshold` lấy từ hồ sơ mẫu.
    `t4` ghi đè T4 (mẹ & bé theo từng sản phẩm); `t5` = P0-33 | P33-66 | P66-100 | None.
    T5 = P66-100 "theo T1": áp hệ số T1 cao nếu T1 của hồ sơ chưa phải cao (không nhân đôi; S-018)."""
    core = load_core(presets_dir)
    preset = load_preset(preset_code, presets_dir)
    axes = dict(preset["axes"])
    if t4 is not None:
        axes["T4"] = t4
    axes["T5"] = t5
    rules = core["axis_rules"]
    chosen: list[dict[str, Any]] = []
    for axis in ("T1", "T2", "T3", "T4", "T5"):
        level = axes.get(axis)
        if level is None:
            continue
        rule = rules[axis][level] or {}
        if rule.get("follow") == "T1_cao":
            rule = {} if axes["T1"] == "cao" else rules["T1"]["cao"]
        chosen.append(rule)
    lo, hi = float(core["weight_min"]), float(core["weight_max"])
    alphas = [float(r["alpha"]) for r in chosen if "alpha" in r]
    alpha = min(alphas) if alphas else float(core["alpha_default"])

    criteria: list[CriterionSpec] = []
    for c in [*core["criteria"], *(preset.get("extra_criteria") or [])]:
        w = float(c["weight"])
        for rule in chosen:
            w *= float((rule.get("mult") or {}).get(c["id"], 1.0))
        criteria.append(
            CriterionSpec(
                id=c["id"],
                group=c["group"],
                weight_prior=float(c["weight"]),
                weight=min(hi, max(lo, w)),
                anchors=c.get("anchors") if len(c.get("anchors") or {}) == 3 else None,
                origin="lõi" if c in core["criteria"] else f"hồ sơ mẫu {preset_code}",
            )
        )
    preset_gates = preset.get("gates") or []
    return EvalProfile(
        profile_id=profile_id,
        category_id=category_id,
        preset=preset_code,
        version=version or str(preset["version"]),
        status=status,
        axes=CategoryAxes(**axes),
        alpha=alpha,
        cqi_threshold=float(preset["cqi_threshold"]),
        gates=[*core["gates"], *(g["id"] for g in preset_gates)],
        gate_refs={g["id"]: str(g["ref"]) for g in preset_gates if g.get("ref")},
        criteria=criteria,
        deductions={k: float(v) for k, v in core["deductions"].items()},
    )
