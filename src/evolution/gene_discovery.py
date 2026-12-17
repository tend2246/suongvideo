"""Khám phá gen mới khi đánh giá lại các vòng đời sau (đặc tả mục 10.8; D-064).

Sau khi một thế hệ video đã đăng và có số liệu: chọn các video thắng bất thường so với trung vị của chính thế hệ
đó, cho model xem khung hình + lời thoại và hỏi video có gì mà bộ gen hiện tại chưa mô tả. Kết quả chỉ là đề xuất,
người dùng duyệt rồi mới thêm vào bộ gen. Vòng đời đầu (bộ video học, thế hệ 0) không chạy bước này.

Chạy: python -m src.evolution.gene_discovery --csv <ket_qua.csv> --generation 1 --out <thư mục> --live --allow-trial
CSV (utf-8): the_he, video_id, file (đường dẫn, tính từ thư mục chứa CSV), luot_xem, don_hang.
"""

from __future__ import annotations

import argparse
import csv
import json
import statistics
import tempfile
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from src.analysis.media_tools import MediaTools, max_frames_for
from src.evolution.gene_table import GENE_NAMES, VideoGenes
from src.evolution.verifier import load_evolution_config


class GeneProposal(BaseModel):
    gen: str = Field(description="tên gen đã có nếu chỉ thiếu một giá trị, hoặc tên gen mới, snake_case không dấu")
    gia_tri: str = Field(description="giá trị đề xuất, snake_case không dấu")
    mo_ta: str = Field(description="điều video làm, một câu tiếng Việt, đủ chung để thử lại ở video khác")
    bang_chung: str = Field(description="thấy ở khung hình số mấy hoặc giây thứ mấy")


class Discovery(BaseModel):
    de_xuat: list[GeneProposal] = Field(max_length=3)


PROMPT = """Video TikTok bán hàng dưới đây ra đơn cao bất thường so với các video cùng đợt. Ảnh kèm theo là các khung \
hình của video theo thứ tự thời gian, có đánh số.

Bộ gen hiện tại đang dùng để mô tả video (tên gen và các giá trị):
{genes}

Câu hỏi: video này có gì mà danh sách trên chưa mô tả? Chỉ nêu điều nhìn thấy trong khung hình hoặc nghe thấy trong \
lời thoại, và đủ cụ thể để cố ý làm lại ở video khác. Tối đa 3 đề xuất. Không nêu thông số sản phẩm. Không diễn đạt \
lại một giá trị đã có. Nếu danh sách đã đủ thì trả về de_xuat rỗng; đừng bịa cho có.

Trả về JSON: {schema}

Lời thoại (giây bắt đầu: câu):
{transcript}
"""

MAX_TRANSCRIPT_CHARS = 6000


def _number(raw: str | None) -> int | None:
    text = (raw or "").strip()
    return int(text) if text else None


def load_results(path: Path, *, generation: int) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8-sig", newline="") as fh:
        rows = [r for r in csv.DictReader(fh) if _number(r["the_he"]) == generation]
    return [{**r, "luot_xem": _number(r["luot_xem"]), "don_hang": _number(r["don_hang"])} for r in rows]


def pick_outliers(rows: list[dict[str, Any]], cfg: dict[str, Any]) -> list[dict[str, Any]]:
    """Video có đơn/lượt xem ≥ `outlier_ratio` lần trung vị thế hệ; đủ view và đủ đơn để không phải may."""
    measured = [r for r in rows if r["don_hang"] is not None and (r["luot_xem"] or 0) >= cfg["min_views"]]
    if len(measured) < cfg["min_videos_in_generation"]:
        return []
    median = statistics.median(r["don_hang"] / r["luot_xem"] for r in measured)
    out = [
        r
        for r in measured
        if r["don_hang"] >= cfg["min_orders"] and r["don_hang"] / r["luot_xem"] >= cfg["outlier_ratio"] * median
    ]
    out.sort(key=lambda r: -r["don_hang"] / r["luot_xem"])
    return out[: cfg["max_videos"]]


def _current_genes() -> str:
    props = VideoGenes.model_json_schema()["properties"]
    lines = [f"- {name}: {', '.join(spec['enum'])}" for name, spec in props.items()]
    lines += ["- nhip: nhanh, vua, cham", "- do_dai: duoi_30s, 30_60s, tren_60s"]
    return "\n".join(lines)


def _unload(gateway: Any) -> None:
    for provider in getattr(gateway, "_providers", {}).values():
        unload = getattr(provider, "unload", None)
        if callable(unload):
            unload()


def render(generation: int, found: dict[str, list[dict[str, Any]]]) -> str:
    lines = [
        f"# Gen đề xuất từ thế hệ {generation}",
        "",
        "Đây là đề xuất của AI khi xem các video ra đơn cao bất thường, **chờ bạn duyệt** rồi mới thêm vào bộ gen.",
        "",
    ]
    for vid, proposals in found.items():
        lines += [f"## Video {vid}", ""]
        if not proposals:
            lines += ["Không thấy gì ngoài danh sách hiện tại.", ""]
            continue
        for p in proposals:
            where = GENE_NAMES.get(p["gen"], f"gen mới: {p['gen'].replace('_', ' ')}")
            lines.append(f"- **{where} → {p['gia_tri'].replace('_', ' ')}**: {p['mo_ta']} ({p['bang_chung']})")
        lines.append("")
    return "\n".join(lines)


