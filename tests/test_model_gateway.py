"""T1b: Model Gateway (đặc tả mục 11.9, 11.10, 19.6; mục 24 MODEL-01…07, LLM-01).

Mọi test dùng provider `fake` với phản hồi giả đặt trong tmp_path (fixture `fake_cfg`);
không dùng tests/fixtures/model_responses/. Mạng bị chặn bởi fixture autouse trong conftest.
DB dùng `:memory:` + migrate của src.core.db.
"""

from __future__ import annotations

import copy
import json
import math
import sqlite3
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel, ValidationError

from src.core import db
from src.models.config import ModelsConfig, load_models_config
from src.models.gateway import ConfigError, ModelGateway, TrialNotAllowed
from src.models.prompts import load_prompt, render
from src.models.providers.base import ProviderRequest
from src.models.providers.fake import FakeProvider

ROOT = Path(__file__).resolve().parents[1]


class KeywordGroups(BaseModel):
    """Schema đầu ra mẫu cho tác vụ JSON (L1 – nhóm từ khóa)."""

    groups: list[str]
    count: int


VALID = {"groups": ["so lanh dien thoai", "quat tan nhiet"], "count": 2}
MISSING_GROUPS = {"count": 1}  # JSON hợp lệ nhưng thiếu trường bắt buộc `groups`
NOT_JSON = "day khong phai JSON"


# ---------------------------------------------------------------- helpers


def responses_dir(cfg: dict[str, Any]) -> Path:
    return Path(cfg["providers"]["fake"]["fixtures_dir"])


def write_responses(
    cfg: dict[str, Any],
    task_id: str,
    responses: list[Any],
    *,
    name: str = "default",
    tokens_in: int = 10,
    tokens_out: int = 5,
) -> None:
    d = responses_dir(cfg) / task_id
    d.mkdir(parents=True, exist_ok=True)
    payload = {"responses": responses, "tokens_in": tokens_in, "tokens_out": tokens_out}
    (d / f"{name}.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def add_fake_b(cfg: dict[str, Any], digest: str | None = "b1") -> None:
    """Khai thêm model `fake_text_b` (provider fake, model "fake-b") – chỉ sửa cấu hình."""
    cfg["models"]["fake_text_b"] = {
        "provider": "fake",
        "model": "fake-b",
        "digest": digest,
        "capabilities": {"vision": True, "json_schema": True, "max_ctx": 131072, "embed": True, "asr": True},
        "price_usd_per_mtok": {"in": 0, "out": 0},
    }


def make_gateway(
    cfg: dict[str, Any], conn: sqlite3.Connection | None = None, **kwargs: Any
) -> tuple[ModelGateway, FakeProvider]:
    config = load_models_config(cfg)
    fake = FakeProvider(responses_dir(cfg))
    return ModelGateway(config, conn, providers={"fake": fake}, **kwargs), fake


@pytest.fixture
def conn() -> sqlite3.Connection:
    c = db.connect(":memory:")
    db.migrate(c)
    return c


def count_calls(c: sqlite3.Connection) -> int:
    return int(c.execute("SELECT COUNT(*) FROM model_calls").fetchone()[0])


def call_rows(c: sqlite3.Connection) -> list[sqlite3.Row]:
    return c.execute("SELECT * FROM model_calls ORDER BY rowid").fetchall()


def insert_qualification(
    c: sqlite3.Connection,
    *,
    task_id: str,
    model_key: str,
    model_ref: str,
    prompt_version: str,
    passed: int = 1,
    approved_by: str | None = "Dung",
) -> None:
    c.execute(
        "INSERT INTO model_qualifications (qualification_id, task_id, model_key, model_ref, prompt_version,"
        " golden_set, metrics_json, passed, approved_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            f"q-{task_id}-{model_key}-{prompt_version}-{passed}-{approved_by}",
            task_id,
            model_key,
            model_ref,
            prompt_version,
            f"tests/golden/{task_id}/",
            "{}",
            passed,
            approved_by,
        ),
    )
    c.commit()


# ---------------------------------------------------------------- MODEL-01


def test_MODEL_01_switch_model_via_config_only(fake_cfg: dict[str, Any]) -> None:
    """Mục 24 MODEL-01, 11.9: đổi tasks.L1.model trong cấu hình -> model_ref đổi theo, không sửa code."""
    write_responses(fake_cfg, "L1", [VALID])
    gw_a, _ = make_gateway(fake_cfg)
    res_a = gw_a.json("L1", KeywordGroups, {"text": "so lanh"})
    assert res_a.status == "ok"
    assert res_a.model_ref.startswith("fake/fake@")

    cfg_b = copy.deepcopy(fake_cfg)
    add_fake_b(cfg_b, digest="b1")
    cfg_b["tasks"]["L1"]["model"] = "fake_text_b"
    gw_b, _ = make_gateway(cfg_b)
    res_b = gw_b.json("L1", KeywordGroups, {"text": "so lanh"})
    assert res_b.status == "ok"
    # model_ref = <provider>/<model>@<digest> (mục 19.6)
    assert res_b.model_ref == "fake/fake-b@b1"
    assert res_b.output == VALID


def test_MODEL_01_gateway_builds_fake_provider_from_config(fake_cfg: dict[str, Any]) -> None:
    """Mục 24 MODEL-01: không truyền `providers`, gateway tự dựng provider `fake`
    theo kind và fixtures_dir."""
    write_responses(fake_cfg, "L1", [VALID])
    gw = ModelGateway(load_models_config(fake_cfg))
    res = gw.json("L1", KeywordGroups, {"text": "so lanh"})
    assert res.status == "ok"
    assert res.output == VALID
    assert res.task_id == "L1"


