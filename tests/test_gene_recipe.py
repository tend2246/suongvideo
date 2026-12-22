"""Bảng gen trội của giai đoạn trước → công thức kịch bản Plan A (D-083). Bảng mẫu theo đúng kết quả thật 17/12/2026."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from src.evolution import gene_table
from src.evolution.verifier import load_evolution_config
from src.production import gene_recipe as gr

ROWS: list[tuple[str, str, int, int, int, str]] = [
    ("mo_dau", "neu_gia", 12, 1, 7, "troi"), ("mo_dau", "khoe_san_pham", 17, 5, 11, "chua_ro"),
    ("mo_dau", "tra_loi_binh_luan", 3, 0, 2, "chua_ro"), ("mo_dau", "neu_van_de", 8, 6, 8, "lan"),
    ("van_de", "gia", 9, 1, 6, "chua_ro"), ("van_de", "pin", 16, 5, 10, "chua_ro"),
    ("van_de", "am_thanh", 9, 4, 7, "chua_ro"), ("kieu_demo", "mo_hop", 17, 3, 10, "troi"),
    ("kieu_demo", "deo_thu", 10, 8, 7, "lan"), ("cau_truc", "liet_ke_tinh_nang", 21, 4, 13, "troi"),
    ("do_dai", "duoi_30s", 11, 2, 6, "chua_ro"), ("do_dai", "30_60s", 26, 8, 14, "chua_ro"),
]  # fmt: skip
DATA: list[dict[str, Any]] = [
    {"gene": g, "value": v, "n_tot": a, "of_tot": 42, "n_kem": b, "of_kem": 15, "creators": c,
     "gap": round(a / 42 - b / 15, 3), "ket_luan": k}
    for g, v, a, b, c, k in ROWS
]  # fmt: skip
TABLE = gene_table.render(DATA, {"done": 57, "total": 100, "missing": ["1"]})
SPIN = {"hinh": "tay xoay hộp", "roles": ["closeup_detail"]}
OPEN = {"hinh": "tay cầm hộp; đang mở nắp, thấy bên trong", "roles": ["closeup_detail"]}


def drive(tmp_path: Path, name: str = "bang_gen_troi.md", text: str = TABLE) -> Path:
    (tmp_path / "gen").mkdir()
    (tmp_path / "gen" / name).write_text(text, encoding="utf-8")
    return tmp_path


def test_the_written_table_reads_back_exactly() -> None:
    key = lambda r: (r["gene"], r["value"])  # noqa: E731
    assert sorted(gr.parse_table(TABLE), key=key) == sorted(DATA, key=key)


def test_ranking_prefers_dominant_genes_and_drops_the_ones_to_avoid() -> None:
    got = gr.ranking(DATA, load_evolution_config())
    assert got["mo_dau"] == ["neu_gia", "khoe_san_pham"]  # mới 3 video thì chưa đủ để theo
    assert got["van_de"] == ["gia", "pin"] and got["kieu_demo"] == ["mo_hop"]


def test_recipe_follows_the_table_when_facts_and_scenes_allow(tmp_path: Path) -> None:
    source, plans, missing = gr.recipes(drive(tmp_path), "hop", [SPIN, OPEN], "giá 1.709.000đ", count=3)
    assert "bang_gen_troi.md" in source and [p["script_id"] for p in plans] == ["KB01", "KB02", "KB03"]
    first = {"mo_dau": "neu_gia", "van_de": "gia", "kieu_demo": "mo_hop", "cau_truc": "liet_ke_tinh_nang"}
    assert plans[0]["genes"] == first | {"do_dai": "duoi_30s"}
    assert len({json.dumps(p["genes"]) for p in plans}) == 3
    assert "THONG_TIN" in missing["pin"] and "3 thông tin" in missing["30_60s"]


def test_genes_that_cannot_be_filmed_or_proven_are_replaced(tmp_path: Path) -> None:
    _, plans, missing = gr.recipes(drive(tmp_path), "hop", [SPIN], "", count=3)
    assert all(p["genes"]["mo_dau"] != "neu_gia" and p["genes"]["van_de"] in ("thiet_ke", "tien_loi") for p in plans)
    assert plans[0]["genes"]["kieu_demo"] == "chi_noi"
    assert len({json.dumps(p["genes"]) for p in plans}) == 3
    assert "cảnh quay" in missing["mo_hop"] and "THONG_TIN" in missing["neu_gia"]


def test_newest_generation_of_the_same_product_wins(tmp_path: Path) -> None:
    out = drive(tmp_path, "bang_gen_troi.json", json.dumps(DATA))
    for n in (2, 10):
        folder = out / "evolution" / "hop" / f"the_he_{n}"
        folder.mkdir(parents=True)
        genes = {
            "mo_dau": "ke_chuyen",
            "van_de": "gia",
            "kieu_demo": "mo_hop",
            "cau_truc": "so_sanh",
            "do_dai": "30_60s",
        }
        (folder / "genomes.json").write_text(json.dumps([{"script_id": f"G{n}V01", "genes": genes}]), encoding="utf-8")
    source, plans, missing = gr.recipes(out, "hop", [OPEN], "giá 5đ", count=3)
    assert "thế hệ 10" in source and [p["script_id"] for p in plans] == ["G10V01"]
    assert plans[0]["genes"]["mo_dau"] == "neu_gia" and "ke_chuyen" in missing
    assert "bang_gen_troi.json" in gr.recipes(out, "khac", [OPEN], "giá 5đ", count=1)[0]


def test_without_a_table_the_starting_formula_is_used(tmp_path: Path) -> None:
    source, plans, _ = gr.recipes(tmp_path, "hop", [OPEN], "", count=2)
    assert "khởi điểm" in source and plans[0]["genes"]["mo_dau"] == "khoe_san_pham"
