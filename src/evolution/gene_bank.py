"""Kho Gen Tiến hóa + RAG Vector Embedding E1 (đặc tả mục 10.1–10.8, 11.9).

Quy ước bất biến:
- LLM tạo/diễn giải gene có cấu trúc, KHÔNG tự thay thế thuật toán selection/crossover/mutation của Python.
- `transcript_text` gốc KHÔNG được nạp vào gene bank hay prompt sinh nội dung (chỉ trích đặc trưng/ý diễn giải).
- Mọi lệnh gọi embedding đi qua `ModelGateway.embed(...)` (tác vụ `E1`).
- Tự fallback sang so khớp từ vựng nếu máy cục bộ chưa cài `sentence-transformers` hoặc chưa bật `--live`.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from pathlib import Path
from typing import Any

from src.analysis.trend_report import script_similarity
from src.evolution.verifier import cosine_similarity, load_evolution_config
from src.models.gateway import ModelGateway

DEFAULT_GENE_BANK_PATH = Path("data/generated_scripts/gene_bank.json")

BASE_GENE_ARCHETYPES: list[dict[str, str]] = [
    {
        "hook_gene_id": "H01",
        "hook_type": "ket_qua_truoc",
        "hook_pattern": "Con số hoặc hiệu quả mạnh nhất ngay 3 giây đầu",
        "body_gene_id": "B01",
        "body_sequence": "hook_ket_qua -> co_che -> demo_nhanh -> phu_kien -> cta",
        "format": "demo_dung_thu",
        "persona_gene_id": "P01",
        "cta_gene_id": "C01",
        "selling_angle": "Chứng minh kết quả tức thì bằng con số đo thực tế",
    },
    {
        "hook_gene_id": "H02",
        "hook_type": "noi_dau",
        "hook_pattern": "Đánh thẳng tình huống ức chế quen thuộc của khách hàng",
        "body_gene_id": "B02",
        "body_sequence": "noi_dau -> hau_qua -> giai_phap -> proof -> cta",
        "format": "review_nhan_vat",
        "persona_gene_id": "P02",
        "cta_gene_id": "C01",
        "selling_angle": "Giải quyết triệt để nỗi đau nóng máy/tụt hiệu năng khi dùng lâu",
    },
    {
        "hook_gene_id": "H03",
        "hook_type": "canh_bao",
        "hook_pattern": "Phản biện sai lầm phổ biến khi chọn mua sản phẩm tương tự",
        "body_gene_id": "B03",
        "body_sequence": "canh_bao_sai_lam -> so_sanh_ly_do -> chuan_san_pham -> cta",
        "format": "so_sanh",
        "persona_gene_id": "P03",
        "cta_gene_id": "C02",
        "selling_angle": "Tránh mua nhầm hàng yếu, chỉ ra tiêu chí chọn đúng chuẩn",
    },
    {
        "hook_gene_id": "H04",
        "hook_type": "cau_hoi",
        "hook_pattern": "Đặt câu hỏi trực diện gãi đúng băn khoăn khách ngại hỏi",
        "body_gene_id": "B04",
        "body_sequence": "cau_hoi_mo -> giai_dap_truc_tiep -> test_thuc_te -> cta",
        "format": "hoi_dap",
        "persona_gene_id": "P01",
        "cta_gene_id": "C01",
        "selling_angle": "Giải đáp thẳng câu hỏi thực tế về tương thích và hiệu quả",
    },
    {
        "hook_gene_id": "H05",
        "hook_type": "story",
        "hook_pattern": "Kể tình huống thật vừa trải qua dẫn tới lúc phát hiện giải pháp",
        "body_gene_id": "B05",
        "body_sequence": "boi_canh_doi_thuong -> van_de_gap -> thu_nghiem -> ket_qua -> cta",
        "format": "chia_se_trai_nghiem",
        "persona_gene_id": "P02",
        "cta_gene_id": "C02",
        "selling_angle": "Storytelling trải nghiệm người dùng thật, tạo đồng cảm tự nhiên",
    },
]


def _loads(raw: Any) -> Any:
    if raw in (None, ""):
        return None
    try:
        return json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        return None


def embed_texts_safe(gateway: ModelGateway | None, texts: list[str]) -> list[list[float]] | None:
    """Gọi embedding `E1` qua ModelGateway; trả None nếu chưa bật live hoặc thiếu thư viện."""
    if gateway is None or not gateway.live or not texts:
        return None
    try:
        vecs = gateway.embed(texts, task_id="E1")
        if len(vecs) == len(texts):
            return vecs
    except Exception:
        return None
    return None


def _gene_card_text(gene: dict[str, Any]) -> str:
    parts = [
        str(gene.get("selling_angle") or ""),
        str(gene.get("hook_type") or ""),
        str(gene.get("hook_pattern") or ""),
        str(gene.get("body_sequence") or ""),
        str(gene.get("format") or ""),
    ]
    return " | ".join(p for p in parts if p)


def _load_bank_json(bank_path: Path | None) -> list[dict[str, Any]]:
    if bank_path is None or not bank_path.is_file():
        return []
    data = _loads(bank_path.read_text(encoding="utf-8"))
    if isinstance(data, dict) and isinstance(data.get("genomes"), list):
        return [g for g in data["genomes"] if isinstance(g, dict)]
    return []


def _load_db_genomes(conn: sqlite3.Connection, product_id: str | None) -> list[dict[str, Any]]:
    row = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='creative_genomes'").fetchone()
    if row is None:
        return []
    if product_id:
        rows = conn.execute(
            "SELECT * FROM creative_genomes WHERE product_id = ? ORDER BY generation DESC, COALESCE(fitness_actual, fitness_pre, 0) DESC",
            (product_id,),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM creative_genomes ORDER BY generation DESC, COALESCE(fitness_actual, fitness_pre, 0) DESC LIMIT 100"
        ).fetchall()
    out: list[dict[str, Any]] = []
    for r in rows:
        genes = _loads(r["genes_json"]) or {}
        out.append(
            {
                "genome_id": r["genome_id"],
                "product_id": r["product_id"],
                "generation": int(r["generation"]),
                "parent_ids": _loads(r["parent_ids_json"]) or [],
                "seed_blueprint_ids": _loads(r["seed_blueprint_ids_json"]) or [],
                "genes": genes,
                "mutation_history": _loads(r["mutation_history_json"]) or [],
                "operation": r["operation"],
                "fitness_pre": r["fitness_pre"],
                "fitness_actual": r["fitness_actual"],
                "status": r["status"],
                **{k: v for k, v in genes.items() if k not in ("genome_id", "genes")},
            }
        )
    return out


def build_gene_pool(
    conn: sqlite3.Connection,
    trend_report: dict[str, Any],
    *,
    product_id: str | None = None,
    bank_path: Path | None = None,
    gateway: ModelGateway | None = None,
) -> dict[str, Any]:
    """Dựng kho gen từ lịch sử `creative_genomes` / JSON + đặc trưng trừu tượng từ `trend_report`."""
    history = _load_db_genomes(conn, product_id)
    seen_ids = {g["genome_id"] for g in history if g.get("genome_id")}
    for g in _load_bank_json(bank_path):
        gid = g.get("genome_id")
        if gid and gid not in seen_ids:
            history.append(g)
            seen_ids.add(gid)

    insights = trend_report.get("insights") or {}
    summary = trend_report.get("summary") or {}
    trend_seeds: list[dict[str, Any]] = []

    # Chỉ lấy ý diễn giải / pattern từ trend_report, KHÔNG đưa transcript_text gốc vào kho gen sinh (mục 17.6)
    for idx, angle in enumerate(insights.get("goc_tiep_can_thang") or [], start=1):
        if not isinstance(angle, dict):
            continue
        trend_seeds.append(
            {
                "genome_id": f"TREND-A{idx:02d}",
                "generation": 0,
                "operation": "trend_seed",
                "parent_ids": [],
                "hook_gene_id": f"HT{idx:02d}",
                "hook_type": "trend_angle",
                "hook_pattern": str(angle.get("hook_pattern") or ""),
                "body_gene_id": f"BT{idx:02d}",
                "body_sequence": str(angle.get("cau_truc_dan_dat") or ""),
                "format": str(angle.get("ten_goc") or "review"),
                "persona_gene_id": "P01",
                "cta_gene_id": "C01",
                "selling_angle": f"{angle.get('ten_goc')}: {angle.get('ly_do_hieu_qua')}",
                "avoid_saturation": str(angle.get("luu_y_tranh_bao_hoa") or ""),
                "fitness_pre": 0.78,
                "status": "trend_seed",
            }
        )

    for idx, hp in enumerate(insights.get("cong_thuc_hook_hieu_qua") or [], start=1):
        if not isinstance(hp, dict):
            continue
        trend_seeds.append(
            {
                "genome_id": f"TREND-H{idx:02d}",
                "generation": 0,
                "operation": "trend_hook",
                "parent_ids": [],
                "hook_gene_id": f"HH{idx:02d}",
                "hook_type": "cong_thuc_hook",
                "hook_pattern": str(hp.get("cau_truc_khung") or ""),
                "body_gene_id": "B01",
                "body_sequence": "hook_theo_khung -> dan_giai_phap -> bang_chung -> cta",
                "format": str(hp.get("phu_hop_voi") or "demo_dung_thu"),
                "persona_gene_id": "P01",
                "cta_gene_id": "C01",
                "selling_angle": f"{hp.get('ten_cong_thuc')}: {hp.get('vi_du_dien_giai')}",
                "fitness_pre": 0.75,
                "status": "trend_seed",
            }
        )

    for idx, th in enumerate(summary.get("top_hooks") or [], start=1):
        if not isinstance(th, dict) or not th.get("hook_dien_giai"):
            continue
        # Phạt nhẹ các cụm bị đọc lặp quá nhiều để tránh bão hòa (mục 10.8)
        c_size = int(th.get("cluster_size") or 1)
        sat_penalty = max(0.45, 0.80 - 0.08 * max(0, c_size - 1))
        trend_seeds.append(
            {
                "genome_id": f"REF-{th.get('cluster_id', idx)}",
                "generation": 0,
                "operation": "reference_cluster",
                "parent_ids": [str(th.get("video_id") or "")],
                "hook_gene_id": f"HR{idx:02d}",
                "hook_type": str(th.get("hook_type") or "khac"),
                "hook_pattern": str(th.get("hook_dien_giai") or ""),
                "body_gene_id": f"BR{idx:02d}",
                "body_sequence": " -> ".join(
                    str(step.get("phan") or "body") for step in (th.get("kich_ban_dien_giai") or []) if isinstance(step, dict)
                )
                or "hook -> body -> proof -> cta",
                "format": str(th.get("format") or "demo_dung_thu"),
                "persona_gene_id": "P01",
                "cta_gene_id": str(th.get("cta_type") or "truc_tiep"),
                "selling_angle": str(th.get("hook_dien_giai") or ""),
                "fitness_pre": sat_penalty,
                "status": "reference_cluster",
            }
        )

    for idx, base in enumerate(BASE_GENE_ARCHETYPES, start=1):
        trend_seeds.append(
            {
                "genome_id": f"BASE-{idx:02d}",
                "generation": 0,
                "operation": "base_archetype",
                "parent_ids": [],
                **base,
                "fitness_pre": 0.70,
                "status": "base",
            }
        )

    all_candidates = [*history, *trend_seeds]
    cards = [_gene_card_text(g) for g in all_candidates]
    vecs = embed_texts_safe(gateway, cards)
    vec_list: list[list[float] | None] = [*vecs] if vecs else [None] * len(all_candidates)
    for g, vec in zip(all_candidates, vec_list):
        g["card_text"] = _gene_card_text(g)
        if vec is not None:
            g["embedding"] = vec

    max_gen = max((int(g.get("generation") or 0) for g in history), default=0)
    return {
        "history": history,
        "trend_seeds": trend_seeds,
        "all_candidates": all_candidates,
        "max_generation": max_gen,
        "used_e1_rag": vecs is not None,
    }


def _fitness_of(gene: dict[str, Any]) -> float:
    if gene.get("fitness_actual") is not None:
        return float(gene["fitness_actual"])
    if gene.get("fitness_pre") is not None:
        return float(gene["fitness_pre"])
    return 0.65


def rag_retrieve_parents(
    query_text: str,
    pool: dict[str, Any],
    *,
    gateway: ModelGateway | None = None,
    top_k: int | None = None,
    cfg: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Truy vấn RAG trên kho gen bằng vector embedding `E1` + điểm fitness quá khứ."""
    ecfg = cfg or load_evolution_config()
    scfg = ecfg["selection"]
    k = int(top_k or scfg["rag_top_k"])
    w_sim = float(scfg["rag_similarity_weight"])
    w_fit = float(scfg["rag_fitness_weight"])

    candidates = [g for g in pool["all_candidates"] if g.get("status") != "HUY"]
    if not candidates:
        return []

    q_vecs = embed_texts_safe(gateway, [query_text]) if query_text else None
    q_vec = q_vecs[0] if q_vecs else None

    scored: list[tuple[float, dict[str, Any]]] = []
    for g in candidates:
        fit = _fitness_of(g)
        if q_vec is not None and g.get("embedding") is not None:
            sim = max(0.0, cosine_similarity(q_vec, g["embedding"]))
        elif query_text:
            sim = script_similarity(query_text, g.get("card_text") or "")
        else:
            sim = 0.5
        total = w_sim * sim + w_fit * fit
        enriched = dict(g)
        enriched["rag_score"] = round(total, 4)
        scored.append((total, enriched))

    scored.sort(key=lambda item: (-item[0], str(item[1].get("genome_id"))))
    return [g for _, g in scored[:k]]