def test_MODEL_01_load_models_config_accepts_dict(fake_cfg: dict[str, Any]) -> None:
    """Mục 19.6: load_models_config nhận cả dict (để đổi model trong test không cần file)."""
    cfg = load_models_config(fake_cfg)
    assert isinstance(cfg, ModelsConfig)
    assert cfg.tasks["L1"].model == "fake_text"


def test_MODEL_01_request_uses_task_config(fake_cfg: dict[str, Any]) -> None:
    """Mục 11.9: tham số gọi (temperature, max_tokens, num_ctx, think, timeout, keep_alive, schema)
    lấy từ models.yaml. L1: temperature 0.3, max_tokens 800, num_ctx 4096, think false, timeout 120."""
    write_responses(fake_cfg, "L1", [VALID])
    gw, fake = make_gateway(fake_cfg)
    gw.json("L1", KeywordGroups, {"text": "so lanh"})
    assert len(fake.calls) == 1
    req = fake.calls[0]
    assert isinstance(req, ProviderRequest)
    assert req.task_id == "L1"
    assert req.model == "fake"
    assert req.temperature == 0.3
    assert req.max_tokens == 800
    assert req.num_ctx == 4096
    assert req.think is False
    assert req.timeout_s == 120
    assert req.keep_alive == "10m"
    # Ràng buộc schema gốc: truyền model_json_schema() cho provider (mục 11.9 bước 5)
    assert req.json_schema == KeywordGroups.model_json_schema()
    # Prompt dựng từ file Jinja2: phần cố định đứng đầu, biến đứng cuối
    assert req.prompt.startswith("Vai trò cố định.")
    assert "so lanh" in req.prompt


def test_MODEL_01_text_task(fake_cfg: dict[str, Any]) -> None:
    """Mục 11.9: tác vụ văn bản (L3) trả chuỗi qua gateway.text()."""
    write_responses(fake_cfg, "L3", ["Nhan dinh: GMV tang 20%."])
    gw, fake = make_gateway(fake_cfg)
    res = gw.text("L3", {"text": "bang so lieu"})
    assert res.status == "ok"
    assert res.output == "Nhan dinh: GMV tang 20%."
    assert res.task_id == "L3"
    assert len(fake.calls) == 1


def test_MODEL_01_subject_ref_response_file(fake_cfg: dict[str, Any], conn: sqlite3.Connection) -> None:
    """Provider fake: ưu tiên <task>/<subject_ref>.json, không có thì default.json;
    subject_ref ghi vào model_calls."""
    write_responses(fake_cfg, "L1", [VALID])
    other = {"groups": ["rieng video 1"], "count": 1}
    write_responses(fake_cfg, "L1", [other], name="vid_1")
    gw, _ = make_gateway(fake_cfg, conn)
    assert gw.json("L1", KeywordGroups, {"text": "a"}, subject_ref="vid_1").output == other
    assert gw.json("L1", KeywordGroups, {"text": "b"}, subject_ref="vid_2").output == VALID
    refs = [r["subject_ref"] for r in call_rows(conn)]
    assert refs == ["vid_1", "vid_2"]


def test_MODEL_01_embed_via_gateway(fake_cfg: dict[str, Any]) -> None:
    """Mục 11.9 E1: gateway.embed trả một vector cho mỗi văn bản; fake xác định (cùng chữ -> cùng vector)."""
    gw, _ = make_gateway(fake_cfg)
    vecs = gw.embed(["quat tan nhiet", "so lanh", "quat tan nhiet"])
    assert len(vecs) == 3
    assert all(len(v) == 8 for v in vecs)
    assert all(isinstance(x, float) for x in vecs[0])
    assert vecs[0] == vecs[2]
    assert vecs[0] != vecs[1]


def test_MODEL_01_transcribe_via_gateway(fake_cfg: dict[str, Any], tmp_path: Path) -> None:
    """Mục 11.9 S1: gateway.transcribe đọc phản hồi fake theo tên file audio (S1/<stem>.json)."""
    transcript = {"text": "xin chao", "segments": [{"start": 0.0, "end": 1.2, "text": "xin chao"}]}
    write_responses(fake_cfg, "S1", [transcript], name="clip01")
    audio = tmp_path / "clip01.wav"
    audio.write_bytes(b"RIFF0000WAVE")
    gw, _ = make_gateway(fake_cfg)
    assert gw.transcribe(audio) == transcript


# ---------------------------------------------------------------- MODEL-02


def test_MODEL_02_ok_first_try_logs_one_row(fake_cfg: dict[str, Any], conn: sqlite3.Connection) -> None:
    """Mục 24 MODEL-02, 18.1: hợp lệ ở lần 1 -> status ok, attempts 1, đúng một dòng model_calls."""
    write_responses(fake_cfg, "L1", [VALID], tokens_in=10, tokens_out=5)
    gw, fake = make_gateway(fake_cfg, conn)
    res = gw.json("L1", KeywordGroups, {"text": "so lanh"})
    assert res.status == "ok"
    assert res.attempts == 1
    assert res.fallback_used is False
    assert res.prompt_version == "v1"
    assert (res.tokens_in, res.tokens_out) == (10, 5)
    assert len(fake.calls) == 1
    assert count_calls(conn) == 1
    row = call_rows(conn)[0]
    assert row["task_id"] == "L1"
    assert row["model_ref"] == res.model_ref
    assert row["prompt_version"] == "v1"
    assert row["input_hash"]
    assert row["attempt"] == 1
    assert row["is_fallback"] == 0
    assert row["status"] == "ok"
    assert (row["tokens_in"], row["tokens_out"]) == (10, 5)


