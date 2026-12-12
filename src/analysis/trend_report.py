"""Phân tích & lọc xu hướng nội dung toàn lô Phase 1 từ `factory.db`.

Luồng xử lý:
1. Gom toàn bộ video đã inspect (`transcript_text` / `video_features`) + metric FastMoss (nếu có).
2. Lọc trùng lặp kịch bản (Jaccard 3-gram lời thoại) để gom các kênh đọc lại cùng 1 kịch bản
   vào cùng một cụm, tránh đếm sai xu hướng và phát hiện kịch bản đã bão hòa.
3. Thống kê phân bố `hook_type`, `format`, `kieu_loi`, `cta_type`, thời lượng & trích hook 0–6s theo cụm.
4. Nếu bật `--live`: gọi LLM (`ModelGateway`, mặc định dùng model của tác vụ `L3`) phân tích sâu
   góc tiếp cận thắng, công thức hook, nỗi đau khách hàng, proof/objection và đề xuất bước viết kịch bản.
5. Xuất báo cáo Markdown (`data/trend_reports/latest.md`) + JSON (`data/trend_reports/latest.json`).
"""

from __future__ import annotations

import json
import sqlite3
import statistics
import sys
from collections import Counter
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from src.evaluation.anti_copy import words
from src.models.gateway import ModelGateway
from src.models.providers.base import ProviderRequest
from src.models.repair import OutputInvalid, parse_output

DEFAULT_TREND_OUT_DIR = Path("data/trend_reports")


class TrendAngle(BaseModel):
    ten_goc: str
    ti_le_xuat_hien: str
    hook_pattern: str
    cau_truc_dan_dat: str
    ly_do_hieu_qua: str
    luu_y_tranh_bao_hoa: str


class HookPattern(BaseModel):
    ten_cong_thuc: str
    cau_truc_khung: str
    vi_du_dien_giai: str
    phu_hop_voi: str


class TrendInsightsOutput(BaseModel):
    tong_quan_thi_truong: str
    goc_tiep_can_thang: list[TrendAngle] = Field(default_factory=list)
    cong_thuc_hook_hieu_qua: list[HookPattern] = Field(default_factory=list)
    pain_points_khach_hang: list[str] = Field(default_factory=list)
    proof_va_objection: list[str] = Field(default_factory=list)
    khuyen_nghi_buoc_sau: list[str] = Field(default_factory=list)


AnalyzerFn = Callable[[dict[str, Any], list[dict[str, Any]]], dict[str, Any]]


def _loads(raw: Any) -> Any:
    if raw in (None, ""):
        return None
    try:
        return json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        return None


def _has_table(conn: sqlite3.Connection, name: str) -> bool:
    row = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone()
    return row is not None


def transcript_plain_text(segments: list[dict[str, Any]] | None) -> str:
    if not segments:
        return ""
    return " ".join(str(s.get("text") or "").strip() for s in segments if isinstance(s, dict)).strip()


def opening_hook_text(
    segments: list[dict[str, Any]] | None,
    *,
    window_sec: float = 6.5,
    max_chars: int = 200,
) -> str:
    """Trích lời mở đầu (0–6.5s đầu tiên, tối thiểu đoạn đầu) làm đại diện hook nói."""
    if not segments:
        return ""
    chosen: list[str] = []
    for idx, seg in enumerate(segments):
        if not isinstance(seg, dict):
            continue
        text = str(seg.get("text") or "").strip()
        if not text:
            continue
        start = float(seg.get("start") or 0.0)
        if idx == 0 or start <= window_sec:
            chosen.append(text)
        else:
            break
    joined = " ".join(chosen).strip()
    if len(joined) > max_chars:
        return joined[: max_chars - 1].rstrip() + "…"
    return joined


def _shingles(tokens: list[str], n: int = 3) -> set[tuple[str, ...]]:
    if len(tokens) < n:
        return {tuple(tokens)} if tokens else set()
    return {tuple(tokens[i : i + n]) for i in range(len(tokens) - n + 1)}


