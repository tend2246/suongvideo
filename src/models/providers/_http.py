"""HTTP tối thiểu cho provider model (stdlib). Test thay `post_json`/`get_json` bằng monkeypatch.

Provider phải gọi qua thuộc tính module (`_http.post_json`), không `from ._http import post_json`.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any


class ProviderHTTPError(RuntimeError):
    def __init__(self, status: int, body: str) -> None:
        super().__init__(f"HTTP {status}: {body[:500]}")
        self.status = status
        self.body = body


def _read(req: urllib.request.Request, timeout: float | None) -> dict[str, Any]:
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data: dict[str, Any] = json.loads(resp.read().decode("utf-8"))
            return data
    except urllib.error.HTTPError as e:
        raise ProviderHTTPError(e.code, e.read().decode("utf-8", "replace")) from e


def post_json(
    url: str,
    payload: dict[str, Any],
    headers: dict[str, str] | None = None,
    timeout: float | None = None,
) -> dict[str, Any]:
    body = json.dumps(payload).encode("utf-8")
    h = {"content-type": "application/json", **(headers or {})}
    return _read(urllib.request.Request(url, data=body, headers=h, method="POST"), timeout)


def get_json(url: str, timeout: float | None = None) -> dict[str, Any]:
    return _read(urllib.request.Request(url, method="GET"), timeout)
