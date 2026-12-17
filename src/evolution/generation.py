"""Một thế hệ kịch bản từ gen: lai, đột biến, chọn lọc theo kết quả đăng thật (đặc tả mục 10.4–10.7; D-065).

Lai, đột biến và chọn lọc do Python làm; model (L7) chỉ viết lời cho genome đã chọn. Lời chỉ được dùng thông tin
sản phẩm do người bán xác nhận; kịch bản có con số ngoài thông tin đó bị viết lại một lần rồi `HUY`.
Kết quả ghi ra `latest.json` cùng dạng với `trend scripts`, nên `production draft` dựng được ngay.
"""

from __future__ import annotations

import json
import random
import re
import sqlite3
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from src.evolution.gene_table import VideoGenes
from src.evolution.verifier import load_evolution_config, verify_script_candidate
from src.production.trend_script_generator import _collect_source_transcripts

LOCI = ("mo_dau", "van_de", "kieu_demo", "cau_truc", "do_dai")
LENGTH_VALUES = ["duoi_30s", "30_60s", "tren_60s"]
LENGTH_WORDS = {"duoi_30s": "khoảng 70–85 chữ", "30_60s": "khoảng 120–160 chữ", "tren_60s": "khoảng 200–240 chữ"}
SYLLABLES_PER_SEC = 3.2


class GenerationError(RuntimeError):
    pass


def generation_cfg() -> dict[str, Any]:
    cfg: dict[str, Any] = load_evolution_config()["generation"]
    return cfg


def _values(locus: str) -> list[str]:
    if locus == "do_dai":
        return LENGTH_VALUES
    return list(VideoGenes.model_json_schema()["properties"][locus]["enum"])


def _genome(gen: int, n: int, operation: str, genes: dict[str, str], parents: list[str]) -> dict[str, Any]:
    return {
        "script_id": f"G{gen}V{n:02d}",
        "generation": gen,
        "operation": operation,
        "parents": parents,
        "genes": dict(genes),
    }


