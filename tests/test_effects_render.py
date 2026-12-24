from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

from src.production.effects.graph import compile_effects, join_slots
from src.production.effects.planner import ART, CATALOG, JOIN
from tests.t7_helpers import make_gateway, prod_cfg, seed_pipeline_db, write_fake
from tests.test_pipeline_a import run_e2e


@pytest.mark.parametrize("preset", ["gaming_rgb", "aero_review"])
def test_pipeline_integration(tmp_path: Path, fake_cfg: dict[str, Any], preset: str) -> None:
    conn, plan = seed_pipeline_db(tmp_path)
    write_fake(fake_cfg, "S1", "default", [{"segments": [{"start": 0.0, "end": 2.0, "text": "gắn sò lạnh"}]}])
    gateway, _ = make_gateway(fake_cfg, conn)
    cfg = prod_cfg()
    cfg["effects"] = {"enabled": True, "preset": preset, "seed": 42, "sfx": True}
    result = run_e2e(tmp_path, conn, plan, gateway, cfg=cfg)
    assert result["status"] == "needs_review", result
    d = Path(result["run_dir"])
    assert json.loads((d / "run_manifest.json").read_bytes())["effects"]["preset"] == preset
    assert result["qa"]["checks"]["fx_timing"]["status"] == "pass"
    assert (d / "effects_plan.json").is_file()


@pytest.fixture(scope="module")
def reference() -> list[str]:
    result = subprocess.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=s=180x320:r=30:d=2",
            "-pix_fmt",
            "yuv420p",
            "-f",
            "framemd5",
            "-",
        ],
        text=True,
        timeout=45,
    )
    return [line.split()[-1] for line in result.splitlines() if not line.startswith("#")]


@pytest.mark.parametrize("name", list(CATALOG))
def test_render_effect(name: str, tmp_path: Path, reference: list[str]) -> None:
    tmp_path = tmp_path / "Đồ họa [1], 'bản thử'"
    tmp_path.mkdir()
    chains = []
    p = {"rect": [0.1, 0.2, 0.9, 0.65], "opacity": 0.5} if name in ART else {}
    a = 30 if name in JOIN else 5
    plan = {"events": [dict(effect=name, start=a, end=a + CATALOG[name], params=p)]}
    if name in JOIN:
        chains.extend(["[0:v]split[left][right]", "[left]trim=end_frame=30[v0]", "[right]trim=start_frame=30[v1]"])
        label = join_slots(chains, [30, 30], plan)
    else:
        label = compile_effects(chains, "0:v", plan, 180, 320, tmp_path)
    result = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=s=180x320:r=30:d=2",
            "-filter_complex",
            ";".join(chains),
            "-map",
            f"[{label}]",
            "-pix_fmt",
            "yuv420p",
            "-f",
            "framemd5",
            "-",
        ],
        capture_output=True,
        text=True,
        timeout=45,
    )
    assert result.returncode == 0, result.stderr
    rows = [line for line in result.stdout.splitlines() if not line.startswith("#")]
    assert len(rows) == 60
    actual = [row.split()[-1] for row in rows]
    end = a + CATALOG[name]
    assert actual[:a] == reference[:a]
    assert actual[a:end] != reference[a:end]
    assert actual[end:] == reference[end:]
