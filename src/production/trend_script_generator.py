"""Sinh bộ N kịch bản (mặc định 10) khác nhau từ kết quả phân tích & lọc xu hướng (`trend_report`).

Mục tiêu (Phase 1 – tập trung Hook, Storytelling & Lời thoại sẵn sàng đưa sang TTS):
- Đọc báo cáo xu hướng (`trend_report.json` hoặc tự tổng hợp từ `factory.db`).
- Bắt buộc phân hóa theo nhiều góc tiếp cận/hook khác nhau (tránh trùng lặp nội dung).
- Tự kiểm tra chống chép nguyên văn (`anti_copy.verbatim_overlaps`) so với toàn bộ lời thoại đối thủ trong DB.
- Xuất đồng thời:
  - Báo cáo Markdown (`latest.md`) dễ đọc, chọn và chỉnh sửa.
  - Dữ liệu JSON (`latest.json`).
  - Mỗi kịch bản một file `.srt` (`srt/KB01.srt` … `srt/KB10.srt`) sẵn sàng nạp vào bước lồng tiếng TTS.
"""

from __future__ import annotations

import json
import re
import sqlite3
import sys
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from src.analysis.transcript_cleaner import segments_to_srt
from src.analysis.trend_report import collect_batch_videos, run_trend_analysis
from src.evaluation.anti_copy import allow_from_config
from src.evaluation.eval_config import load_eval_config
from src.evolution.gene_bank import (
    build_gene_pool,
    embed_texts_safe,
    persist_generation,
    plan_evolved_generation,
    rag_retrieve_parents,
)
from src.evolution.verifier import load_evolution_config, verify_script_candidate
from src.models.gateway import ModelGateway

DEFAULT_SCRIPTS_OUT_DIR = Path("data/generated_scripts")

CREATIVE_ARCHETYPES: list[dict[str, str]] = [
    {
        "id": "G01",
        "hook_type": "ket_qua_truoc",
        "name": "Kết quả/Con số mạnh ngay 3s đầu",
        "desc": "Mở bằng kết quả thực tế hoặc thông số nổi bật nhất, sau đó giải thích cơ chế và chốt.",
    },
    {
        "id": "G02",
        "hook_type": "noi_dau",
        "name": "Đánh thẳng nỗi đau người dùng",
        "desc": "Mở bằng tình huống gây ức chế quen thuộc mà khách hàng đang gặp mỗi ngày.",
    },
    {
        "id": "G03",
        "hook_type": "canh_bao",
        "name": "Phản biện / Bóc sự thật",
        "desc": "Phá vỡ hiểu lầm phổ biến hoặc chỉ ra sai lầm khi chọn mua sản phẩm giá rẻ kém chất lượng.",
    },
    {
        "id": "G04",
        "hook_type": "cau_hoi",
        "name": "Câu hỏi gãi đúng chỗ ngứa",
        "desc": "Đặt câu hỏi trực diện khiến người xem khựng lại muốn nghe câu trả lời ngay.",
    },
    {
        "id": "G05",
        "hook_type": "demo_dung_thu",
        "name": "Thực nghiệm / Đo kiểm tận tay",
        "desc": "Dẫn theo lối test thực tế trước-sau, chứng minh trực quan bằng số liệu/cảm nhận thật.",
    },
    {
        "id": "G06",
        "hook_type": "story",
        "name": "Kể chuyện tình huống đời thật",
        "desc": "Mở bằng một mẩu chuyện nhỏ hoặc tình huống vừa gặp rồi dẫn sang giải pháp.",
    },
    {
        "id": "G07",
        "hook_type": "so_sanh",
        "name": "Bài toán chi phí & Phụ kiện tặng kèm",
        "desc": "Phân tích mức giá, phụ kiện đi kèm, bảo hành để thấy rõ độ hời so với lựa chọn khác.",
    },
    {
        "id": "G08",
        "hook_type": "hoi_dap",
        "name": "Giải đáp trọn bộ băn khoăn hay gặp",
        "desc": "Gom 2–3 câu hỏi khách hay ngại nhất để giải tỏa dứt điểm trước khi CTA.",
    },
    {
        "id": "G09",
        "hook_type": "review_nhanh",
        "name": "Nhịp nhanh 20–25s đi thẳng trọng tâm",
        "desc": "Cắt gọn tối đa câu thừa, tốc độ cao: Hook gắt -> 2 điểm mạnh -> CTA.",
    },
    {
        "id": "G10",
        "hook_type": "chia_se_trai_nghiem",
        "name": "Góc người dùng thật chia sẻ ưu/nhược",
        "desc": "Giọng tự sự chân thật, nói cả điểm thích lẫn lưu ý nhỏ để tăng độ tin cậy.",
    },
]