def plan_evolved_generation(
    count: int,
    pool: dict[str, Any],
    *,
    retrieved_parents: list[dict[str, Any]],
    product_id: str | None = None,
    cfg: dict[str, Any] | None = None,
) -> tuple[int, list[dict[str, Any]]]:
    """Lập kế hoạch thế hệ tiến hóa tiếp theo: giữ elite, lai ghép crossover, đột biến và exploration."""
    ecfg = cfg or load_evolution_config()
    scfg = ecfg["selection"]
    next_gen = int(pool.get("max_generation") or 0) + 1
    max_share = max(1, int(count * float(scfg["max_lineage_share"])))

    parents: list[dict[str, Any]] = list(retrieved_parents or pool["all_candidates"])
    if not parents:
        parents = [dict(g) for g in BASE_GENE_ARCHETYPES]

    lineage_counts: dict[str, int] = {}
    plans: list[dict[str, Any]] = []

    def _pick_parent(start_idx: int) -> dict[str, Any]:
        for offset in range(len(parents)):
            cand = parents[(start_idx + offset) % len(parents)]
            pid = str(cand.get("genome_id") or cand.get("hook_gene_id"))
            if lineage_counts.get(pid, 0) < max_share:
                return cand
        return parents[start_idx % len(parents)]

    n_elite = max(1, round(count * float(scfg["elite_ratio"]))) if pool.get("history") else 0
    n_explore = max(2, round(count * float(scfg["exploration_ratio"])))
    n_evolve = max(0, count - n_elite - n_explore)

    for i in range(count):
        slot = f"KB{i + 1:02d}"
        gen_tag = f"G{next_gen:03d}"
        gid = f"{(product_id or 'GEN')[:8]}-{gen_tag}-{slot}"

        if i < n_elite and pool.get("history"):
            # Elite / L1 controlled mutation giữ cấu trúc thắng từ lịch sử
            p = _pick_parent(i)
            pid = str(p.get("genome_id") or "elite")
            lineage_counts[pid] = lineage_counts.get(pid, 0) + 1
            op = "mutation"
            muts = [{"level": "L1", "locus": "H", "note": "Giữ cấu trúc thắng, làm mới câu hook 3s đầu"}]
            parent_ids = [pid]
            hook_type = str(p.get("hook_type") or "ket_qua_truoc")
            hook_pattern = str(p.get("hook_pattern") or "")
            body_seq = str(p.get("body_sequence") or "")
            fmt = str(p.get("format") or "demo_dung_thu")
            angle = str(p.get("selling_angle") or "")
            genes = {
                "hook_gene_id": p.get("hook_gene_id", "H01"),
                "body_gene_id": p.get("body_gene_id", "B01"),
                "persona_gene_id": f"P{(i % 3) + 1:02d}",
                "cta_gene_id": p.get("cta_gene_id", "C01"),
                "hook_type": hook_type,
                "hook_pattern": hook_pattern,
                "body_sequence": body_seq,
                "format": fmt,
                "selling_angle": angle,
            }
        elif i < n_elite + n_evolve and len(parents) >= 2:
            # Crossover (lai H của parent A + B/proof của parent B) hoặc Mutation L2/L4
            pa = _pick_parent(i)
            pb = _pick_parent(i + 1)
            pa_id = str(pa.get("genome_id") or "pA")
            pb_id = str(pb.get("genome_id") or "pB")
            if i % 2 == 0 and pa_id != pb_id:
                op = "crossover"
                parent_ids = [pa_id, pb_id]
                muts = [{"level": "L2", "locus": "H+B", "note": f"Lai Hook {pa_id} với Body/Proof {pb_id}"}]
                hook_type = str(pa.get("hook_type") or "ket_qua_truoc")
                hook_pattern = str(pa.get("hook_pattern") or "")
                body_seq = str(pb.get("body_sequence") or pa.get("body_sequence") or "")
                fmt = str(pb.get("format") or pa.get("format") or "demo_dung_thu")
                angle = f"Kết hợp mở đầu '{pa.get('hook_pattern')}' + dẫn dắt '{pb.get('selling_angle')}'"
                genes = {
                    "hook_gene_id": pa.get("hook_gene_id", "H01"),
                    "body_gene_id": pb.get("body_gene_id", "B02"),
                    "persona_gene_id": f"P{(i % 3) + 1:02d}",
                    "cta_gene_id": pb.get("cta_gene_id", "C01"),
                    "hook_type": hook_type,
                    "hook_pattern": hook_pattern,
                    "body_sequence": body_seq,
                    "format": fmt,
                    "selling_angle": angle,
                }
            else:
                op = "mutation"
                parent_ids = [pa_id]
                mut_level = "L4" if i % 3 == 1 else "L2"
                muts = [{"level": mut_level, "locus": "P+B", "note": "Đột biến giọng kể hoặc đảo thứ tự proof"}]
                hook_type = str(pa.get("hook_type") or "noi_dau")
                hook_pattern = str(pa.get("hook_pattern") or "")
                body_seq = str(pa.get("body_sequence") or "")
                fmt = "chia_se_trai_nghiem" if pa.get("format") != "chia_se_trai_nghiem" else "so_sanh"
                angle = str(pa.get("selling_angle") or "")
                genes = {
                    "hook_gene_id": pa.get("hook_gene_id", "H02"),
                    "body_gene_id": f"BM{i + 1:02d}",
                    "persona_gene_id": f"P{(i % 4) + 1:02d}",
                    "cta_gene_id": "C02" if pa.get("cta_gene_id") == "C01" else "C01",
                    "hook_type": hook_type,
                    "hook_pattern": hook_pattern,
                    "body_sequence": body_seq,
                    "format": fmt,
                    "selling_angle": f"Đột biến {mut_level}: {angle}",
                }
            lineage_counts[pa_id] = lineage_counts.get(pa_id, 0) + 1
        else:
            # Exploration / Seed từ BASE_GENE_ARCHETYPES hoặc trend chưa thử
            base = BASE_GENE_ARCHETYPES[i % len(BASE_GENE_ARCHETYPES)]
            op = "seed"
            parent_ids = []
            muts = []
            genes = dict(base)
            hook_type = base["hook_type"]
            hook_pattern = base["hook_pattern"]
            body_seq = base["body_sequence"]
            fmt = base["format"]
            angle = base["selling_angle"]

        plans.append(
            {
                "slot": slot,
                "genome_id": gid,
                "generation": next_gen,
                "operation": op,
                "parent_ids": parent_ids,
                "mutation_history": muts,
                "genes": genes,
                "hook_type": hook_type,
                "name": hook_pattern or angle,
                "desc": f"{angle} | Trình tự: {body_seq} | Format: {fmt}",
            }
        )

    return next_gen, plans


