"""T1b: cổng kiểm định và lệnh `models` (đặc tả mục 11.10, 21 nhóm 18; mục 24 MODEL-05).

Chạy hoàn toàn bằng provider fake, golden set và models.yaml đặt trong tmp_path.
"""

from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel

from src import orchestrator
from src.core import db
from src.models import task_registry
from src.models.config import DEFAULT_MODELS_YAML, load_models_config
from src.models.gateway import ModelGateway
from src.models.providers import _http
from src.models.qualify import QualifyError, approve, load_cases, run_qualification


class Out(BaseModel):
    label: str


@pytest.fixture
def conn() -> sqlite3.Connection:
    c = db.connect(":memory:")
    db.migrate(c)
    return c


@pytest.fixture
def setup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Path]:
    """models.yaml thật, chỉ đổi L1 sang fake_text, prompt và phản hồi fake trong tmp_path."""
    prompt = tmp_path / "prompts" / "L1" / "v1.md"
    prompt.parent.mkdir(parents=True)
    prompt.write_text("Cố định.\n{{ text }}", encoding="utf-8")
    responses = tmp_path / "responses" / "L1"
    responses.mkdir(parents=True)
    (responses / "default.json").write_text(json.dumps({"responses": [{"label": "ok"}]}), encoding="utf-8")
    text = DEFAULT_MODELS_YAML.read_text(encoding="utf-8")
    text = text.replace("fixtures_dir: tests/fixtures/model_responses", f"fixtures_dir: {tmp_path / 'responses'}")
    text = re.sub(
        r"^(\s*L1:\s*\{model: )local_text(, fallback: \[\], prompt: )prompts/L1/v1\.md",
        rf"\1fake_text\2{prompt}",
        text,
        flags=re.MULTILINE,
    )
    yaml_path = tmp_path / "models.yaml"
    yaml_path.write_text(text, encoding="utf-8")
    golden = tmp_path / "golden" / "L1"
    for i in range(2):
        case = golden / f"c{i}"
        case.mkdir(parents=True)
        (case / "input.json").write_text(json.dumps({"text": f"mau {i}"}), encoding="utf-8")
        (case / "expected.json").write_text(json.dumps({"label": "ok"}), encoding="utf-8")
    monkeypatch.setitem(task_registry.TASK_SCHEMAS, "L1", Out)

    def scorer(pairs: list[tuple[Any, Any]]) -> tuple[dict[str, Any], bool]:
        acc = sum(exp == out for exp, out in pairs) / len(pairs)
        return {"accuracy": acc}, acc >= 0.8

    monkeypatch.setitem(task_registry.SCORERS, "L1", scorer)
    return {"yaml": yaml_path, "golden": tmp_path / "golden", "out": tmp_path / "out"}


def test_MODEL_05_qualify_then_approve_makes_task_qualified(setup: dict[str, Path], conn: sqlite3.Connection) -> None:
    """Mục 11.10: qualify ghi báo cáo + dòng chưa duyệt (vẫn trial); approve ghi approved_by,
    đổi status trong models.yaml -> qualified; --live chạy được không cần --allow-trial."""
    config = load_models_config(setup["yaml"])
    report = run_qualification(
        config,
        "L1",
        "fake_text",
        conn,
        lambda cfg: ModelGateway(cfg, conn),
        golden_root=setup["golden"],
        out_root=setup["out"],
    )
    assert report["passed"] is True
    assert report["metrics"]["json_valid_rate"] == 1.0
    assert Path(report["report_path"]).is_file()
    assert Path(report["report_path"]).parent == setup["out"] / "L1" / "fake_text"
    row = conn.execute("SELECT passed, approved_by, prompt_version FROM model_qualifications").fetchone()
    assert (row["passed"], row["approved_by"], row["prompt_version"]) == (1, None, "v1")
    assert ModelGateway(config, conn).effective_status("L1") == "trial"

    approve(conn, config, setup["yaml"], "L1", "fake_text", "Dung")
    assert re.search(r"^\s*L1:.*status: qualified", setup["yaml"].read_text("utf-8"), re.MULTILINE)
    assert re.search(r"^\s*L2:.*status: trial", setup["yaml"].read_text("utf-8"), re.MULTILINE)
    config2 = load_models_config(setup["yaml"])
    gw = ModelGateway(config2, conn, live=True)
    assert gw.effective_status("L1") == "qualified"
    assert gw.json("L1", Out, {"text": "x"}).output == {"label": "ok"}


def test_MODEL_05_approve_requires_passed_qualification(setup: dict[str, Path], conn: sqlite3.Connection) -> None:
    """Mục 11.10: chưa có lần kiểm định đạt thì không duyệt được; models.yaml giữ nguyên."""
    before = setup["yaml"].read_text("utf-8")
    with pytest.raises(QualifyError, match="models qualify"):
        approve(conn, load_models_config(setup["yaml"]), setup["yaml"], "L1", "fake_text", "Dung")
    assert setup["yaml"].read_text("utf-8") == before


