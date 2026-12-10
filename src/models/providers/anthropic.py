"""Provider `anthropic` (Claude API) qua HTTP – đặc tả mục 11.9.

Ràng buộc schema bằng tool `output` + `tool_choice`. Khóa lấy từ biến `SVF_*` (api_key_env), header `x-api-key`.
`mode: batch` (Batch API) chưa dựng ở T1b.
"""

from __future__ import annotations

import json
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

API_URL = "https://api.anthropic.com/v1/messages"
API_VERSION = "2023-06-01"


class AnthropicProvider(TextOnlyProvider):
    name = "anthropic"

    def __init__(self, api_key: str | None, base_url: str | None = None) -> None:
        self.api_key = api_key
        self.url = base_url or API_URL

    def generate(self, req: ProviderRequest) -> ProviderResponse:
        if not self.api_key:
            raise ProviderConfigError("anthropic: chưa có khóa trong biến SVF_* (api_key_env)")
        content: list[dict[str, Any]] = [
            {"type": "image", "source": {"type": "base64", "media_type": image_mime(i), "data": b64(i)}}
            for i in req.images
        ]
        content.append({"type": "text", "text": req.prompt})
        payload: dict[str, Any] = {
            "model": req.model,
            "max_tokens": req.max_tokens,
            "temperature": req.temperature,
            "messages": [{"role": "user", "content": content}],
        }
        if req.json_schema is not None:
            payload["tools"] = [
                {"name": "output", "description": "Trả kết quả theo schema", "input_schema": req.json_schema}
            ]
            payload["tool_choice"] = {"type": "tool", "name": "output"}
        headers = {"x-api-key": self.api_key, "anthropic-version": API_VERSION}
        resp = _http.post_json(self.url, payload, headers, req.timeout_s)
        text = ""
        for block in resp.get("content", []):
            if block.get("type") == "tool_use":
                text = json.dumps(block.get("input"), ensure_ascii=False)
                break
            if block.get("type") == "text":
                text += str(block.get("text", ""))
        usage = resp.get("usage") or {}
        return ProviderResponse(text, usage.get("input_tokens"), usage.get("output_tokens"))
