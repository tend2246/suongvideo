from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.production.effects.planner import CATALOG, PRESETS, Timeline, plan_effects

ROOT = Path(__file__).resolve().parents[1] / "docs/design/t17"


def test_golden_plan() -> None:
    timeline = Timeline.model_validate_json((ROOT / "input.json").read_bytes())
    result = plan_effects(timeline)
    assert result == json.loads((ROOT / "plan.json").read_text())
    assert len(CATALOG) == 30 and len(PRESETS) == 8


def test_reduced_and_proof() -> None:
    t = Timeline.model_validate_json((ROOT / "input.json").read_bytes())
    t.reduced_motion = True
    assert [e["effect"] for e in plan_effects(t)["events"]] == ["corner_brackets"]
    for slot in t.slots:
        slot.proof = True
    assert not plan_effects(t)["events"]


@pytest.mark.parametrize("field,value", [("frames", 0), ("fps", 0), ("intensity", "bad"), ("badkey", 0)])
def test_bad_timeline(field: str, value: object) -> None:
    data = json.loads((ROOT / "input.json").read_bytes())
    data[field] = value
    with pytest.raises(ValueError):
        Timeline.model_validate(data)