def test_MODEL_05_failed_qualification_not_passed(
    setup: dict[str, Path], conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Mục 11.10: bộ chấm báo không đạt -> passed = 0."""
    monkeypatch.setitem(task_registry.SCORERS, "L1", lambda pairs: ({"accuracy": 0.0}, False))
    report = run_qualification(
        load_models_config(setup["yaml"]),
        "L1",
        "fake_text",
        conn,
        lambda cfg: ModelGateway(cfg, conn),
        golden_root=setup["golden"],
        out_root=setup["out"],
    )
    assert report["passed"] is False
    assert conn.execute("SELECT passed FROM model_qualifications").fetchone()[0] == 0


def test_MODEL_05_qualify_without_golden_set_stops(tmp_path: Path) -> None:
    """Mục 11.10: thiếu tests/golden/<mã>/ thì dừng và báo cần dữ liệu gì."""
    with pytest.raises(QualifyError, match="README"):
        load_cases("L2", tmp_path)


def test_MODEL_05_cli_help_lists_models_group(capsys: pytest.CaptureFixture[str]) -> None:
    """Mục 21 nhóm 18: orchestrator có nhóm lệnh models với đủ 6 lệnh."""
    with pytest.raises(SystemExit):
        orchestrator.main(["models", "--help"])
    out = capsys.readouterr().out
    for cmd in ("list", "check", "test", "benchmark", "qualify", "approve"):
        assert cmd in out


def test_MODEL_05_cli_list(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Mục 21: `models list` in 15 tác vụ kèm trạng thái."""
    rc = orchestrator.main(["models", "--db", str(tmp_path / "f.db"), "list"])
    assert rc == 0
    out = capsys.readouterr().out
    for t in ("L1", "L10", "V3", "E1", "S1"):
        assert re.search(rf"^{t}\s", out, re.MULTILINE)
    assert "trial" in out


def test_MODEL_05_cli_test_dry_run_uses_fake(setup: dict[str, Path], tmp_path: Path) -> None:
    """Mục 11.9: `models test` không --live chạy bằng provider fake (không mạng)."""
    inp = tmp_path / "in.json"
    inp.write_text(json.dumps({"text": "x"}), encoding="utf-8")
    rc = orchestrator.main(
        [
            "models",
            "--config",
            str(setup["yaml"]),
            "--db",
            str(tmp_path / "f.db"),
            "test",
            "--task",
            "L1",
            "--input",
            str(inp),
        ]
    )
    assert rc == 0


def test_MODEL_05_cli_test_live_rejects_trial(setup: dict[str, Path], tmp_path: Path) -> None:
    """Mục 24 MODEL-05: `models test --live` từ chối tác vụ trial khi không có --allow-trial."""
    from src.models.gateway import TrialNotAllowed

    inp = tmp_path / "in.json"
    inp.write_text(json.dumps({"text": "x"}), encoding="utf-8")
    args = ["models", "--config", str(setup["yaml"]), "--db", str(tmp_path / "f.db")]
    with pytest.raises(TrialNotAllowed):
        orchestrator.main([*args, "test", "--task", "L1", "--input", str(inp), "--live"])


def test_MODEL_05_cli_check_reports_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Mục 11.9: `models check` kiểm Ollama (/api/tags giả lập), model đã kéo, thư mục model local.

    Ollama trả qwen3.5:4b -> ĐẠT; thư mục embedding/ASR có thể thiếu -> THIẾU, mã thoát 1 nếu có THIẾU.
    """
    monkeypatch.setattr(
        _http, "get_json", lambda url, timeout=None: {"models": [{"name": "qwen3.5:4b", "digest": "abc"}]}
    )
    rc = orchestrator.main(["models", "--db", str(tmp_path / "f.db"), "check"])
    out = capsys.readouterr().out
    assert "Model qwen3.5:4b" in out
    assert "ĐẠT" in out
    assert rc in (0, 1)
    assert (rc == 1) == ("THIẾU" in out)


def test_MODEL_05_cli_check_ollama_down(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Mục 11.9: Ollama không trả lời -> THIẾU, mã thoát 1."""

    def down(url: str, timeout: float | None = None) -> dict[str, Any]:
        raise ConnectionError("refused")

    monkeypatch.setattr(_http, "get_json", down)
    rc = orchestrator.main(["models", "--db", str(tmp_path / "f.db"), "check"])
    assert rc == 1
    assert "không trả lời" in capsys.readouterr().out


def test_MODEL_05_cli_benchmark_live_needs_allow_trial(setup: dict[str, Path], tmp_path: Path) -> None:
    """Mục 11.9 bước 1: `models benchmark --live` cũng từ chối tác vụ trial khi thiếu --allow-trial."""
    from src.models.gateway import TrialNotAllowed

    inp = tmp_path / "in.json"
    inp.write_text(json.dumps({"text": "x"}), encoding="utf-8")
    args = ["models", "--config", str(setup["yaml"]), "--db", str(tmp_path / "f.db")]
    with pytest.raises(TrialNotAllowed):
        orchestrator.main([*args, "benchmark", "--task", "L1", "--n", "1", "--input", str(inp), "--live"])


def test_MODEL_05_cli_live_blocks_paid_api_without_cost_guard(
    setup: dict[str, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """CLAUDE.md, mục 22.12: lệnh models --live không gọi API trả phí (kể cả model chưa điền giá) khi chưa có
    cost guard; provider HTTP không bị gọi."""
    text = (
        setup["yaml"]
        .read_text("utf-8")
        .replace("model: fake_text, fallback: []", "model: api_claude_haiku, fallback: []")
    )
    setup["yaml"].write_text(text, encoding="utf-8")
    monkeypatch.setenv("SVF_ANTHROPIC_API_KEY", "svf-test")
    posts: list[str] = []
    monkeypatch.setattr(_http, "post_json", lambda url, payload, headers=None, timeout=None: posts.append(url) or {})
    inp = tmp_path / "in.json"
    inp.write_text(json.dumps({"text": "x"}), encoding="utf-8")
    args = ["models", "--config", str(setup["yaml"]), "--db", str(tmp_path / "f.db")]
    rc = orchestrator.main([*args, "test", "--task", "L1", "--input", str(inp), "--live", "--allow-trial"])
    assert rc == 2
    assert posts == []
    assert "cost guard" in capsys.readouterr().out
