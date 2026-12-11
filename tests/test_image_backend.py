"""T8: adapter tạo ảnh (đặc tả mục 13.1 "adapter, không khóa vendor", 22.13: ảnh qua Batch, 1K; D-011).

FakeImageBackend sinh PNG giả bằng PIL; GeminiBatchImageBackend dùng transport giả, không mạng.
Định dạng phản hồi Gemini Batch trong test là giả định của test (xem `gemini_done`); implement phải đọc được dạng này.
"""

from __future__ import annotations

import base64
import io
import json
from pathlib import Path
from typing import Any

import pytest
from PIL import Image

from src.adapters.image_backend import (
    FakeImageBackend,
    GeminiBatchImageBackend,
    ImageBackendError,
    ImageConfigError,
    ImageRequest,
)
from tests.t8_helpers import make_png

CFG = {
    "model": "gemini-3.1-flash-image",
    "resolution": "1K",
    "require_batch": True,
    "api_base": "https://generativelanguage.example/v1beta",
}


def req(rid: str, prompt: str = "nhân vật cầm sò lạnh", refs: list[Path] | None = None) -> ImageRequest:
    return ImageRequest(request_id=rid, prompt=prompt, reference_images=refs or [], seed=1)


# ---------------------------------------------------------------- FakeImageBackend


def test_IMG_01_fake_backend_batch_returns_pngs(tmp_path: Path) -> None:
    backend = FakeImageBackend(tmp_path / "out", model_version="fake-image-9")
    job = backend.submit_batch([req("r1"), req("r2", prompt="khác")])
    status = backend.collect(job)
    assert status.state == "done"
    assert [r.request_id for r in status.results] == ["r1", "r2"]
    for r in status.results:
        assert r.status == "ok" and r.path is not None and r.path.is_file()
        assert r.model_version == "fake-image-9"
        assert str(r.path).startswith(str(tmp_path / "out"))
        with Image.open(r.path) as im:
            assert im.format == "PNG"
    assert [x.request_id for x in backend.submitted] == ["r1", "r2"]


def test_IMG_01_fake_backend_color_depends_on_prompt(tmp_path: Path) -> None:
    backend = FakeImageBackend(tmp_path / "out")
    res = backend.collect(backend.submit_batch([req("a", "một"), req("b", "hai")])).results
    with Image.open(res[0].path) as i0, Image.open(res[1].path) as i1:  # type: ignore[arg-type]
        assert i0.convert("RGB").getpixel((0, 0)) != i1.convert("RGB").getpixel((0, 0))


def test_IMG_01_fake_backend_fail_ids_give_error_result(tmp_path: Path) -> None:
    backend = FakeImageBackend(tmp_path / "out", fail_ids={"bad"})
    res = backend.collect(backend.submit_batch([req("ok"), req("bad")])).results
    by_id = {r.request_id: r for r in res}
    assert by_id["ok"].status == "ok"
    assert by_id["bad"].status == "error" and by_id["bad"].path is None and by_id["bad"].error


def test_IMG_01_fake_backend_pending_polls(tmp_path: Path) -> None:
    backend = FakeImageBackend(tmp_path / "out", pending_polls=2)
    job = backend.submit_batch([req("r1")])
    assert backend.collect(job).state == "pending"
    assert backend.collect(job).state == "pending"
    done = backend.collect(job)
    assert done.state == "done" and done.results[0].status == "ok"


# ---------------------------------------------------------------- GeminiBatchImageBackend (transport giả)


class Transport:
    """Ghi mọi lần gọi; trả phản hồi theo hàng đợi (`responses`)."""

    def __init__(self, responses: list[dict[str, Any]] | None = None) -> None:
        self.calls: list[tuple[str, str, dict[str, Any] | None, dict[str, str]]] = []
        self.responses = list(responses or [{"name": "batches/job-1"}])

    def __call__(
        self, method: str, url: str, payload: dict[str, Any] | None, headers: dict[str, str]
    ) -> dict[str, Any]:
        self.calls.append((method, url, payload, headers))
        return self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]


def png_b64() -> str:
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), (10, 200, 30)).save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("ascii")


def gemini_done(ids: list[str]) -> dict[str, Any]:
    """Giả định định dạng: state ở `state` và `metadata.state`; kết quả inline theo thứ tự `key` = request_id."""
    items = [
        {
            "metadata": {"key": rid},
            "response": {
                "candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "image/png", "data": png_b64()}}]}}]
            },
        }
        for rid in ids
    ]
    return {
        "name": "batches/job-1",
        "state": "JOB_STATE_SUCCEEDED",
        "metadata": {"state": "JOB_STATE_SUCCEEDED"},
        "response": {"inlinedResponses": {"inlinedResponses": items}},
    }


def test_IMG_02_gemini_submit_requires_api_key(tmp_path: Path) -> None:
    t = Transport()
    for key in (None, ""):
        backend = GeminiBatchImageBackend(key, CFG, tmp_path / "out", transport=t)
        with pytest.raises(ImageConfigError):
            backend.submit_batch([req("r1")])
    assert t.calls == []  # thiếu khóa thì không gọi gì


def test_IMG_02_gemini_submit_payload_has_1k_model_and_key_header(tmp_path: Path) -> None:
    ref = make_png(tmp_path / "ref.png")
    t = Transport()
    backend = GeminiBatchImageBackend("khoa-gia", CFG, tmp_path / "out", transport=t)
    job = backend.submit_batch([req("r1", refs=[ref])])
    assert job == "batches/job-1"
    assert len(t.calls) == 1
    method, url, payload, headers = t.calls[0]
    assert method.upper() == "POST" and url.startswith(CFG["api_base"])
    blob = json.dumps(payload)
    assert "1K" in blob and "gemini-3.1-flash-image" in blob
    assert "nhân vật cầm sò lạnh" in blob or "nh\\u00e2n" in blob  # prompt đi vào payload
    assert {k.lower(): v for k, v in headers.items()}.get("x-goog-api-key") == "khoa-gia"


def test_IMG_02_gemini_collect_pending_running_failed_succeeded(tmp_path: Path) -> None:
    states = [
        ({"name": "batches/job-1", "state": "JOB_STATE_PENDING"}, "pending"),
        ({"name": "batches/job-1", "state": "JOB_STATE_RUNNING"}, "pending"),
        ({"name": "batches/job-1", "state": "JOB_STATE_FAILED"}, "failed"),
    ]
    for resp, expected in states:
        backend = GeminiBatchImageBackend("k", CFG, tmp_path / "out", transport=Transport([resp]))
        assert backend.collect("batches/job-1").state == expected

    t = Transport([gemini_done(["r1", "r2"])])
    backend = GeminiBatchImageBackend("k", CFG, tmp_path / "out", transport=t)
    status = backend.collect("batches/job-1")
    assert status.state == "done"
    assert [r.request_id for r in status.results] == ["r1", "r2"]
    for r in status.results:
        assert r.status == "ok" and r.path is not None and r.path.is_file()
        assert str(r.path).startswith(str(tmp_path / "out"))
        with Image.open(r.path) as im:
            assert im.size == (8, 8)
    assert t.calls[0][0].upper() == "GET"


def test_IMG_02_gemini_generate_now_refused_without_calling_transport(tmp_path: Path) -> None:
    """configs: image_ai.require_batch = true → gọi thường làm B-ảnh vượt trần, luôn bị từ chối."""
    t = Transport()
    backend = GeminiBatchImageBackend("khoa-gia", CFG, tmp_path / "out", transport=t)
    with pytest.raises(ImageBackendError):
        backend.generate_now(req("r1"))
    assert t.calls == []