def test_MODEL_02_repaired_after_invalid(fake_cfg: dict[str, Any], conn: sqlite3.Connection) -> None:
    """Mục 24 MODEL-02: không parse được, sai schema, rồi hợp lệ;
    retries=2 -> repaired, attempts 3, 3 dòng."""
    assert fake_cfg["tasks"]["L1"]["retries"] == 2
    write_responses(fake_cfg, "L1", [NOT_JSON, MISSING_GROUPS, VALID])
    gw, fake = make_gateway(fake_cfg, conn)
    res = gw.json("L1", KeywordGroups, {"text": "so lanh"})
    assert res.status == "repaired"
    assert res.attempts == 3
    assert res.output == VALID
    assert len(fake.calls) == 3
    assert count_calls(conn) == 3
    rows = call_rows(conn)
    assert [r["attempt"] for r in rows] == [1, 2, 3]
    assert [r["is_fallback"] for r in rows] == [0, 0, 0]
    assert rows[-1]["status"] == "repaired"


def test_MODEL_02_repair_prompt_contains_validation_error(fake_cfg: dict[str, Any]) -> None:
    """Mục 11.9 bước 6: lần gửi lại kèm thông báo lỗi validation của Pydantic (thiếu `groups`)."""
    write_responses(fake_cfg, "L1", [MISSING_GROUPS, VALID])
    gw, fake = make_gateway(fake_cfg)
    res = gw.json("L1", KeywordGroups, {"text": "so lanh"})
    assert res.status == "repaired"
    assert len(fake.calls) == 2
    first, second = fake.calls[0].prompt, fake.calls[1].prompt
    assert second != first
    # Pydantic báo thiếu trường: msg "Field required", type "missing"
    assert "Field required" in second or "missing" in second
    assert "Field required" not in first


def test_MODEL_02_fallback_after_retries(fake_cfg: dict[str, Any], conn: sqlite3.Connection) -> None:
    """Mục 24 MODEL-02: sai đủ 1 + retries lần ở model chính -> model dự phòng (is_fallback=1).

    retries=2 -> 3 lần ở fake_text (đều sai) -> lần 4 ở fake_text_b trả hợp lệ.
    Cùng một FakeProvider nên danh sách phản hồi đi tiếp theo thứ tự.
    """
    add_fake_b(fake_cfg)
    fake_cfg["tasks"]["L1"]["fallback"] = ["fake_text_b"]
    write_responses(fake_cfg, "L1", [NOT_JSON, MISSING_GROUPS, NOT_JSON, VALID])
    gw, fake = make_gateway(fake_cfg, conn)
    res = gw.json("L1", KeywordGroups, {"text": "so lanh"})
    assert res.output == VALID
    assert res.status in {"ok", "repaired"}
    assert res.fallback_used is True
    assert res.model_ref == "fake/fake-b@b1"
    assert [c.model for c in fake.calls] == ["fake", "fake", "fake", "fake-b"]
    assert count_calls(conn) == 4
    rows = call_rows(conn)
    assert [r["is_fallback"] for r in rows] == [0, 0, 0, 1]
    assert rows[-1]["model_ref"] == "fake/fake-b@b1"


def test_MODEL_02_all_fail_status_failed(fake_cfg: dict[str, Any], conn: sqlite3.Connection) -> None:
    """Mục 24 MODEL-02: hết retries và hết fallback -> failed, output None; mỗi lần gọi một dòng.

    retries=1, fallback 1 model -> (1+1) + (1+1) = 4 lần gọi.
    """
    add_fake_b(fake_cfg)
    fake_cfg["tasks"]["L1"]["retries"] = 1
    fake_cfg["tasks"]["L1"]["fallback"] = ["fake_text_b"]
    write_responses(fake_cfg, "L1", [NOT_JSON])
    gw, fake = make_gateway(fake_cfg, conn)
    res = gw.json("L1", KeywordGroups, {"text": "so lanh"})
    assert res.status == "failed"
    assert res.output is None
    assert len(fake.calls) == 4
    assert count_calls(conn) == 4
    assert [r["is_fallback"] for r in call_rows(conn)] == [0, 0, 1, 1]


def test_MODEL_02_retries_zero(fake_cfg: dict[str, Any], conn: sqlite3.Connection) -> None:
    """Mục 19.6: retries=0, không fallback -> chỉ 1 lần gọi rồi failed."""
    fake_cfg["tasks"]["L1"]["retries"] = 0
    write_responses(fake_cfg, "L1", [NOT_JSON, VALID])
    gw, fake = make_gateway(fake_cfg, conn)
    res = gw.json("L1", KeywordGroups, {"text": "so lanh"})
    assert res.status == "failed"
    assert len(fake.calls) == 1
    assert count_calls(conn) == 1


def test_MODEL_02_cost_usd(fake_cfg: dict[str, Any], conn: sqlite3.Connection) -> None:
    """Mục 11.9: cost_usd = tokens_in/1e6*price.in + tokens_out/1e6*price.out.

    Giá 0,10 / 0,50 USD mỗi 1M token; 1000 token vào, 200 token ra:
    1000/1e6*0.10 + 200/1e6*0.50 = 0.0001 + 0.0001 = 0.0002 USD.
    """
    fake_cfg["models"]["fake_text"]["price_usd_per_mtok"] = {"in": 0.10, "out": 0.50}
    write_responses(fake_cfg, "L1", [VALID], tokens_in=1000, tokens_out=200)
    gw, _ = make_gateway(fake_cfg, conn)
    res = gw.json("L1", KeywordGroups, {"text": "so lanh"})
    assert res.cost_usd == pytest.approx(0.0002)
    assert call_rows(conn)[0]["cost_usd"] == pytest.approx(0.0002)