def run(
    gateway: Any,
    tools: MediaTools,
    csv_path: Path,
    out_dir: Path,
    *,
    generation: int,
    cfg: dict[str, Any],
    acfg: dict[str, Any],
) -> dict[str, Any]:
    if generation < cfg["min_generation"]:
        return {"status": "vong_dau"}
    picked = pick_outliers(load_results(csv_path, generation=generation), cfg)
    if not picked:
        return {"status": "khong_co_video_bat_thuong"}

    errors: dict[str, str] = {}
    seen: dict[str, tuple[list[bytes], str]] = {}
    with tempfile.TemporaryDirectory() as tmp:
        for row in picked:
            vid = row["video_id"]
            video = csv_path.parent / row["file"]
            if not video.is_file():
                errors[vid] = f"không thấy file {video}"
                continue
            try:
                work = Path(tmp) / vid
                work.mkdir()
                asr = gateway.transcribe(tools.extract_audio(video, work / "audio.wav"), subject_ref=vid)
                segments = asr.get("segments") or []
                text = "\n".join(f"{s.get('start', '?')}: {s.get('text', '')}" for s in segments)
                frames = tools.extract_frames(video, work / "frames", max_frames_for(tools.duration(video), acfg))
                sheets = tools.contact_sheets(
                    [f["path"] for f in frames],
                    int(acfg["contact_sheet_max_images"]),
                    int(acfg["contact_sheet_max_side"]),
                )
                seen[vid] = (sheets, text[:MAX_TRANSCRIPT_CHARS] or "(video không có lời nói)")
            except Exception as exc:
                errors[vid] = f"{type(exc).__name__}: {exc}"

    _unload(gateway)  # nhả VRAM của S1 trước khi nạp model xem hình
    found: dict[str, list[dict[str, Any]]] = {}
    for vid, (sheets, text) in seen.items():
        prompt = PROMPT.format(
            genes=_current_genes(),
            schema=json.dumps(Discovery.model_json_schema(), ensure_ascii=False),
            transcript=text,
        )
        try:
            res = gateway.json_prompt(
                "L2", Discovery, prompt, subject_ref=vid, images=sheets,
                temperature=0.2, max_tokens=900, num_ctx=16384, timeout_s=420,
            )  # fmt: skip
        except Exception as exc:
            errors[vid] = f"{type(exc).__name__}: {exc}"
            continue
        if res.output is None:
            errors[vid] = f"model trả {res.status}"
            continue
        found[vid] = Discovery.model_validate(res.output).model_dump()["de_xuat"]

    if found:
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / f"de_xuat_gen_the_he_{generation}.md").write_text(render(generation, found), encoding="utf-8")
    return {"status": "xong", "videos": list(found), "errors": errors}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--csv", type=Path, required=True)
    ap.add_argument("--generation", type=int, required=True, help="thế hệ video vừa đăng; 0 là bộ video học")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--db", default="data/factory.db")
    ap.add_argument("--live", action="store_true", help="gọi model local thật qua Model Gateway")
    ap.add_argument("--allow-trial", action="store_true")
    args = ap.parse_args(argv)
    cfg: dict[str, Any] = load_evolution_config()["gene_discovery"]
    if not args.live:
        picked = [r["video_id"] for r in pick_outliers(load_results(args.csv, generation=args.generation), cfg)]
        if args.generation < cfg["min_generation"]:
            picked = []
        print(f"Chế độ thử: {len(picked)} video sẽ được xem {picked}. Thêm --live để chạy model.")
        return 0

    from src.analysis.media_tools import FfmpegMediaTools
    from src.core.db import open_db
    from src.discovery.reference_fetcher import fetcher_cfg
    from src.models.cli import block_paid_calls
    from src.models.config import load_models_config
    from src.models.gateway import ModelGateway

    acfg = fetcher_cfg()["analysis"]
    conn = open_db(args.db)
    try:
        gateway = ModelGateway(
            load_models_config(), conn, live=True, allow_trial=args.allow_trial, cost_guard=block_paid_calls
        )
        result = run(
            gateway, FfmpegMediaTools(acfg), args.csv, args.out, generation=args.generation, cfg=cfg, acfg=acfg
        )
    finally:
        conn.close()
    messages = {
        "vong_dau": "Vòng đời đầu: không chạy bước khám phá gen.",
        "khong_co_video_bat_thuong": "Thế hệ này chưa có video nào thắng bất thường (hoặc chưa đủ số liệu).",
    }
    if result["status"] != "xong":
        print(messages[result["status"]])
        return 0
    for vid, err in result["errors"].items():
        print(f"lỗi {vid}: {err}")
    if result["videos"]:
        print(f"Đề xuất gen: {args.out / f'de_xuat_gen_the_he_{args.generation}.md'}")
    return 1 if result["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
