"""Tách gen video học và bảng gen trội (D-063). Không gọi model thật: gateway giả."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from src.core.db import open_db
from src.discovery.deduplicator import upsert_video
from src.evolution import gene_table as gt

GENES = {
    "mo_dau": "tra_loi_binh_luan",
    "van_de": "pin",
    "kieu_demo": "deo_thu",
    "cau_truc": "van_de_giai_phap",
    "noi_gia": "con_so_cu_the",
    "chot": "chi_vao_gio",
}
CFG = {
    "min_videos": 4,
    "min_gap": 0.15,
    "min_creators": 3,
    "same_price_band_groups": ["ho_van", "cong_nghe_1_3tr"],
    "same_price_band_genes": ["noi_gia", "chot"],
}


class FakeGateway:
    def __init__(self, outputs: list[dict[str, Any] | None]) -> None:
        self.outputs = outputs
        self.prompts: list[str] = []

    def json_prompt(self, task_id: str, schema: Any, prompt: str, **_kw: Any) -> Any:
        self.prompts.append(prompt)
        out = self.outputs.pop(0)
        return SimpleNamespace(output=out, status="ok" if out else "failed")


def _db(tmp_path: Path, *, transcript: list[dict[str, Any]] | None) -> Any:
    conn = open_db(tmp_path / "t.db")
    upsert_video(
        conn,
        {
            "video_id": "v1",
            "canonical_url": "https://www.tiktok.com/@a/video/1",
            "product_ids": [],
            "provider_name": "manual_urls",
            "source_paths": ["manual"],
            "download_status": "none",
        },
    )
    if transcript is not None:
        conn.execute(
            "UPDATE discovered_videos SET transcript_text = ? WHERE video_id = 'v1'",
            (json.dumps(transcript, ensure_ascii=False),),
        )
        conn.execute(
            "INSERT INTO video_analyses (analysis_id, video_id, analysis_json) VALUES ('x', 'v1', ?)",
            (json.dumps({"asl_giay": 1.5, "do_dai_giay": 42.0, "v3": {"scenes": []}}),),
        )
    conn.commit()
    return conn


def test_extract_reads_transcript_and_adds_measured_genes(tmp_path: Path) -> None:
    conn = _db(tmp_path, transcript=[{"start": 0, "end": 2, "text": "pin dùng cả ngày"}])
    gw = FakeGateway([dict(GENES)])
    out = gt.extract_one(conn, gw, "v1", caption="tai nghe")
    assert out == {**GENES, "nhip": "nhanh", "do_dai": "30_60s"}
    assert "pin dùng cả ngày" in gw.prompts[0]


def test_extract_skips_video_without_analysis(tmp_path: Path) -> None:
    conn = _db(tmp_path, transcript=None)
    gw = FakeGateway([dict(GENES)])
    assert gt.extract_one(conn, gw, "v1", caption="") is None
    assert gw.prompts == []


def test_extract_retries_once_then_gives_up(tmp_path: Path) -> None:
    conn = _db(tmp_path, transcript=[])
    assert gt.extract_one(conn, FakeGateway([None, dict(GENES)]), "v1", caption="") is not None
    assert gt.extract_one(conn, FakeGateway([None, None]), "v1", caption="") is None


@pytest.mark.parametrize(("asl", "expected"), [(None, None), (1.9, "nhanh"), (2.0, "vua"), (4.0, "vua"), (4.1, "cham")])
def test_pace(asl: float | None, expected: str | None) -> None:
    assert gt.pace(asl) == expected


@pytest.mark.parametrize(("sec", "expected"), [(None, None), (29.9, "duoi_30s"), (60, "30_60s"), (61, "tren_60s")])
def test_length(sec: float | None, expected: str | None) -> None:
    assert gt.length_bucket(sec) == expected


def _rows(spec: list[tuple[int, str, str, str, str]]) -> list[dict[str, Any]]:
    """(số video, tot|kem, nhóm, kênh, giá trị mo_dau); kênh có '*' thì mỗi video một kênh."""
    rows = []
    for n, label, group, creator, value in spec:
        for i in range(n):
            rows.append(
                {
                    "nhom_ban": label,
                    "nhom": group,
                    "creator": f"{creator}{i}" if creator.endswith("*") else creator,
                    "genes": {"mo_dau": value, "chot": value},
                }
            )
    return rows


def _find(table: list[dict[str, Any]], gene: str, value: str) -> dict[str, Any]:
    return next(r for r in table if r["gene"] == gene and r["value"] == value)


def test_dominant_needs_gap_and_several_creators() -> None:
    bt = "tai_nghe_bluetooth"
    rows = _rows([(6, "tot", bt, "k*", "hoi"), (4, "tot", bt, "k*", "khac"), (10, "kem", bt, "z*", "khac")])
    row = _find(gt.dominance(rows, CFG), "mo_dau", "hoi")
    assert (row["n_tot"], row["n_kem"], row["creators"], row["ket_luan"]) == (6, 0, 6, "troi")


def test_same_gap_from_one_creator_is_only_a_candidate() -> None:
    bt = "tai_nghe_bluetooth"
    rows = _rows([(6, "tot", bt, "mot_kenh", "keo"), (4, "tot", bt, "k*", "khac"), (10, "kem", bt, "z*", "khac")])
    assert _find(gt.dominance(rows, CFG), "mo_dau", "keo")["ket_luan"] == "thu"


def test_value_common_in_weak_videos_is_recessive() -> None:
    bt = "tai_nghe_bluetooth"
    rows = _rows([(10, "tot", bt, "k*", "hay"), (6, "kem", bt, "z*", "do"), (4, "kem", bt, "z*", "hay")])
    assert _find(gt.dominance(rows, CFG), "mo_dau", "do")["ket_luan"] == "lan"


def test_too_few_videos_is_unclear() -> None:
    bt = "tai_nghe_bluetooth"
    rows = _rows([(3, "tot", bt, "k*", "hiem"), (7, "tot", bt, "k*", "khac"), (10, "kem", bt, "z*", "khac")])
    assert _find(gt.dominance(rows, CFG), "mo_dau", "hiem")["ket_luan"] == "chua_ro"


def test_closing_genes_only_count_same_price_band() -> None:
    rows = _rows(
        [
            (8, "tot", "tai_nghe_bluetooth", "k*", "re"),
            (5, "tot", "ho_van", "h*", "bao_hanh"),
            (5, "kem", "cong_nghe_1_3tr", "c*", "khac"),
        ]
    )
    table = gt.dominance(rows, CFG)
    assert not [r for r in table if r["gene"] == "chot" and r["value"] == "re"]
    assert _find(table, "chot", "bao_hanh")["ket_luan"] == "troi"
    assert _find(table, "mo_dau", "re")["n_tot"] == 8


def test_run_is_resumable_and_writes_report(tmp_path: Path) -> None:
    conn = _db(tmp_path, transcript=[])
    csv_path = tmp_path / "set.csv"
    with csv_path.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["nhom", "nhom_ban", "video_id", "creator_handle", "caption_text"])
        w.writerow(["ho_van", "tot", "v1", "a", "xin"])
        w.writerow(["ho_van", "kem", "v2", "b", "chua tai duoc"])
    out = tmp_path / "out"
    summary = gt.run(conn, FakeGateway([dict(GENES)]), csv_path, out, CFG)
    assert summary == {"total": 2, "done": 1, "missing": ["v2"]}
    assert "Bảng gen trội" in (out / "bang_gen_troi.md").read_text(encoding="utf-8")
    assert isinstance(json.loads((out / "bang_gen_troi.json").read_text(encoding="utf-8")), list)
    again = FakeGateway([])
    assert gt.run(conn, again, csv_path, out, CFG)["done"] == 1
    assert again.prompts == []