class ScriptBeat(BaseModel):
    phan: str = Field(..., description="hook | body | proof | cta")
    tu_giay: float = Field(..., ge=0.0)
    den_giay: float = Field(..., ge=0.0)
    loi_thoai: str
    chu_tren_man_hinh: str | None = None


class GeneratedScript(BaseModel):
    script_id: str
    tieu_de: str
    goc_xu_huong: str
    hook_type: str
    format: str
    phong_cach: str
    hook_3s_dau: str
    beats: list[ScriptBeat] = Field(default_factory=list)
    objections_da_xu_ly: list[str] = Field(default_factory=list)
    cta_chot: str


class ScriptBatchOutput(BaseModel):
    scripts: list[GeneratedScript]


GeneratorFn = Callable[[dict[str, Any], list[dict[str, str]], list[str]], list[dict[str, Any]]]


def _loads(raw: Any) -> Any:
    if raw in (None, ""):
        return None
    try:
        return json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        return None


def _load_product_context(conn: sqlite3.Connection, product_id: str | None) -> dict[str, Any]:
    """Đọc sản phẩm + claim đã xác minh từ DB nếu có, fallback rỗng nếu chưa đăng ký bảng products."""
    if not product_id:
        return {}
    row = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='products'").fetchone()
    if row is None:
        return {"product_id": product_id}
    prod = conn.execute("SELECT * FROM products WHERE product_id = ?", (product_id,)).fetchone()
    if prod is None:
        return {"product_id": product_id}
    claims = conn.execute(
        "SELECT claim_id, claim_type, claim_value, verification_status "
        "FROM product_claims WHERE product_id = ? AND verification_status = 'verified'",
        (product_id,),
    ).fetchall()
    return {
        "product_id": prod["product_id"],
        "product_name": prod["product_name"],
        "brand": prod["brand"],
        "profile": _loads(prod["product_profile_json"]) or {},
        "verified_claims": [dict(c) for c in claims],
    }


def _collect_source_transcripts(conn: sqlite3.Connection) -> list[str]:
    videos = collect_batch_videos(conn, limit=200)
    return [v["transcript_plain"] for v in videos if v.get("transcript_plain")]


def _pick_archetypes(count: int) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for i in range(max(1, count)):
        base = CREATIVE_ARCHETYPES[i % len(CREATIVE_ARCHETYPES)]
        out.append({"slot": f"KB{i + 1:02d}", **base})
    return out


