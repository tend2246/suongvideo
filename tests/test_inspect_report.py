"""Kiểm tra `scripts/inspect_report.py` và các target `make inspect*` trong `Makefile`."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from inspect_report import collect_inspected_videos, count_pending, main, render_markdown  # noqa: E402
from src.core.db import open_db  # noqa: E402


def test_inspect_report_renders_s1_v3_and_j8a(tmp_path: Path) -> None:
    db_path = tmp_path / "factory.db"
    cache_dir = tmp_path / "reference_cache"
    out_dir = tmp_path / "inspect_reports"
    vid = "7691614911352343815"

    conn = open_db(db_path)
    try:
        conn.execute(
            "INSERT INTO discovered_videos (video_id, canonical_url, provider_name, download_status, "
            "transcript_text, duration_sec, caption, creator_name) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                vid,
                f"https://www.tiktok.com/@demo/video/{vid}",
                "manual_urls",
                "deleted",
                json.dumps([{"start": 0.0, "end": 2.5, "text": "Quạt tản nhiệt gắn vào mát liền"}], ensure_ascii=False),
                24.0,
                "Test sò lạnh",
                "demo",
            ),
        )
        conn.execute(
            "INSERT INTO video_analyses (analysis_id, video_id, analysis_json, model_ref, confidence) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                "a1",
                vid,
                json.dumps(
                    {
                        "pass": "2-3",
                        "so_canh": 2,
                        "asl_giay": 12.0,
                        "do_dai_giay": 24.0,
                        "scenes": [{"index": 0, "t": 0.0}, {"index": 1, "t": 12.0}],
                        "v3": {
                            "a5": 2,
                            "a6": 2,
                            "c2": 2,
                            "confidence": 0.9,
                            "scenes": [
                                {
                                    "index": 0,
                                    "mo_ta": "Cầm điện thoại gắn quạt sau lưng",
                                    "loai_canh": "pov",
                                    "san_pham_xuat_hien": True,
                                    "visual_hook": "Đóng sương bề mặt",
                                }
                            ],
                        },
                    },
                    ensure_ascii=False,
                ),
                "ollama:qwen3.5:4b",
                0.9,
            ),
        )
        conn.execute(
            "INSERT INTO video_features (video_id, schema_version, sample_role, features_json, confidence, model_ref) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                vid,
                "j8a-v1",
                "product_lookup",
                json.dumps(
                    {
                        "video_id": vid,
                        "hook_type": "ket_qua_truoc",
                        "hook_dien_giai": "Cho thấy nhiệt độ giảm nhanh ngay đầu video",
                        "format": "demo_dung_thu",
                        "kieu_loi": "noi_truoc_camera",
                        "cta_type": "truc_tiep",
                        "cta_giay": 20.0,
                        "lo_san_pham_giay": 0.5,
                        "nhac_gia": False,
                        "nhac_khuyen_mai": True,
                        "chu_tren_man_hinh": True,
                        "nhac_mood": "nhanh",
                        "storyboard_source": "media",
                        "confidence": 0.85,
                        "kich_ban_dien_giai": [
                            {"phan": "hook", "tu_giay": 0.0, "den_giay": 3.0, "y_chinh": "Đo nhiệt độ thực tế"}
                        ],
                        "storyboard": [
                            {
                                "tu_giay": 0.0,
                                "den_giay": 12.0,
                                "loai_canh": "pov",
                                "hanh_dong": "Đặt nhiệt kế lên mặt sò lạnh",
                                "san_pham_hien": True,
                                "chu_tren_man_hinh": "Giảm nhiệt tức thì",
                                "chuyen_canh": "cat",
                                "nhip_nhac": "nhanh",
                            }
                        ],
                        "claims": [{"giay": 5.0, "claim_type": "ket_qua", "tom_luoc": "Hạ nhiệt nhanh khi chơi game"}],
                    },
                    ensure_ascii=False,
                ),
                0.85,
                "ollama:qwen3.5:4b",
            ),
        )
        conn.commit()
        assert count_pending(conn, cache_dir) == 0
        items = collect_inspected_videos(conn)
    finally:
        conn.close()

    md = render_markdown(items)
    assert f"## Video `{vid}`" in md
    assert "Quạt tản nhiệt gắn vào mát liền" in md
    assert "Cầm điện thoại gắn quạt sau lưng" in md
    assert "ket_qua_truoc" in md
    assert "Đặt nhiệt kế lên mặt sò lạnh" in md

    rc = main(["--db", str(db_path), "--out-dir", str(out_dir)])
    assert rc == 0
    assert (out_dir / "latest.md").is_file()


def test_count_pending_detects_fetched_cache_dir(tmp_path: Path) -> None:
    db_path = tmp_path / "factory.db"
    cache_dir = tmp_path / "reference_cache"
    vid = "7710975887725825300"
    (cache_dir / vid).mkdir(parents=True)

    conn = open_db(db_path)
    try:
        conn.execute(
            "INSERT INTO discovered_videos (video_id, canonical_url, provider_name, download_status) "
            "VALUES (?, ?, ?, ?)",
            (vid, f"https://www.tiktok.com/@demo/video/{vid}", "manual_urls", "fetched"),
        )
        conn.commit()
        assert count_pending(conn, cache_dir) == 1
        assert count_pending(conn, cache_dir, video_ids=["khong_ton_tai"]) == 0
    finally:
        conn.close()


def test_makefile_inspect_targets_parse() -> None:
    for cmd in (
        ["make", "-n", "inspect-plan"],
        ["make", "-n", "inspect"],
        ["make", "-n", "inspect-report"],
    ):
        res = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=False)
        assert res.returncode == 0, f"{cmd} failed: {res.stderr}"