def test_MODEL_02_calls_log_without_conn(fake_cfg: dict[str, Any]) -> None:
    """Mục 11.9 bước 8: không có DB thì vẫn ghi mỗi lần gọi vào gateway.calls_log."""
    write_responses(fake_cfg, "L1", [NOT_JSON, VALID])
    gw, _ = make_gateway(fake_cfg)
    gw.json("L1", KeywordGroups, {"text": "so lanh"})
    assert len(gw.calls_log) == 2
    assert all(entry["task_id"] == "L1" for entry in gw.calls_log)
    assert all("status" in entry for entry in gw.calls_log)


def test_MODEL_02_cache_hit_skips_provider(fake_cfg: dict[str, Any], tmp_path: Path) -> None:
    """Mục 11.9 bước 9: cùng task + model_ref + prompt_version + input đã ok -> trả cache, không gọi."""
    write_responses(fake_cfg, "L1", [VALID])
    gw, fake = make_gateway(fake_cfg, cache_dir=tmp_path / "cache")
    r1 = gw.json("L1", KeywordGroups, {"text": "so lanh"})
    r2 = gw.json("L1", KeywordGroups, {"text": "so lanh"})
    assert len(fake.calls) == 1
    assert r2.output == r1.output == VALID
    # Input khác -> gọi lại
    gw.json("L1", KeywordGroups, {"text": "quat tan nhiet"})
    assert len(fake.calls) == 2


def test_MODEL_02_cache_persists_across_gateways(fake_cfg: dict[str, Any], tmp_path: Path) -> None:
    """Mục 11.9 (lô chạy qua đêm): chạy lại bằng gateway mới cùng cache_dir bỏ qua lệnh đã có kết quả."""
    write_responses(fake_cfg, "L1", [VALID])
    gw1, fake1 = make_gateway(fake_cfg, cache_dir=tmp_path / "cache")
    gw1.json("L1", KeywordGroups, {"text": "so lanh"})
    gw2, fake2 = make_gateway(fake_cfg, cache_dir=tmp_path / "cache")
    res = gw2.json("L1", KeywordGroups, {"text": "so lanh"})
    assert len(fake1.calls) == 1
    assert len(fake2.calls) == 0
    assert res.output == VALID


def test_MODEL_02_cache_key_includes_model_ref(fake_cfg: dict[str, Any], tmp_path: Path) -> None:
    """Mục 11.9 bước 9: đổi model -> model_ref khác -> không dùng cache cũ."""
    write_responses(fake_cfg, "L1", [VALID])
    gw1, _ = make_gateway(fake_cfg, cache_dir=tmp_path / "cache")
    gw1.json("L1", KeywordGroups, {"text": "so lanh"})
    cfg_b = copy.deepcopy(fake_cfg)
    add_fake_b(cfg_b)
    cfg_b["tasks"]["L1"]["model"] = "fake_text_b"
    gw2, fake2 = make_gateway(cfg_b, cache_dir=tmp_path / "cache")
    gw2.json("L1", KeywordGroups, {"text": "so lanh"})
    assert len(fake2.calls) == 1


def test_MODEL_02_failed_result_not_cached(fake_cfg: dict[str, Any], tmp_path: Path) -> None:
    """Mục 11.9 bước 9: chỉ cache kết quả ok; lần failed không được trả lại từ cache."""
    fake_cfg["tasks"]["L1"]["retries"] = 0
    write_responses(fake_cfg, "L1", [NOT_JSON, VALID])
    gw, fake = make_gateway(fake_cfg, cache_dir=tmp_path / "cache")
    assert gw.json("L1", KeywordGroups, {"text": "so lanh"}).status == "failed"
    res = gw.json("L1", KeywordGroups, {"text": "so lanh"})
    assert len(fake.calls) == 2
    assert res.status == "ok"
    assert res.output == VALID


# ---------------------------------------------------------------- MODEL-03


def test_MODEL_03_network_is_blocked() -> None:
    """Mục 24 MODEL-03: fixture autouse chặn mọi kết nối mạng trong test."""
    import socket

    with pytest.raises(RuntimeError, match="network disabled"):
        socket.create_connection(("127.0.0.1", 11434), timeout=1)
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        with pytest.raises(RuntimeError, match="network disabled"):
            s.connect(("127.0.0.1", 11434))
    finally:
        s.close()


def test_MODEL_03_full_flow_with_fake_no_network(fake_cfg: dict[str, Any], conn: sqlite3.Connection) -> None:
    """Mục 24 MODEL-03: json, text, embed, transcribe chạy trọn với provider fake khi mạng bị chặn."""
    write_responses(fake_cfg, "L2", [VALID])
    write_responses(fake_cfg, "L3", ["ok"])
    write_responses(fake_cfg, "S1", [{"text": "a", "segments": []}])
    gw = ModelGateway(load_models_config(fake_cfg), conn)
    assert gw.json("L2", KeywordGroups, {"text": "x"}).status == "ok"
    assert gw.text("L3", {"text": "x"}).status == "ok"
    assert len(gw.embed(["x"])) == 1
    assert gw.transcribe(responses_dir(fake_cfg) / "khong_co.wav") == {"text": "a", "segments": []}


def test_MODEL_03_fake_provider_has_no_network_imports() -> None:
    """Mục 11.9 (provider fake): không mở kết nối mạng – không import thư viện mạng."""
    src = (ROOT / "src" / "models" / "providers" / "fake.py").read_text(encoding="utf-8")
    for mod in ["socket", "urllib", "http.client", "httpx", "requests", "_http", "aiohttp"]:
        assert f"import {mod}" not in src
        assert f"from {mod}" not in src