def _build_script_prompt(
    *,
    trend_report: dict[str, Any],
    archetypes_batch: list[dict[str, str]],
    already_used: list[dict[str, str]],
    product_ctx: dict[str, Any],
    product_note: str | None,
    persona: str,
    max_verbatim_words: int,
) -> str:
    summary = trend_report.get("summary") or {}
    insights = trend_report.get("insights") or {}
    context_bundle = {
        "tong_quan_xu_huong": insights.get("tong_quan_thi_truong"),
        "goc_tiep_can_thang": insights.get("goc_tiep_can_thang") or [],
        "cong_thuc_hook_hieu_qua": insights.get("cong_thuc_hook_hieu_qua") or [],
        "pain_points": insights.get("pain_points_khach_hang") or [],
        "proof_va_objection": insights.get("proof_va_objection") or [],
        "khuyen_nghi": insights.get("khuyen_nghi_buoc_sau") or [],
        "phan_bo_hook_type": summary.get("hook_types") or [],
        "thoi_luong_trung_vi_giay": (summary.get("duration_stats") or {}).get("median_sec"),
        "sample_captions_top": [h.get("caption") for h in (summary.get("top_hooks") or [])[:8] if h.get("caption")],
    }
    return (
        "Bạn là Creative Director & Scriptwriter chuyên viết kịch bản TikTok Shop bán hàng tự nhiên, tỷ lệ chuyển đổi cao.\n"
        f"Nhiệm vụ: dựa trên phân tích xu hướng bên dưới, hãy viết ĐÚNG {len(archetypes_batch)} kịch bản HOÀN TOÀN KHÁC NHAU "
        "theo đúng từng khung/góc tiếp cận được giao.\n\n"
        "Quy tắc bắt buộc:\n"
        "1. MỖI kịch bản phải dùng một cấu trúc mở đầu (`hook_3s_dau`), giọng kể, tình huống và cách dẫn dắt KHÁC BIỆT hoàn toàn nhau "
        "và khác với các kịch bản đã viết trước đó.\n"
        f"2. CHỐNG CHÉP NGUYÊN VĂN: tuyệt đối KHÔNG lặp lại từ {max_verbatim_words} từ liên tiếp trở lên giống văn mẫu đối thủ. "
        "Viết câu thoại ngắn gọn, tự nhiên như người Việt nói thật, ngắt nhịp rõ bằng dấu phẩy/dấu chấm để đọc TTS mượt.\n"
        "3. Chia mỗi kịch bản thành 4–6 beat liên tiếp (`beats`), nối mốc `tu_giay` -> `den_giay` sát nhịp nói thật (tốc độ ~3.2 chữ/giây, "
        "tổng thời lượng khoảng 22–40 giây tùy góc). Mỗi beat có `phan` là `hook`, `body`, `proof`, hoặc `cta`.\n"
        "4. KHÔNG bịa thông số sai sự thật ngoài ngữ cảnh sản phẩm/claims được cung cấp; giải quyết được ít nhất 1–2 băn khoăn khách hay hỏi.\n"
        "5. Gán đúng `script_id` theo trường `slot` (`KB01`, `KB02`...) trong danh sách yêu cầu bên dưới.\n"
        '6. Trả về đúng JSON theo schema `{"scripts": [...]}`.\n\n'
        f"Giọng đọc / Persona mục tiêu: {persona}\n"
        f"Thông tin sản phẩm từ DB: {json.dumps(product_ctx, ensure_ascii=False)}\n"
        f"Ghi chú thêm của chủ shop: {product_note or 'không có'}\n"
        f"Bối cảnh & Xu hướng đã lọc từ thị trường:\n{json.dumps(context_bundle, ensure_ascii=False)}\n"
        + (
            f"Các kịch bản ĐÃ VIẾT ở lượt trước (tuyệt đối không lặp lại ý/hook):\n{json.dumps(already_used, ensure_ascii=False)}\n"
            if already_used
            else ""
        )
        + f"Danh sách {len(archetypes_batch)} kịch bản cần viết trong lượt này:\n{json.dumps(archetypes_batch, ensure_ascii=False)}\n"
    )


