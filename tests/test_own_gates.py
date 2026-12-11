"""S-032: phán quyết G-1, G-2, G-4 của video tự làm chỉ `pass` khi nguồn đầy đủ (Dũng chốt 11/12/2026; D-044, D-054).

Dữ liệu giả của chạy thử (D-034), không mạng.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

import pytest

from src.core.db import open_db
from src.pilot.own_gates import ai_label_verdict, make_own_verdicts, rights_verdict


@pytest.fixture
def conn() -> sqlite3.Connection:
    c = open_db(":memory:")
    c.execute(
        "INSERT INTO products (product_id, sku_code, product_name, product_profile_json) VALUES ('p1', 'K', 'SP', '{}')"
    )
    for aid, rights in (("a_owned", "owned"), ("a_ref", "reference_only"), ("a_pending", "permission_pending")):
        c.execute(
            "INSERT INTO media_assets (asset_id, product_id, asset_type, file_path, rights_status) "
            "VALUES (?, 'p1', 'raw_footage', ?, ?)",
            (aid, f"/x/{aid}.mp4", rights),
        )
        c.execute(
            "INSERT INTO clips (clip_id, asset_id, product_id, file_path, start_ms, end_ms, duration_sec, width, "
            "height, fps, role_tags_json, review_status, is_active) "
            "VALUES (?, ?, 'p1', ?, 0, 1000, 1, 480, 854, 25, '[]', 'usable', 1)",
            (f"c_{aid}", aid, f"/x/{aid}.mp4"),
        )
    c.execute(
        "INSERT INTO creative_genomes (genome_id, product_id, pipeline_type, generation, genes_json, operation, "
        "status) VALUES ('g_real', 'p1', 'real_footage', 1, '{}', 'seed', 'active'), "
        "('g_ai', 'p1', 'ai_character', 1, '{}', 'seed', 'active')"
    )
    c.commit()
    return c


def plan(*clips: str, **extra: Any) -> dict[str, Any]:
    return {"slots": [{"slot_id": 1, "clip_ids": list(clips)}], **extra}


def test_G2_owned_clips_pass(conn: sqlite3.Connection) -> None:
    assert rights_verdict(conn, plan("c_a_owned")) == "pass"


def test_G2_reference_only_fails_and_unclear_or_missing_is_unverified(conn: sqlite3.Connection) -> None:
    assert rights_verdict(conn, plan("c_a_owned", "c_a_ref")) == "fail"
    assert rights_verdict(conn, plan("c_a_pending")) == "unverified"
    assert rights_verdict(conn, plan("c_khong_co")) == "unverified"
    assert rights_verdict(conn, {"slots": []}) == "unverified"


def test_G4_flag_must_be_explicit_and_ai_video_needs_label(conn: sqlite3.Connection) -> None:
    assert ai_label_verdict(conn, {"genome_id": "g_real", "disclosure_required": False}) == "pass"
    assert ai_label_verdict(conn, {"genome_id": "g_ai", "disclosure_required": True}) == "pass"
    assert ai_label_verdict(conn, {"genome_id": "g_ai", "disclosure_required": False}) == "fail"
    assert ai_label_verdict(conn, {"genome_id": "g_real"}) == "unverified"
    assert ai_label_verdict(conn, {"genome_id": "g_khong_co", "disclosure_required": False}) == "unverified"


class BrokenMedia:
    def extract_frames(self, *a: Any, **k: Any) -> list[Any]:
        raise RuntimeError("ffmpeg lỗi")


def test_G1_error_in_duplicate_check_is_unverified_not_pass(conn: sqlite3.Connection, tmp_path: Path) -> None:
    fn = make_own_verdicts(
        conn,
        variant_code="V1",
        channel_id="CH",
        embedder=None,
        media=BrokenMedia(),
        pub_cfg={"duplicate": {"frames_for_check": 4}},
    )
    out = fn(tmp_path / "final.mp4", plan("c_a_owned", genome_id="g_real", disclosure_required=False))
    assert out == {"G-1": "unverified", "G-2": "pass", "G-4": "pass"}
