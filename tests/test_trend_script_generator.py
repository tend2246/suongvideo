"""Kiểm tra sinh 10 kịch bản khác nhau từ báo cáo xu hướng (`trend_script_generator.py`)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

from src.core.db import open_db
from src.models.config import load_models_config
from src.models.gateway import ModelGateway
from src.models.providers.base import ProviderResponse
from src.production.trend_script_generator import generate_scripts_from_trends

ROOT = Path(__file__).resolve().parents[1]


def _seed_source_db(conn: Any) -> None:
    conn.execute(
        "INSERT INTO discovered_videos (video_id, canonical_url, provider_name, creator_name, "
        "download_status, transcript_text, duration_sec, caption, product_ids_json) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            "9001",
            "https://www.tiktok.com/@demo/video/9001",
            "manual_urls",
            "demo",
            "fetched",
            json.dumps(
                [
                    {"start": 0.0, "end": 4.0, "text": "Sò lạnh K52 đông được cả đá cho anh em luôn nha."},
                    {"start": 4.0, "end": 8.0, "text": "Mặt lưng điện thoại hít chặt giảm nhiệt cực nhanh khi chơi Genshin."},
                ],
                ensure_ascii=False,
            ),
            30.0,
            "Sò lạnh K52 âm 9 độ C",
            json.dumps(["p1"]),
        ),
    )
    conn.execute(
        "INSERT INTO video_features (video_id, schema_version, sample_role, features_json, confidence) "
        "VALUES (?, ?, ?, ?, ?)",
        (
            "9001",
            "j8a-v1",
            "product_lookup",
            json.dumps(
                {
                    "video_id": "9001",
                    "hook_type": "ket_qua_truoc",
                    "hook_dien_giai": "Đưa ngay khả năng làm lạnh sâu ở đầu video",
                    "format": "demo_dung_thu",
                    "kieu_loi": "chia_se_trai_nghiem",
                    "cta_type": "truc_tiep",
                    "do_dai_giay": 30.0,
                    "storyboard_source": "transcript",
                },
                ensure_ascii=False,
            ),
            0.85,
        ),
    )
    conn.commit()


def test_generate_scripts_plan_without_live(tmp_path: Path) -> None:
    db_path = tmp_path / "factory.db"
    conn = open_db(db_path)
    try:
        _seed_source_db(conn)
        plan = generate_scripts_from_trends(conn, count=10, write_files=False)
        assert plan["status"] == "planned"
        assert plan["count_requested"] == 10
        assert len(plan["archetypes"]) == 10
        assert plan["archetypes"][0]["slot"] == "KB01"
        assert plan["archetypes"][-1]["slot"] == "KB10"
    finally:
        conn.close()


def test_generate_10_distinct_scripts_exports_md_json_srt_and_checks_anticopy(tmp_path: Path) -> None:
    db_path = tmp_path / "factory.db"
    out_dir = tmp_path / "generated_scripts"
    conn = open_db(db_path)
    try:
        _seed_source_db(conn)
        trend_report = {
            "generated_date": "2026-12-12",
            "summary": {"unique_script_clusters": 1, "hook_types": [{"value": "ket_qua_truoc", "count": 1, "pct": 100.0}], "duration_stats": {"median_sec": 30.0}, "top_hooks": []},
            "insights": {
                "tong_quan_thi_truong": "Tập trung demo làm mát nhanh cho game thủ.",
                "goc_tiep_can_thang": [{"ten_goc": "Test nhiệt trực tiếp"}],
                "cong_thuc_hook_hieu_qua": [],
                "pain_points_khach_hang": ["Nóng máy tụt FPS"],
                "proof_va_objection": ["Tặng miếng dán từ tính cho máy Android"],
                "khuyen_nghi_buoc_sau": ["Đa dạng hóa câu mở đầu 3s"],
            },
        }
        cfg = load_models_config()
        gw = ModelGateway(cfg, conn, live=True, allow_trial=True, source_guard=None)

        call_counter = {"n": 0}

        distinct_bodies = [
            "Gắn mặt từ tính lên điện thoại giúp hạ nhiệt nhanh rõ rệt khi chiến game nặng.",
            "Cơ chế bán dẫn hút nhiệt tức thì, giữ màn hình luôn sáng mượt không bị tụt khung hình.",
            "Thiết kế nhỏ gọn ôm sát lưng máy, đi kèm miếng dán từ tính cho mọi dòng Android.",
            "Quạt chạy êm ru không lọt tạp âm vào mic khi anh em livestream bán hàng hay gọi đồng đội.",
            "Đèn LED đổi màu cực chất kết hợp ba mức làm mát tùy chỉnh theo nhu cầu chơi game.",
            "Cắm nguồn vào là mặt lạnh xuống sâu chỉ sau vài giây, hạn chế nóng tay khó chịu.",
            "Bộ sản phẩm đầy đủ ngàm kẹp và cáp sạc, mua về dùng ngay không tốn thêm chi phí.",
            "Bảo hành đổi mới rõ ràng giúp người dùng yên tâm sử dụng cày rank xuyên trưa.",
            "Nhiệt độ giảm ổn định khi quay video ngoài trời nắng nóng hoặc chỉnh sửa clip dài.",
            "Tích hợp màn hình hiển thị độ thực tế ngay trên lưng để dễ dàng theo dõi khi dùng.",
        ]
        distinct_hooks = [
            "Chơi game mùa nóng mà điện thoại bỏng rát tụt khung hình thì thử ngay món này.",
            "Ba lý do khiến chiếc tản nhiệt từ tính này đang bán chạy nhất tuần qua.",
            "Đừng vội mua quạt tản nhiệt giá rẻ nếu bạn chưa kiểm tra mặt lạnh bán dẫn.",
            "Tại sao quay video ngoài trời hay bị giảm độ sáng màn hình đột ngột?",
            "Kiểm chứng thực tế khả năng làm lạnh sâu chỉ sau mười giây cắm điện.",
            "Hôm qua cày rank liên tục hai tiếng mà lưng máy vẫn mát lạnh bất ngờ.",
            "So sánh nhanh phụ kiện tản nhiệt kèm sẵn ngàm kẹp có thật sự đáng tiền?",
            "Máy không hỗ trợ sạc không dây từ tính thì có gắn được cục tản nhiệt này không?",
            "Gọn nhẹ đúng bằng lòng bàn tay nhưng gánh mượt mọi tựa game đồ họa cao.",
            "Sò lạnh K52 đông được cả đá cho anh em luôn nha mọi người ơi.",
        ]

        class FakeScriptWriter:
            def generate(self, req: Any) -> ProviderResponse:
                subj = str(getattr(req, "subject_ref", ""))
                if subj.startswith("repair_"):
                    call_counter["n"] += 1
                    # Giả lập ca vẫn không đạt sau repair để kiểm tra Verifier giữ nhãn HUY
                    copied = distinct_hooks[9]
                    return ProviderResponse(
                        text=json.dumps(
                            {
                                "scripts": [
                                    {
                                        "script_id": "KB10",
                                        "tieu_de": "Sửa thử KB10",
                                        "goc_xu_huong": "Góc 10",
                                        "hook_type": "ket_qua_truoc",
                                        "format": "demo_dung_thu",
                                        "phong_cach": "Tự nhiên",
                                        "hook_3s_dau": copied,
                                        "beats": [
                                            {"phan": "hook", "tu_giay": 0.0, "den_giay": 4.5, "loi_thoai": copied},
                                            {"phan": "body", "tu_giay": 4.5, "den_giay": 10.5, "loi_thoai": distinct_bodies[9]},
                                            {"phan": "cta", "tu_giay": 10.5, "den_giay": 14.5, "loi_thoai": "Nhấp ngay giỏ hàng góc trái màn hình đặt nhé."},
                                        ],
                                        "objections_da_xu_ly": [],
                                        "cta_chot": "Nhấp giỏ hàng góc trái",
                                    }
                                ]
                            },
                            ensure_ascii=False,
                        )
                    )

                start_idx = call_counter["n"] * 5 + 1
                call_counter["n"] += 1
                batch = []
                for offset in range(5):
                    idx = start_idx + offset
                    slot = f"KB{idx:02d}"
                    hook_line = distinct_hooks[idx - 1]
                    body_line = distinct_bodies[idx - 1]
                    batch.append(
                        {
                            "script_id": slot,
                            "tieu_de": f"Ý tưởng kịch bản {idx}",
                            "goc_xu_huong": f"Góc xu hướng {idx}",
                            "hook_type": "ket_qua_truoc",
                            "format": "demo_dung_thu",
                            "phong_cach": "Tự nhiên, ngắn gọn",
                            "hook_3s_dau": hook_line,
                            "beats": [
                                {"phan": "hook", "tu_giay": 0.0, "den_giay": 4.5, "loi_thoai": hook_line, "chu_tren_man_hinh": f"Test {idx}"},
                                {"phan": "body", "tu_giay": 4.5, "den_giay": 10.5, "loi_thoai": body_line},
                                {"phan": "cta", "tu_giay": 10.5, "den_giay": 14.5, "loi_thoai": f"Nhấp giỏ hàng góc trái đặt mẫu số {idx} nhé."},
                            ],
                            "objections_da_xu_ly": ["Máy Android dùng miếng dán từ tính đi kèm"],
                            "cta_chot": "Nhấp giỏ hàng góc trái",
                        }
                    )
                return ProviderResponse(text=json.dumps({"scripts": batch}, ensure_ascii=False))

        l7_key = cfg.tasks["L7"].model
        gw._providers[gw.spec(l7_key).provider] = FakeScriptWriter()

        res = generate_scripts_from_trends(
            conn,
            trend_report=trend_report,
            gateway=gw,
            count=10,
            batch_size=5,
            out_dir=out_dir,
            write_files=True,
        )
        assert call_counter["n"] == 3  # 2 batch sinh 10 kịch bản + 1 lượt repair riêng cho KB10
        assert res["status"] == "ok"
        assert res["count_generated"] == 10
        assert (out_dir / "latest.md").is_file()
        assert (out_dir / "latest.json").is_file()
        assert (out_dir / "gene_bank.json").is_file()
        for i in range(1, 11):
            srt = out_dir / "srt" / f"KB{i:02d}.srt"
            assert srt.is_file(), f"Thiếu {srt}"

        # KB01..KB09 phải đạt DANG, còn KB10 cố tình trùng cụm nguồn phải bị gắn HUY + anti_copy_ok=False
        assert res["scripts"][0]["anti_copy_ok"] is True
        assert res["scripts"][0]["status"] == "DANG"
        assert res["scripts"][9]["anti_copy_ok"] is False
        assert res["scripts"][9]["status"] == "HUY"
    finally:
        conn.close()


def test_makefile_trend_scripts_targets_parse() -> None:
    for cmd in (["make", "-n", "trend-scripts-plan"], ["make", "-n", "trend-scripts"]):
        res = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=False)
        assert res.returncode == 0, f"{cmd} failed: {res.stderr}"
