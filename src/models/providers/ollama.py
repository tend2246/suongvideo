"""Provider `ollama`: API gốc `/api/chat` (không dùng lớp /v1 tương thích OpenAI) – đặc tả mục 11.9.

Đặt `format` (JSON schema), `options.num_ctx`, `options.temperature`, `options.num_predict`, `keep_alive`, `think`.
"""

from __future__ import annotations

from typing import Any

from src.models.providers import _http
from src.models.providers.base import ProviderRequest, ProviderResponse, TextOnlyProvider, b64


class OllamaProvider(TextOnlyProvider):
    name = "ollama"

    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")

    def generate(self, req: ProviderRequest) -> ProviderResponse:
        message: dict[str, Any] = {"role": "user", "content": req.prompt}
        if req.images:
            message["images"] = [b64(i) for i in req.images]
        options: dict[str, Any] = {"temperature": req.temperature, "num_predict": req.max_tokens}
        if req.num_ctx:
            options["num_ctx"] = req.num_ctx
        payload: dict[str, Any] = {
            "model": req.model,
            "messages": [message],
            "stream": False,
            "options": options,
            "think": req.think,
        }
        if req.keep_alive:
            payload["keep_alive"] = req.keep_alive
        if req.json_schema is not None:
            payload["format"] = req.json_schema
        resp = _http.post_json(f"{self.base_url}/api/chat", payload, {}, req.timeout_s)
        return ProviderResponse(
            text=str((resp.get("message") or {}).get("content", "")),
            tokens_in=resp.get("prompt_eval_count"),
            tokens_out=resp.get("eval_count"),
        )

    def tags(self, timeout: float = 5) -> list[dict[str, Any]]:
        """Danh sách model đã kéo (`/api/tags`) – dùng cho `models check`."""
        models: list[dict[str, Any]] = _http.get_json(f"{self.base_url}/api/tags", timeout).get("models", [])
        return models
