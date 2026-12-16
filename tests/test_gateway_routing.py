"""Lệnh gọi LLM của cleaner, trend analyze và trend scripts phải đi qua Model Gateway (CLAUDE.md, mục 11.9).

Kiểm: cost guard, ghi `model_calls`, chặn tác vụ trial, chặn lời thoại nguồn ở L7/L9 (REF-06).
Provider giả, không gọi model thật.
"""

from __future__ import annotations

import json
import re
import sqlite3
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from src.analysis.transcript_cleaner import clean_transcript_segments
from src.analysis.trend_report import analyze_trends_with_llm
from src.core.db import open_db
from src.models.cli import block_paid_calls
from src.models.config import load_models_config
from src.models.gateway import ModelGateway
from src.models.providers.base import ProviderResponse
from src.production.trend_script_generator import generate_scripts_from_trends

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "Mặt lưng điện thoại hít chặt giảm nhiệt cực nhanh khi chơi Genshin suốt buổi trưa"


def _script(line: str) -> dict[str, Any]:
    return {
        "script_id": "KB01",
        "tieu_de": "Thử",
        "goc_xu_huong": "Góc thử",
        "hook_type": "noi_dau",
        "format": "demo_dung_thu",
        "phong_cach": "Tự nhiên",
        "hook_3s_dau": line,
        "beats": [{"phan": "hook", "tu_giay": 0.0, "den_giay": 5.0, "loi_thoai": line}],
        "objections_da_xu_ly": [],
        "cta_chot": "Bấm giỏ hàng",
    }


class Recorder:
    """Provider giả: ghi lại mọi request, trả lần lượt các phản hồi (hết thì lặp phản hồi cuối)."""

    def __init__(self, *outputs: dict[str, Any]) -> None:
        self.outputs = list(outputs)
        self.requests: list[Any] = []

    def generate(self, req: Any) -> ProviderResponse:
        self.requests.append(req)
        out = self.outputs[min(len(self.requests), len(self.outputs)) - 1]
        return ProviderResponse(text=json.dumps(out, ensure_ascii=False))


class NoEmbed:
    def embed(self, model: str, texts: list[str]) -> list[list[float]]:
        raise RuntimeError("test không dùng E1")


@pytest.fixture
def conn(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    c = open_db(tmp_path / "factory.db")
    c.execute(
        "INSERT INTO discovered_videos (video_id, canonical_url, provider_name, download_status, transcript_text) "
        "VALUES ('9001', 'https://www.tiktok.com/@demo/video/9001', 'manual_urls', 'fetched', ?)",
        (json.dumps([{"start": 0.0, "end": 6.0, "text": SOURCE}], ensure_ascii=False),),
    )
    c.commit()
    yield c
    c.close()


def _gateway(
    conn: sqlite3.Connection, provider: Recorder, *, paid: bool = False, allow_trial: bool = True
) -> ModelGateway:
    cfg = load_models_config()
    key = cfg.tasks["L7"].model
    if paid:
        cfg.models[key].price_usd_per_mtok = {"in": 1.0, "out": 1.0}
    providers = {cfg.models[key].provider: provider, cfg.models[cfg.tasks["E1"].model].provider: NoEmbed()}
    return ModelGateway(cfg, conn, live=True, allow_trial=allow_trial, providers=providers, cost_guard=block_paid_calls)


def _clean(gw: ModelGateway) -> None:
    clean_transcript_segments(gw, "9001", [{"start": 0.0, "end": 2.0, "text": "sọ lạnh nè"}])


def _trend(gw: ModelGateway) -> None:
    summary = dict.fromkeys(
        [
            "total_videos",
            "unique_script_clusters",
            "duplicate_video_count",
            "hook_types",
            "formats",
            "kieu_loi",
            "cta_types",
            "duration_stats",
        ],
        0,
    )
    analyze_trends_with_llm(gw, {**summary, "clusters": [], "top_hooks": []}, [{"video_id": "9001"}])


def _scripts(gw: ModelGateway, out_dir: Path, insights: dict[str, Any] | None = None) -> dict[str, Any]:
    assert gw.conn is not None
    return generate_scripts_from_trends(
        gw.conn,
        trend_report={"summary": {}, "insights": insights or {}},
        gateway=gw,
        count=1,
        batch_size=5,
        out_dir=out_dir,
        write_files=False,
    )


def _call(kind: str, gw: ModelGateway, tmp_path: Path) -> None:
    if kind == "L1":
        _clean(gw)
    elif kind == "L3":
        _trend(gw)
    else:
        _scripts(gw, tmp_path)


@pytest.mark.parametrize("kind", ["L1", "L3", "L7"])
def test_paid_model_is_stopped_by_cost_guard(kind: str, conn: sqlite3.Connection, tmp_path: Path) -> None:
    provider = Recorder({})
    _call(kind, _gateway(conn, provider, paid=True), tmp_path)
    assert provider.requests == []


@pytest.mark.parametrize("kind", ["L1", "L3", "L7"])
def test_trial_task_needs_allow_trial(kind: str, conn: sqlite3.Connection, tmp_path: Path) -> None:
    provider = Recorder({})
    _call(kind, _gateway(conn, provider, allow_trial=False), tmp_path)
    assert provider.requests == []


@pytest.mark.parametrize("kind", ["L1", "L3", "L7"])
def test_call_is_logged_in_model_calls(kind: str, conn: sqlite3.Connection, tmp_path: Path) -> None:
    provider = Recorder({})
    _call(kind, _gateway(conn, provider), tmp_path)
    assert provider.requests
    rows = conn.execute("SELECT COUNT(*) FROM model_calls WHERE task_id = ?", (kind,)).fetchone()
    assert rows[0] >= 1


def test_REF_06_source_text_in_trend_insights_is_dropped_from_L7(conn: sqlite3.Connection, tmp_path: Path) -> None:
    provider = Recorder({"scripts": [_script("Máy nóng quá thì thử món nhỏ gọn này xem sao.")]})
    insights = {"pain_points_khach_hang": [SOURCE, "Nóng máy tụt khung hình"]}
    res = _scripts(_gateway(conn, provider), tmp_path, insights)
    writer = [r for r in provider.requests if r.task_id == "L7"]
    assert writer, "lô sinh kịch bản không được chết vì một câu insight trùng lời gốc"
    assert SOURCE not in writer[0].prompt
    assert "Nóng máy tụt khung hình" in writer[0].prompt
    assert res["count_generated"] == 1


def test_REF_06_repair_of_a_copied_script_does_not_resend_the_copy(conn: sqlite3.Connection, tmp_path: Path) -> None:
    provider = Recorder(
        {"scripts": [_script(SOURCE)]}, {"scripts": [_script("Cầm máy lâu mà rát tay thì xem thử món này.")]}
    )
    res = _scripts(_gateway(conn, provider), tmp_path)
    repair = [r for r in provider.requests if r.task_id == "L9"]
    assert len(repair) == 1, "kịch bản bị chép vẫn phải tới được lượt sửa"
    assert SOURCE not in repair[0].prompt
    assert "source_copy_lexical" in repair[0].prompt
    assert SOURCE not in res["scripts"][0]["loi_thoai_day_du"]


def test_only_the_gateway_calls_providers() -> None:
    offenders = [
        str(p.relative_to(ROOT))
        for p in (ROOT / "src").rglob("*.py")
        if "models" not in p.relative_to(ROOT / "src").parts[:1]
        and re.search(r"\.generate\(|ProviderRequest\(", p.read_text(encoding="utf-8"))
    ]
    assert offenders == []
