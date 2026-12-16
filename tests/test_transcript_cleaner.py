"""Kiểm tra agent lọc chính tả `transcript_cleaner` và bộ xuất phụ đề `.srt`."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

from src.analysis.transcript_cleaner import (
    clean_transcript_segments,
    format_srt_timestamp,
    segments_to_srt,
)
from src.models.config import load_models_config
from src.models.gateway import ModelGateway
from src.models.providers.base import ProviderResponse


def test_format_srt_timestamp_and_segments_to_srt() -> None:
    assert format_srt_timestamp(0.0) == "00:00:00,000"
    assert format_srt_timestamp(2.345) == "00:00:02,345"
    assert format_srt_timestamp(62.5) == "00:01:02,500"

    srt = segments_to_srt(
        [
            {"start": 0.0, "end": 2.4, "text": "  Sò lạnh  hạ nhiệt  xuống âm 9 độ C. "},
            {"start": 2.4, "end": 3.0, "text": "   "},
            {"start": 3.0, "end": 5.5, "text": "Nhấp vào giỏ hàng góc trái nha anh em."},
        ]
    )
    assert srt == (
        "1\n"
        "00:00:00,000 --> 00:00:02,400\n"
        "Sò lạnh hạ nhiệt xuống âm 9 độ C.\n\n"
        "2\n"
        "00:00:03,000 --> 00:00:05,500\n"
        "Nhấp vào giỏ hàng góc trái nha anh em.\n"
    )


def test_clean_transcript_preserves_timestamps_and_rejects_hallucinations() -> None:
    cfg = load_models_config()
    gw = ModelGateway(cfg, live=False, source_guard=None)
    raw = [
        {"start": 0.25, "end": 3.1, "text": "Chiếc sọ lạnh làm mát âm chính độ xê anh em ơi"},
        {"start": 3.1, "end": 6.4, "text": "Đèn nét a di bi nhìn cực kỳ ghê minh luôn"},
        {"start": 6.4, "end": 9.0, "text": "Nhấp vào vỏ hàng góc trái mua ngay nha"},
        {"start": 9.0, "end": 11.2, "text": "Bảo hành chính hãng mười hai tháng"},
    ]

    def fake_cleaner(batch: list[dict[str, Any]], meta: dict[str, Any]) -> dict[int, str]:
        assert "caption" in meta
        return {
            1: "Chiếc sò lạnh làm mát âm 9 độ C anh em ơi",
            2: "Đèn LED RGB nhìn cực kỳ gaming luôn",
            3: "Xin lỗi, tôi không thể chỉnh sửa đoạn hội thoại này theo yêu cầu",
            4: "",
        }

    res = clean_transcript_segments(
        gw,
        "vid1",
        raw,
        metadata={"caption": "Sò lạnh Soxi RGB gaming"},
        cleaner_fn=fake_cleaner,
    )
    assert res["status"] == "ok"
    segs = res["segments"]
    assert [(s["start"], s["end"]) for s in segs] == [(0.25, 3.1), (3.1, 6.4), (6.4, 9.0), (9.0, 11.2)]
    assert segs[0]["text"] == "Chiếc sò lạnh làm mát âm 9 độ C anh em ơi"
    assert segs[1]["text"] == "Đèn LED RGB nhìn cực kỳ gaming luôn"
    # Câu từ chối và câu rỗng phải fallback về bản gốc S1
    assert segs[2]["text"] == raw[2]["text"]
    assert segs[3]["text"] == raw[3]["text"]
    assert len(res["changes"]) == 2


def test_clean_transcript_live_gateway_provider_and_error_fallback() -> None:
    cfg = load_models_config()
    captured: list[Any] = []

    class FakeTextProvider:
        def generate(self, req: Any) -> ProviderResponse:
            captured.append(req)
            return ProviderResponse(
                text=json.dumps(
                    {
                        "segments": [
                            {"id": 1, "text": "Cuối cùng thì mình cũng tìm thấy sò lạnh Soxi rồi anh em ơi"},
                        ]
                    },
                    ensure_ascii=False,
                )
            )

    gw = ModelGateway(cfg, live=True, allow_trial=True, source_guard=None)
    gw._providers[gw.spec(cfg.tasks["L1"].model).provider] = FakeTextProvider()

    out = clean_transcript_segments(
        gw,
        "vid2",
        [{"start": 0.0, "end": 2.5, "text": "Cuối cùng thì mình cũng tìm thấy sọ lạnh xô xi rồi anh em ơi"}],
        metadata={"caption": "Sò lạnh Soxi"},
    )
    assert out["status"] == "ok"
    assert out["segments"][0]["text"] == "Cuối cùng thì mình cũng tìm thấy sò lạnh Soxi rồi anh em ơi"
    assert len(captured) == 1

    class BrokenProvider:
        def generate(self, req: Any) -> ProviderResponse:
            raise RuntimeError("timeout")

    gw_broken = ModelGateway(cfg, live=True, allow_trial=True, source_guard=None)
    gw_broken._providers[gw_broken.spec(cfg.tasks["L1"].model).provider] = BrokenProvider()
    orig = [{"start": 0.0, "end": 2.0, "text": "Câu gốc giữ nguyên"}]
    out_err = clean_transcript_segments(gw_broken, "vid3", orig)
    assert out_err["status"] == "failed"
    assert out_err["segments"] == orig
    assert SimpleNamespace(**out_err).changes == []
