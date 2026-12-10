"""T1: hợp đồng Model Gateway (đặc tả mục 19.6, 11.9) và nạp configs/models.yaml.

Mục 24 không có mã test riêng cho T1 nên tên hàm dùng tiền tố `test_T1_`.
Các ca lỗi dựng bằng cách copy dict YAML thật đã nạp rồi sửa một chỗ. Không gọi model.
"""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any, get_args

import pytest
import yaml
from pydantic import ValidationError

from src.models.config import (
    ASR_TASKS,
    EMBED_TASKS,
    VISION_TASKS,
    ModelCapabilities,
    ModelResult,
    ModelsConfig,
    ModelSpec,
    TaskConfig,
    TaskId,
    load_models_config,
)

ROOT = Path(__file__).resolve().parents[1]
MODELS_YAML = ROOT / "configs" / "models.yaml"

ALL_TASKS = {"L1", "L2", "L3", "L4", "L5", "L6", "L7", "L8", "L9", "L10", "V1", "V2", "V3", "E1", "S1"}


@pytest.fixture
def raw() -> dict[str, Any]:
    with MODELS_YAML.open(encoding="utf-8") as f:
        data = yaml.safe_load(f)
    assert isinstance(data, dict)
    return copy.deepcopy(data)


def test_T1_task_sets_match_spec() -> None:
    """Mục 19.6: TaskId và nhóm tác vụ cần vision/embedding/ASR."""
    assert set(get_args(TaskId)) == ALL_TASKS
    assert set(VISION_TASKS) == {"L2", "L8", "V1", "V2", "V3"}
    assert set(EMBED_TASKS) == {"E1"}
    assert set(ASR_TASKS) == {"S1"}


def test_T1_load_models_yaml_ok() -> None:
    """Mục 11.9, 19.6: configs/models.yaml nạp được, đủ 15 tác vụ."""
    cfg = load_models_config(MODELS_YAML)
    assert isinstance(cfg, ModelsConfig)
    assert set(cfg.tasks) == ALL_TASKS
    assert cfg.version == 1
    assert cfg.tasks["L2"].model == "local_text"
    assert cfg.tasks["E1"].model == "local_embed"
    assert cfg.tasks["S1"].model == "local_asr"
    assert isinstance(cfg.models["local_text"], ModelSpec)
    assert cfg.models["local_text"].capabilities.vision is True
    assert cfg.runtime["max_concurrency"] == 1


def test_T1_load_models_yaml_accepts_str_path() -> None:
    """Mục 19.6: load_models_config nhận cả str."""
    cfg = load_models_config(str(MODELS_YAML))
    assert set(cfg.tasks) == ALL_TASKS


def test_T1_unassigned_api_slot_allowed_when_unused(raw: dict[str, Any]) -> None:
    """Mục 19.6: ô API model null được phép nằm trong models khi không tác vụ nào trỏ tới."""
    assert raw["models"]["api_gemini"]["model"] is None
    assert raw["models"]["api_openai_compatible"]["model"] is None
    cfg = ModelsConfig.model_validate(raw)
    assert cfg.models["api_gemini"].model is None


def test_T1_vision_task_needs_vision_model(raw: dict[str, Any]) -> None:
    """Mục 19.6: L2 (vision) trỏ tới model không có vision -> lỗi."""
    raw["models"]["text_only"] = {
        "provider": "ollama",
        "model": "text-only:1b",
        "capabilities": {"vision": False, "json_schema": True, "max_ctx": 32768},
    }
    raw["tasks"]["L2"]["model"] = "text_only"
    with pytest.raises(ValidationError, match="vision"):
        ModelsConfig.model_validate(raw)


def test_T1_vision_task_fallback_needs_vision(raw: dict[str, Any]) -> None:
    """Mục 19.6: kiểm cả model dự phòng của tác vụ vision."""
    raw["models"]["text_only"] = {
        "provider": "ollama",
        "model": "text-only:1b",
        "capabilities": {"vision": False, "max_ctx": 32768},
    }
    raw["tasks"]["V2"]["fallback"] = ["text_only"]
    with pytest.raises(ValidationError, match="vision"):
        ModelsConfig.model_validate(raw)


def test_T1_num_ctx_exceeds_max_ctx(raw: dict[str, Any]) -> None:
    """Mục 19.6: num_ctx của tác vụ vượt max_ctx của model -> lỗi.

    local_text có max_ctx 32768; đặt L1.num_ctx = 40000 > 32768.
    """
    assert raw["models"]["local_text"]["capabilities"]["max_ctx"] == 32768
    raw["tasks"]["L1"]["num_ctx"] = 40000
    with pytest.raises(ValidationError, match="max_ctx"):
        ModelsConfig.model_validate(raw)


def test_T1_num_ctx_equal_max_ctx_ok(raw: dict[str, Any]) -> None:
    """Mục 19.6: num_ctx bằng max_ctx vẫn hợp lệ (điều kiện là vượt)."""
    raw["tasks"]["L1"]["num_ctx"] = 32768
    ModelsConfig.model_validate(raw)