def test_MODEL_03_sdk_imports_only_in_src_models() -> None:
    """Mục 11.9, skill model-gateway quy tắc 1: chỉ src/models/ được import SDK model."""
    sdks = ["ollama", "anthropic", "openai", "google.genai", "sentence_transformers", "faster_whisper"]
    offenders = []
    for py in (ROOT / "src").rglob("*.py"):
        if (ROOT / "src" / "models") in py.parents:
            continue
        text = py.read_text(encoding="utf-8")
        for sdk in sdks:
            if f"import {sdk}" in text or f"from {sdk}" in text:
                offenders.append(f"{py.relative_to(ROOT)}: {sdk}")
    assert offenders == []


# ---------------------------------------------------------------- MODEL-04


def test_MODEL_04_overflow_blocks_call(fake_cfg: dict[str, Any], conn: sqlite3.Connection) -> None:
    """Mục 24 MODEL-04: prompt vượt num_ctx − max_tokens -> context_overflow, không gọi model.

    L1: num_ctx 4096, max_tokens 800 -> giới hạn 3296 token.
    12000 ký tự / 3 ký tự mỗi token (mặc định) = 4000 token > 3296.
    """
    write_responses(fake_cfg, "L1", [VALID])
    gw, fake = make_gateway(fake_cfg, conn)
    res = gw.json("L1", KeywordGroups, {"text": "a" * 12000})
    assert res.status == "context_overflow"
    assert res.output is None
    assert fake.calls == []
    rows = call_rows(conn)
    assert len(rows) == 1
    assert rows[0]["status"] == "context_overflow"


def test_MODEL_04_under_limit_is_called(fake_cfg: dict[str, Any]) -> None:
    """Mục 24 MODEL-04: 3000 ký tự ≈ 1000 token + phần cố định < 3296 -> gọi bình thường."""
    write_responses(fake_cfg, "L1", [VALID])
    gw, fake = make_gateway(fake_cfg)
    res = gw.json("L1", KeywordGroups, {"text": "a" * 3000})
    assert res.status == "ok"
    assert len(fake.calls) == 1


def test_MODEL_04_chars_per_token_from_runtime(fake_cfg: dict[str, Any]) -> None:
    """Mục 11.9 bước 4 (ngưỡng đọc từ configs/): runtime.chars_per_token = 1.

    3500 ký tự / 1 = 3500 token > 3296 -> overflow (với mặc định 3 thì ≈ 1167 token, không vượt).
    """
    fake_cfg["runtime"]["chars_per_token"] = 1
    write_responses(fake_cfg, "L1", [VALID])
    gw, fake = make_gateway(fake_cfg)
    assert gw.json("L1", KeywordGroups, {"text": "a" * 3500}).status == "context_overflow"
    assert fake.calls == []


def test_MODEL_04_images_count_toward_context(fake_cfg: dict[str, Any], png_bytes: bytes) -> None:
    """Mục 11.9 bước 4: mỗi ảnh tính runtime.image_tokens (mặc định 800).

    L2 đặt num_ctx 4096, max_tokens 1000 -> giới hạn 3096 token.
    3 ảnh: 2400 + prompt ngắn (< 20 token) < 3096 -> gọi.
    4 ảnh: 3200 > 3096 -> context_overflow, không gọi.
    """
    fake_cfg["tasks"]["L2"]["num_ctx"] = 4096
    fake_cfg["tasks"]["L2"]["max_tokens"] = 1000
    write_responses(fake_cfg, "L2", [VALID])
    gw, fake = make_gateway(fake_cfg)
    ok = gw.json("L2", KeywordGroups, {"text": "x"}, images=[png_bytes] * 3)
    assert ok.status == "ok"
    assert len(fake.calls) == 1
    assert len(fake.calls[0].images) == 3
    over = gw.json("L2", KeywordGroups, {"text": "y"}, images=[png_bytes] * 4)
    assert over.status == "context_overflow"
    assert len(fake.calls) == 1


def test_MODEL_04_num_ctx_none_uses_model_max_ctx(fake_cfg: dict[str, Any]) -> None:
    """Mục 11.9 bước 4: tác vụ không khai num_ctx -> dùng max_ctx của model.

    L1 dùng model riêng max_ctx = 4096 (các tác vụ khác giữ fake_text vì num_ctx của chúng > 4096),
    L1.max_tokens 800 -> giới hạn 3296; 12000 ký tự ≈ 4000 token -> overflow.
    """
    fake_cfg["models"]["fake_small"] = {
        "provider": "fake",
        "model": "fake-small",
        "capabilities": {"vision": True, "json_schema": True, "max_ctx": 4096},
    }
    fake_cfg["tasks"]["L1"]["model"] = "fake_small"
    fake_cfg["tasks"]["L1"]["num_ctx"] = None
    write_responses(fake_cfg, "L1", [VALID])
    gw, fake = make_gateway(fake_cfg)
    assert gw.json("L1", KeywordGroups, {"text": "a" * 12000}).status == "context_overflow"
    assert fake.calls == []


def test_MODEL_04_shrink_then_call(fake_cfg: dict[str, Any]) -> None:
    """Mục 11.9 bước 4: vượt -> rút gọn theo quy tắc của tác vụ rồi tính lại; vừa -> gọi."""
    write_responses(fake_cfg, "L1", [VALID])
    gw, fake = make_gateway(fake_cfg)
    seen: list[dict[str, Any]] = []

    def shrink(variables: dict[str, Any]) -> dict[str, Any] | None:
        seen.append(variables)
        return {"text": variables["text"][:300]}

    res = gw.json("L1", KeywordGroups, {"text": "a" * 12000}, shrink=shrink)
    assert res.status == "ok"
    assert len(seen) >= 1
    assert len(fake.calls) == 1
    assert "a" * 301 not in fake.calls[0].prompt


