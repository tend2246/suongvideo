"""Tách gen từ video học đã phân tích và lập bảng gen trội (đặc tả mục 10.1; D-063).

Đầu vào: DB sau `reference analyze` (lời thoại S1, cảnh V3) + CSV bộ học (nhóm, bán tốt/bán kém, kênh).
Gen nội dung do tác vụ L2 xếp vào tập nhãn đóng (cùng loại việc với J8a, được đọc lời thoại nguồn);
nhịp và độ dài tính bằng Python từ số đo. Kết quả chỉ chứa nhãn và số đếm, không chứa lời thoại.

Chạy: python -m src.evolution.gene_table --db <db> --csv <bo_hoc.csv> --out <thư mục> --live --allow-trial
"""

from __future__ import annotations

import argparse
import csv
import json
import sqlite3
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel

from src.core.db import open_db
from src.evolution.verifier import load_evolution_config


class VideoGenes(BaseModel):
    mo_dau: Literal[
        "tra_loi_binh_luan",
        "neu_gia",
        "neu_van_de",
        "cau_hoi",
        "khoe_san_pham",
        "cho_nghe_thu",
        "uu_dai_qua",
        "ke_chuyen",
        "so_sanh",
        "khac",
    ]
    van_de: Literal[
        "on_ao",
        "pin",
        "am_thanh",
        "choi_game",
        "goi_dien",
        "gia",
        "tien_loi",
        "thiet_ke",
        "khong_co",
        "khac",
    ]
    kieu_demo: Literal[
        "deo_thu",
        "can_canh",
        "mo_hop",
        "test_tinh_nang",
        "cho_nghe_am",
        "so_sanh",
        "chi_noi",
        "khong_co",
        "khac",
    ]
    cau_truc: Literal[
        "van_de_giai_phap",
        "liet_ke_tinh_nang",
        "review_trai_nghiem",
        "ke_chuyen",
        "tin_khuyen_mai",
        "so_sanh",
        "khac",
    ]
    noi_gia: Literal["con_so_cu_the", "so_sanh_gia", "giam_gia", "khong_noi"]
    chot: Literal["chi_vao_gio", "khan_hiem", "qua_tang", "bao_hanh", "moi_vao_live", "khong_co", "khac"]


GENE_NAMES = {
    "mo_dau": "Mở đầu",
    "van_de": "Vấn đề nêu ra",
    "kieu_demo": "Kiểu demo",
    "cau_truc": "Cấu trúc",
    "nhip": "Nhịp cắt",
    "do_dai": "Độ dài",
    "noi_gia": "Cách nói giá",
    "chot": "Cách chốt",
}
VERDICTS = {
    "troi": "**Gen trội**",
    "thu": "Nên thử (mới ít kênh)",
    "lan": "Nên tránh",
    "chua_ro": "Chưa rõ",
}

PROMPT = """Bạn phân loại một video TikTok bán hàng thành các "gen" nội dung. Với mỗi trường, chọn đúng một nhãn \
trong danh sách cho phép của schema. Chỉ dựa vào lời thoại, cảnh quay và caption bên dưới. Không chắc thì chọn \
"khac" (hoặc "khong_co"/"khong_noi" khi video không có phần đó). Không chép lời thoại vào câu trả lời.

- mo_dau: cách video mở đầu trong khoảng 3 giây đầu.
- van_de: vấn đề hoặc mong muốn chính của người mua mà video đánh vào.
- kieu_demo: cách video chứng minh sản phẩm.
- cau_truc: khung của cả video.
- noi_gia: video nói về giá bằng cách nào.
- chot: cách video kêu gọi mua ở cuối.

Trả về JSON: {schema}

Caption: {caption}
Lời thoại (giây bắt đầu: câu):
{transcript}
Cảnh quay: {scenes}
"""

MAX_TRANSCRIPT_CHARS = 6000


def pace(asl_sec: float | None) -> str | None:
    if asl_sec is None:
        return None
    if asl_sec < 2:
        return "nhanh"
    return "vua" if asl_sec <= 4 else "cham"


