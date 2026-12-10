"""T1b: provider của Model Gateway (đặc tả mục 11.9; mục 24 MODEL-03, MODEL-07, LLM-01).

Provider HTTP gọi qua `src.models.providers._http.post_json`/`get_json`; test monkeypatch hai hàm này
để bắt request và trả phản hồi giả lập dạng chuẩn của từng API. Không mở kết nối mạng.
Provider được dựng bởi gateway theo `kind` trong cấu hình (không truyền `providers`).
"""

from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel

from src.models.config import load_models_config
from src.models.gateway import ModelGateway
from src.models.providers import _http
from src.models.providers.fake import FakeProvider

LEGACY_KEY = "ANTHROPIC" + "_API_KEY"


class KeywordGroups(BaseModel):
    groups: list[str]
    count: int


VALID = {"groups": ["so lanh", "quat tan nhiet"], "count": 2}


class HttpRecorder:
    """Thay `_http.post_json`/`get_json`: ghi request, trả phản hồi định sẵn."""

    def __init__(self, response: dict[str, Any]) -> None:
        self.response = response
        self.posts: list[dict[str, Any]] = []
        self.gets: list[str] = []

    def post_json(
        self,
        url: str,
        payload: dict[str, Any],
        headers: dict[str, str] | None = None,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        self.posts.append({"url": url, "payload": payload, "headers": dict(headers or {}), "timeout": timeout})
        return self.response

    def get_json(self, url: str, timeout: float | None = None) -> dict[str, Any]:
        self.gets.append(url)
        return {"models": [{"name": "qwen3.5:4b", "digest": "abc"}]}


def install(monkeypatch: pytest.MonkeyPatch, response: dict[str, Any]) -> HttpRecorder:
    rec = HttpRecorder(response)
    monkeypatch.setattr(_http, "post_json", rec.post_json)
    monkeypatch.setattr(_http, "get_json", rec.get_json)
    return rec


def header(rec_headers: dict[str, str], name: str) -> str | None:
    for k, v in rec_headers.items():
        if k.lower() == name.lower():
            return v
    return None


# ---------------------------------------------------------------- Ollama


def test_MODEL_03_ollama_native_api_chat_payload(
    monkeypatch: pytest.MonkeyPatch, fake_cfg: dict[str, Any], png_bytes: bytes
) -> None:
    """Mục 11.9 (provider ollama): POST {base_url}/api/chat, không qua lớp /v1 tương thích OpenAI;
    đặt format = JSON schema, options.num_ctx/temperature/num_predict, keep_alive, think; ảnh base64.

    L2 trong models.yaml: num_ctx 16384, max_tokens 2500, temperature 0, think false; runtime keep_alive 10m.
    """
    fake_cfg["tasks"]["L2"]["model"] = "local_text"
    fake_cfg["models"]["local_text"]["digest"] = "abc"
    rec = install(
        monkeypatch,
        {
            "message": {"role": "assistant", "content": json.dumps(VALID)},
            "prompt_eval_count": 123,
            "eval_count": 45,
        },
    )
    gw = ModelGateway(load_models_config(fake_cfg))
    res = gw.json("L2", KeywordGroups, {"text": "video 1"}, images=[png_bytes])

    assert res.status == "ok"
    assert res.output == VALID
    assert (res.tokens_in, res.tokens_out) == (123, 45)
    assert res.model_ref == "ollama/qwen3.5:4b@abc"

    assert len(rec.posts) == 1
    post = rec.posts[0]
    assert post["url"] == "http://localhost:11434/api/chat"
    assert "/v1" not in post["url"]
    p = post["payload"]
    assert p["model"] == "qwen3.5:4b"
    assert p["stream"] is False
    assert p["format"] == KeywordGroups.model_json_schema()
    assert p["options"]["num_ctx"] == 16384
    assert p["options"]["temperature"] == 0
    assert p["options"]["num_predict"] == 2500
    assert p["keep_alive"] == "10m"
    assert p["think"] is False
    images = p["messages"][0]["images"]
    assert len(images) == 1
    assert isinstance(images[0], str)
    assert len(base64.b64decode(images[0])) > 0
    assert "video 1" in p["messages"][0]["content"]


def test_LLM_01_ollama_invalid_json_triggers_repair(monkeypatch: pytest.MonkeyPatch, fake_cfg: dict[str, Any]) -> None:
    """Mục 24 LLM-01 với provider ollama: phản hồi không phải JSON -> gửi lại (retries=2) -> failed."""
    fake_cfg["tasks"]["L1"]["model"] = "local_text"
    rec = install(monkeypatch, {"message": {"content": "khong phai json"}, "prompt_eval_count": 1, "eval_count": 1})
    gw = ModelGateway(load_models_config(fake_cfg))
    res = gw.json("L1", KeywordGroups, {"text": "x"})
    assert res.status == "failed"
    assert res.output is None
    assert len(rec.posts) == 3  # 1 + retries(2)


# ---------------------------------------------------------------- API providers (giả lập)


def test_MODEL_07_anthropic_key_from_svf_env(monkeypatch: pytest.MonkeyPatch, fake_cfg: dict[str, Any]) -> None:
    """Mục 24 MODEL-07: provider anthropic lấy khóa từ SVF_ANTHROPIC_API_KEY, gửi qua header x-api-key;
    biến ANTHROPIC_API_KEY không bao giờ được dùng. Kết quả JSON lấy từ content[0] (tool_use).input."""
    monkeypatch.setenv("SVF_ANTHROPIC_API_KEY", "svf-anthropic")
    monkeypatch.setenv(LEGACY_KEY, "leak-should-not-be-used")
    fake_cfg["tasks"]["L1"]["model"] = "api_claude_haiku"
    rec = install(
        monkeypatch,
        {
            "content": [{"type": "tool_use", "id": "t1", "name": "output", "input": VALID}],
            "usage": {"input_tokens": 11, "output_tokens": 7},
        },
    )
    gw = ModelGateway(load_models_config(fake_cfg))
    res = gw.json("L1", KeywordGroups, {"text": "x"})
    assert res.status == "ok"
    assert res.output == VALID
    assert len(rec.posts) == 1
    hdrs = rec.posts[0]["headers"]
    assert header(hdrs, "x-api-key") == "svf-anthropic"
    assert all("leak-should-not-be-used" not in str(v) for v in hdrs.values())
    assert "leak-should-not-be-used" not in json.dumps(rec.posts[0]["payload"])


def test_MODEL_07_gemini_key_from_svf_env(monkeypatch: pytest.MonkeyPatch, fake_cfg: dict[str, Any]) -> None:
    """Mục 11.9 (provider gemini): khóa SVF_GEMINI_API_KEY vào header x-goog-api-key;
    text lấy từ candidates[0].content.parts[0].text."""
    monkeypatch.setenv("SVF_GEMINI_API_KEY", "svf-gemini")
    fake_cfg["models"]["api_gemini"]["model"] = "gemini-test"
    fake_cfg["tasks"]["L1"]["model"] = "api_gemini"
    rec = install(
        monkeypatch,
        {
            "candidates": [{"content": {"parts": [{"text": json.dumps(VALID)}]}}],
            "usageMetadata": {"promptTokenCount": 11, "candidatesTokenCount": 7},
        },
    )
    gw = ModelGateway(load_models_config(fake_cfg))
    res = gw.json("L1", KeywordGroups, {"text": "x"})
    assert res.status == "ok"
    assert res.output == VALID
    assert header(rec.posts[0]["headers"], "x-goog-api-key") == "svf-gemini"


def test_MODEL_07_openai_compatible_key_from_svf_env(monkeypatch: pytest.MonkeyPatch, fake_cfg: dict[str, Any]) -> None:
    """Mục 11.9 (provider openai_compatible): khóa SVF_OPENAI_COMPAT_API_KEY vào Authorization: Bearer;
    text lấy từ choices[0].message.content."""
    monkeypatch.setenv("SVF_OPENAI_COMPAT_API_KEY", "svf-openai")
    fake_cfg["providers"]["cloud_openai"]["base_url"] = "https://llm.example.invalid/v1"
    fake_cfg["models"]["api_openai_compatible"]["model"] = "compat-test"
    fake_cfg["tasks"]["L1"]["model"] = "api_openai_compatible"
    rec = install(
        monkeypatch,
        {
            "choices": [{"message": {"role": "assistant", "content": json.dumps(VALID)}}],
            "usage": {"prompt_tokens": 11, "completion_tokens": 7},
        },
    )
    gw = ModelGateway(load_models_config(fake_cfg))
    res = gw.json("L1", KeywordGroups, {"text": "x"})
    assert res.status == "ok"
    assert res.output == VALID
    assert header(rec.posts[0]["headers"], "Authorization") == "Bearer svf-openai"
    assert rec.posts[0]["url"].startswith("https://llm.example.invalid/v1")


# ---------------------------------------------------------------- Fake provider (trực tiếp)


def test_MODEL_03_fake_embed_deterministic(tmp_path: Path) -> None:
    """Mục 11.9 (provider fake): embed trả vector dài 8, xác định theo nội dung, không mạng."""
    fake = FakeProvider(tmp_path)
    a = fake.embed("fake", ["so lanh", "quat"])
    b = fake.embed("fake", ["so lanh"])
    assert len(a) == 2
    assert all(len(v) == 8 for v in a)
    assert a[0] == b[0]
    assert a[0] != a[1]


def test_MODEL_03_fake_transcribe_default(tmp_path: Path) -> None:
    """Mục 11.9 (provider fake): transcribe đọc S1/<stem>.json, không có thì S1/default.json."""
    d = tmp_path / "S1"
    d.mkdir()
    first = {"text": "mac dinh", "segments": []}
    (d / "default.json").write_text(
        json.dumps({"responses": [first, {"text": "thu hai"}], "tokens_in": 0, "tokens_out": 0}),
        encoding="utf-8",
    )
    own = {"text": "rieng", "segments": [{"start": 0.0, "end": 0.5, "text": "rieng"}]}
    (d / "clip07.json").write_text(json.dumps({"responses": [own]}), encoding="utf-8")
    fake = FakeProvider(tmp_path)
    assert fake.transcribe("fake", tmp_path / "khac.wav") == first
    assert fake.transcribe("fake", tmp_path / "clip07.m4a") == own