def test_MODEL_04_shrink_exhausted_overflow(fake_cfg: dict[str, Any], conn: sqlite3.Connection) -> None:
    """Mục 24 MODEL-04: rút gọn không được nữa (shrink trả None) mà vẫn vượt
    -> context_overflow, không gọi."""
    write_responses(fake_cfg, "L1", [VALID])
    gw, fake = make_gateway(fake_cfg, conn)
    res = gw.json("L1", KeywordGroups, {"text": "a" * 12000}, shrink=lambda _v: None)
    assert res.status == "context_overflow"
    assert fake.calls == []
    assert [r["status"] for r in call_rows(conn)] == ["context_overflow"]


def test_MODEL_04_token_estimate_formula() -> None:
    """Mục 11.9 bước 4: ước tính = ceil(len(prompt)/chars_per_token) + số ảnh × image_tokens.

    Tính tay kiểm điểm biên dùng ở trên: ceil(12000/3) = 4000; ceil(3500/1) = 3500; 4 × 800 = 3200.
    """
    assert math.ceil(12000 / 3) == 4000 > 4096 - 800
    assert math.ceil(3500 / 1) == 3500 > 4096 - 800
    assert 4 * 800 > 4096 - 1000 > 3 * 800


# ---------------------------------------------------------------- MODEL-05


def test_MODEL_05_live_rejects_trial(fake_cfg: dict[str, Any]) -> None:
    """Mục 24 MODEL-05: --live từ chối tác vụ trial khi không có --allow-trial; không gọi provider."""
    write_responses(fake_cfg, "L1", [VALID])
    write_responses(fake_cfg, "L3", ["x"])
    gw, fake = make_gateway(fake_cfg, live=True)
    assert gw.effective_status("L1") == "trial"
    with pytest.raises(TrialNotAllowed):
        gw.json("L1", KeywordGroups, {"text": "so lanh"})
    with pytest.raises(TrialNotAllowed):
        gw.text("L3", {"text": "x"})
    assert fake.calls == []


def test_MODEL_05_live_allow_trial_runs(fake_cfg: dict[str, Any]) -> None:
    """Mục 11.9 bước 1: --allow-trial cho phép tác vụ trial và ghi model_status = trial."""
    write_responses(fake_cfg, "L1", [VALID])
    gw, fake = make_gateway(fake_cfg, live=True, allow_trial=True)
    res = gw.json("L1", KeywordGroups, {"text": "so lanh"})
    assert res.status == "ok"
    assert len(fake.calls) == 1
    assert gw.model_status("L1") == "trial"


def test_MODEL_05_not_live_runs_trial(fake_cfg: dict[str, Any]) -> None:
    """Mục 11.9: không --live (dry-run/test) thì tác vụ trial vẫn chạy với fake."""
    write_responses(fake_cfg, "L1", [VALID])
    gw, _ = make_gateway(fake_cfg)
    assert gw.json("L1", KeywordGroups, {"text": "so lanh"}).status == "ok"


def test_MODEL_05_yaml_qualified_without_db_is_trial(fake_cfg: dict[str, Any]) -> None:
    """Mục 11.10: models.yaml ghi qualified nhưng không có DB kiểm định -> vẫn trial."""
    fake_cfg["tasks"]["L1"]["status"] = "qualified"
    gw, _ = make_gateway(fake_cfg, live=True)
    assert gw.effective_status("L1") == "trial"
    with pytest.raises(TrialNotAllowed):
        gw.json("L1", KeywordGroups, {"text": "so lanh"})


def _qualified_setup(fake_cfg: dict[str, Any]) -> str:
    """L1 qualified trong yaml, fake_text digest d1; trả model_ref thật lấy từ một lần gọi."""
    fake_cfg["models"]["fake_text"]["digest"] = "d1"
    fake_cfg["tasks"]["L1"]["status"] = "qualified"
    write_responses(fake_cfg, "L1", [VALID])
    probe, _ = make_gateway(fake_cfg)
    ref = probe.json("L1", KeywordGroups, {"text": "probe"}).model_ref
    assert ref == "fake/fake@d1"
    return ref


def test_MODEL_05_qualified_with_approved_row(fake_cfg: dict[str, Any], conn: sqlite3.Connection) -> None:
    """Mục 11.10: yaml qualified + dòng model_qualifications passed=1, đã duyệt, khớp model/digest/prompt
    -> qualified; --live chạy không cần --allow-trial."""
    ref = _qualified_setup(fake_cfg)
    insert_qualification(conn, task_id="L1", model_key="fake_text", model_ref=ref, prompt_version="v1")
    gw, fake = make_gateway(fake_cfg, conn, live=True)
    assert gw.effective_status("L1") == "qualified"
    res = gw.json("L1", KeywordGroups, {"text": "so lanh"})
    assert res.status == "ok"
    assert len(fake.calls) == 1
    assert gw.model_status("L1") == "qualified"


def test_MODEL_05_yaml_trial_with_row_is_trial(fake_cfg: dict[str, Any], conn: sqlite3.Connection) -> None:
    """Mục 11.10: có dòng kiểm định nhưng yaml vẫn ghi trial -> trial (code không tự đổi status)."""
    ref = _qualified_setup(fake_cfg)
    insert_qualification(conn, task_id="L1", model_key="fake_text", model_ref=ref, prompt_version="v1")
    fake_cfg["tasks"]["L1"]["status"] = "trial"
    gw, _ = make_gateway(fake_cfg, conn, live=True)
    assert gw.effective_status("L1") == "trial"