def plan_first(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    """Thế hệ 1: công thức từ bảng gen trội, vài đột biến một gen và một video đối chứng làm ngược."""
    first = cfg["first"]
    base: dict[str, str] = first["base"]
    angles: list[str] = first["van_de"]
    plans = [("cong_thuc", {**base, "van_de": a}) for a in angles]
    plans += [("dot_bien", {**base, "van_de": angles[i], **m}) for i, m in enumerate(first["mutants"])]
    plans += [("doi_chung", {**base, "van_de": angles[0], **first["control"]})]
    return [_genome(1, i, op, genes, []) for i, (op, genes) in enumerate(plans, start=1)]


def select_parents(measured: list[dict[str, Any]], cfg: dict[str, Any]) -> list[dict[str, Any]]:
    """Video đã đăng tốt nhất: theo đơn/lượt xem; chưa video nào có đơn thì theo lượt xem (mục 10.7)."""
    ok = [r for r in measured if (r.get("luot_xem") or 0) >= cfg["min_views"] and r.get("don_hang") is not None]
    if any(r["don_hang"] for r in ok):
        ok = [r for r in ok if r["don_hang"]]
    ok.sort(key=lambda r: (-r["don_hang"] / r["luot_xem"], -r["luot_xem"], r["script_id"]))
    return ok[: cfg["parents"]]


def _mutate(genes: dict[str, str], rng: random.Random, cfg: dict[str, Any]) -> dict[str, str]:
    locus = rng.choice(LOCI)
    avoid = cfg["avoid"].get(locus, [])
    options = [v for v in _values(locus) if v != genes[locus] and v not in avoid and v != "khac"]
    return {**genes, locus: rng.choice(options)}


def plan_next(
    gen: int, measured: list[dict[str, Any]], approved: list[str], cfg: dict[str, Any]
) -> list[dict[str, Any]]:
    """Thế hệ sau: giữ lại video tốt nhất, lai các cặp cha mẹ, đột biến, và một suất khám phá."""
    parents = select_parents(measured, cfg)
    if len(parents) < 2:
        raise GenerationError(f"Cần ít nhất 2 video đã đăng có từ {cfg['min_views']} lượt xem để chọn cha mẹ.")
    rng = random.Random(gen)
    mix = cfg["next"]
    out: list[dict[str, Any]] = []
    for p in parents[: mix["keep"]]:
        out.append(_genome(gen, len(out) + 1, "giu_lai", p["genes"], [p["script_id"]]))
    for _ in range(mix["crossover"]):
        a, b = rng.sample(parents, 2)
        genes = {k: rng.choice((a["genes"][k], b["genes"][k])) for k in LOCI}
        out.append(_genome(gen, len(out) + 1, "lai", genes, [a["script_id"], b["script_id"]]))
    for _ in range(mix["mutation"]):
        p = rng.choice(parents)
        out.append(_genome(gen, len(out) + 1, "dot_bien", _mutate(p["genes"], rng, cfg), [p["script_id"]]))
    best = parents[0]
    if approved:
        explore = _genome(gen, len(out) + 1, "kham_pha", best["genes"], [best["script_id"]])
        explore["them"] = approved[(gen - 2) % len(approved)]
    else:
        tried = {(k, r["genes"][k]) for r in measured for k in LOCI}
        fresh = [(k, v) for k in LOCI for v in _values(k) if (k, v) not in tried and v not in cfg["avoid"].get(k, [])]
        fresh = [(k, v) for k, v in fresh if v not in ("khac", "khong_co")]
        genes = dict(best["genes"])
        if fresh:
            k, v = rng.choice(fresh)
            genes[k] = v
        explore = _genome(gen, len(out) + 1, "kham_pha", genes, [best["script_id"]])
    out.append(explore)
    return out


# ---------------------------------------------------------------- viết lời


class Line(BaseModel):
    phan: str
    loi_thoai: str
    chu_tren_man_hinh: str | None = None


class Draft(BaseModel):
    tieu_de: str
    hook_3s_dau: str
    beats: list[Line]


_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")


def unknown_numbers(text: str, allowed_text: str) -> list[str]:
    """Con số xuất hiện trong lời nhưng không có trong thông tin người bán đưa."""
    allowed = {n.replace(".", "").replace(",", "") for n in _NUMBER.findall(allowed_text)}
    return [n for n in _NUMBER.findall(text) if n.replace(".", "").replace(",", "") not in allowed]


def _label(value: str, cfg: dict[str, Any]) -> str:
    return str(cfg["labels"].get(value, value.replace("_", " ")))


def _prompt(genome: dict[str, Any], product: str, facts: str, cfg: dict[str, Any], fix: str) -> str:
    g = genome["genes"]
    extra = f"- Bắt buộc thử thêm: {genome['them']}\n" if genome.get("them") else ""
    return (
        "Viết một kịch bản lời đọc tiếng Việt cho video TikTok Shop bán hàng, giọng nói chuyện tự nhiên, xưng 'mình'.\n"
        "Chia thành 4–6 beat, mỗi beat có phan là hook, body, proof hoặc cta.\n\n"
        "Quy tắc:\n"
        "- Chỉ nói về sản phẩm những gì có trong 'Thông tin được phép nói'. "
        "Không bịa tính năng, thông số, khuyến mãi.\n"
        "- Con số viết bằng chữ số, đúng như trong thông tin được phép.\n"
        "- Không nói 'tốt nhất', 'số 1', '100%', không hứa hẹn kết quả.\n\n"
        "Công thức của video này:\n"
        f"- Mở đầu: {_label(g['mo_dau'], cfg)}\n"
        f"- Nhu cầu đánh vào: {_label(g['van_de'], cfg)}\n"
        f"- Hình minh họa chính: {_label(g['kieu_demo'], cfg)}\n"
        f"- Cấu trúc: {_label(g['cau_truc'], cfg)}\n"
        f"- Độ dài lời: {LENGTH_WORDS[g['do_dai']]}\n"
        f"{extra}\n"
        f"Sản phẩm: {product}\nThông tin được phép nói: {facts}\n{fix}"
        f"Trả về JSON: {json.dumps(Draft.model_json_schema(), ensure_ascii=False)}\n"
    )


def _to_script(raw: dict[str, Any], genome: dict[str, Any]) -> dict[str, Any]:
    beats: list[dict[str, Any]] = []
    t = 0.0
    for b in Draft.model_validate(raw).beats:
        text = b.loi_thoai.strip()
        if not text:
            continue
        end = round(t + len(text.split()) / SYLLABLES_PER_SEC, 2)
        beats.append(
            {"phan": b.phan, "tu_giay": t, "den_giay": end, "loi_thoai": text, "chu_tren_man_hinh": b.chu_tren_man_hinh}
        )
        t = end
    return {
        **genome,
        "tieu_de": raw["tieu_de"],
        "hook_3s_dau": raw["hook_3s_dau"],
        "beats": beats,
        "loi_thoai_day_du": " ".join(b["loi_thoai"] for b in beats),
        "thoi_luong_du_kien_giay": round(t, 1),
    }


def render_markdown(scripts: list[dict[str, Any]], cfg: dict[str, Any]) -> str:
    lines = ["# Kịch bản", ""]
    for sc in scripts:
        genes = " + ".join(_label(sc["genes"][k], cfg) for k in LOCI)
        lines += [f"## {sc['script_id']} ({sc['status']}): {sc['tieu_de']}", "", f"*{sc['operation']}: {genes}*", ""]
        lines += [f"- **{b['phan']}**: {b['loi_thoai']}" for b in sc["beats"]]
        lines += [f"- Lưu ý: {i['detail']}" for i in sc["issues"]]
        lines.append("")
    return "\n".join(lines)


def write_scripts(
    conn: sqlite3.Connection,
    gateway: Any,
    genomes: list[dict[str, Any]],
    product: str,
    facts: str,
    out_dir: Path,
) -> dict[str, Any]:
    """Viết lời cho từng genome, kiểm chống chép + từ cấm + con số bịa, ghi `latest.json` và `latest.md`."""
    cfg = generation_cfg()
    sources = _collect_source_transcripts(conn)
    scripts: list[dict[str, Any]] = []
    errors: dict[str, str] = {}
    accepted: list[str] = []
    for genome in genomes:
        sid = genome["script_id"]
        fix = ""
        script: dict[str, Any] | None = None
        for _ in range(2):
            try:
                res = gateway.json_prompt(
                    "L7", Draft, _prompt(genome, product, facts, cfg, fix), subject_ref=sid,
                    temperature=0.7, max_tokens=2000, num_ctx=8192, timeout_s=240,
                )  # fmt: skip
            except Exception as exc:
                errors[sid] = f"{type(exc).__name__}: {exc}"
                break
            if res.output is None:
                errors[sid] = f"model trả {res.status}"
                continue
            errors.pop(sid, None)
            script = _to_script(res.output, genome)
            invented = unknown_numbers(script["loi_thoai_day_du"], f"{product}\n{facts}")
            verdict = verify_script_candidate(script, sources_text=sources, accepted_texts=accepted)
            issues = list(verdict.issues)
            status = verdict.label
            if invented:
                detail = f"Có con số không nằm trong thông tin được phép nói: {', '.join(invented)}"
                issues.append({"code": "unverified_number", "detail": detail})
                status = "HUY"
            script.update(status=status, issues=issues)
            if status != "HUY":
                break
            fix = "Bản trước bị loại vì: " + "; ".join(i["detail"] for i in issues) + ". Viết lại, tránh lỗi đó.\n"
        if script is not None:
            scripts.append(script)
            if script["status"] != "HUY":
                accepted.append(script["loi_thoai_day_du"])
    if scripts:
        out_dir.mkdir(parents=True, exist_ok=True)
        payload = json.dumps({"scripts": scripts}, ensure_ascii=False, indent=2)
        (out_dir / "latest.json").write_text(payload, encoding="utf-8")
        (out_dir / "latest.md").write_text(render_markdown(scripts, cfg), encoding="utf-8")
    return {"scripts": scripts, "errors": errors}