def script_similarity(text_a: str, text_b: str) -> float:
    """Độ tương đồng kịch bản (0..1) dựa trên Jaccard 3-gram từ tiếng Việt."""
    toks_a = words(text_a)
    toks_b = words(text_b)
    if not toks_a or not toks_b:
        return 0.0
    sh_a = _shingles(toks_a, 3)
    sh_b = _shingles(toks_b, 3)
    if min(len(toks_a), len(toks_b)) >= 6 and sh_a and sh_b:
        inter = len(sh_a & sh_b)
        union = len(sh_a | sh_b)
        return round(inter / union, 4) if union else 0.0
    set_a, set_b = set(toks_a), set(toks_b)
    union = len(set_a | set_b)
    return round(len(set_a & set_b) / union, 4) if union else 0.0


def collect_batch_videos(
    conn: sqlite3.Connection,
    *,
    video_ids: list[str] | None = None,
    product_id: str | None = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    """Đọc các video đã inspect trong DB kèm đặc trưng J8a và metric mới nhất."""
    if not _has_table(conn, "discovered_videos"):
        return []

    has_features = _has_table(conn, "video_features")
    has_analyses = _has_table(conn, "video_analyses")
    has_metrics = _has_table(conn, "video_metric_snapshots")

    if video_ids:
        placeholders = ",".join("?" for _ in video_ids)
        rows = conn.execute(
            f"SELECT * FROM discovered_videos WHERE video_id IN ({placeholders})",
            video_ids,
        ).fetchall()
    else:
        feature_filter = "OR video_id IN (SELECT DISTINCT video_id FROM video_features)" if has_features else ""
        rows = conn.execute(
            f"SELECT * FROM discovered_videos "
            f"WHERE transcript_text IS NOT NULL {feature_filter} "
            f"ORDER BY COALESCE(media_fetched_at, first_seen_at) DESC, rowid DESC LIMIT ?",
            (max(1, limit * 3 if product_id else limit),),
        ).fetchall()

    items: list[dict[str, Any]] = []
    for row in rows:
        vid = row["video_id"]
        pids = _loads(row["product_ids_json"])
        if product_id and str(product_id) not in [str(x) for x in (pids or [])]:
            continue

        segs = _loads(row["transcript_text"])
        segments = segs if isinstance(segs, list) else None

        feat: dict[str, Any] = {}
        if has_features:
            frow = conn.execute(
                "SELECT features_json FROM video_features WHERE video_id = ? ORDER BY rowid DESC LIMIT 1",
                (vid,),
            ).fetchone()
            parsed_f = _loads(frow["features_json"]) if frow else None
            if isinstance(parsed_f, dict):
                feat = parsed_f

        analysis: dict[str, Any] = {}
        if has_analyses:
            arow = conn.execute(
                "SELECT analysis_json FROM video_analyses WHERE video_id = ? ORDER BY created_at DESC, rowid DESC LIMIT 1",
                (vid,),
            ).fetchone()
            parsed_a = _loads(arow["analysis_json"]) if arow else None
            if isinstance(parsed_a, dict):
                analysis = parsed_a

        metric: dict[str, Any] = {}
        if has_metrics:
            mrow = conn.execute(
                "SELECT gmv, views, likes, ad_flag FROM video_metric_snapshots "
                "WHERE video_id = ? ORDER BY observed_at DESC, rowid DESC LIMIT 1",
                (vid,),
            ).fetchone()
            if mrow is not None:
                metric = {
                    "gmv": mrow["gmv"],
                    "views": mrow["views"],
                    "likes": mrow["likes"],
                    "ad_flag": bool(mrow["ad_flag"]) if mrow["ad_flag"] is not None else None,
                }

        plain = transcript_plain_text(segments)
        dur = feat.get("do_dai_giay") or analysis.get("do_dai_giay") or row["duration_sec"]
        items.append(
            {
                "video_id": vid,
                "canonical_url": row["canonical_url"],
                "creator_name": row["creator_name"],
                "caption": row["caption"],
                "hashtags": _loads(row["hashtags_json"]) or [],
                "product_ids": pids or [],
                "duration_sec": float(dur) if dur is not None else None,
                "transcript_segments": segments,
                "transcript_plain": plain,
                "opening_hook": opening_hook_text(segments),
                "features": feat,
                "gmv": metric.get("gmv"),
                "views": metric.get("views"),
                "likes": metric.get("likes"),
                "ad_flag": metric.get("ad_flag"),
                "trend_label": row["trend_label"],
            }
        )
        if len(items) >= limit:
            break

    items.sort(
        key=lambda x: (
            x["gmv"] is None,
            -(float(x["gmv"] or 0)),
            x["views"] is None,
            -(int(x["views"] or 0)),
            -len(x["transcript_plain"]),
            str(x["video_id"]),
        )
    )
    return items


def cluster_duplicate_scripts(
    videos: list[dict[str, Any]],
    *,
    similarity_threshold: float = 0.55,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Gom các video đọc lại cùng một kịch bản; trả về `(clusters, unique_representatives)`."""
    if not videos:
        return [], []

    # Ưu tiên xếp video có GMV/lời thoại dài làm ứng viên gốc trước
    ordered = sorted(
        videos,
        key=lambda x: (
            x["gmv"] is None,
            -(float(x["gmv"] or 0)),
            -len(x["transcript_plain"]),
            str(x["video_id"]),
        ),
    )

    clusters: list[dict[str, Any]] = []
    for item in ordered:
        text = item["transcript_plain"]
        assigned = False
        if text:
            for cl in clusters:
                rep_text = cl["representative"]["transcript_plain"]
                if rep_text and script_similarity(text, rep_text) >= similarity_threshold:
                    cl["members"].append(item)
                    assigned = True
                    break
        if not assigned:
            cid = f"C{len(clusters) + 1:02d}"
            clusters.append({"cluster_id": cid, "representative": item, "members": [item]})

    unique_videos: list[dict[str, Any]] = []
    for cl in clusters:
        cid = cl["cluster_id"]
        rep = dict(cl["representative"])
        rep["cluster_id"] = cid
        rep["cluster_size"] = len(cl["members"])
        rep["is_duplicate"] = False
        cl["representative"] = rep
        cl["size"] = len(cl["members"])
        unique_videos.append(rep)
        for m in cl["members"]:
            m["cluster_id"] = cid
            m["cluster_size"] = len(cl["members"])
            m["is_duplicate"] = m["video_id"] != rep["video_id"]
            if m["is_duplicate"]:
                m["duplicate_of"] = rep["video_id"]

    return clusters, unique_videos


def _counter_list(items: list[dict[str, Any]], field: str) -> list[dict[str, Any]]:
    counts: Counter[str] = Counter()
    for it in items:
        val = (it.get("features") or {}).get(field)
        if val:
            counts[str(val)] += 1
    total = sum(counts.values()) or 1
    return [
        {"value": k, "count": v, "pct": round(v * 100 / total, 1)}
        for k, v in counts.most_common()
    ]


def summarize_trend_stats(
    videos: list[dict[str, Any]],
    unique_videos: list[dict[str, Any]],
    clusters: list[dict[str, Any]],
) -> dict[str, Any]:
    """Tổng hợp số liệu phân bố Hook / Format / CTA / Thời lượng sau khi đã lọc trùng."""
    with_speech = [v for v in videos if v["transcript_plain"]]
    with_features = [v for v in videos if v.get("features")]
    durations = [v["duration_sec"] for v in unique_videos if v.get("duration_sec")]
    cta_times = [
        float((v.get("features") or {})["cta_giay"])
        for v in unique_videos
        if isinstance((v.get("features") or {}).get("cta_giay"), int | float)
    ]

    duplicate_clusters = [
        {
            "cluster_id": cl["cluster_id"],
            "size": cl["size"],
            "representative_id": cl["representative"]["video_id"],
            "representative_creator": cl["representative"].get("creator_name"),
            "opening_hook": cl["representative"].get("opening_hook"),
            "member_ids": [m["video_id"] for m in cl["members"]],
        }
        for cl in clusters
        if cl["size"] > 1
    ]
    duplicate_clusters.sort(key=lambda c: (-c["size"], c["cluster_id"]))

    top_hooks: list[dict[str, Any]] = []
    for cl in clusters:
        rep = cl["representative"]
        feat = rep.get("features") or {}
        if not rep.get("opening_hook") and not feat.get("hook_dien_giai"):
            continue
        top_hooks.append(
            {
                "cluster_id": cl["cluster_id"],
                "cluster_size": cl["size"],
                "video_id": rep["video_id"],
                "creator_name": rep.get("creator_name"),
                "hook_type": feat.get("hook_type"),
                "hook_dien_giai": feat.get("hook_dien_giai"),
                "format": feat.get("format"),
                "cta_type": feat.get("cta_type"),
                "duration_sec": rep.get("duration_sec"),
                "gmv": rep.get("gmv"),
                "views": rep.get("views"),
                "opening_hook": rep.get("opening_hook"),
                "kich_ban_dien_giai": feat.get("kich_ban_dien_giai") or [],
                "caption": rep.get("caption"),
            }
        )

    return {
        "total_videos": len(videos),
        "videos_with_speech": len(with_speech),
        "videos_with_features": len(with_features),
        "unique_script_clusters": len(clusters),
        "duplicate_video_count": max(0, len(videos) - len(clusters)),
        "duplicate_clusters": duplicate_clusters,
        "hook_types": _counter_list(unique_videos, "hook_type"),
        "formats": _counter_list(unique_videos, "format"),
        "kieu_loi": _counter_list(unique_videos, "kieu_loi"),
        "cta_types": _counter_list(unique_videos, "cta_type"),
        "duration_stats": {
            "min_sec": round(min(durations), 1) if durations else None,
            "median_sec": round(statistics.median(durations), 1) if durations else None,
            "max_sec": round(max(durations), 1) if durations else None,
        },
        "median_cta_sec": round(statistics.median(cta_times), 1) if cta_times else None,
        "top_hooks": top_hooks,
    }


def _build_trend_prompt(summary: dict[str, Any], unique_videos: list[dict[str, Any]]) -> str:
    compact_videos: list[dict[str, Any]] = []
    for item in unique_videos[:35]:
        feat = item.get("features") or {}
        compact_videos.append(
            {
                "cluster_id": item.get("cluster_id"),
                "so_kenh_doc_giong": item.get("cluster_size", 1),
                "video_id": item["video_id"],
                "creator": item.get("creator_name"),
                "caption": item.get("caption"),
                "duration_sec": item.get("duration_sec"),
                "gmv": item.get("gmv"),
                "views": item.get("views"),
                "hook_type": feat.get("hook_type"),
                "hook_dien_giai": feat.get("hook_dien_giai"),
                "format": feat.get("format"),
                "kieu_loi": feat.get("kieu_loi"),
                "cta_type": feat.get("cta_type"),
                "opening_0_6s": item.get("opening_hook"),
                "story_steps": feat.get("kich_ban_dien_giai") or [],
            }
        )
    stats_compact = {
        "total_videos": summary["total_videos"],
        "unique_script_clusters": summary["unique_script_clusters"],
        "duplicate_video_count": summary["duplicate_video_count"],
        "hook_types": summary["hook_types"],
        "formats": summary["formats"],
        "kieu_loi": summary["kieu_loi"],
        "cta_types": summary["cta_types"],
        "duration_stats": summary["duration_stats"],
    }
    return (
        "Bạn là Creative Strategist phân tích xu hướng video bán hàng TikTok Shop tiếng Việt.\n"
        "Nhiệm vụ: đọc dữ liệu cả lô video ĐÃ ĐƯỢC LỌC TRÙNG KỊCH BẢN bên dưới để rút ra xu hướng nội dung, "
        "công thức hook, nỗi đau khách hàng và chiến lược viết kịch bản mới.\n\n"
        "Quy tắc bắt buộc:\n"
        "1. KHÔNG chép nguyên văn câu thoại của video đối thủ; khi nêu ví dụ trong `vi_du_dien_giai`, "
        "hãy khái quát thành cấu trúc/ý diễn giải mới.\n"
        "2. Phân biệt rõ góc nào được NHIỀU KÊNH SÁNG TẠO ĐỘC LẬP dùng hiệu quả vs kịch bản bị nhiều kênh "
        "đọc lặp lại y hệt (`so_kenh_doc_giong > 1`, có nguy cơ bão hòa/nhàm chán).\n"
        "3. Mọi nhận định phải bám đúng số liệu thống kê và danh sách video được cung cấp, không bịa số.\n"
        "4. Trả về đúng JSON theo schema `TrendInsightsOutput`.\n\n"
        f"Thống kê tổng hợp đã lọc trùng:\n{json.dumps(stats_compact, ensure_ascii=False)}\n\n"
        f"Danh sách cụm kịch bản độc lập (tối đa 35 cụm):\n{json.dumps(compact_videos, ensure_ascii=False)}\n"
    )


def analyze_trends_with_llm(
    gateway: ModelGateway | None,
    summary: dict[str, Any],
    unique_videos: list[dict[str, Any]],
    *,
    analyzer_fn: AnalyzerFn | None = None,
) -> tuple[dict[str, Any] | None, str | None, str]:
    """Gọi LLM tổng hợp xu hướng (chỉ chạy khi `--live` hoặc truyền `analyzer_fn`)."""
    if not unique_videos:
        return None, None, "skipped"
    if analyzer_fn is not None:
        return analyzer_fn(summary, unique_videos), "custom-trend-analyzer", "ok"
    if gateway is None or not gateway.live:
        return None, None, "skipped"

    task_cfg = gateway.config.tasks.get("L3") or gateway.config.tasks.get("L1")
    task_id = "L3" if "L3" in gateway.config.tasks else "L1"
    model_key = task_cfg.model if task_cfg else next(iter(gateway.config.models))
    spec = gateway.spec(model_key)
    provider = gateway.provider(spec.provider)
    req = ProviderRequest(
        task_id=task_id,
        model=spec.model,
        prompt=_build_trend_prompt(summary, unique_videos),
        json_schema=TrendInsightsOutput.model_json_schema(),
        temperature=0.2,
        max_tokens=3000,
        num_ctx=task_cfg.num_ctx if task_cfg else 16384,
        think=False,
        timeout_s=max(180, int(task_cfg.timeout_s if task_cfg else 240)),
        keep_alive=gateway.keep_alive,
        subject_ref="trend_batch",
    )
    try:
        resp = provider.generate(req)
        parsed = parse_output(resp.text, TrendInsightsOutput)
        out = parsed if isinstance(parsed, dict) else parsed.model_dump()
        return out, gateway.model_ref(model_key), "ok"
    except (OutputInvalid, Exception) as exc:
        print(f"[trend-analyze] Lỗi gọi LLM tổng hợp xu hướng ({type(exc).__name__}: {exc})", file=sys.stderr)
        return None, gateway.model_ref(model_key), "failed"


def _fmt_dist(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return "_chưa có dữ liệu J8a_"
    return ", ".join(f"`{r['value']}` ({r['count']} – {r['pct']}%)" for r in rows)


def render_trend_markdown(report: dict[str, Any]) -> str:
    summary = report["summary"]
    insights = report.get("insights")
    lines: list[str] = [
        f"# Báo cáo Phân tích & Lọc Xu hướng Video ({report['generated_date']})",
        "",
        f"- **Tổng video đã inspect**: **{summary['total_videos']}** (có lời thoại: **{summary['videos_with_speech']}** | có phân tích L2: **{summary['videos_with_features']}**)",
        f"- **Số cụm kịch bản độc lập (sau lọc trùng)**: **{summary['unique_script_clusters']}**",
        f"- **Video đọc lặp lại kịch bản đã lọc**: **{summary['duplicate_video_count']}**",
        "",
    ]

    if summary["total_videos"] == 0:
        lines.append("_Chưa có video nào được inspect trong DB. Hãy chạy `make inspect` trước._")
        return "\n".join(lines)

    # 1. Lọc trùng & Cảnh báo bão hòa
    lines.extend(["## 1. Lọc trùng lặp kịch bản & Mức độ bão hòa", ""])
    dup_clusters = summary.get("duplicate_clusters") or []
    if not dup_clusters:
        lines.append("- Không phát hiện cụm video nào đọc lặp lại cùng một kịch bản.")
    else:
        lines.append(
            f"Phát hiện **{len(dup_clusters)} cụm** có từ 2 video trở lên dùng chung/biến tấu rất gần cùng một kịch bản:"
        )
        lines.append("")
        for dc in dup_clusters:
            lines.append(
                f"- **Cụm `{dc['cluster_id']}` ({dc['size']} video dùng chung)**: "
                f"đại diện `{dc['representative_id']}` (`{dc['representative_creator'] or '?'}`) — "
                f"_{dc['opening_hook'] or 'không rõ mở đầu'}_ | gồm: `{', '.join(dc['member_ids'])}`"
            )
    lines.append("")

    # 2. Thống kê định lượng xu hướng
    dur = summary.get("duration_stats") or {}
    lines.extend(
        [
            "## 2. Thống kê cấu trúc xu hướng (trên các cụm độc lập)",
            "",
            f"- **Kiểu Hook (`hook_type`)**: {_fmt_dist(summary.get('hook_types') or [])}",
            f"- **Format trình bày (`format`)**: {_fmt_dist(summary.get('formats') or [])}",
            f"- **Kiểu truyền đạt (`kieu_loi`)**: {_fmt_dist(summary.get('kieu_loi') or [])}",
            f"- **Kiểu CTA (`cta_type`)**: {_fmt_dist(summary.get('cta_types') or [])}",
            f"- **Thời lượng video**: min `{dur.get('min_sec') or '?'}s` | trung vị `{dur.get('median_sec') or '?'}s` | max `{dur.get('max_sec') or '?'}s` | CTA trung vị: `{summary.get('median_cta_sec') or '?'}s`",
            "",
        ]
    )

    # 3. Top Hook mở đầu theo cụm
    lines.extend(["## 3. Câu mở đầu (Hook 0–6.5s) của các cụm độc lập", ""])
    top_hooks = summary.get("top_hooks") or []
    if not top_hooks:
        lines.append("- _Chưa có dữ liệu mở đầu có lời thoại._")
    else:
        for th in top_hooks[:25]:
            badge = f" (lặp {th['cluster_size']} video)" if th["cluster_size"] > 1 else ""
            meta_parts = [f"`{th['cluster_id']}`{badge}", f"ID `{th['video_id']}`"]
            if th.get("creator_name"):
                meta_parts.append(f"`{th['creator_name']}`")
            if th.get("hook_type"):
                meta_parts.append(f"hook=`{th['hook_type']}`")
            if th.get("duration_sec"):
                meta_parts.append(f"{th['duration_sec']:.1f}s")
            if th.get("gmv") is not None:
                meta_parts.append(f"GMV={th['gmv']}")
            lines.append(f"- **{' | '.join(meta_parts)}**")
            if th.get("opening_hook"):
                lines.append(f"  - Lời mở đầu: _{th['opening_hook']}_")
            if th.get("hook_dien_giai"):
                lines.append(f"  - Diễn giải J8a: {th['hook_dien_giai']}")
    lines.append("")

    # 4. Tổng hợp AI (nếu chạy --live)
    lines.extend(["## 4. Phân tích & Lọc Xu hướng Chiến lược (AI)", ""])
    if not insights:
        lines.append(
            "- _Chưa chạy tổng hợp AI (chế độ thống kê nhanh). Chạy `make trend-analyze` khi có Ollama/Colab để AI rút ra công thức Hook & góc tiếp cận thắng._"
        )
        return "\n".join(lines)

    lines.append(f"**Tổng quan thị trường:** {insights.get('tong_quan_thi_truong') or ''}")
    lines.append("")

    angles = insights.get("goc_tiep_can_thang") or []
    if angles:
        lines.append("### Các góc tiếp cận đang thắng")
        for a in angles:
            lines.extend(
                [
                    f"- **{a.get('ten_goc')}** ({a.get('ti_le_xuat_hien')})",
                    f"  - *Hook pattern*: {a.get('hook_pattern')}",
                    f"  - *Cấu trúc dẫn dắt*: {a.get('cau_truc_dan_dat')}",
                    f"  - *Vì sao hiệu quả*: {a.get('ly_do_hieu_qua')}",
                    f"  - *Tránh bão hòa*: {a.get('luu_y_tranh_bao_hoa')}",
                ]
            )
        lines.append("")

    patterns = insights.get("cong_thuc_hook_hieu_qua") or []
    if patterns:
        lines.append("### Công thức Hook hiệu quả")
        for p in patterns:
            lines.extend(
                [
                    f"- **{p.get('ten_cong_thuc')}**: `{p.get('cau_truc_khung')}`",
                    f"  - *Gợi ý triển khai*: {p.get('vi_du_dien_giai')} *(phù hợp: {p.get('phu_hop_voi')})*",
                ]
            )
        lines.append("")

    for heading, key in (
        ("### Nỗi đau khách hàng thường nhắc", "pain_points_khach_hang"),
        ("### Bằng chứng & Xử lý băn khoăn (Proof / Objection)", "proof_va_objection"),
        ("### Khuyến nghị cho bước viết Hook & Kịch bản", "khuyen_nghi_buoc_sau"),
    ):
        items = insights.get(key) or []
        if items:
            lines.append(heading)
            for txt in items:
                lines.append(f"- {txt}")
            lines.append("")

    return "\n".join(lines)


def run_trend_analysis(
    conn: sqlite3.Connection,
    *,
    gateway: ModelGateway | None = None,
    video_ids: list[str] | None = None,
    product_id: str | None = None,
    limit: int = 100,
    similarity_threshold: float = 0.55,
    out_dir: Path = DEFAULT_TREND_OUT_DIR,
    write_files: bool = True,
    analyzer_fn: AnalyzerFn | None = None,
) -> dict[str, Any]:
    """Chạy đầy đủ bước phân tích & lọc xu hướng trên dữ liệu đã inspect trong `factory.db`."""
    videos = collect_batch_videos(conn, video_ids=video_ids, product_id=product_id, limit=limit)
    clusters, unique_videos = cluster_duplicate_scripts(videos, similarity_threshold=similarity_threshold)
    summary = summarize_trend_stats(videos, unique_videos, clusters)
    insights, model_ref, llm_status = analyze_trends_with_llm(
        gateway, summary, unique_videos, analyzer_fn=analyzer_fn
    )
    today = date.today().isoformat()
    report = {
        "generated_date": today,
        "product_id": product_id,
        "llm_status": llm_status,
        "model_ref": model_ref,
        "summary": summary,
        "insights": insights,
    }
    markdown = render_trend_markdown(report)
    report["markdown"] = markdown

    if write_files:
        out_dir.mkdir(parents=True, exist_ok=True)
        payload = {k: v for k, v in report.items() if k != "markdown"}
        (out_dir / f"{today}.md").write_text(markdown, encoding="utf-8")
        (out_dir / "latest.md").write_text(markdown, encoding="utf-8")
        (out_dir / f"{today}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        (out_dir / "latest.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    return report
