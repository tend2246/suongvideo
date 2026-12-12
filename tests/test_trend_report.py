"""Kiểm tra bước phân tích & lọc xu hướng lô video đã inspect (`src/analysis/trend_report.py`)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

from src.analysis.trend_report import (
    cluster_duplicate_scripts,
    collect_batch_videos,
    render_trend_markdown,
    run_trend_analysis,
    script_similarity,
    summarize_trend_stats,
)
from src.core.db import open_db
from src.models.config import load_models_config
from src.models.gateway import ModelGateway
from src.models.providers.base import ProviderResponse

ROOT = Path(__file__).resolve().parents[1]


def _seed_video(
    conn: Any,
    vid: str,
    *,
    creator: str,
    transcript: list[dict[str, Any]],
    hook_type: str,
    fmt: str = "demo_dung_thu",
    gmv: float | None = None,
    duration_sec: float = 35.0,
) -> None:
    conn.execute(
        "INSERT INTO discovered_videos (video_id, canonical_url, provider_name, creator_name, "
        "download_status, transcript_text, duration_sec, caption, product_ids_json) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            vid,
            f"https://www.tiktok.com/@{creator}/video/{vid}",
            "manual_urls",
            creator,
            "fetched",
            json.dumps(transcript, ensure_ascii=False),
            duration_sec,
            "Sò lạnh K52 gaming",
            json.dumps(["1737346155651237176"]),
        ),
    )
    conn.execute(
        "INSERT INTO video_features (video_id, schema_version, sample_role, features_json, confidence) "
        "VALUES (?, ?, ?, ?, ?)",
        (
            vid,
            "j8a-v1",
            "product_lookup",
            json.dumps(
                {
                    "video_id": vid,
                    "hook_type": hook_type,
                    "hook_dien_giai": f"Mở đầu kiểu {hook_type}",
                    "format": fmt,
                    "kieu_loi": "chia_se_trai_nghiem",
                    "cta_type": "truc_tiep",
                    "cta_giay": 30.0,
                    "do_dai_giay": duration_sec,
                    "storyboard_source": "transcript",
                },
                ensure_ascii=False,
            ),
            0.85,
        ),
    )
    if gmv is not None:
        conn.execute(
            "INSERT INTO video_metric_snapshots (snapshot_id, video_id, observed_at, gmv, views) "
            "VALUES (?, ?, ?, ?, ?)",
            (f"snap_{vid}", vid, "2026-12-12T10:00:00Z", gmv, int(gmv * 2)),
        )


def test_script_similarity_and_duplicate_clustering(tmp_path: Path) -> None:
    s1 = "Cuối cùng thì mình cũng tìm thấy chiếc sò lạnh làm mát xuống âm 9 độ C cho điện thoại rồi anh em ơi."
    s2 = "Cuối cùng thì mình cũng tìm thấy chiếc sò lạnh làm mát xuống âm 9 độ C cho điện thoại rồi các bác ơi!"
    s3 = "Mùa hè chơi Genshin Impact nóng máy tụt FPS? Thử ngay quạt tản nhiệt từ tính công suất lớn này nhé."
    assert script_similarity(s1, s2) >= 0.55
    assert script_similarity(s1, s3) < 0.2

    db_path = tmp_path / "factory.db"
    conn = open_db(db_path)
    try:
        _seed_video(
            conn,
            "1001",
            creator="kenh_a",
            transcript=[{"start": 0.0, "end": 5.0, "text": s1}],
            hook_type="ket_qua_truoc",
            gmv=12000.0,
        )
        _seed_video(
            conn,
            "1002",
            creator="kenh_b",
            transcript=[{"start": 0.0, "end": 5.0, "text": s2}],
            hook_type="ket_qua_truoc",
            gmv=3000.0,
        )
        _seed_video(
            conn,
            "1003",
            creator="kenh_c",
            transcript=[{"start": 0.0, "end": 5.0, "text": s3}],
            hook_type="noi_dau",
            gmv=15000.0,
        )
        conn.commit()

        videos = collect_batch_videos(conn)
        clusters, unique = cluster_duplicate_scripts(videos, similarity_threshold=0.55)
        assert len(videos) == 3
        assert len(clusters) == 2
        assert len(unique) == 2

        # Cụm trùng phải chọn video GMV cao hơn (1001) làm đại diện
        dup_cluster = next(c for c in clusters if c["size"] == 2)
        assert dup_cluster["representative"]["video_id"] == "1001"
        assert set(m["video_id"] for m in dup_cluster["members"]) == {"1001", "1002"}

        summary = summarize_trend_stats(videos, unique, clusters)
        assert summary["unique_script_clusters"] == 2
        assert summary["duplicate_video_count"] == 1
        # Sau lọc trùng chỉ còn 1 ket_qua_truoc và 1 noi_dau (không bị đếm đúp thành 2 ket_qua_truoc)
        hooks_map = {r["value"]: r["count"] for r in summary["hook_types"]}
        assert hooks_map == {"ket_qua_truoc": 1, "noi_dau": 1}
    finally:
        conn.close()


def test_run_trend_analysis_offline_and_live_llm(tmp_path: Path) -> None:
    db_path = tmp_path / "factory.db"
    out_dir = tmp_path / "trend_reports"
    conn = open_db(db_path)
    try:
        _seed_video(
            conn,
            "2001",
            creator="demo1",
            transcript=[{"start": 0.0, "end": 4.0, "text": "Chơi game nóng máy tụt FPS dùng ngay sò lạnh K52."}],
            hook_type="noi_dau",
            gmv=5000.0,
        )
        _seed_video(
            conn,
            "2002",
            creator="demo2",
            transcript=[{"start": 0.0, "end": 4.0, "text": "Đặt nhiệt kế lên mặt sò lạnh giảm ngay âm 9 độ C."}],
            hook_type="ket_qua_truoc",
            gmv=9000.0,
        )
        conn.commit()

        # 1. Offline mode (không cần LLM)
        off = run_trend_analysis(conn, out_dir=out_dir, write_files=True)
        assert off["llm_status"] == "skipped"
        assert (out_dir / "latest.md").is_file()
        assert (out_dir / "latest.json").is_file()
        assert "Thống kê cấu trúc xu hướng" in (out_dir / "latest.md").read_text(encoding="utf-8")

        # 2. Live mode với mocked Gateway provider
        cfg = load_models_config()
        gw = ModelGateway(cfg, conn, live=True, allow_trial=True, source_guard=None)

        class FakeTrendProvider:
            def generate(self, req: object) -> ProviderResponse:
                return ProviderResponse(
                    text=json.dumps(
                        {
                            "tong_quan_thi_truong": "Thị trường tập trung test nhiệt độ trực tiếp và đánh nỗi đau tụt FPS.",
                            "goc_tiep_can_thang": [
                                {
                                    "ten_goc": "Test nhiệt độ trực tiếp + chơi game nặng",
                                    "ti_le_xuat_hien": "2/2 cụm độc lập",
                                    "hook_pattern": "Đưa con số âm độ hoặc tình huống tụt FPS ngay 3 giây đầu",
                                    "cau_truc_dan_dat": "Hook -> Demo gắn lưng máy -> Đo nhiệt -> Phụ kiện tặng kèm -> CTA",
                                    "ly_do_hieu_qua": "Chứng minh trực quan ngay lập tức",
                                    "luu_y_tranh_bao_hoa": "Đổi bối cảnh game và tình huống mở đầu thay vì đọc lại văn mẫu",
                                }
                            ],
                            "cong_thuc_hook_hieu_qua": [
                                {
                                    "ten_cong_thuc": "Nỗi đau game thủ + giải pháp tức thì",
                                    "cau_truc_khung": "[Tình huống nóng/giật khi chơi game] -> [Lắp thiết bị hạ nhiệt ngay]",
                                    "vi_du_dien_giai": "Vào giao tranh máy nóng tụt khung hình, kẹp thử sò lạnh xem tụt mấy độ",
                                    "phu_hop_voi": "Sản phẩm tản nhiệt / phụ kiện gaming",
                                }
                            ],
                            "pain_points_khach_hang": ["Nóng máy tụt FPS khi chơi Genshin, PUBG"],
                            "proof_va_objection": ["Tặng miếng dán từ tính / ngàm kẹp cho máy Android không có MagSafe"],
                            "khuyen_nghi_buoc_sau": ["Viết 5 biến thể Hook test nhiệt độ cho video mới"],
                        },
                        ensure_ascii=False,
                    )
                )

        l3_key = cfg.tasks["L3"].model
        gw._providers[gw.spec(l3_key).provider] = FakeTrendProvider()
        live_rep = run_trend_analysis(conn, gateway=gw, out_dir=out_dir, write_files=True)
        assert live_rep["llm_status"] == "ok"
        md = render_trend_markdown(live_rep)
        assert "Test nhiệt độ trực tiếp + chơi game nặng" in md
        assert "Nỗi đau game thủ + giải pháp tức thì" in md
    finally:
        conn.close()


def test_makefile_trend_targets_parse() -> None:
    for cmd in (["make", "-n", "trend-report"], ["make", "-n", "trend-analyze"]):
        res = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=False)
        assert res.returncode == 0, f"{cmd} failed: {res.stderr}"