def _normalize_script(
    raw: dict[str, Any],
    fallback_slot: str,
    plan_meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    s = dict(raw)
    s["script_id"] = str(s.get("script_id") or fallback_slot)
    beats: list[dict[str, Any]] = []
    cursor = 0.0
    for b in s.get("beats") or []:
        if not isinstance(b, dict):
            continue
        text = str(b.get("loi_thoai") or "").strip()
        if not text:
            continue
        raw_start, raw_end = b.get("tu_giay"), b.get("den_giay")
        start = float(raw_start) if raw_start is not None else cursor
        end = float(raw_end) if raw_end is not None else max(start + 2.0, start + len(text.split()) / 3.2)
        if end <= start:
            end = round(start + max(2.0, len(text.split()) / 3.2), 1)
        beats.append(
            {
                "phan": str(b.get("phan") or "body"),
                "tu_giay": round(start, 2),
                "den_giay": round(end, 2),
                "loi_thoai": text,
                "chu_tren_man_hinh": b.get("chu_tren_man_hinh"),
            }
        )
        cursor = end
    s["beats"] = beats
    full_text = " ".join(b["loi_thoai"] for b in beats).strip()
    s["loi_thoai_day_du"] = full_text
    s["thoi_luong_du_kien_giay"] = round(beats[-1]["den_giay"], 1) if beats else 0.0
    if plan_meta:
        s["genome_id"] = plan_meta["genome_id"]
        s["generation"] = plan_meta["generation"]
        s["operation"] = plan_meta["operation"]
        s["parent_ids"] = plan_meta["parent_ids"]
        s["mutation_history"] = plan_meta["mutation_history"]
        s["genes"] = plan_meta["genes"]
    return s


def _without_source_text(gateway: ModelGateway, task_id: str, value: Any) -> Any:
    """Bản sao của `value` đã lược mọi chuỗi trùng lời thoại video gốc (REF-06), trước khi đưa vào prompt viết."""
    if isinstance(value, str):
        return None if gateway.contains_source_text(task_id, value) else value
    if isinstance(value, list):
        cleaned = [_without_source_text(gateway, task_id, v) for v in value]
        return [c for c, v in zip(cleaned, value, strict=True) if c is not None or v is None]
    if isinstance(value, dict):
        return {k: _without_source_text(gateway, task_id, v) for k, v in value.items()}
    return value


def _source_sentences(sources_text: list[str], *, limit: int = 80) -> list[str]:
    out: list[str] = []
    for txt in sources_text:
        for sent in re.split(r"(?<=[.!?…])\s+", txt):
            cleaned = sent.strip()
            if len(cleaned.split()) >= 5:
                out.append(cleaned)
            if len(out) >= limit:
                return out
    return out


def _repair_script_with_gateway(
    gateway: ModelGateway,
    script: dict[str, Any],
    issues: list[dict[str, str]],
    already_hooks: list[str],
    *,
    persona: str,
) -> dict[str, Any] | None:
    task_id = "L9" if "L9" in gateway.config.tasks else ("L7" if "L7" in gateway.config.tasks else "L1")
    script = _without_source_text(gateway, task_id, script)
    safe_issues = _without_source_text(gateway, task_id, issues)
    already_hooks = _without_source_text(gateway, task_id, already_hooks)
    prompt = (
        "Bạn là biên tập viên sửa lỗi kịch bản TikTok Shop theo kết quả kiểm định (Verifier).\n"
        "Hãy viết lại đúng 1 kịch bản này để khắc phục TRIỆT ĐỂ mọi lỗi được chỉ ra bên dưới:\n"
        "- Nếu lỗi trùng/giống đối thủ: đổi hoàn toàn cách diễn đạt và góc mở đầu bằng ngôn từ mới.\n"
        "- Nếu lỗi trùng kịch bản trong lô: đổi hook và cách triển khai khác hẳn các hook đã dùng.\n"
        "- Nếu lỗi nhịp đọc âm tiết/giây: điều chỉnh độ dài lời thoại hoặc thời lượng beat cho nằm gọn trong 2.5–4.5 âm tiết/giây.\n"
        "- Nếu lỗi chính sách: xóa bỏ các cụm từ cấm.\n"
        "- Trường có giá trị null đã bị lược vì trùng lời video gốc: viết mới hoàn toàn cho trường đó.\n"
        'Trả về đúng JSON schema `{"scripts": [...]}` chứa đúng 1 phần tử có `script_id` giữ nguyên.\n\n'
        f"Giọng đọc: {persona}\n"
        f"Các hook đã dùng trong lô (tránh trùng): {json.dumps(already_hooks, ensure_ascii=False)}\n"
        f"Lỗi cần sửa: {json.dumps(safe_issues, ensure_ascii=False)}\n"
        f"Kịch bản hiện tại:\n{json.dumps(script, ensure_ascii=False)}\n"
    )
    try:
        task_cfg = gateway.task(task_id)
        res = gateway.json_prompt(
            task_id,
            ScriptBatchOutput,
            prompt,
            subject_ref=f"repair_{script.get('script_id')}",
            temperature=0.6,
            max_tokens=2048,
            num_ctx=max(task_cfg.num_ctx or 8192, 8192),
            timeout_s=max(180, task_cfg.timeout_s),
        )
    except Exception as exc:
        print(
            f"[trend-scripts] Không sửa được {script.get('script_id')} ({type(exc).__name__}: {exc})", file=sys.stderr
        )
        return None
    repaired = list((res.output or {}).get("scripts") or [])
    return repaired[0] if repaired else None


def generate_scripts_from_trends(
    conn: sqlite3.Connection,
    *,
    trend_report: dict[str, Any] | None = None,
    gateway: ModelGateway | None = None,
    count: int = 10,
    batch_size: int = 5,
    product_id: str | None = None,
    product_note: str | None = None,
    persona: str = "Tự nhiên, gần gũi như review thật trên TikTok, xưng 'mình' - gọi 'anh em' hoặc 'mọi người'",
    out_dir: Path = DEFAULT_SCRIPTS_OUT_DIR,
    write_files: bool = True,
    generator_fn: GeneratorFn | None = None,
) -> dict[str, Any]:
    """Sinh `count` kịch bản tiến hóa (RAG E1 + lai ghép/đột biến) và kiểm định 5 cổng chuẩn chỉ."""
    ecfg = load_eval_config()
    evo_cfg = load_evolution_config()
    allow = allow_from_config(conn, ecfg)
    sources_text = _collect_source_transcripts(conn)
    bank_path = out_dir / "gene_bank.json"

    if trend_report is None:
        trend_report = run_trend_analysis(
            conn,
            gateway=gateway,
            product_id=product_id,
            write_files=False,
        )

    product_ctx = _load_product_context(conn, product_id)
    pool = build_gene_pool(conn, trend_report, product_id=product_id, bank_path=bank_path, gateway=gateway)
    insights = trend_report.get("insights") or {}
    rag_query = " | ".join(
        part
        for part in [
            str(product_ctx.get("product_name") or ""),
            str(product_note or ""),
            str(insights.get("tong_quan_thi_truong") or ""),
            " ".join(insights.get("pain_points_khach_hang") or []),
        ]
        if part
    )
    retrieved = rag_retrieve_parents(rag_query, pool, gateway=gateway, cfg=evo_cfg)
    next_gen, evolved_plans = plan_evolved_generation(
        count,
        pool,
        retrieved_parents=retrieved,
        product_id=product_id,
        cfg=evo_cfg,
    )
    today = date.today().isoformat()

    if generator_fn is None and (gateway is None or not gateway.live):
        return {
            "generated_date": today,
            "status": "planned",
            "generation": next_gen,
            "used_e1_rag": pool["used_e1_rag"],
            "count_requested": count,
            "count_generated": 0,
            "archetypes": evolved_plans,
            "trend_clusters": (trend_report.get("summary") or {}).get("unique_script_clusters", 0),
            "scripts": [],
            "markdown": "",
        }

    model_ref: str | None = None
    raw_candidates: list[tuple[dict[str, Any], dict[str, Any]]] = []
    already_used: list[dict[str, str]] = []
    failed_batches = 0
    min_verbatim = int(evo_cfg["verifier"]["max_verbatim_words"])

    for offset in range(0, len(evolved_plans), max(1, batch_size)):
        batch_arch = evolved_plans[offset : offset + max(1, batch_size)]
        try:
            if generator_fn is not None:
                raw_scripts = generator_fn(trend_report, batch_arch, [u["hook"] for u in already_used])
                model_ref = model_ref or "custom-script-generator"
            else:
                assert gateway is not None
                task_id = "L7" if "L7" in gateway.config.tasks else ("L3" if "L3" in gateway.config.tasks else "L1")
                task_cfg = gateway.task(task_id)
                prompt = _build_script_prompt(
                    trend_report=_without_source_text(gateway, task_id, trend_report),
                    archetypes_batch=batch_arch,
                    already_used=_without_source_text(gateway, task_id, already_used),
                    product_ctx=product_ctx,
                    product_note=product_note,
                    persona=persona,
                    max_verbatim_words=min_verbatim,
                )
                res = gateway.json_prompt(
                    task_id,
                    ScriptBatchOutput,
                    prompt,
                    subject_ref=f"trend_scripts_{offset // max(1, batch_size) + 1}",
                    temperature=0.7,
                    max_tokens=4096,
                    num_ctx=max(task_cfg.num_ctx or 8192, 12288),
                    timeout_s=max(240, task_cfg.timeout_s),
                )
                if res.output is None:
                    raise RuntimeError(f"{task_id} {res.status}")
                raw_scripts = list(res.output.get("scripts") or [])
                model_ref = res.model_ref

            for i, raw in enumerate(raw_scripts):
                meta: dict[str, Any] = (
                    batch_arch[i]
                    if i < len(batch_arch)
                    else {
                        "slot": f"KB{len(raw_candidates) + 1:02d}",
                        "genome_id": f"GEN-G{next_gen:03d}-KB{len(raw_candidates) + 1:02d}",
                        "generation": next_gen,
                        "operation": "seed",
                        "parent_ids": [],
                        "mutation_history": [],
                        "genes": {},
                    }
                )
                norm = _normalize_script(raw, meta["slot"], meta)
                raw_candidates.append((norm, meta))
                already_used.append(
                    {"slot": norm["script_id"], "title": norm.get("tieu_de", ""), "hook": norm.get("hook_3s_dau", "")}
                )
        except Exception as exc:
            failed_batches += 1
            print(
                f"[trend-scripts] Lô {offset + 1}-{offset + len(batch_arch)} lỗi ({type(exc).__name__}: {exc})",
                file=sys.stderr,
            )

    # Chuẩn bị vector E1 cho Verifier 5 cổng (nếu E1 khả dụng)
    src_sents = _source_sentences(sources_text)
    source_vecs = embed_texts_safe(gateway, src_sents) if src_sents else None
    cand_vecs = embed_texts_safe(gateway, [sc["loi_thoai_day_du"] for sc, _ in raw_candidates])

    all_scripts: list[dict[str, Any]] = []
    accepted_texts: list[str] = []
    accepted_vecs: list[list[float]] = []

    for idx, (sc, meta) in enumerate(raw_candidates):
        cvec = cand_vecs[idx] if cand_vecs and idx < len(cand_vecs) else None
        verdict = verify_script_candidate(
            sc,
            sources_text=sources_text,
            accepted_texts=accepted_texts,
            allow=allow,
            candidate_vec=cvec,
            source_vecs=source_vecs,
            accepted_vecs=accepted_vecs if accepted_vecs else None,
            cfg=evo_cfg,
        )
        # Vòng sửa tự động 1 lượt nếu chưa đạt DANG (chỉ khi dùng gateway live thật)
        if not verdict.passed and generator_fn is None and gateway is not None and gateway.live:
            repaired_raw = _repair_script_with_gateway(
                gateway,
                sc,
                verdict.issues,
                [u["hook"] for u in already_used],
                persona=persona,
            )
            if repaired_raw is not None:
                sc = _normalize_script(repaired_raw, meta["slot"], meta)
                rvec_list = embed_texts_safe(gateway, [sc["loi_thoai_day_du"]]) if source_vecs is not None else None
                cvec = rvec_list[0] if rvec_list else None
                verdict = verify_script_candidate(
                    sc,
                    sources_text=sources_text,
                    accepted_texts=accepted_texts,
                    allow=allow,
                    candidate_vec=cvec,
                    source_vecs=source_vecs,
                    accepted_vecs=accepted_vecs if accepted_vecs else None,
                    cfg=evo_cfg,
                )

        sc["verifier"] = verdict.to_dict()
        sc["fitness_pre"] = round(verdict.fitness_pre, 4)
        sc["status"] = verdict.label
        sc["anti_copy_overlaps"] = verdict.lexical_overlaps
        sc["anti_copy_ok"] = verdict.label != "HUY" and not verdict.lexical_overlaps
        all_scripts.append(sc)
        if verdict.label != "HUY" and sc.get("loi_thoai_day_du"):
            accepted_texts.append(sc["loi_thoai_day_du"])
            if cvec is not None:
                accepted_vecs.append(cvec)

    if write_files and all_scripts:
        genome_records = [
            {
                "genome_id": sc.get("genome_id") or sc["script_id"],
                "generation": sc.get("generation") or next_gen,
                "operation": sc.get("operation") or "seed",
                "parent_ids": sc.get("parent_ids") or [],
                "mutation_history": sc.get("mutation_history") or [],
                "genes": sc.get("genes") or {},
                "hook_type": sc.get("hook_type"),
                "format": sc.get("format"),
                "selling_angle": sc.get("goc_xu_huong"),
                "fitness_pre": sc.get("fitness_pre"),
                "status": sc.get("status"),
            }
            for sc in all_scripts
        ]
        persist_generation(conn, genome_records, product_id=product_id, bank_path=bank_path)

    status = "ok" if failed_batches == 0 and all_scripts else ("partial" if all_scripts else "failed")
    counts_by_label = {lbl: sum(1 for sc in all_scripts if sc.get("status") == lbl) for lbl in ("DANG", "SUA", "HUY")}
    result: dict[str, Any] = {
        "generated_date": today,
        "status": status,
        "generation": next_gen,
        "used_e1_rag": pool["used_e1_rag"],
        "verifier_summary": counts_by_label,
        "model_ref": model_ref,
        "product_id": product_id,
        "count_requested": count,
        "count_generated": len(all_scripts),
        "scripts": all_scripts,
    }
    markdown = render_scripts_markdown(result)
    result["markdown"] = markdown

    if write_files and all_scripts:
        out_dir.mkdir(parents=True, exist_ok=True)
        srt_root = out_dir / "srt"
        srt_root.mkdir(parents=True, exist_ok=True)
        payload = {k: v for k, v in result.items() if k != "markdown"}
        (out_dir / f"{today}.md").write_text(markdown, encoding="utf-8")
        (out_dir / "latest.md").write_text(markdown, encoding="utf-8")
        (out_dir / f"{today}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        (out_dir / "latest.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        for sc in all_scripts:
            srt_segs = [
                {"start": b["tu_giay"], "end": b["den_giay"], "text": b["loi_thoai"]} for b in sc.get("beats") or []
            ]
            srt_txt = segments_to_srt(srt_segs)
            if srt_txt:
                (srt_root / f"{sc['script_id']}.srt").write_text(srt_txt, encoding="utf-8")

    return result


def render_scripts_markdown(data: dict[str, Any]) -> str:
    scripts = data.get("scripts") or []
    vsum = data.get("verifier_summary") or {}
    rag_txt = "Có (`E1 Vietnamese_Embedding`)" if data.get("used_e1_rag") else "Fallback từ vựng"
    lines: list[str] = [
        f"# Bộ {len(scripts)} Kịch Bản Tiến Hóa Thế Hệ G{int(data.get('generation') or 1):03d} ({data['generated_date']})",
        "",
        f"- **Trạng thái**: `{data.get('status')}` | **Model**: `{data.get('model_ref') or '-'}` | **Số kịch bản**: **{len(scripts)}/{data.get('count_requested')}**",
        f"- **RAG & Mã gen**: {rag_txt} | **Verifier 5 cổng**: `DANG={vsum.get('DANG', 0)}`, `SUA={vsum.get('SUA', 0)}`, `HUY={vsum.get('HUY', 0)}`",
        "",
    ]
    if not scripts:
        lines.append("_Chưa sinh được kịch bản nào._")
        return "\n".join(lines)

    for sc in scripts:
        v = sc.get("verifier") or {}
        lbl = sc.get("status") or ("DANG" if sc.get("anti_copy_ok") else "HUY")
        parents = ", ".join(sc.get("parent_ids") or []) or "seed"
        lines.extend(
            [
                "---",
                f"## {sc['script_id']} — {sc.get('tieu_de')}",
                "",
                f"- **Mã gen**: `{sc.get('genome_id') or '-'}` (`{sc.get('operation') or 'seed'}`, cha: `{parents}`) | **Fitness**: `{sc.get('fitness_pre')}` | **Verifier**: `{lbl}`",
                f"- **Góc xu hướng**: {sc.get('goc_xu_huong')} | **Hook type**: `{sc.get('hook_type')}` | **Format**: `{sc.get('format')}`",
                f"- **Phong cách nói**: {sc.get('phong_cach')} | **Thời lượng**: `{sc.get('thoi_luong_du_kien_giay')}s` | **Nhịp TTS**: `{v.get('syllables_per_sec', '?')} âm tiết/s` | **E1 sim đối thủ**: `{v.get('source_semantic_max')}` | **E1 sim nội bộ**: `{v.get('batch_similarity_max')}`",
                f"- **Hook 3s đầu**: _{sc.get('hook_3s_dau')}_",
            ]
        )
        if v.get("issues"):
            iss_txt = "; ".join(f"[{it.get('code')}] {it.get('detail')}" for it in v["issues"])
            lines.append(f"- **Lưu ý Verifier**: {iss_txt}")
        lines.extend(["", "### Lời thoại theo nhịp (chuẩn TTS / SRT)"])
        for b in sc.get("beats") or []:
            text_screen = f" *(chữ màn hình: `{b['chu_tren_man_hinh']}`)*" if b.get("chu_tren_man_hinh") else ""
            lines.append(
                f"- `[{b['tu_giay']:.1f}s – {b['den_giay']:.1f}s | {str(b['phan']).upper()}]` {b['loi_thoai']}{text_screen}"
            )
        lines.append("")
        lines.append(f"**Lời thoại liền mạch (copy đọc/TTS):** {sc.get('loi_thoai_day_du')}")
        objs = sc.get("objections_da_xu_ly") or []
        if objs:
            lines.append(f"- **Băn khoăn đã giải quyết**: {'; '.join(objs)}")
        lines.append(f"- **CTA chốt**: {sc.get('cta_chot')}")
        lines.append("")

    return "\n".join(lines)