def persist_generation(
    conn: sqlite3.Connection,
    records: list[dict[str, Any]],
    *,
    product_id: str | None = None,
    bank_path: Path | None = None,
) -> None:
    """Lưu mã gen và fitness của thế hệ mới vào `gene_bank.json` và DB (`creative_genomes`)."""
    if bank_path is not None:
        bank_path.parent.mkdir(parents=True, exist_ok=True)
        existing = _load_bank_json(bank_path)
        by_id = {str(g.get("genome_id")): g for g in existing if g.get("genome_id")}
        for rec in records:
            clean_rec = {k: v for k, v in rec.items() if k != "embedding"}
            by_id[str(clean_rec["genome_id"])] = clean_rec
        bank_path.write_text(
            json.dumps({"genomes": list(by_id.values())}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    if not product_id:
        return
    prod_exists = conn.execute("SELECT 1 FROM products WHERE product_id = ?", (product_id,)).fetchone()
    if prod_exists is None:
        return

    for rec in records:
        genes_json = json.dumps(rec.get("genes") or {}, ensure_ascii=False)
        ghash = hashlib.sha256(genes_json.encode("utf-8")).hexdigest()[:16]
        conn.execute(
            "INSERT OR REPLACE INTO creative_genomes "
            "(genome_id, product_id, pipeline_type, generation, genome_hash, parent_ids_json, "
            "seed_blueprint_ids_json, genes_json, mutation_history_json, operation, fitness_pre, status) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                rec["genome_id"],
                product_id,
                "phase1_storytelling",
                int(rec.get("generation") or 1),
                ghash,
                json.dumps(rec.get("parent_ids") or [], ensure_ascii=False),
                json.dumps(rec.get("seed_blueprint_ids") or [], ensure_ascii=False),
                genes_json,
                json.dumps(rec.get("mutation_history") or [], ensure_ascii=False),
                str(rec.get("operation") or "seed"),
                rec.get("fitness_pre"),
                str(rec.get("status") or "candidate"),
            ),
        )
        conn.execute(
            "INSERT INTO evolution_events "
            "(event_id, product_id, generation, source_genome_ids_json, operation, parameters_json, child_genome_id, result_status) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                uuid.uuid4().hex,
                product_id,
                int(rec.get("generation") or 1),
                json.dumps(rec.get("parent_ids") or [], ensure_ascii=False),
                str(rec.get("operation") or "seed"),
                json.dumps(rec.get("mutation_history") or [], ensure_ascii=False),
                rec["genome_id"],
                str(rec.get("status") or "candidate"),
            ),
        )
    conn.commit()
