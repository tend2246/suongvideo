"""T1b: các ca bổ sung của Model Gateway sau khi kiểm đặc tả (mục 11.9, 18.2, 19.6)."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel

from src.core import db
from src.models.config import load_models_config
from src.models.gateway import ConfigError, ModelGateway
from src.models.providers.base import ProviderRequest, ProviderResponse
from src.models.providers.fake import FakeProvider


class Out(BaseModel):
    label: str


@pytest.fixture
def conn() -> sqlite3.Connection:
    c = db.connect(":memory:")
    db.migrate(c)
    return c


def _responses(cfg: dict[str, Any], task: str, items: list[Any]) -> FakeProvider:
    d = Path(cfg["providers"]["fake"]["fixtures_dir"]) / task
    d.mkdir(parents=True, exist_ok=True)
    (d / "default.json").write_text(json.dumps({"responses": items}), encoding="utf-8")
    return FakeProvider(Path(cfg["providers"]["fake"]["fixtures_dir"]))


class TimeoutProvider:
    def __init__(self) -> None:
        self.calls = 0

    def generate(self, req: ProviderRequest) -> ProviderResponse:
        self.calls += 1
        raise TimeoutError("quá timeout_s")


def test_MODEL_02_all_timeouts_give_timeout_status(fake_cfg: dict[str, Any], conn: sqlite3.Connection) -> None:
    """Mục 19.6: mọi lần gọi đều timeout -> ModelResult.status = timeout; mỗi lần một dòng 'timeout'."""
    prov = TimeoutProvider()
    gw = ModelGateway(load_models_config(fake_cfg), conn, providers={"fake": prov})
    res = gw.json("L1", Out, {"text": "x"})
    assert res.status == "timeout"
    assert prov.calls == 3
    assert [r[0] for r in conn.execute("SELECT status FROM model_calls")] == ["timeout"] * 3


def test_MODEL_02_repaired_result_not_cached(fake_cfg: dict[str, Any], tmp_path: Path) -> None:
    """Mục 11.9 bước 9: chỉ dùng lại kết quả ok; kết quả repaired không vào cache."""
    fake = _responses(fake_cfg, "L1", ["khong json", {"label": "a"}, {"label": "b"}])
    gw = ModelGateway(load_models_config(fake_cfg), providers={"fake": fake}, cache_dir=tmp_path / "c")
    assert gw.json("L1", Out, {"text": "x"}).status == "repaired"
    again = gw.json("L1", Out, {"text": "x"})
    assert again.output == {"label": "b"}
    assert len(fake.calls) == 3


def test_MODEL_02_embed_failure_logged(fake_cfg: dict[str, Any], conn: sqlite3.Connection) -> None:
    """Mục 11.9 bước 8: lỗi provider ở E1 vẫn ghi một dòng model_calls 'failed' với prompt_version 'none'."""

    class Broken(FakeProvider):
        def embed(self, model: str, texts: list[str]) -> list[list[float]]:
            raise RuntimeError("hỏng")

    gw = ModelGateway(load_models_config(fake_cfg), conn, providers={"fake": Broken(Path("."))})
    with pytest.raises(RuntimeError):
        gw.embed(["a"])
    row = conn.execute("SELECT status, prompt_version, error FROM model_calls").fetchone()
    assert (row["status"], row["prompt_version"]) == ("failed", "none")
    assert "hỏng" in row["error"]


def test_MODEL_02_transcribe_hash_uses_content(
    fake_cfg: dict[str, Any], conn: sqlite3.Connection, tmp_path: Path
) -> None:
    """Mục 18.2: input_hash của S1 theo nội dung audio, hai file cùng tên khác nội dung -> khác hash."""
    fake = _responses(fake_cfg, "S1", [{"text": "a", "segments": []}])
    gw = ModelGateway(load_models_config(fake_cfg), conn, providers={"fake": fake})
    a = tmp_path / "x" / "clip.wav"
    b = tmp_path / "y" / "clip.wav"
    a.parent.mkdir()
    b.parent.mkdir()
    a.write_bytes(b"RIFF-a")
    b.write_bytes(b"RIFF-b")
    gw.transcribe(a)
    gw.transcribe(b)
    hashes = [r[0] for r in conn.execute("SELECT input_hash FROM model_calls")]
    assert len(set(hashes)) == 2


def test_MODEL_01_batch_mode_not_silently_sync(fake_cfg: dict[str, Any]) -> None:
    """Mục 11.9: mode batch chưa dựng -> báo lỗi cấu hình, không âm thầm chạy sync."""
    fake_cfg["tasks"]["L1"]["mode"] = "batch"
    fake = _responses(fake_cfg, "L1", [{"label": "a"}])
    gw = ModelGateway(load_models_config(fake_cfg), providers={"fake": fake})
    with pytest.raises(ConfigError, match="batch"):
        gw.json("L1", Out, {"text": "x"})
    assert fake.calls == []
