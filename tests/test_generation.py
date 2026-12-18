"""Lai, đột biến, chọn lọc và viết kịch bản từ gen (D-065). Không gọi model thật."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from src.core.db import open_db
from src.evolution import generation as g
from src.evolution.verifier import load_evolution_config

CFG = load_evolution_config()["generation"]
LOCI = ("mo_dau", "van_de", "kieu_demo", "cau_truc", "do_dai")


def _ids(genomes: list[dict[str, Any]]) -> list[str]:
    return [x["script_id"] for x in genomes]


def test_first_generation_is_formula_mutants_and_one_control() -> None:
    out = g.plan_first(CFG)
    assert _ids(out) == [f"G1V{i:02d}" for i in range(1, 11)]
    assert [x["operation"] for x in out] == ["cong_thuc"] * 6 + ["dot_bien"] * 3 + ["doi_chung"]
    base = CFG["first"]["base"]
    for x in out[:6]:
        assert {k: x["genes"][k] for k in base} == base
    assert len({x["genes"]["van_de"] for x in out[:6]}) == 6
    for x in out[6:9]:
        assert sum(x["genes"][k] != v for k, v in base.items()) == 1
    assert out[9]["genes"]["kieu_demo"] == "deo_thu"


def _measured() -> list[dict[str, Any]]:
    first = g.plan_first(CFG)
    orders = [40, 30, 20, 10, 0, 0, 0, 0, 0, 0]
    return [{**x, "luot_xem": 10000, "don_hang": n} for x, n in zip(first, orders, strict=True)]


def test_parents_are_best_by_orders_per_view_and_need_enough_views() -> None:
    rows = _measured()
    rows[9] = {**rows[9], "luot_xem": 200, "don_hang": 150}
    assert _ids(g.select_parents(rows, CFG)) == ["G1V01", "G1V02", "G1V03", "G1V04"]


def test_without_any_order_parents_are_picked_by_views() -> None:
    rows = [{**x, "don_hang": 0, "luot_xem": 1000 + i} for i, x in enumerate(_measured())]
    assert _ids(g.select_parents(rows, CFG))[0] == "G1V10"


def test_next_generation_mix_is_reproducible() -> None:
    out = g.plan_next(2, _measured(), [], CFG)
    assert out == g.plan_next(2, _measured(), [], CFG)
    assert _ids(out) == [f"G2V{i:02d}" for i in range(1, 11)]
    ops = [x["operation"] for x in out]
    assert ops == ["giu_lai"] * 2 + ["lai"] * 5 + ["dot_bien"] * 2 + ["kham_pha"]


def test_crossover_only_uses_genes_of_its_two_parents() -> None:
    rows = _measured()
    by_id = {x["script_id"]: x["genes"] for x in rows}
    for child in [x for x in g.plan_next(2, rows, [], CFG) if x["operation"] == "lai"]:
        a, b = child["parents"]
        assert all(child["genes"][k] in (by_id[a][k], by_id[b][k]) for k in LOCI)


def test_mutation_changes_one_gene_and_never_to_an_avoided_value() -> None:
    rows = _measured()
    by_id = {x["script_id"]: x["genes"] for x in rows}
    for seed in range(2, 30):
        for child in [x for x in g.plan_next(seed, rows, [], CFG) if x["operation"] == "dot_bien"]:
            changed = [k for k in LOCI if child["genes"][k] != by_id[child["parents"][0]][k]]
            assert len(changed) == 1
            assert child["genes"][changed[0]] not in CFG["avoid"].get(changed[0], [])


def test_approved_discovery_goes_into_the_exploration_slot() -> None:
    out = g.plan_next(2, _measured(), ["gõ hộp xuống bàn ở giây đầu"], CFG)
    assert out[-1]["them"] == "gõ hộp xuống bàn ở giây đầu"
    assert all("them" not in x for x in out[:-1])


def test_one_parent_is_not_enough() -> None:
    with pytest.raises(g.GenerationError):
        g.plan_next(2, _measured()[:1], [], CFG)


@pytest.mark.parametrize(
    ("text", "bad"),
    [
        ("Chống ồn 52dB, pin 6 giờ", []),
        ("Pin trâu 30 giờ luôn", ["30"]),
        ("Giá 1.709.000 đồng", []),
        ("Bảo hành 12 tháng", ["12"]),
        ("Không nói số nào", []),
    ],
)
def test_numbers_not_given_by_the_seller_are_flagged(text: str, bad: list[str]) -> None:
    assert g.unknown_numbers(text, "Chống ồn 52dB; pin 6 giờ; giá 1.709.000đ") == bad


def _raw(body: str) -> dict[str, Any]:
    return {
        "tieu_de": "Mở hộp Pro 3",
        "hook_3s_dau": "Cái hộp này vừa về tới tay mình",
        "beats": [
            {"phan": "hook", "loi_thoai": "Cái hộp này vừa về tới tay mình, mở luôn cho mọi người xem."},
            {"phan": "body", "loi_thoai": body},
            {"phan": "proof", "loi_thoai": "Cầm lên thấy chắc tay, nắp đóng mở gọn, bỏ túi quần cũng vừa."},
            {"phan": "cta", "loi_thoai": "Ai đang tìm thì bấm giỏ hàng bên dưới xem thử nha."},
        ],
    }


class FakeGateway:
    live = True

    def __init__(self, outputs: list[dict[str, Any] | None]) -> None:
        self.outputs = outputs
        self.prompts: list[str] = []

    def json_prompt(self, task_id: str, schema: Any, prompt: str, **_kw: Any) -> Any:
        assert task_id == "L7"
        self.prompts.append(prompt)
        out = self.outputs.pop(0)
        return SimpleNamespace(output=out, status="ok" if out else "failed")


def _write(tmp_path: Path, gw: FakeGateway) -> dict[str, Any]:
    conn = open_db(tmp_path / "t.db")
    try:
        return g.write_scripts(conn, gw, g.plan_first(CFG)[:1], "Tai nghe Pro 3", "Chống ồn 52dB", tmp_path / "out")
    finally:
        conn.close()


def test_script_is_written_from_genes_and_given_facts(tmp_path: Path) -> None:
    gw = FakeGateway([_raw("Con này có chống ồn 52dB, đeo vào là phòng yên hẳn.")])
    data = _write(tmp_path, gw)
    assert "mở hộp" in gw.prompts[0].lower() and "Chống ồn 52dB" in gw.prompts[0]
    saved = json.loads((tmp_path / "out" / "latest.json").read_text(encoding="utf-8"))
    (sc,) = saved["scripts"]
    assert sc["script_id"] == "G1V01" and sc["genes"]["kieu_demo"] == "mo_hop"
    assert sc["beats"][0]["tu_giay"] == 0 and sc["beats"][1]["tu_giay"] == sc["beats"][0]["den_giay"] > 0
    assert sc["status"] != "HUY"
    assert "G1V01" in (tmp_path / "out" / "latest.md").read_text(encoding="utf-8")
    assert data["errors"] == {}


def test_invented_spec_is_rewritten_once(tmp_path: Path) -> None:
    gw = FakeGateway([_raw("Pin trâu 40 giờ luôn nha."), _raw("Con này chống ồn 52dB.")])
    data = _write(tmp_path, gw)
    assert len(gw.prompts) == 2 and "40" in gw.prompts[1]
    assert "40" not in data["scripts"][0]["loi_thoai_day_du"]


def test_script_that_keeps_inventing_is_blocked(tmp_path: Path) -> None:
    gw = FakeGateway([_raw("Pin trâu 40 giờ luôn nha.")] * 2)
    assert _write(tmp_path, gw)["scripts"][0]["status"] == "HUY"


def test_model_failure_is_reported(tmp_path: Path) -> None:
    assert list(_write(tmp_path, FakeGateway([None, None]))["errors"]) == ["G1V01"]