def length_bucket(seconds: float | None) -> str | None:
    if seconds is None:
        return None
    if seconds < 30:
        return "duoi_30s"
    return "30_60s" if seconds <= 60 else "tren_60s"


def _loads(raw: Any) -> Any:
    try:
        return json.loads(raw) if raw else None
    except (TypeError, json.JSONDecodeError):
        return None


def extract_one(conn: sqlite3.Connection, gateway: Any, video_id: str, *, caption: str) -> dict[str, Any] | None:
    """Gen của một video; None khi video chưa phân tích xong hoặc model trả lỗi hai lần."""
    row = conn.execute("SELECT transcript_text FROM discovered_videos WHERE video_id = ?", (video_id,)).fetchone()
    arow = conn.execute(
        "SELECT analysis_json FROM video_analyses WHERE video_id = ? ORDER BY created_at DESC, rowid DESC LIMIT 1",
        (video_id,),
    ).fetchone()
    segments = _loads(row["transcript_text"]) if row else None
    analysis = _loads(arow["analysis_json"]) if arow else None
    if not isinstance(segments, list) or not isinstance(analysis, dict):
        return None
    lines = [f"{s.get('start', '?')}: {s.get('text', '')}" for s in segments if isinstance(s, dict)]
    prompt = PROMPT.format(
        schema=json.dumps(VideoGenes.model_json_schema(), ensure_ascii=False),
        caption=caption,
        transcript="\n".join(lines)[:MAX_TRANSCRIPT_CHARS] or "(video không có lời nói)",
        scenes=json.dumps((analysis.get("v3") or {}).get("scenes") or [], ensure_ascii=False)[:2500],
    )
    for _ in range(2):
        res = gateway.json_prompt(
            "L2", VideoGenes, prompt, subject_ref=video_id,
            temperature=0.0, max_tokens=400, num_ctx=16384, timeout_s=300,
        )  # fmt: skip
        if res.output is not None:
            genes = VideoGenes.model_validate(res.output).model_dump()
            genes["nhip"] = pace(analysis.get("asl_giay"))
            genes["do_dai"] = length_bucket(analysis.get("do_dai_giay"))
            return genes
    return None


def dominance(rows: list[dict[str, Any]], cfg: dict[str, Any]) -> list[dict[str, Any]]:
    """So tỷ lệ xuất hiện của từng giá trị gen ở video bán tốt và bán kém.

    Gen nói giá và gen chốt chỉ đếm trên các nhóm cùng khoảng giá với sản phẩm gắn giỏ (D-063).
    """
    out: list[dict[str, Any]] = []
    for gene in GENE_NAMES:
        scope = [r for r in rows if r["genes"].get(gene) is not None]
        if gene in cfg["same_price_band_genes"]:
            scope = [r for r in scope if r["nhom"] in cfg["same_price_band_groups"]]
        good = [r for r in scope if r["nhom_ban"] == "tot"]
        weak = [r for r in scope if r["nhom_ban"] == "kem"]
        if not good or not weak:
            continue
        for value in sorted({str(r["genes"][gene]) for r in scope}):
            g = [r for r in good if r["genes"][gene] == value]
            w = [r for r in weak if r["genes"][gene] == value]
            gap = len(g) / len(good) - len(w) / len(weak)
            creators = len({r["creator"] for r in g})
            verdict = "chua_ro"
            if gap >= cfg["min_gap"] and len(g) >= cfg["min_videos"]:
                verdict = "troi" if creators >= cfg["min_creators"] else "thu"
            elif -gap >= cfg["min_gap"] and len(w) >= cfg["min_videos"]:
                verdict = "lan"
            out.append(
                {
                    "gene": gene, "value": value, "n_tot": len(g), "of_tot": len(good),
                    "n_kem": len(w), "of_kem": len(weak), "creators": creators,
                    "gap": round(gap, 3), "ket_luan": verdict,
                }
            )  # fmt: skip
    return out