@pytest.mark.parametrize(("passed", "approved_by"), [(1, None), (0, "Dung")])
def test_MODEL_05_unapproved_or_failed_row_is_trial(
    fake_cfg: dict[str, Any], conn: sqlite3.Connection, passed: int, approved_by: str | None
) -> None:
    """Mục 11.10: chưa `models approve` (approved_by NULL) hoặc không đạt (passed=0) -> trial."""
    ref = _qualified_setup(fake_cfg)
    insert_qualification(
        conn,
        task_id="L1",
        model_key="fake_text",
        model_ref=ref,
        prompt_version="v1",
        passed=passed,
        approved_by=approved_by,
    )
    gw, _ = make_gateway(fake_cfg, conn, live=True)
    assert gw.effective_status("L1") == "trial"


def test_MODEL_05_digest_change_back_to_trial(fake_cfg: dict[str, Any], conn: sqlite3.Connection) -> None:
    """Mục 24 MODEL-05: đổi digest của model sau khi kiểm định -> trial; --live bị từ chối."""
    ref = _qualified_setup(fake_cfg)
    insert_qualification(conn, task_id="L1", model_key="fake_text", model_ref=ref, prompt_version="v1")
    fake_cfg["models"]["fake_text"]["digest"] = "d2"
    gw, fake = make_gateway(fake_cfg, conn, live=True)
    assert gw.effective_status("L1") == "trial"
    with pytest.raises(TrialNotAllowed):
        gw.json("L1", KeywordGroups, {"text": "so lanh"})
    assert fake.calls == []


def test_MODEL_05_prompt_version_change_back_to_trial(
    fake_cfg: dict[str, Any], conn: sqlite3.Connection, tmp_path: Path
) -> None:
    """Mục 24 MODEL-05: đổi prompt sang v2 -> prompt_version khác dòng kiểm định -> trial."""
    ref = _qualified_setup(fake_cfg)
    insert_qualification(conn, task_id="L1", model_key="fake_text", model_ref=ref, prompt_version="v1")
    v2 = tmp_path / "prompts" / "L1" / "v2.md"
    v2.write_text("Vai trò cố định, bản 2.\n{{ text }}", encoding="utf-8")
    fake_cfg["tasks"]["L1"]["prompt"] = str(v2)
    gw, _ = make_gateway(fake_cfg, conn, live=True)
    assert gw.effective_status("L1") == "trial"


def test_MODEL_05_model_change_back_to_trial(fake_cfg: dict[str, Any], conn: sqlite3.Connection) -> None:
    """Mục 24 MODEL-05: đổi tasks.L1.model sang model khác -> model_key không khớp -> trial."""
    ref = _qualified_setup(fake_cfg)
    insert_qualification(conn, task_id="L1", model_key="fake_text", model_ref=ref, prompt_version="v1")
    add_fake_b(fake_cfg)
    fake_cfg["tasks"]["L1"]["model"] = "fake_text_b"
    gw, _ = make_gateway(fake_cfg, conn, live=True)
    assert gw.effective_status("L1") == "trial"


def test_MODEL_05_prompt_version_is_file_stem(tmp_path: Path) -> None:
    """Mục 11.9 bước 3: prompt Jinja2; prompt_version = tên file không đuôi."""
    p = tmp_path / "prompts" / "L1" / "v3.md"
    p.parent.mkdir(parents=True)
    p.write_text("Vai trò cố định.\n{{ text }}", encoding="utf-8")
    template, version = load_prompt(p)
    assert version == "v3"
    assert "{{ text }}" in template
    rendered, version2 = render(p, {"text": "xin chao"})
    assert version2 == "v3"
    assert rendered.startswith("Vai trò cố định.")
    assert rendered.rstrip().endswith("xin chao")


# ---------------------------------------------------------------- MODEL-06


def test_MODEL_06_gateway_cannot_be_built_with_non_vision_model(fake_cfg: dict[str, Any]) -> None:
    """Mục 24 MODEL-06: tác vụ có ảnh (L2) trỏ tới model không có vision -> lỗi khi nạp cấu hình."""
    fake_cfg["models"]["fake_text_only"] = {
        "provider": "fake",
        "model": "fake-text-only",
        "capabilities": {"vision": False, "json_schema": True, "max_ctx": 131072},
    }
    fake_cfg["tasks"]["L2"]["model"] = "fake_text_only"
    with pytest.raises(ValidationError, match="vision"):
        ModelGateway(load_models_config(fake_cfg))


def test_MODEL_06_gateway_cannot_be_built_when_num_ctx_exceeds(fake_cfg: dict[str, Any]) -> None:
    """Mục 24 MODEL-06: num_ctx vượt max_ctx -> lỗi khi nạp cấu hình (fake_text max_ctx 4096 < L2 16384)."""
    fake_cfg["models"]["fake_text"]["capabilities"]["max_ctx"] = 4096
    with pytest.raises(ValidationError, match="max_ctx"):
        ModelGateway(load_models_config(fake_cfg))


def test_MODEL_06_images_to_non_vision_model_rejected(fake_cfg: dict[str, Any], png_bytes: bytes) -> None:
    """Mục 11.9 bước 2: gửi ảnh cho tác vụ có model không có vision -> lỗi cấu hình, không gọi."""
    fake_cfg["models"]["fake_text_only"] = {
        "provider": "fake",
        "model": "fake-text-only",
        "capabilities": {"vision": False, "json_schema": True, "max_ctx": 131072},
    }
    fake_cfg["tasks"]["L1"]["model"] = "fake_text_only"  # L1 không thuộc VISION_TASKS nên nạp được
    write_responses(fake_cfg, "L1", [VALID])
    gw, fake = make_gateway(fake_cfg)
    with pytest.raises(ConfigError):
        gw.json("L1", KeywordGroups, {"text": "x"}, images=[png_bytes])
    assert fake.calls == []


