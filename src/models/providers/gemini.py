"""Provider `gemini` (Gemini API) qua HTTP – đặc tả mục 11.9.

Ràng buộc schema bằng `responseMimeType` + `responseJsonSchema`. Khóa từ biến `SVF_*`, header `x-goog-api-key`.
`mode: batch` chưa dựng ở T1b.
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

API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"


class GeminiProvider(TextOnlyProvider):
    name = "gemini"

    def __init__(self, api_key: str | None, base_url: str | None = None) -> None:
        self.api_key = api_key
        self.base = (base_url or API_BASE).rstrip("/")

    def generate(self, req: ProviderRequest) -> ProviderResponse:
        if not self.api_key:
            raise ProviderConfigError("gemini: chưa có khóa trong biến SVF_* (api_key_env)")
        parts: list[dict[str, Any]] = [
            {"inline_data": {"mime_type": image_mime(i), "data": b64(i)}} for i in req.images
        ]
        parts.append({"text": req.prompt})
        gen: dict[str, Any] = {"temperature": req.temperature, "maxOutputTokens": req.max_tokens}
        if req.json_schema is not None:
            gen["responseMimeType"] = "application/json"
            gen["responseJsonSchema"] = req.json_schema
        payload = {"contents": [{"role": "user", "parts": parts}], "generationConfig": gen}
        url = f"{self.base}/{req.model}:generateContent"
        resp = _http.post_json(url, payload, {"x-goog-api-key": self.api_key}, req.timeout_s)
        text = ""
        cands = resp.get("candidates") or []
        if cands:
            for part in (cands[0].get("content") or {}).get("parts", []):
                text += str(part.get("text", ""))
        usage = resp.get("usageMetadata") or {}
        return ProviderResponse(text, usage.get("promptTokenCount"), usage.get("candidatesTokenCount"))
