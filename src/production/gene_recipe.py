"""Nối đầu ra của giai đoạn học gen vào Plan A: bảng gen trội → công thức cho từng kịch bản (mục 8.5, 10.4; D-083).

Lấy gen theo thứ tự: thế hệ mới nhất của chính sản phẩm (`out/evolution/<mã>/the_he_<N>/genomes.json`), bảng gen trội
(`out/gen/bang_gen_troi.json`, hoặc `.md` của bản cũ), rồi công thức khởi điểm trong `configs/evolution.yaml`.
Chỉ dùng nhãn gen, không đọc lời hay hình của video nguồn. Gen không làm được với cảnh và thông tin đang có thì thay
bằng gen kế tiếp và báo cần quay hay khai thêm gì.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from src.evolution.gene_table import GENE_NAMES, VERDICTS
from src.evolution.generation import LOCI
from src.evolution.verifier import load_evolution_config

_HEAD = {name: gene for gene, name in GENE_NAMES.items()}
_ROW = re.compile(r"^\|\s*([^|]+?)\s*\|\s*(\d+)/(\d+)[^|]*\|\s*(\d+)/(\d+)[^|]*\|\s*(\d+)\s*\|\s*([^|]+?)\s*\|\s*$")
_VERDICT = {v.strip("*"): k for k, v in VERDICTS.items()}

# Gen → từ phải có trong thông tin đã khai
FACT_FOR = {
    "neu_gia": r"\bgiá\b", "gia": r"\bgiá\b", "uu_dai_qua": r"giảm|tặng|quà|ưu đãi",
    "tin_khuyen_mai": r"giảm|tặng|quà|ưu đãi",
    "pin": r"\bpin\b", "am_thanh": r"\bâm\b|bass|driver", "on_ao": r"\bồn\b", "choi_game": r"trễ|game",
    "goi_dien": r"mic|gọi",
}  # fmt: skip
# Gen → vai trò cảnh, hoặc chữ trong mô tả cảnh
SCENE_FOR = {
    "mo_hop": ({"unboxing"}, r"mở nắp|mở hộp|bóc"), "can_canh": ({"closeup_detail"}, None),
    "test_tinh_nang": ({"demo_action", "how_to_use"}, None), "deo_thu": (set[str](), r"\bđeo\b"),
    "so_sanh": ({"comparison"}, None),
}  # fmt: skip
# Cần bình luận thật, tiếng sản phẩm, hoặc phải kể trải nghiệm chưa có (G-5)
NEVER = {"tra_loi_binh_luan", "cho_nghe_thu", "cho_nghe_am", "ke_chuyen", "review_trai_nghiem", "khac", "khong_co"}
SAFE = {"mo_dau": "khoe_san_pham", "van_de": "thiet_ke", "kieu_demo": "chi_noi", "cau_truc": "liet_ke_tinh_nang",
        "do_dai": "duoi_30s"}  # fmt: skip


def parse_table(text: str) -> list[dict[str, Any]]:
    """Đọc lại `bang_gen_troi.md` do `gene_table.render` ghi."""
    rows: list[dict[str, Any]] = []
    gene = None
    for line in text.replace("\\", "").splitlines():
        if line.startswith("## "):
            gene = _HEAD.get(line[3:].strip())
        m = _ROW.match(line)
        if not m or gene is None:
            continue
        value, good, of_good, weak, of_weak, creators, verdict = m.groups()
        n = [int(x) for x in (good, of_good, weak, of_weak)]
        rows.append(
            {
                "gene": gene, "value": value.replace(" ", "_"), "n_tot": n[0], "of_tot": n[1], "n_kem": n[2],
                "of_kem": n[3], "creators": int(creators), "gap": round(n[0] / n[1] - n[2] / n[3], 3),
                "ket_luan": _VERDICT.get(verdict.strip("* "), "chua_ro"),
            }
        )  # fmt: skip
    return rows


def ranking(table: list[dict[str, Any]], cfg: dict[str, Any]) -> dict[str, list[str]]:
    """Thứ tự thử của từng gen: trội, nên thử, rồi chưa rõ mà nghiêng về video bán tốt. Gen nên tránh thì bỏ."""
    least = int(cfg["learning_set"]["dominance"]["min_videos"])
    order = {"troi": 0, "thu": 1, "chua_ro": 2}
    out: dict[str, list[str]] = {}
    for locus in LOCI:
        rows = [r for r in table if r["gene"] == locus and r["ket_luan"] in order]
        rows = [r for r in rows if r["ket_luan"] != "chua_ro" or (r["n_tot"] >= least and r["gap"] > 0)]
        out[locus] = [r["value"] for r in sorted(rows, key=lambda r: (order[r["ket_luan"]], -r["gap"]))]
    return out


def default_ranking(cfg: dict[str, Any]) -> dict[str, list[str]]:
    first = cfg["generation"]["first"]
    return {k: list(first["van_de"]) if k == "van_de" else [first["base"][k]] for k in LOCI}


def lacking(value: str, scenes: list[dict[str, Any]], facts: str) -> str | None:
    """Thiếu gì để dùng gen này; None là dùng được."""
    if value in NEVER:
        return "gen này cần bình luận, âm thanh hoặc trải nghiệm thật"
    need = FACT_FOR.get(value)
    if need and not re.search(need, facts.lower()):
        return "chưa có thông tin này trong ô THONG_TIN"
    if value in SCENE_FOR:
        roles, words = SCENE_FOR[value]
        if not any(roles & set(s["roles"]) or (words and re.search(words, s["hinh"].lower())) for s in scenes):
            return "chưa có cảnh quay kiểu này"
    if value in ("30_60s", "tren_60s"):
        rules = load_evolution_config()["plan_a"]["long_video"]
        if len([f for f in facts.split(";") if f.strip()]) < rules["min_facts"] or len(scenes) < rules["min_scenes"]:
            return f"cần ít nhất {rules['min_facts']} thông tin và {rules['min_scenes']} cảnh"
    return None


def fit(
    genes: dict[str, str], order: dict[str, list[str]], scenes: list[dict[str, Any]], facts: str
) -> tuple[dict[str, str], dict[str, str]]:
    """(gen dùng được, gen phải bỏ → lý do)."""
    out: dict[str, str] = {}
    dropped: dict[str, str] = {}
    for locus in LOCI:
        for value in [genes.get(locus, ""), *order.get(locus, []), SAFE[locus]]:
            why = lacking(value, scenes, facts) if value else "trống"
            if why is None:
                out[locus] = value
                break
            if value:
                dropped[value] = why
        else:
            out[locus] = SAFE[locus]
    return out, dropped


def _read_source(
    out: Path, product: str, cfg: dict[str, Any]
) -> tuple[str, dict[str, list[str]], list[dict[str, Any]]]:
    genomes: list[dict[str, Any]] = []
    source = "công thức khởi điểm trong configs/evolution.yaml (chưa thấy out/gen trên Drive)"
    order = default_ranking(cfg)
    for name in ("bang_gen_troi.json", "bang_gen_troi.md"):
        path = out / "gen" / name
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        table = json.loads(text) if name.endswith(".json") else parse_table(text)
        found = ranking(table, cfg)
        if any(found.values()):
            order = {k: found[k] or order[k] for k in LOCI}
            source = f"bảng gen trội {path}"
            break
    folders = [p.parent for p in (out / "evolution" / product).glob("the_he_*/genomes.json")]
    if folders:
        last = max(folders, key=lambda p: int(p.name.removeprefix("the_he_")))
        genomes = json.loads((last / "genomes.json").read_text(encoding="utf-8"))
        source = f"thế hệ {last.name.removeprefix('the_he_')} trong {last}"
    return source, order, genomes


def recipes(
    out: Path, product: str, scenes: list[dict[str, Any]], facts: str, *, count: int
) -> tuple[str, list[dict[str, Any]], dict[str, str]]:
    """(nguồn gen, công thức cho từng kịch bản, gen tốt nhưng chưa làm được → lý do)."""
    cfg = load_evolution_config()
    source, order, genomes = _read_source(out, product, cfg)
    missing: dict[str, str] = {}
    plans: list[tuple[str, dict[str, str]]] = []
    if genomes:
        plans = [(str(g["script_id"]), dict(g["genes"])) for g in genomes]
    else:  # bản 1 đúng công thức; các bản sau đổi góc và cách mở đầu để không giống nhau
        usable = {k: [v for v in order[k] if lacking(v, scenes, facts) is None] or [SAFE[k]] for k in LOCI}
        for k in LOCI:
            missing |= {v: why for v in order[k] if (why := lacking(v, scenes, facts))}
        extra = {"mo_dau": ["khoe_san_pham", "cau_hoi"], "van_de": ["thiet_ke", "tien_loi"]}
        pick = {k: list(dict.fromkeys([*usable[k], *extra.get(k, [])])) for k in LOCI}
        pairs = [(i, j) for i in range(len(pick["mo_dau"])) for j in range(len(pick["van_de"]))]
        pairs.sort(key=lambda ij: (sum(ij), ij))  # đổi từng thứ một, thứ hạng cao dùng trước
        first = {k: pick[k][0] for k in LOCI}
        for n in range(count):
            i, j = pairs[n % len(pairs)]
            plans.append((f"KB{n + 1:02d}", first | {"mo_dau": pick["mo_dau"][i], "van_de": pick["van_de"][j]}))
    result = []
    for sid, genes in plans[:count]:
        used, dropped = fit(genes, order, scenes, facts)
        missing |= dropped
        result.append({"script_id": sid, "genes": used})
    return source, result, missing


def label(value: str) -> str:
    labels = load_evolution_config()["generation"]["labels"]
    return str(labels.get(value, value.replace("_", " ")))


__all__ = ["fit", "label", "lacking", "parse_table", "ranking", "recipes"]