# ---------------------------------------------------------------- MODEL-07

LEGACY_KEY = "ANTHROPIC" + "_API_KEY"  # ghép chuỗi để chính file test không chứa tên biến


def test_MODEL_07_config_rejects_non_svf_api_key_env(models_cfg_dict: dict[str, Any]) -> None:
    """Mục 24 MODEL-07: api_key_env của provider phải có tiền tố SVF_."""
    models_cfg_dict["providers"]["anthropic"]["api_key_env"] = LEGACY_KEY
    with pytest.raises(ValidationError, match="SVF_"):
        ModelsConfig.model_validate(models_cfg_dict)


def test_MODEL_07_config_allows_null_api_key_env(models_cfg_dict: dict[str, Any]) -> None:
    """Mục 11.9: provider local (lmstudio) có api_key_env null vẫn hợp lệ; yaml thật nạp được."""
    assert models_cfg_dict["providers"]["lmstudio"]["api_key_env"] is None
    cfg = ModelsConfig.model_validate(models_cfg_dict)
    for name, prov in cfg.providers.items():
        env = prov.get("api_key_env")
        assert env is None or env.startswith("SVF_"), name


def test_MODEL_07_src_never_mentions_legacy_key() -> None:
    """Mục 24 MODEL-07: không file .py nào trong src/ chứa tên biến ANTHROPIC_API_KEY."""
    offenders = [
        str(py.relative_to(ROOT)) for py in (ROOT / "src").rglob("*.py") if LEGACY_KEY in py.read_text("utf-8")
    ]
    assert offenders == []


def test_MODEL_07_get_api_key_rejects_non_svf(tmp_path: Path) -> None:
    """Mục 24 MODEL-07: tên biến không có tiền tố SVF_ -> ValueError."""
    from src.models.secrets import get_api_key

    with pytest.raises(ValueError):
        get_api_key(LEGACY_KEY, env_file=tmp_path / ".env")
    with pytest.raises(ValueError):
        get_api_key("GEMINI_API_KEY", env_file=tmp_path / ".env")


def test_MODEL_07_get_api_key_reads_svf_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Mục 11.9: khóa đọc từ biến SVF_* trong môi trường."""
    from src.models.secrets import get_api_key

    monkeypatch.setenv("SVF_ANTHROPIC_API_KEY", "svf-secret")
    assert get_api_key("SVF_ANTHROPIC_API_KEY", env_file=tmp_path / ".env") == "svf-secret"


def test_MODEL_07_get_api_key_reads_env_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Mục 11.9: không có trong môi trường thì đọc dòng NAME=value trong .env
    (file tạm, không phải .env thật)."""
    from src.models.secrets import get_api_key

    monkeypatch.delenv("SVF_GEMINI_API_KEY", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text(f"{LEGACY_KEY}=leak\nSVF_GEMINI_API_KEY=g-123\n", encoding="utf-8")
    assert get_api_key("SVF_GEMINI_API_KEY", env_file=env_file) == "g-123"


def test_MODEL_07_legacy_env_never_returned(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Mục 24 MODEL-07: ANTHROPIC_API_KEY có trong môi trường và .env nhưng không bao giờ được trả về."""
    from src.models.secrets import get_api_key

    monkeypatch.setenv(LEGACY_KEY, "sk-leak")
    monkeypatch.delenv("SVF_ANTHROPIC_API_KEY", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text(f"{LEGACY_KEY}=sk-leak-file\n", encoding="utf-8")
    assert get_api_key("SVF_ANTHROPIC_API_KEY", env_file=env_file) is None


# ---------------------------------------------------------------- LLM-01


def test_LLM_01_output_matches_schema(fake_cfg: dict[str, Any]) -> None:
    """Mục 24 LLM-01: kết quả ok là dict đã kiểm bằng Pydantic (model_dump) đúng schema."""
    write_responses(fake_cfg, "L1", [VALID])
    gw, fake = make_gateway(fake_cfg)
    res = gw.json("L1", KeywordGroups, {"text": "so lanh"})
    assert res.status == "ok"
    assert KeywordGroups.model_validate(res.output).model_dump() == res.output
    assert fake.calls[0].json_schema == KeywordGroups.model_json_schema()


def test_LLM_01_wrong_type_is_not_accepted(fake_cfg: dict[str, Any]) -> None:
    """Mục 24 LLM-01: JSON đúng cú pháp nhưng sai kiểu (groups là chuỗi) không được trả như ok."""
    fake_cfg["tasks"]["L1"]["retries"] = 0
    write_responses(fake_cfg, "L1", [{"groups": 5, "count": "hai"}])
    gw, _ = make_gateway(fake_cfg)
    res = gw.json("L1", KeywordGroups, {"text": "so lanh"})
    assert res.status == "failed"
    assert res.output is None


def test_LLM_01_fail_has_log_and_retry(fake_cfg: dict[str, Any], conn: sqlite3.Connection) -> None:
    """Mục 24 LLM-01: sai mãi -> failed kèm log: 1 + retries dòng model_calls, dòng cuối status failed,
    có ghi lỗi (cột error) cho lần sai."""
    write_responses(fake_cfg, "L1", [NOT_JSON])
    gw, fake = make_gateway(fake_cfg, conn)
    res = gw.json("L1", KeywordGroups, {"text": "so lanh"})
    assert res.status == "failed"
    assert res.output is None
    assert len(fake.calls) == 3  # 1 + retries(2)
    rows = call_rows(conn)
    assert len(rows) == 3
    assert rows[-1]["status"] == "failed"
    assert all(r["error"] for r in rows)