def test_T1_task_pointing_to_unassigned_api_model(raw: dict[str, Any]) -> None:
    """Mục 19.6: tác vụ trỏ tới api_gemini (model null) -> lỗi chưa điền tên model."""
    raw["tasks"]["L3"]["model"] = "api_gemini"
    with pytest.raises(ValidationError, match="chưa điền tên model"):
        ModelsConfig.model_validate(raw)


def test_T1_fallback_pointing_to_unassigned_api_model(raw: dict[str, Any]) -> None:
    """Mục 19.6: model dự phòng null cũng bị chặn."""
    raw["tasks"]["L3"]["fallback"] = ["api_openai_compatible"]
    with pytest.raises(ValidationError, match="chưa điền tên model"):
        ModelsConfig.model_validate(raw)


def test_T1_task_pointing_to_undeclared_model(raw: dict[str, Any]) -> None:
    """Mục 19.6: model chưa khai trong models -> lỗi."""
    raw["tasks"]["L4"]["model"] = "khong_ton_tai"
    with pytest.raises(ValidationError, match="chưa khai trong models"):
        ModelsConfig.model_validate(raw)


def test_T1_model_with_undeclared_provider(raw: dict[str, Any]) -> None:
    """Mục 19.6: provider của model chưa khai -> lỗi."""
    raw["models"]["local_text"]["provider"] = "vllm_chua_khai"
    with pytest.raises(ValidationError, match="provider"):
        ModelsConfig.model_validate(raw)


def test_T1_embed_task_needs_embed_model(raw: dict[str, Any]) -> None:
    """Mục 19.6: E1 trỏ tới model không có embed -> lỗi."""
    raw["tasks"]["E1"]["model"] = "local_text"
    with pytest.raises(ValidationError, match="embedding"):
        ModelsConfig.model_validate(raw)


def test_T1_asr_task_needs_asr_model(raw: dict[str, Any]) -> None:
    """Mục 19.6: S1 trỏ tới model không có asr -> lỗi."""
    raw["tasks"]["S1"]["model"] = "local_text"
    with pytest.raises(ValidationError, match="ASR"):
        ModelsConfig.model_validate(raw)


def test_T1_unknown_task_id_rejected(raw: dict[str, Any]) -> None:
    """Mục 19.6: task_id ngoài TaskId (vd. L11) -> lỗi."""
    raw["tasks"]["L11"] = copy.deepcopy(raw["tasks"]["L1"])
    with pytest.raises(ValidationError):
        ModelsConfig.model_validate(raw)


def test_T1_load_models_config_rejects_bad_file(tmp_path: Path, raw: dict[str, Any]) -> None:
    """Mục 19.6: load_models_config validate khi nạp file (num_ctx vượt max_ctx)."""
    raw["tasks"]["L8"]["num_ctx"] = 65536
    bad = tmp_path / "models.yaml"
    bad.write_text(yaml.safe_dump(raw, allow_unicode=True), encoding="utf-8")
    # ValidationError là lớp con của ValueError; chấp nhận cả trường hợp code bọc lỗi lại.
    with pytest.raises(ValueError, match="max_ctx"):
        load_models_config(bad)


def test_T1_task_config_field_ranges() -> None:
    """Mục 19.6: temperature [0, 2], retries [0, 5], num_ctx >= 512, mode sync | batch."""
    TaskConfig.model_validate({"model": "local_text"})
    for bad in [
        {"temperature": 2.1},
        {"retries": 6},
        {"num_ctx": 256},
        {"max_tokens": 0},
        {"mode": "stream"},
        {"status": "approved"},
    ]:
        with pytest.raises(ValidationError):
            TaskConfig.model_validate({"model": "local_text", **bad})


def test_T1_model_capabilities_defaults() -> None:
    """Mục 19.6: capabilities mặc định không có vision/embed/asr; max_ctx >= 512."""
    caps = ModelCapabilities()
    assert (caps.vision, caps.embed, caps.asr, caps.max_ctx) == (False, False, False, 8192)
    with pytest.raises(ValidationError):
        ModelCapabilities.model_validate({"max_ctx": 100})


def test_T1_model_result_contract() -> None:
    """Mục 19.6: ModelResult status theo danh sách của model_calls; latency_ms >= 0."""
    ok = {
        "task_id": "L1",
        "output": {"x": 1},
        "model_ref": "ollama/qwen3.5:4b@abc",
        "latency_ms": 10,
        "status": "ok",
    }
    r = ModelResult.model_validate(ok)
    assert r.attempts == 1
    assert r.fallback_used is False
    with pytest.raises(ValidationError):
        ModelResult.model_validate({**ok, "status": "success"})
    with pytest.raises(ValidationError):
        ModelResult.model_validate({**ok, "latency_ms": -1})
    with pytest.raises(ValidationError):
        ModelResult.model_validate({**ok, "task_id": "L11"})
