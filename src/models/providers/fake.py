"""Provider `fake` cho test (đặc tả mục 11.9): trả phản hồi từ file, không mở kết nối mạng.

Phản hồi: `<fixtures_dir>/<task_id>/<subject_ref>.json`, không có thì `default.json`.
Định dạng: {"responses": [<chuỗi | object>, ...], "tokens_in": n, "tokens_out": n}.
Mỗi lần gọi lấy phần tử kế tiếp; hết thì lặp phần tử cuối. Mọi request ghi vào `calls`.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from src.models.providers.base import ProviderRequest, ProviderResponse


class FakeProvider:
    name = "fake"

    def __init__(self, fixtures_dir: Path | str) -> None:
        self.fixtures_dir = Path(fixtures_dir)
        self.calls: list[ProviderRequest] = []
        self._cursor: dict[Path, int] = {}

    def _file(self, task_id: str, stem: str | None) -> Path:
        d = self.fixtures_dir / task_id
        if stem and (d / f"{stem}.json").is_file():
            return d / f"{stem}.json"
        default = d / "default.json"
        if not default.is_file():
            raise FileNotFoundError(f"Provider fake: thiếu phản hồi mẫu {default}")
        return default

    def _next(self, path: Path) -> tuple[Any, dict[str, Any]]:
        data = json.loads(path.read_text(encoding="utf-8"))
        responses = data.get("responses") or []
        if not responses:
            raise ValueError(f"Provider fake: {path} không có responses")
        i = self._cursor.get(path, 0)
        self._cursor[path] = i + 1
        return responses[min(i, len(responses) - 1)], data

    def generate(self, req: ProviderRequest) -> ProviderResponse:
        self.calls.append(req)
        item, data = self._next(self._file(req.task_id, req.subject_ref))
        text = item if isinstance(item, str) else json.dumps(item, ensure_ascii=False)
        return ProviderResponse(text=text, tokens_in=data.get("tokens_in"), tokens_out=data.get("tokens_out"))

    def embed(self, model: str, texts: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        for t in texts:
            h = hashlib.sha256(t.encode("utf-8")).digest()
            out.append([b / 255.0 for b in h[:8]])
        return out

    def transcribe(self, model: str, audio_path: Path) -> dict[str, Any]:
        path = self._file("S1", Path(audio_path).stem)
        data = json.loads(path.read_text(encoding="utf-8"))
        first: dict[str, Any] = data["responses"][0]
        return first
