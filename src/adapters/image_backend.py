"""Adapter tạo ảnh cho Pipeline B (đặc tả mục 13.1, 22.13; D-011, D-048).

Không khóa vendor: giao diện `ImageBackend` có `submit_batch` và `collect`. Bản Gemini gọi REST bằng urllib
(không dùng SDK), chỉ chế độ Batch, độ phân giải 1K; gọi thường bị từ chối vì làm B-ảnh vượt trần 5.000đ.
Bản giả sinh PNG bằng PIL cho test và chạy khô.
"""

from __future__ import annotations

import base64
import hashlib
import json
import random
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, Protocol

from PIL import Image


class ImageBackendError(RuntimeError):
    pass


class ImageConfigError(ImageBackendError):
    """Thiếu khóa hoặc sai cấu hình."""


@dataclass(frozen=True)
class ImageRequest:
    request_id: str
    prompt: str
    reference_images: list[Path]
    seed: int | None = None
    resolution: str = "1K"


@dataclass
class ImageResult:
    request_id: str
    status: Literal["ok", "error"]
    path: Path | None
    seed: int | None
    model_version: str
    error: str | None = None


@dataclass
class BatchStatus:
    state: Literal["pending", "done", "failed"]
    results: list[ImageResult] = field(default_factory=list)


class ImageBackend(Protocol):
    def submit_batch(self, requests: list[ImageRequest]) -> str: ...

    def collect(self, job_id: str) -> BatchStatus: ...


class FakeImageBackend:
    """Sinh PNG 1K giả (màu theo hash prompt). Không mạng."""

    def __init__(
        self,
        out_dir: Path,
        *,
        fail_ids: set[str] | frozenset[str] = frozenset(),
        pending_polls: int = 0,
        model_version: str = "fake-image-1",
        size: tuple[int, int] = (64, 96),
    ) -> None:
        self.out_dir = Path(out_dir)
        self.fail_ids = set(fail_ids)
        self.pending_polls = pending_polls
        self.model_version = model_version
        self.size = size
        self.submitted: list[ImageRequest] = []
        self._jobs: dict[str, list[ImageRequest]] = {}
        self._polls: dict[str, int] = {}

    def submit_batch(self, requests: list[ImageRequest]) -> str:
        self.submitted.extend(requests)
        job_id = f"fake-job-{len(self._jobs) + 1}"
        self._jobs[job_id] = list(requests)
        self._polls[job_id] = 0
        return job_id

    def collect(self, job_id: str) -> BatchStatus:
        if self._polls[job_id] < self.pending_polls:
            self._polls[job_id] += 1
            return BatchStatus("pending")
        self.out_dir.mkdir(parents=True, exist_ok=True)
        results: list[ImageResult] = []
        for r in self._jobs[job_id]:
            if r.request_id in self.fail_ids:
                results.append(ImageResult(r.request_id, "error", None, r.seed, self.model_version, "lỗi giả lập"))
                continue
            digest = hashlib.sha256(f"{r.prompt}|{r.seed}".encode()).digest()
            path = self.out_dir / f"{job_id}_{r.request_id}.png"
            # ảnh có vân (nhiễu theo prompt) để chuyển động pan/zoom tạo thay đổi thật giữa các khung hình
            rng = random.Random(digest)
            base = (digest[0], digest[1], digest[2])
            im = Image.frombytes("RGB", self.size, rng.randbytes(self.size[0] * self.size[1] * 3))
            im.putpixel((0, 0), base)
            im.save(path)
            results.append(ImageResult(r.request_id, "ok", path, r.seed, self.model_version))
        return BatchStatus("done", results)


Transport = Callable[[str, str, dict[str, Any] | None, dict[str, str]], dict[str, Any]]


def _urllib_transport(method: str, url: str, payload: dict[str, Any] | None, headers: dict[str, str]) -> dict[str, Any]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json", **headers})
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            body: dict[str, Any] = json.loads(resp.read().decode("utf-8"))
            return body
    except urllib.error.HTTPError as exc:
        raise ImageBackendError(f"HTTP {exc.code} từ dịch vụ ảnh") from exc
    except urllib.error.URLError as exc:
        raise ImageBackendError(f"không kết nối được dịch vụ ảnh: {exc.reason}") from exc