def render(table: list[dict[str, Any]], summary: dict[str, Any]) -> str:
    lines = [
        "# Bảng gen trội",
        "",
        f"Đã tách gen {summary['done']}/{summary['total']} video. Phần lớn video học có chạy quảng cáo, "
        "nên đây là giả thuyết để thử, chưa phải kết luận.",
        "",
    ]
    if not table:
        lines.append("Chưa đủ video ở cả hai nhóm bán tốt và bán kém để so.")
    for gene, name in GENE_NAMES.items():
        part = sorted((r for r in table if r["gene"] == gene), key=lambda r: -r["gap"])
        if not part:
            continue
        lines += [f"## {name}", "", "| Gen | Video bán tốt | Video bán kém | Thắng ở mấy kênh | Kết luận |"]
        lines.append("|---|---|---|---|---|")
        for r in part:
            lines.append(
                f"| {r['value'].replace('_', ' ')} | {r['n_tot']}/{r['of_tot']} ({r['n_tot'] / r['of_tot']:.0%}) "
                f"| {r['n_kem']}/{r['of_kem']} ({r['n_kem'] / r['of_kem']:.0%}) | {r['creators']} "
                f"| {VERDICTS[r['ket_luan']]} |"
            )
        lines.append("")
    if summary["missing"]:
        lines += ["## Video chưa tách được", "", ", ".join(summary["missing"]), ""]
    return "\n".join(lines)


def run(conn: sqlite3.Connection, gateway: Any, csv_path: Path, out_dir: Path, cfg: dict[str, Any]) -> dict[str, Any]:
    """Tách gen cho mọi video trong CSV (chạy lại thì dùng tiếp `genes.jsonl`) rồi ghi bảng."""
    out_dir.mkdir(parents=True, exist_ok=True)
    store = out_dir / "genes.jsonl"
    known: dict[str, dict[str, Any]] = {}
    if store.is_file():
        for line in store.read_text(encoding="utf-8").splitlines():
            rec = _loads(line)
            if isinstance(rec, dict):
                known[str(rec["video_id"])] = rec["genes"]
    with csv_path.open(encoding="utf-8-sig", newline="") as fh:
        videos = list(csv.DictReader(fh))
    rows: list[dict[str, Any]] = []
    missing: list[str] = []
    for i, v in enumerate(videos, start=1):
        vid = v["video_id"]
        genes = known.get(vid)
        if genes is None:
            genes = extract_one(conn, gateway, vid, caption=v.get("caption_text") or "")
            if genes is None:
                missing.append(vid)
                continue
            with store.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps({"video_id": vid, "genes": genes}, ensure_ascii=False) + "\n")
            print(f"[gen {i}/{len(videos)}] {vid}: OK", flush=True)
        rows.append({"nhom": v["nhom"], "nhom_ban": v["nhom_ban"], "creator": v["creator_handle"], "genes": genes})
    summary = {"total": len(videos), "done": len(rows), "missing": missing}
    table = dominance(rows, cfg)
    (out_dir / "bang_gen_troi.md").write_text(render(table, summary), encoding="utf-8")
    # Plan A đọc bản JSON này để lập công thức (D-083)
    (out_dir / "bang_gen_troi.json").write_text(json.dumps(table, ensure_ascii=False, indent=1), encoding="utf-8")
    return summary


def dominance_cfg() -> dict[str, Any]:
    cfg: dict[str, Any] = load_evolution_config()["learning_set"]["dominance"]
    return cfg


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", required=True)
    ap.add_argument("--csv", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--live", action="store_true", help="gọi model local thật qua Model Gateway")
    ap.add_argument("--allow-trial", action="store_true")
    args = ap.parse_args(argv)
    if not args.live:
        print("Chế độ thử: không gọi model. Thêm --live để tách gen.")
        return 0
    from src.models.cli import block_paid_calls
    from src.models.config import load_models_config
    from src.models.gateway import ModelGateway

    conn = open_db(args.db)
    try:
        gw = ModelGateway(
            load_models_config(), conn, live=True, allow_trial=args.allow_trial, cost_guard=block_paid_calls
        )
        summary = run(conn, gw, args.csv, args.out, dominance_cfg())
    finally:
        conn.close()
    print(f"Tách gen {summary['done']}/{summary['total']} video. Bảng: {args.out / 'bang_gen_troi.md'}")
    return 0 if summary["done"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
