"""Viết kịch bản Plan A theo blueprint đã duyệt (mục 11.4, 16.6; D-084). Phản hồi model là dữ liệu giả."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from src.analysis import learned_blueprints as lb
from src.analysis.blueprint_builder import _store
from src.core.db import open_db
from src.discovery.product_store import upsert_product
from src.production import blueprint_script as bs
from src.production import facts as fx
from src.production import scene_script as ss
from tests.t7_helpers import prod_cfg
from tests.test_blueprint_builder import L5_OK
from tests.test_own_source import TAG, VIEW, FakeGateway, grades, judge, pa, said, texture, write_video

FACTS = "giá 1.709.000đ; pin 6 giờ"
CFG = prod_cfg()


def scene(so: int, hinh: str, roles: list[str], sec: float = 4.0) -> dict[str, Any]:
    return {"so": so, "clip_id": f"N-{so}", "sec": sec, "words": 16, "budget": 12, "hinh": hinh, "vat": [],
            "proof": "closeup_detail" in roles, "roles": roles}  # fmt: skip


SCENES = [
    scene(1, "xoay hộp", ["product_overview", "closeup_detail"]),
    scene(2, "mặt có chữ", ["closeup_detail"]),
    scene(3, "cắm dây sạc", ["how_to_use"]),
    scene(4, "hộp trên bàn", ["product_overview", "cta_product"]),
    scene(5, "xoay cạnh hộp", ["product_overview", "closeup_detail"]),
    scene(6, "mở nắp", ["closeup_detail"]),
    scene(7, "lật hộp", ["product_overview"]),
]


def blueprint(sequence: list[str], pattern: str = "neu_van_de", **kw: Any) -> lb.Blueprint:
    l5 = json.loads(json.dumps(L5_OK))
    l5["body"] |= {"sequence": sequence, "objection_targets": ["sợ quên sạc"]}
    l5["hook"]["pattern"] = pattern
    return lb.Blueprint.model_validate(
        {
            **l5, "blueprint_id": "BP1_11", "product_id": "hop", "source_video_ids": ["11"],
            "source_eval": [{"video_id": "11", "eval_label": "MAU_HOC", "profile_id": "p", "profile_version": "1"}],
            "target_criteria": [
                {"id": "C-1", "weight": 5, "how_to_reach_level_2": "Từ 3 ý cụ thể"},
                {"id": "C-3", "weight": 3, "how_to_reach_level_2": "Vấn đề → giải quyết"},
            ], **kw,
        }
    )  # fmt: skip


# ---------------------------------------------------------------- dàn ý


def codes(steps: list[dict[str, Any]]) -> list[str]:
    return [s["ma"] for s in steps]


def test_steps_keep_the_blueprint_order_between_hook_and_cta() -> None:
    steps, notes = bs.steps_of(blueprint(["tinh_huong", "chi_tiet", "cach_dung", "loi_ich"]), SCENES, FACTS)
    assert codes(steps) == ["mo_dau", "tinh_huong", "chi_tiet", "cach_dung", "loi_ich", "keu_goi"]
    assert steps[0]["viec"] and "nêu vấn đề máy nóng" in steps[0]["y_goc"]
    assert notes == []


def test_step_without_a_declared_fact_is_replaced_and_reported() -> None:
    """Không khai thông tin thì không được nói giá hay lợi ích (G-3); thay bằng bước làm được để đủ dài."""
    steps, notes = bs.steps_of(blueprint(["loi_ich", "gia_uu_dai", "chi_tiet"], "gia_khuyen_mai"), SCENES, "")
    assert not {"loi_ich", "gia_uu_dai"} & set(codes(steps))
    assert len(steps) >= bs.least_steps() and "tinh_huong" in codes(steps)
    assert any("lợi ích" in n and "THONG_TIN" in n for n in notes) and any("Mở đầu" in n for n in notes)


def test_unknown_step_keeps_its_own_meaning() -> None:
    steps, _ = bs.steps_of(blueprint(["ke_ve_mau_sac", "chi_tiet"]), SCENES, FACTS)
    assert steps[1]["ma"] == "ke_ve_mau_sac" and "ke ve mau sac" in steps[1]["ten"]


# ---------------------------------------------------------------- chọn hình theo vai


def place(
    picks: list[tuple[int, int]], steps: list[dict[str, Any]], **kw: Any
) -> tuple[list[dict[str, Any]], list[str]]:
    base: dict[str, Any] = {"hi": 9, "avoid": (), "need": 0}
    return bs.settle([{"buoc": b, "canh": c, "y": "ý"} for b, c in picks], steps, SCENES, **(base | kw))


def test_each_step_gets_its_own_scene_even_when_the_model_errs() -> None:
    steps, _ = bs.steps_of(blueprint(["chi_tiet", "cach_dung"]), SCENES, FACTS)
    order, missing = place([(1, 1), (2, 1), (3, 99)], steps)
    assert [o["buoc"] for o in order] == [0, 1, 2, 3] and len({o["canh"] for o in order}) == 4
    assert order[2]["canh"] == 3 and order[-1]["canh"] == 4  # cách dùng → cảnh cắm dây; chốt → sản phẩm đứng yên
    assert missing == []


def test_missing_kind_of_scene_is_reported_not_invented() -> None:
    steps, _ = bs.steps_of(blueprint(["so_sanh_kich_thuoc", "tinh_huong"]), SCENES[:2] + SCENES[3:], FACTS)
    order, missing = place([], steps)
    assert len(order) == len(steps)
    assert any("tình huống" in m and "quay thêm" in m for m in missing)


def test_short_outline_gets_more_scenes_for_the_same_step() -> None:
    steps, _ = bs.steps_of(blueprint(["chi_tiet", "cach_dung"]), SCENES, FACTS)
    order, _ = place([], steps, need=70)
    assert len(order) >= 6 and [o["buoc"] for o in order] == sorted(o["buoc"] for o in order)
    assert order[-1]["buoc"] == len(steps) - 1


# ---------------------------------------------------------------- viết lời


def write(answers: dict[str, Any], bp: lb.Blueprint, facts: str = FACTS) -> tuple[dict[str, Any], FakeGateway]:
    cfg = prod_cfg()
    cfg["campaign"]["duration_sec"]["min"] = 0
    lines = said(
        *["Hay quên sạc tai nghe hả bạn?", "Mặt này có in chữ nè.", "Cắm dây vào đây là sạc.", "Xem giỏ hàng nhé."]
    )
    gw = FakeGateway({"StepOrder": None, "SceneLines": lines, "LineVerdicts": judge, "ScriptScore": grades()} | answers)
    recipe = bs.recipe("KB01", bp, SCENES, facts)
    return ss.write_scripts(SCENES, [recipe], product="tai nghe", facts=facts, cfg=cfg, gateway=gw)[0], gw


def test_writer_gets_the_job_of_each_step_and_the_target_criteria() -> None:
    script, gw = write({}, blueprint(["chi_tiet", "cach_dung"]))
    asked = next(p for p in gw.prompts if "Viết lời đọc" in p)
    assert "Từ 3 ý cụ thể" in asked and "sợ quên sạc" in asked  # target_criteria và băn khoăn (11.4)
    assert asked.count("Việc của câu:") == 4
    assert script["blueprint_id"] == "BP1_11" and script["status"] == "DANG"
    assert [b["buoc"] for b in script["beats"]] == ["mo_dau", "chi_tiet", "cach_dung", "keu_goi"]
    assert [b["phan"] for b in script["beats"]] == ["hook", "body", "body", "cta"]


def test_critic_knows_the_job_of_each_line() -> None:
    """Câu nêu tình huống không tả hình thì không bị coi là lệch hình, nếu không mọi câu lại bị kéo về tả hộp."""
    _, gw = write({}, blueprint(["chi_tiet", "cach_dung"]))
    asked = next(p for p in gw.prompts if "visual_audio_alignment" in p)
    assert "mở đầu" in asked and "không cần tả hình" in asked


def test_unmet_target_criterion_is_repaired_once_on_its_own_steps() -> None:
    """11.4 bước 5–6: tiêu chí đích chưa đạt mức 2 thì sửa đúng câu có vai đó, giữ bản điểm cao hơn."""
    fixed = said("KHÔNG ĐỔI", "Mặt này có chữ trắng, cạnh có nút tròn.", "KHÔNG ĐỔI", "KHÔNG ĐỔI")
    first = said(
        "Hay quên sạc tai nghe hả bạn?", "Mặt này có in chữ nè.", "Cắm dây vào đây là sạc.", "Xem giỏ hàng nhé."
    )
    script, gw = write(
        {
            "SceneLines": lambda p: fixed if "phải viết lại" in p else first,
            "ScriptScore": lambda p: _with(grades(), {"C-1.2": "nút tròn" in p, "C-3.1": True, "C-3.2": True}),
        },
        blueprint(["chi_tiet", "cach_dung"]),
    )
    fixes = [p for p in gw.prompts if "phải viết lại" in p]
    assert len(fixes) == 1 and "3 chi tiết cụ thể" in fixes[0] and "- Câu 2," in fixes[0] and "- Câu 1," not in fixes[0]
    assert script["beats"][1]["loi_thoai"].startswith("Mặt này có chữ trắng")
    assert script["beats"][0]["loi_thoai"] == "Hay quên sạc tai nghe hả bạn?"


def _with(answer: dict[str, Any], more: dict[str, bool]) -> dict[str, Any]:
    return {**answer, "tra_loi": answer["tra_loi"] | more}


def test_markdown_shows_the_outline_and_missing_footage() -> None:
    script, _ = write({}, blueprint(["tinh_huong", "cach_dung"]))
    text = ss.to_markdown([script])
    assert "BP1_11" in text and "**tình huống dùng**" in text and "Nên quay thêm" in text


def test_declared_numbers_written_as_words_become_digits() -> None:
    """Model hay viết giá bằng chữ. Số đã khai thì đổi về chữ số, khỏi trả câu hay lại chỉ vì cách viết."""
    facts = "giá 199.000đ; pin 6 giờ; Bluetooth 5.3; kết nối hai máy cùng lúc"
    for said_, want in {
        "Chỉ một trăm chín mươi chín nghìn đồng thôi.": "Chỉ 199.000đ thôi.",
        "Chỉ Một trăm chín mươi chín ngàn thôi.": "Chỉ 199.000đ thôi.",
        "Pin dùng được sáu tiếng nhé.": "Pin dùng được 6 tiếng nhé.",
        "Bluetooth năm chấm ba nối nhanh.": "Bluetooth 5.3 nối nhanh.",
        "Có Bluetooth năm ba.": "Có Bluetooth 5.3.",
        "Nối hai máy cùng lúc.": "Nối hai máy cùng lúc.",
        "Chỉ hai trăm nghìn đồng thôi.": "Chỉ hai trăm nghìn đồng thôi.",  # không phải số đã khai: để bước kiểm bắt
        "Sáu bạn cùng nghe.": "Sáu bạn cùng nghe.",
        "Sinh viên năm ba hay dùng.": "Sinh viên năm ba hay dùng.",
    }.items():
        assert fx.digits(said_, facts) == want
    assert fx.digits("Pin sáu đến bảy giờ, hoặc Sáu tới 7 giờ.", "pin 6-7 giờ") == "Pin 6 đến 7 giờ, hoặc 6 tới 7 giờ."


def test_word_range_never_asks_for_more_than_the_scene_holds() -> None:
    """Cảnh 2,6 giây chỉ vừa 8 từ mà bị đòi ít nhất 9 từ thì câu nào cũng sai."""
    slots = [{"budget": 8}, {"budget": 21}, {"budget": 12}]
    for need in (0, 20, 41, 90):
        ranges = bs.word_ranges(slots, need)
        assert all(1 <= lo <= hi <= s["budget"] for (lo, hi), s in zip(ranges, slots, strict=True))
    assert sum(lo for lo, _ in bs.word_ranges(slots, 30)) >= 30
    _, gw = write({}, blueprint(["chi_tiet", "cach_dung"]))
    asked = next(p for p in gw.prompts if "Viết lời đọc" in p)
    assert "1. (" in asked and "ít nhất" not in asked


def test_only_too_long_lines_are_told_to_keep_their_idea() -> None:
    long = "Hay quên sạc tai nghe nên lúc cần gọi điện thì nó lại hết pin mất rồi đúng không bạn ơi?"
    first = said(long, "Mặt này có in chữ nè.", "Cắm dây vào đây là sạc.", "Xem giỏ hàng nhé.")
    fixed = said("Hay quên sạc tai nghe hả bạn?", "KHÔNG ĐỔI", "KHÔNG ĐỔI", "KHÔNG ĐỔI")
    script, gw = write(
        {"SceneLines": lambda p: fixed if "phải viết lại" in p else first}, blueprint(["chi_tiet", "cach_dung"])
    )
    asked = next(p for p in gw.prompts if "phải viết lại" in p)
    assert "giữ nguyên ý" in asked and "- Câu 1," in asked and "- Câu 2," not in asked
    assert script["beats"][0]["loi_thoai"] == "Hay quên sạc tai nghe hả bạn?"


def test_outline_ideas_needing_an_undeclared_fact_are_left_out() -> None:
    """“So với giá cũ”, “thấy độ chắc chắn” là chuyện của video nguồn, sản phẩm này chưa khai (8.2, G-3)."""
    bp = blueprint(["bang_chung"], "phan_ung")
    bp.hook.purpose = "gây bất ngờ khi so giá bây giờ với giá cũ"
    bp.body.proof_requirements = ["gõ vào vỏ để thấy độ chắc chắn", "cắm dây cho đèn sáng"]
    steps, _ = bs.steps_of(bp, SCENES, FACTS)
    assert steps[0]["y_goc"] == "" and steps[1]["y_goc"] == "cắm dây cho đèn sáng"


def test_proof_idea_goes_to_the_writer_only_with_a_scene_that_can_show_it() -> None:
    bp = blueprint(["bang_chung"])
    bp.body.proof_requirements = ["cắm dây cho đèn sáng"]
    turning = [SCENES[0], SCENES[1], SCENES[3], SCENES[4]]
    outline = bs.recipe("KB01", bp, turning, FACTS)["outline"]
    gw = FakeGateway({"StepOrder": None})
    _, slots, missing = bs.choose(gw, outline, turning, {"product": "hộp", "facts": []}, hi=9, need=0, avoid=[])
    assert slots[1]["y_goc"] == "" and any("cắm dây cho đèn sáng" in m for m in missing)
    outline = bs.recipe("KB01", bp, SCENES, FACTS)["outline"]
    _, slots, missing = bs.choose(gw, outline, SCENES, {"product": "hộp", "facts": []}, hi=9, need=0, avoid=[])
    assert slots[1]["canh"] == 3 and slots[1]["y_goc"] == "cắm dây cho đèn sáng" and missing == []


def test_line_naming_an_action_the_scene_does_not_show_is_sent_back() -> None:
    """Hình đang cắm sạc mà lời mời đeo vào tai: chỉ bắt ở bước có việc nói về thao tác."""
    slot = {"buoc": "cach_dung", "hinh": "tay cắm dây sạc vào cổng sạc ở đáy hộp"}
    assert "đeo" in bs.off_screen("Mở nắp ra và đeo ngay vào tai nhé.", slot)[0]
    assert bs.off_screen("Tối về cắm dây là xong.", slot) == []
    assert bs.off_screen("Đeo đi làm cả ngày.", slot | {"buoc": "tinh_huong"}) == []


def test_repeated_line_inside_one_script_is_sent_back() -> None:
    lines = ["Cổng sạc ở đáy hộp giúp nạp pin tiện hơn.", "Tối về cắm dây là xong.",
             "Cổng sạc ở đáy hộp giúp nạp pin rất tiện."]  # fmt: skip
    assert bs.repeats(lines[2], lines[:2]) and not bs.repeats(lines[1], lines[:1])


def test_hidden_discount_and_prompt_wording_are_sent_back() -> None:
    """Chạy thật ra “Giá chỉ còn 199.000đ” (chưa khai giảm giá, G-6) và “Thông tin xác nhận là …” (chữ của câu lệnh)."""
    by_no = {s["so"]: s for s in SCENES}

    def wrong(text: str, facts: str = FACTS) -> list[str]:
        shape = ss.shape_errors(text, first=False, last=False, opening="", cfg=CFG)
        return ss.check_line({"canh": 1, "loi_thoai": text}, by_no, facts, CFG) + shape

    assert any("chỉ còn" in e for e in wrong("Giá chỉ còn 1.709.000đ thôi bạn."))
    assert wrong("Giá chỉ còn 1.709.000đ thôi bạn.", "giá chỉ còn 1.709.000đ") == []
    assert wrong("Cắm vào là pin đầy ngay lập tức.") and wrong("Kết nối siêu nhanh nha.")
    assert wrong("Thông tin xác nhận là pin 6 giờ.") and wrong("Giá 1.709.000đ nhé bạn.") == []


# ---------------------------------------------------------------- cả luồng trên Drive giả


@pytest.fixture(scope="module")
def clips(tmp_path_factory: pytest.TempPathFactory) -> Path:
    folder = tmp_path_factory.mktemp("clip")
    for i in range(4):
        img = texture(i + 5)
        write_video(folder / f"{i}.mp4", [img[300:940, 100 + 2 * (n % 60) : 460 + 2 * (n % 60)] for n in range(100)])
    return folder


@pytest.fixture
def shop(clips: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, list[str], FakeGateway]:
    """Drive có clip tự quay đã dán nhãn và hai blueprint chờ duyệt."""
    drive = tmp_path / "drive"
    shutil.copytree(clips, drive / "source" / "hop")
    state = drive / "out" / "hop" / "state"
    state.mkdir(parents=True)
    conn = open_db(state / "blueprint.db")
    upsert_product(conn, product_id="hop", sku_code="hop", product_name="hộp")
    for n in ("11", "12"):
        bp = blueprint(["chi_tiet", "cach_dung"]).model_copy(update={"blueprint_id": f"BP1_{n}"})
        conn.execute(
            "INSERT INTO discovered_videos (video_id, canonical_url, relevance_class) VALUES (?, ?, 'category_match')",
            (n, f"https://www.tiktok.com/@x/video/{n}"),
        )
        source = bp.source_eval[0].model_copy(update={"video_id": n})
        _store(conn, bp.model_copy(update={"source_video_ids": [n], "source_eval": [source]}), 1)
    conn.commit()
    conn.close()
    lines = said("Hay quên sạc hả bạn?", "Hộp có chữ in ở đây.", "Cắm dây vào là sạc.", "Bạn xem giỏ hàng nhé.")
    gw = FakeGateway({"OwnTag": TAG, "EmptyFrame": None, "OwnView": VIEW, "StepOrder": None, "SceneLines": lines,
                      "LineVerdicts": judge, "ScriptScore": grades()})  # fmt: skip
    cfg = prod_cfg()
    cfg["campaign"]["duration_sec"]["min"] = 0
    monkeypatch.setattr(pa, "load_production_config", lambda: cfg)
    common = [
        "--drive-dir",
        str(drive),
        "--work-root",
        str(tmp_path / "w"),
        "--product",
        "hop",
        "--product-name",
        "hộp",
    ]
    return drive, common, gw


def run(shop: tuple[Path, list[str], FakeGateway], step: str, *more: str) -> int:
    from src.adapters.tts_backend import FakeTTSBackend

    return int(pa.main([step, *shop[1], *more], tts_factory=FakeTTSBackend, gateway_factory=lambda _c: shop[2]))


def scripts_in(drive: Path) -> list[dict[str, Any]]:
    return list(json.loads((drive / "out" / "hop" / "scripts" / "latest.json").read_text(encoding="utf-8"))["scripts"])


def test_APPR_01_nothing_is_written_before_a_blueprint_is_approved(
    shop: tuple[Path, list[str], FakeGateway], capsys: pytest.CaptureFixture[str]
) -> None:
    drive = shop[0]
    assert run(shop, "nap-canh") == 0
    assert run(shop, "blueprint", "--blueprints", "2") == 2
    said_out = capsys.readouterr().out
    assert (
        "Dừng: chưa duyệt blueprint nào" in said_out
        and "Blueprint 2" in said_out
        and "tiktok.com/@x/video/11" in said_out
    )
    assert run(shop, "kich-ban") == 2 and not (drive / "out" / "hop" / "scripts" / "latest.json").exists()
    assert run(shop, "blueprint", "--blueprints", "2", "--approve", "1", "--by", "người lạ") == 2
    assert run(shop, "blueprint", "--blueprints", "2", "--approve", "9", "--by", "dung") == 2


def test_approved_blueprint_reaches_the_video_plan_and_is_asked_once(
    shop: tuple[Path, list[str], FakeGateway], capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    drive = shop[0]
    old = drive / "out" / "hop" / "scripts"
    old.mkdir(parents=True)
    (old / "latest.json").write_text(json.dumps({"scripts": [{"script_id": "CU"}]}), encoding="utf-8")
    assert run(shop, "nap-canh") == 0
    assert run(shop, "blueprint", "--blueprints", "2", "--approve", "tất cả", "--by", "dung") == 0
    assert run(shop, "blueprint", "--blueprints", "2") == 0  # lần sau không phải duyệt lại
    assert run(shop, "kich-ban") == 0
    got = scripts_in(drive)
    assert {s["blueprint_id"] for s in got} == {"BP1_11", "BP1_12"}  # mỗi blueprint một kịch bản (8.5)
    kept = list(old.glob("cu_*.json"))
    assert len(kept) == 1 and "CU" in kept[0].read_text(encoding="utf-8")  # kịch bản cũ được cất, không mất
    n = len(shop[2].prompts)
    assert run(shop, "kich-ban") == 0 and len(shop[2].prompts) == n  # chưa đổi gì thì dùng lại
    sid = got[0]["script_id"]
    assert run(shop, "ke-hoach", "--kb", sid) == 0
    plan = json.loads((tmp_path / "w" / "hop" / "plan_a" / "ke_hoach" / f"{sid}.json").read_text(encoding="utf-8"))
    assert plan["plan_input"]["blueprint_ids"] == [got[0]["blueprint_id"]]
    assert plan["so"]["blueprint_id"] == got[0]["blueprint_id"]


def test_claim_of_the_source_video_never_reaches_the_script() -> None:
    """8.2: `claims_excluded` không vào kịch bản."""
    outline = bs.recipe(
        "KB01", blueprint(["chi_tiet"], claims_excluded=[{"tom_luoc": "nghe trong vắt"}]), SCENES, FACTS
    )
    assert bs.barred_claims("Đeo vào nghe trong vắt luôn", outline["outline"])
    assert bs.barred_claims("Mặt này có in chữ", outline["outline"]) == []


def test_missing_facts_do_not_stop_the_step_list(shop: tuple[Path, list[str], FakeGateway]) -> None:
    """Không còn blueprint và chưa có bộ học thì dừng có hướng dẫn, không lỗi lạ."""
    drive = shop[0]
    (drive / "out" / "hop" / "state" / "blueprint.db").unlink()
    assert run(shop, "nap-canh") == 0
    assert run(shop, "blueprint") == 2


def test_ideas_with_undeclared_numbers_do_not_reach_the_writer() -> None:
    """Chạy thật: L5 đưa “bảo hành 6 tháng” của video nguồn vào `proof_requirements`."""
    bp = blueprint(["bang_chung", "go_ban_khoan"])
    bp.body.proof_requirements = ["cho xem phiếu bảo hành 6 tháng", "cho xem đèn báo khi cắm sạc"]
    bp.body.objection_targets = ["sợ giá 89k là hàng kém", "ngại pin yếu"]
    steps = {s["ma"]: s for s in bs.steps_of(bp, SCENES, FACTS)[0]}
    assert steps["bang_chung"]["y_goc"] == "cho xem đèn báo khi cắm sạc"
    assert steps["go_ban_khoan"]["y_goc"] == "ngại pin yếu"


def test_note_says_why_a_long_outline_is_cut() -> None:
    long = ["van_de", "tinh_huong", "gioi_thieu", "trong_hop", "chi_tiet", "cach_dung", "bang_chung", "go_ban_khoan"]
    many = [SCENES[0] | {"so": n} for n in range(1, 30)]
    notes = bs.steps_of(blueprint(long), many, FACTS)[1]
    assert notes and "tối đa 9 câu" in notes[-1]
    assert "chỉ có 4 cảnh" in bs.steps_of(blueprint(long), SCENES[:4], FACTS)[1][-1]


def test_APPR_01_a_number_left_in_the_box_is_not_applied_twice(
    shop: tuple[Path, list[str], FakeGateway], capsys: pytest.CaptureFixture[str]
) -> None:
    """Bỏ số 1 rồi chạy lại nguyên ô: số 1 lúc này là bản khác, không được bỏ theo."""
    assert run(shop, "nap-canh") == 0
    more = ["--blueprints", "1", "--by", "dung"]
    assert run(shop, "blueprint", *more, "--reject", "1") == 2
    out = capsys.readouterr().out
    assert "video/12" in out and "video/11" not in out
    assert run(shop, "blueprint", *more, "--reject", "1") == 2
    out = capsys.readouterr().out
    assert "video/12" in out and "đã ghi ở lần chạy trước" in out
    assert run(shop, "blueprint", *more, "--reject", "BP1_11", "--approve", "BP1_12") == 0  # mã đầy đủ thì luôn rõ


def test_approving_goes_on_without_studying_more_videos(
    shop: tuple[Path, list[str], FakeGateway], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Có hai bản, muốn ba: duyệt xong thì đi tiếp ngay; bỏ một bản thì mới học thêm video."""
    drive, tried = shop[0], list[int]()
    (drive / "out" / "gen" / "state").mkdir(parents=True)
    (drive / "out" / "gen" / "state" / "factory.db").touch()
    for name, answer in {"import_learning": None, "spoken_words": {}, "pick_sources": []}.items():
        monkeypatch.setattr(lb, name, lambda *_a, answer=answer: answer)
    monkeypatch.setattr(lb, "prepare", lambda *_a, want, **_k: tried.append(want))
    assert run(shop, "nap-canh") == 0
    more = ["--blueprints", "3", "--by", "dung"]
    assert run(shop, "blueprint", *more, "--approve", "1") == 0 and tried == []
    assert run(shop, "blueprint", *more) == 0 and tried == []
    assert run(shop, "blueprint", *more, "--reject", "2") == 0 and tried == [3]
