"""Provider `openai_compatible` (LM Studio, llama.cpp server, vLLM, dịch vụ chuẩn OpenAI) – mục 11.9.

`response_format` kiểu `json_schema`. Khóa (nếu có) từ biến `SVF_*`, header `Authorization: Bearer`.
"""

from __future__ import annotations

from typing import Any

from src.models.providers import _http
from src.models.providers.base import (
    ProviderConfigError,
    ProviderRequest,
    ProviderResponse,
    TextOnlyProvider,
    b64,
    image_mime,
)


class OpenAICompatibleProvider(TextOnlyProvider):
    name = "openai_compatible"

    def __init__(self, base_url: str | None, api_key: str | None = None) -> None:
        self.base_url = base_url.rstrip("/") if base_url else None
        self.api_key = api_key

    def generate(self, req: ProviderRequest) -> ProviderResponse:
        if not self.base_url:
            raise ProviderConfigError("openai_compatible: chưa điền base_url trong models.yaml")
        content: str | list[dict[str, Any]]
        if req.images:
            content = [{"type": "text", "text": req.prompt}] + [
                {"type": "image_url", "image_url": {"url": f"data:{image_mime(i)};base64,{b64(i)}"}} for i in req.images
            ]
        else:
            content = req.prompt
        payload: dict[str, Any] = {
            "model": req.model,
            "messages": [{"role": "user", "content": content}],
            "max_tokens": req.max_tokens,
            "temperature": req.temperature,
        }
        if req.json_schema is not None:
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "output", "schema": req.json_schema},
            }
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        resp = _http.post_json(f"{self.base_url}/chat/completions", payload, headers, req.timeout_s)
        choices = resp.get("choices") or []
        text = str(((choices[0].get("message") or {}).get("content")) or "") if choices else ""
        usage = resp.get("usage") or {}
        return ProviderResponse(text, usage.get("prompt_tokens"), usage.get("completion_tokens"))