class GeminiBatchImageBackend:
    """Gemini image qua Batch REST, ảnh đi kèm inline. Chỉ chế độ Batch (D-011)."""

    def __init__(self, api_key: str | None, cfg: dict[str, Any], out_dir: Path, transport: Transport | None = None):
        self.api_key = api_key
        self.cfg = cfg
        self.out_dir = Path(out_dir)
        self.transport = transport or _urllib_transport
        self.base = str(cfg["api_base"]).rstrip("/")
        self.model = str(cfg["model"])

    def _headers(self) -> dict[str, str]:
        if not self.api_key:
            raise ImageConfigError("chưa có khóa ảnh (SVF_GEMINI_API_KEY)")
        return {"x-goog-api-key": self.api_key}

    @staticmethod
    def _mime(path: Path) -> str:
        return "image/jpeg" if path.suffix.lower() in (".jpg", ".jpeg") else "image/png"

    def submit_batch(self, requests: list[ImageRequest]) -> str:
        headers = self._headers()
        items: list[dict[str, Any]] = []
        for r in requests:
            parts: list[dict[str, Any]] = [
                {"inline_data": {"mime_type": self._mime(p), "data": base64.b64encode(p.read_bytes()).decode("ascii")}}
                for p in r.reference_images
            ]
            parts.append({"text": r.prompt})
            gen: dict[str, Any] = {
                "responseModalities": ["IMAGE"],
                "imageConfig": {"imageSize": r.resolution or self.cfg.get("resolution", "1K")},
            }
            if r.seed is not None:
                gen["seed"] = r.seed
            items.append(
                {
                    "request": {"contents": [{"role": "user", "parts": parts}], "generationConfig": gen},
                    "metadata": {"key": r.request_id},
                }
            )
        payload = {
            "batch": {
                "display_name": "svf-pipeline-b",
                "input_config": {"requests": {"requests": items}},
            },
            "model": self.model,
        }
        resp = self.transport("POST", f"{self.base}/models/{self.model}:batchGenerateContent", payload, headers)
        name = resp.get("name")
        if not name:
            raise ImageBackendError("dịch vụ ảnh không trả tên job")
        return str(name)

    def collect(self, job_id: str) -> BatchStatus:
        resp = self.transport("GET", f"{self.base}/{job_id}", None, self._headers())
        state = str(resp.get("state") or (resp.get("metadata") or {}).get("state") or "")
        if state in ("JOB_STATE_FAILED", "JOB_STATE_CANCELLED", "JOB_STATE_EXPIRED"):
            return BatchStatus("failed")
        if state != "JOB_STATE_SUCCEEDED":
            return BatchStatus("pending")
        self.out_dir.mkdir(parents=True, exist_ok=True)
        items = ((resp.get("response") or {}).get("inlinedResponses") or {}).get("inlinedResponses") or []
        results: list[ImageResult] = []
        for i, item in enumerate(items):
            rid = str((item.get("metadata") or {}).get("key") or f"r{i}")
            data = None
            for cand in (item.get("response") or {}).get("candidates") or []:
                for part in (cand.get("content") or {}).get("parts") or []:
                    blob = part.get("inlineData") or part.get("inline_data")
                    if blob and blob.get("data"):
                        data = blob["data"]
            if data is None:
                results.append(ImageResult(rid, "error", None, None, self.model, "không có ảnh trong phản hồi"))
                continue
            path = self.out_dir / f"{job_id.replace('/', '_')}_{rid}.png"
            path.write_bytes(base64.b64decode(data))
            results.append(ImageResult(rid, "ok", path, None, self.model))
        return BatchStatus("done", results)

    def generate_now(self, request: ImageRequest) -> ImageResult:
        raise ImageBackendError("gọi thường bị từ chối (require_batch): ảnh phải qua Batch 1K để giữ trần chi phí")
