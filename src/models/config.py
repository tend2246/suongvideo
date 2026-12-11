"""Hợp đồng Model Gateway (đặc tả v3.6 mục 19.6) và nạp `configs/models.yaml` (mục 11.9).

Tên trường và luật kiểm chép nguyên từ đặc tả; chỉ đổi cú pháp kiểu cho mypy strict.
Ô API chưa gán (`model: null`) được phép nằm trong `models`, nhưng không tác vụ nào được trỏ tới.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Literal, Self

import yaml
from pydantic import BaseModel, Field, model_validator

TaskId = Literal["L1", "L2", "L3", "L4", "L5", "L6", "L7", "L8", "L9", "L10", "V1", "V2", "V3", "E1", "S1"]
VISION_TASKS = {"L2", "L8", "V1", "V2", "V3"}
EMBED_TASKS = {"E1"}
ASR_TASKS = {"S1"}

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MODELS_YAML = REPO_ROOT / "configs" / "models.yaml"


class ModelCapabilities(BaseModel):
    vision: bool = False
    json_schema: bool = False
    max_ctx: int = Field(default=8192, ge=512)
    batch: bool = False
    cache: bool = False
    embed: bool = False
    asr: bool = False


class ModelSpec(BaseModel):
    provider: str
    model: str | None = None  # None = ô API chưa gán
    digest: str | None = None
    capabilities: ModelCapabilities = Field(default_factory=ModelCapabilities)
    price_usd_per_mtok: dict[str, float] = Field(default_factory=lambda: {"in": 0.0, "out": 0.0})


class TaskConfig(BaseModel):
    model: str
    fallback: list[str] = Field(default_factory=list)
    prompt: str | None = None
    temperature: float = Field(default=0.0, ge=0, le=2)
    max_tokens: int = Field(default=1024, ge=1)
    num_ctx: int | None = Field(default=None, ge=512)
    think: bool = False
    timeout_s: int = Field(default=120, ge=1)
    retries: int = Field(default=2, ge=0, le=5)
    mode: Literal["sync", "batch"] = "sync"
    status: Literal["trial", "qualified"] = "trial"


class ModelsConfig(BaseModel):
    version: int
    providers: dict[str, dict[str, Any]]
    models: dict[str, ModelSpec]
    tasks: dict[TaskId, TaskConfig]
    runtime: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def check_refs(self) -> Self:
        # MODEL-07 (mục 11.9, D-008): khóa API của pipeline chỉ đọc từ biến có tiền tố SVF_.
        for name, prov in self.providers.items():
            env = prov.get("api_key_env")
            if env is not None and not str(env).startswith("SVF_"):
                raise ValueError(f"provider '{name}': api_key_env phải có tiền tố SVF_ (mục 11.9)")
        for task_id, task in self.tasks.items():
            for key in [task.model, *task.fallback]:
                if key not in self.models:
                    raise ValueError(f"{task_id}: model '{key}' chưa khai trong models")
                spec = self.models[key]
                if spec.provider not in self.providers:
                    raise ValueError(f"{key}: provider '{spec.provider}' chưa khai")
                if spec.model is None:
                    raise ValueError(f"{task_id}: model '{key}' chưa điền tên model")
                caps = spec.capabilities
                if task_id in VISION_TASKS and not caps.vision:
                    raise ValueError(f"{task_id} cần vision, '{key}' không có")
                if task_id in EMBED_TASKS and not caps.embed:
                    raise ValueError(f"{task_id} cần embedding, '{key}' không có")
                if task_id in ASR_TASKS and not caps.asr:
                    raise ValueError(f"{task_id} cần ASR, '{key}' không có")
                if task.num_ctx and task.num_ctx > caps.max_ctx:
                    raise ValueError(f"{task_id}: num_ctx vượt max_ctx của '{key}'")
        return self


class ModelResult(BaseModel):
    task_id: TaskId
    output: Any
    model_ref: str  # <provider>/<model>@<digest>
    prompt_version: str | None = None
    tokens_in: int | None = None
    tokens_out: int | None = None
    latency_ms: int = Field(ge=0)
    cost_usd: float = Field(default=0.0, ge=0)
    attempts: int = Field(default=1, ge=1)
    fallback_used: bool = False
    status: Literal["ok", "repaired", "failed", "context_overflow", "timeout"]


def resolve_models_yaml(path: str | Path | None = None) -> Path:
    """Ưu tiên đường dẫn truyền vào, sau đó `SVF_MODELS_CONFIG`, mặc định `configs/models.yaml`."""
    raw = path if path is not None else (os.environ.get("SVF_MODELS_CONFIG") or DEFAULT_MODELS_YAML)
    p = Path(raw)
    if not p.is_absolute() and not p.exists():
        p = REPO_ROOT / p
    return p


def load_models_config(path: str | Path | dict[str, Any] | None = None) -> ModelsConfig:
    """Đọc và kiểm `models.yaml` (hoặc dict cùng cấu trúc). Đường dẫn tương đối tính theo gốc repo."""
    if isinstance(path, dict):
        return ModelsConfig.model_validate(path)
    p = resolve_models_yaml(path)
    data = yaml.safe_load(p.read_text(encoding="utf-8"))
    return ModelsConfig.model_validate(data)
