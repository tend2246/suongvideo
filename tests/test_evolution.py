"""Kiểm tra Kho Gen Tiến hóa + RAG Embedding E1 + Verifier 5 cổng (`src/evolution/`)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from src.core.db import open_db
from src.evolution.gene_bank import (
    build_gene_pool,
    persist_generation,
    plan_evolved_generation,
    rag_retrieve_parents,
)
from src.evolution.verifier import load_evolution_config, verify_script_candidate
from src.models.config import load_models_config
from src.models.gateway import ModelGateway


def _sample_script(text: str, beats: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    beats = beats or [
        {"phan": "hook", "tu_giay": 0.0, "den_giay": 4.0, "loi_thoai": text},
        {"phan": "body", "tu_giay": 4.0, "den_giay": 9.0, "loi_thoai": "Gắn mặt từ tính tản nhiệt sâu khi chơi game."},
        {"phan": "cta", "tu_giay": 9.0, "den_giay": 13.0, "loi_thoai": "Nhấp giỏ hàng góc trái đặt mua ngay nhé."},
    ]
    return {
        "script_id": "KB01",
        "hook_3s_dau": text,
        "beats": beats,
        "loi_thoai_day_du": " ".join(str(b["loi_thoai"]) for b in beats),
    }


def test_verifier_five_gates_pass_sua_and_huy() -> None:
    cfg = load_evolution_config()
    sources = ["Sò lạnh K52 đông được cả đá cho anh em luôn nha mọi người ơi."]

    # 1. Đạt tất cả 5 cổng -> DANG
    ok_sc = _sample_script("Chơi game nóng tụt FPS? Thử kẹp tản nhiệt từ tính này.")
    v_ok = verify_script_candidate(
        ok_sc,
        sources_text=sources,
        accepted_texts=["Góc khác biệt hoàn toàn về tiết kiệm chi phí sử dụng lâu dài."],
        candidate_vec=[1.0, 0.0, 0.0],
        source_vecs=[[0.0, 1.0, 0.0]],
        accepted_vecs=[[0.0, 0.0, 1.0]],
        cfg=cfg,
    )
    assert v_ok.passed is True
    assert v_ok.label == "DANG"
    assert v_ok.fitness_pre >= 0.65

    # 2. Chép từ vựng đối thủ -> HUY, fitness_pre = 0
    lex_sc = _sample_script("Sò lạnh K52 đông được cả đá cho anh em luôn nha mọi người ơi.")
    v_lex = verify_script_candidate(lex_sc, sources_text=sources, accepted_texts=[], cfg=cfg)
    assert v_lex.label == "HUY"
    assert v_lex.fitness_pre == 0.0
    assert any(i["code"] == "source_copy_lexical" for i in v_lex.issues)

    # 3. Paraphrase trùng nghĩa E1 (>= 0.85) -> HUY
    sem_sc = _sample_script("Thiết bị làm mát này đóng băng được cả nước cho các bạn xem.")
    v_sem = verify_script_candidate(
        sem_sc,
        sources_text=sources,
        accepted_texts=[],
        candidate_vec=[0.95, 0.31, 0.0],
        source_vecs=[[1.0, 0.0, 0.0]],
        cfg=cfg,
    )
    assert v_sem.label == "HUY"
    assert any(i["code"] == "source_copy_semantic" for i in v_sem.issues)

    # 4. Nhồi quá nhiều chữ / giây & trùng trong lô -> SUA
    dense_beats = [
        {"phan": "hook", "tu_giay": 0.0, "den_giay": 1.0, "loi_thoai": "Đây là câu thoại nhồi quá nhiều âm tiết trong đúng một giây đồng hồ nghe rất gấp."},
        {"phan": "body", "tu_giay": 1.0, "den_giay": 2.0, "loi_thoai": "Thêm thật nhiều chữ nữa cho vượt giới hạn tốc độ đọc."},
        {"phan": "cta", "tu_giay": 2.0, "den_giay": 3.0, "loi_thoai": "Đặt mua ngay hôm nay kẻo hết hàng nha."},
    ]
    pace_sc = _sample_script(dense_beats[0]["loi_thoai"], beats=dense_beats)
    v_pace = verify_script_candidate(
        pace_sc,
        sources_text=sources,
        accepted_texts=[],
        candidate_vec=[0.1, 0.99, 0.0],
        source_vecs=[[1.0, 0.0, 0.0]],
        accepted_vecs=[[0.1, 0.99, 0.0]],
        cfg=cfg,
    )
    assert v_pace.label == "SUA"
    codes = {i["code"] for i in v_pace.issues}
    assert "pacing_violation" in codes
    assert "duplicate_in_batch" in codes

    # 5. Vi phạm từ cấm chính sách TikTok -> HUY
    pol_sc = _sample_script("Sản phẩm cam kết 100% chữa khỏi nóng máy vĩnh viễn nhé.")
    v_pol = verify_script_candidate(pol_sc, sources_text=[], accepted_texts=[], cfg=cfg)
    assert v_pol.label == "HUY"
    assert any(i["code"] == "policy_violation" for i in v_pol.issues)


def test_rag_gene_pool_crossover_mutation_and_persistence(tmp_path: Path) -> None:
    db_path = tmp_path / "factory.db"
    bank_path = tmp_path / "gene_bank.json"
    conn = open_db(db_path)
    try:
        conn.execute(
            "INSERT INTO products (product_id, sku_code, product_name, product_profile_json) VALUES (?, ?, ?, ?)",
            ("prod_k52", "K52", "Sò lạnh K52", "{}"),
        )
        conn.commit()

        cfg = load_models_config()
        gw = ModelGateway(cfg, conn, live=True, allow_trial=True, source_guard=None)

        class FakeEmbedProvider:
            def embed(self, model: str, texts: list[str]) -> list[list[float]]:
                vecs: list[list[float]] = []
                for t in texts:
                    low = t.lower()
                    vecs.append(
                        [
                            1.0 if ("nhiệt" in low or "âm" in low or "game" in low) else 0.1,
                            1.0 if ("phụ kiện" in low or "chi phí" in low) else 0.1,
                            0.2,
                        ]
                    )
                return vecs

        e1_key = cfg.tasks["E1"].model
        gw._providers[gw.spec(e1_key).provider] = FakeEmbedProvider()

        trend_report = {
            "summary": {"top_hooks": [{"cluster_id": "C01", "cluster_size": 1, "video_id": "v1", "hook_type": "ket_qua_truoc", "hook_dien_giai": "Đo nhiệt độ âm 9 độ C", "format": "demo_dung_thu", "cta_type": "truc_tiep"}]},
            "insights": {
                "tong_quan_thi_truong": "Test nhiệt độ khi chơi game",
                "goc_tiep_can_thang": [
                    {
                        "ten_goc": "Test nhiệt độ game nặng",
                        "hook_pattern": "Đưa con số âm độ ngay 3 giây đầu",
                        "cau_truc_dan_dat": "Hook -> Demo -> Đo nhiệt -> CTA",
                        "ly_do_hieu_qua": "Trực quan ngay",
                        "luu_y_tranh_bao_hoa": "Đổi bối cảnh game",
                    }
                ],
                "cong_thuc_hook_hieu_qua": [],
            },
        }

        # Thế hệ 1: seed + trend
        pool1 = build_gene_pool(conn, trend_report, product_id="prod_k52", bank_path=bank_path, gateway=gw)
        assert pool1["used_e1_rag"] is True
        retrieved1 = rag_retrieve_parents("giảm nhiệt khi chơi game", pool1, gateway=gw, top_k=6)
        assert len(retrieved1) > 0
        gen1, plans1 = plan_evolved_generation(10, pool1, retrieved_parents=retrieved1, product_id="prod_k52")
        assert gen1 == 1
        assert len(plans1) == 10

        # Lưu kết quả thế hệ 1 (chấm điểm fitness giả định cho crossover ở G2)
        for i, p in enumerate(plans1):
            p["fitness_pre"] = 0.88 if i < 3 else 0.72
            p["status"] = "DANG"
        persist_generation(conn, plans1, product_id="prod_k52", bank_path=bank_path)

        assert bank_path.is_file()
        assert conn.execute("SELECT COUNT(*) FROM creative_genomes WHERE product_id = 'prod_k52'").fetchone()[0] == 10
        assert conn.execute("SELECT COUNT(*) FROM evolution_events WHERE product_id = 'prod_k52'").fetchone()[0] == 10

        # Thế hệ 2: phải tự lên generation=2 và sinh crossover/mutation từ thế hệ 1
        pool2 = build_gene_pool(conn, trend_report, product_id="prod_k52", bank_path=bank_path, gateway=gw)
        assert pool2["max_generation"] == 1
        retrieved2 = rag_retrieve_parents("giảm nhiệt khi chơi game", pool2, gateway=gw, top_k=6)
        gen2, plans2 = plan_evolved_generation(10, pool2, retrieved_parents=retrieved2, product_id="prod_k52")
        assert gen2 == 2
        ops = {p["operation"] for p in plans2}
        assert "crossover" in ops
        assert "mutation" in ops
        assert any(p["parent_ids"] for p in plans2)
        # Xác nhận lineage share cap không để 1 parent chiếm quá 30% (tối đa 3/10)
        parent_counts: dict[str, int] = {}
        for p in plans2:
            if p["parent_ids"]:
                lead = p["parent_ids"][0]
                parent_counts[lead] = parent_counts.get(lead, 0) + 1
        assert all(cnt <= 3 for cnt in parent_counts.values()), parent_counts
    finally:
        conn.close()
