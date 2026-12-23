"""Blueprint cho Plan A từ bộ video học (mục 7.3, 8.2, 8.5, 11.4, 16.6; D-084).

Mã test mục 24: ANAL-01, PILOT-03, EVAL-09, REF-06, APPR-01. Lời thoại, cảnh, phản hồi model: DỮ LIỆU GIẢ (D-025).
"""

from __future__ import annotations

import copy
import csv
import json
import sqlite3
from pathlib import Path
from typing import Any

import pytest

from src.analysis import learned_blueprints as lb
from src.analysis.blueprint_builder import build_blueprint
from src.core.db import open_db
from src.discovery.product_store import upsert_product
from src.evaluation.eval_config import load_eval_config
from src.evaluation.feature_extractor import cached_features, extract_features
from src.evaluation.schemas import L2Output
from src.models.gateway import ModelGateway
from src.production.approval import ApprovalError, approve_blueprint, reject_blueprint
from tests.t9_helpers import team_cfg
from tests.test_blueprint_builder import L5_OK
from tests.test_reference_analyzer import make_gateway, write_responses

COPIED = "sáng nào ra khỏi nhà cũng phát hiện tai nghe hết sạch pin"
SPEECH = [
    {"start": 0.0, "end": 4.0, "text": COPIED},
    {"start": 4.0, "end": 12.0, "text": "cái hộp này nhỏ xíu mà mở nắp ra là kết nối liền luôn mấy bạn ơi"},
    {"start": 12.0, "end": 20.0, "text": "bấm góc trái màn hình chốt đơn cho mình nha cả nhà yêu"},
]
SCENES = [
    {"index": 0, "mo_ta": "tay cầm hộp", "loai_canh": "can", "san_pham_xuat_hien": True, "visual_hook": None},
    {"index": 1, "mo_ta": "mở nắp hộp", "loai_canh": "can", "san_pham_xuat_hien": True, "visual_hook": None},
]
FEATURES: dict[str, Any] = {
    "hook_type": "neu_van_de", "hook_dien_giai": "gợi chuyện quên sạc", "format": "review_noi", "kieu_loi": "voiceover",
    "cta_type": "truc_tiep", "confidence": 0.8,
    "claims": [{"tom_luoc": "tự kết nối khi mở nắp", "claim_type": "cong_dung", "giay": 5.0}],
    "storyboard": [
        {"tu_giay": 0.0, "den_giay": 4.0, "loai_canh": "can", "hanh_dong": "đưa hộp ra máy", "san_pham_hien": True},
        {"tu_giay": 4.0, "den_giay": 20.0, "loai_canh": "can", "hanh_dong": "bật nắp hộp", "san_pham_hien": True},
    ],
    "kich_ban_dien_giai": [
        {"phan": "hook", "tu_giay": 0.0, "den_giay": 4.0, "y_chinh": "nhắc chuyện quên sạc"},
        {"phan": "cta", "tu_giay": 12.0, "den_giay": 20.0, "y_chinh": "mời mua"},
    ],
}  # fmt: skip


def row(vid: str, nhom: str = "tai_nghe_bluetooth", ban: str = "tot", units: int = 100, **kw: Any) -> dict[str, str]:
    base = {"nhom": nhom, "nhom_ban": ban, "video_id": vid, "units_sold": units, "gia_dong": 90000, "duration_s": 20,
            "is_ad": 1, "product_id": f"p{vid}", "product_title": "tai nghe"}  # fmt: skip
    return {k: str(v) for k, v in (base | kw).items()}


def learned_db(path: Path, ids: list[str]) -> Path:
    """DB học như của giai đoạn tìm gen: lời, cảnh có đủ nhưng `video_features` rỗng (lỗi thật ở 57 video)."""
    conn = open_db(path)
    for v in ids:
        conn.execute(
            "INSERT INTO discovered_videos (video_id, canonical_url, duration_sec, transcript_text) "
            "VALUES (?, ?, 20, ?)",
            (v, f"https://www.tiktok.com/@x/video/{v}", json.dumps(SPEECH, ensure_ascii=False)),
        )
        analysis = {
            "scenes": [{"index": 0, "t": 0.0}, {"index": 1, "t": 4.0}], "v3": {"scenes": SCENES},
            "so_canh": 2, "asl_giay": 10.0, "do_dai_giay": 20.0,
        }  # fmt: skip
        conn.execute(
            "INSERT INTO video_analyses (analysis_id, video_id, analysis_json) VALUES (?, ?, ?)",
            (f"a{v}", v, json.dumps(analysis, ensure_ascii=False)),
        )
        conn.execute(
            "INSERT INTO video_features (video_id, schema_version, sample_role, features_json) VALUES (?, 'j8a-v1', "
            "'product_lookup', ?)",
            (v, json.dumps({"video_id": v, "storyboard": [], "storyboard_source": "media"})),
        )
    conn.commit()
    conn.close()
    return path


@pytest.fixture
def conn(tmp_path: Path) -> sqlite3.Connection:
    c = open_db(tmp_path / "blueprint.db")
    upsert_product(c, product_id="hopsac", sku_code="hopsac", product_name="tai nghe hổ vằn")
    return c


def pick(vid: str = "11", tier: str = "category_match") -> lb.Source:
    return lb.Source(video_id=vid, relevance=tier, gmv=1.0, units=100, product_title="tai nghe", paid=True)


def score_answer(level: int = 1, *, skip: tuple[str, ...] = ()) -> dict[str, Any]:
    ids = [c["id"] for c in lb.criteria_to_ask(lb.learned_profile())]
    return {
        "tieu_chi": [
            {"id": i, "thay_gi": "cầm hộp cho xem gần", "giay": 3, "muc": None if i in skip else level} for i in ids
        ]
    }


def tags(*codes: str) -> dict[str, Any]:
    return {"doan": [{"so": i, "buoc": c} for i, c in enumerate(codes, 1)]}


class AskGateway(ModelGateway):
    """Gateway thật với provider giả cho L2/L5 theo file; prompt riêng (`json_prompt`) trả theo tên schema."""

    answers: dict[str, Any]
    asked: list[tuple[str, str]]

    def json_prompt(self, task_id: str, schema: Any, prompt: str, **kw: Any) -> Any:
        from src.models.gateway import ModelResult

        self.asked.append((schema.__name__, prompt))
        answer = self.answers.get(schema.__name__)
        out = answer(prompt) if callable(answer) else answer
        return ModelResult(task_id=task_id, output=out, model_ref="fake", prompt_version="inline", latency_ms=0,
                           status="ok" if out is not None else "failed")  # fmt: skip


@pytest.fixture
def gateway(fake_cfg: dict[str, Any], conn: sqlite3.Connection) -> AskGateway:
    write_responses(fake_cfg, "L2", "default", [{"features": FEATURES, "eval": None}])
    write_responses(fake_cfg, "L5", "default", [L5_OK])
    gw, _ = make_gateway(fake_cfg, conn)
    gw.__class__ = AskGateway
    gw.answers, gw.asked = {"ScrapedScore": score_answer(), "StepTags": tags("mo_dau", "chi_tiet", "keu_goi")}, []  # type: ignore[attr-defined]
    return gw  # type: ignore[return-value]


@pytest.fixture(autouse=True)
def _real_prompts(fake_cfg: dict[str, Any]) -> None:
    """Dùng prompt L2, L5 thật để REF-06 kiểm đúng chữ sẽ gửi model."""
    from src.models.config import REPO_ROOT, load_models_config

    for task in ("L2", "L5"):
        fake_cfg["tasks"][task]["prompt"] = str(REPO_ROOT / load_models_config().tasks[task].prompt)


def short_outline() -> dict[str, Any]:
    """Lời giả chỉ có ba đoạn nên dàn ý chỉ có một bước."""
    cfg = load_eval_config()
    cfg["blueprint"]["learned"] |= {"min_steps": 1}
    return cfg


def far_apart(texts: list[str]) -> list[list[float]]:
    return [[float(i == j) for j in range(len(texts))] for i in range(len(texts))]


# ---------------------------------------------------------------- L2 trả rỗng


def test_every_L2_field_is_required_in_the_schema_sent_to_the_model() -> None:
    """Trường không bắt buộc cho phép model đóng JSON sớm: 57/57 video học ra storyboard rỗng mà vẫn báo ok."""
    schema = L2Output.model_json_schema()
    nodes = [schema["properties"], *(d for d in schema["$defs"].values() if "properties" in d)]
    assert len(nodes) >= 4
    for name, d in schema["$defs"].items():
        assert set(d["required"]) == set(d["properties"]), name
    j8a = schema["$defs"]["J8aFeatures"]["properties"]
    assert {"type": "null"} in j8a["hook_type"]["anyOf"]  # thiếu căn cứ vẫn trả null được (mục 7.3)


def test_missing_fields_are_still_read_as_null() -> None:
    got = L2Output.model_validate({"features": {"hook_type": "cau_hoi"}})
    assert got.features.hook_dien_giai is None and got.features.storyboard == []


def test_PILOT_03_empty_storyboard_is_a_failure_and_is_not_saved(
    conn: sqlite3.Connection, fake_cfg: dict[str, Any], tmp_path: Path
) -> None:
    lb.import_learning(conn, learned_db(tmp_path / "hoc.db", ["11"]), [pick()])
    write_responses(fake_cfg, "L2", "default", [{"features": {}, "eval": None}])
    gw, _ = make_gateway(fake_cfg, conn)
    res = extract_features(
        conn,
        gw,
        "11",
        sample_role="product_lookup",
        product_context=None,
        cfg=load_eval_config(),
        storyboard_dir=tmp_path,
    )
    assert res["status"] == "failed" and "storyboard" in res["error"]
    assert cached_features(conn, "11", "j8a-v1") is None


# ---------------------------------------------------------------- chép lời: chỉ viết lại đoạn trùng


def test_EVAL_09_only_copied_fields_are_rewritten() -> None:
    features = copy.deepcopy(FEATURES)
    features["kich_ban_dien_giai"][0]["y_chinh"] = COPIED
    seen: list[list[str]] = []

    def rewriter(texts: list[str]) -> list[str]:
        seen.append(texts)
        return ["nêu cảnh quên sạc trước khi đi làm"]

    out = lb.rewrite_copied(features, [s["text"] for s in SPEECH], 8, [], rewriter, rounds=2)
    assert seen == [[COPIED]]
    assert out["kich_ban_dien_giai"][0]["y_chinh"] == "nêu cảnh quên sạc trước khi đi làm"
    assert out["kich_ban_dien_giai"][1] == FEATURES["kich_ban_dien_giai"][1]


def test_EVAL_09_text_still_copied_after_rewriting_becomes_null(
    conn: sqlite3.Connection, gateway: AskGateway, fake_cfg: dict[str, Any], tmp_path: Path
) -> None:
    lb.import_learning(conn, learned_db(tmp_path / "hoc.db", ["11"]), [pick()])
    copied = copy.deepcopy(FEATURES)
    copied["kich_ban_dien_giai"][0]["y_chinh"] = COPIED
    write_responses(fake_cfg, "L2", "default", [{"features": copied, "eval": None}])
    gateway.answers["Reworded"] = {"cau": [{"so": 1, "y": COPIED}]}
    got = lb.study(conn, gateway, pick(), product="tai nghe", cfg=load_eval_config())
    assert got.status == "graded"
    saved = cached_features(conn, "11", "j8a-v1") or {}
    assert saved["kich_ban_dien_giai"][0]["y_chinh"] is None
    assert COPIED not in json.dumps(saved, ensure_ascii=False)


# ---------------------------------------------------------------- chọn video nguồn (8.5)


def test_sources_follow_match_order_then_gmv() -> None:
    cfg = load_eval_config()["blueprint"]["learned"]
    words = {str(n): 100 for n in range(11, 30)} | {"17": 2}
    rows = [
        row("11", units=500), row("12", units=900), row("13", ban="kem", units=9999), row("14", "ho_van", units=50),
        row("15", "ho_van", units=1), row("16", duration_s=8, units=999), row("17", units=999),
        row("18", duration_s=300, units=999), row("19", "cong_nghe_1_3tr", units=999),
        row("20", units=800, product_id="p12"), row("21", units=700, product_id="p12"), row("22", units=990),
    ]  # fmt: skip
    got = lb.pick_sources(rows, words | {"22": 0}, cfg)
    assert [s.video_id for s in got] == ["14", "12", "20", "11"]
    assert got[0].relevance == "equivalent_match" and got[1].relevance == "category_match"
    assert all(s.paid for s in got)


def test_learning_db_is_only_read(conn: sqlite3.Connection, tmp_path: Path) -> None:
    src = learned_db(tmp_path / "hoc.db", ["11", "12"])
    before = src.read_bytes()
    lb.import_learning(conn, src, [pick("11")])
    assert src.read_bytes() == before
    rows = {r["video_id"]: r for r in conn.execute("SELECT * FROM discovered_videos")}
    assert set(rows) == {"11", "12"}  # lời của mọi video học đều cần để chặn chép
    assert rows["11"]["relevance_class"] == "category_match" and rows["11"]["trend_label"] == "PAID_DRIVEN"
    assert conn.execute("SELECT COUNT(*) FROM video_features").fetchone()[0] == 0  # không mang storyboard rỗng theo
    lb.import_learning(conn, src, [pick("11")])  # chạy lại không lỗi


# ---------------------------------------------------------------- chấm và dựng blueprint


def test_studied_video_becomes_a_blueprint_source(
    conn: sqlite3.Connection, gateway: AskGateway, tmp_path: Path
) -> None:
    lb.import_learning(conn, learned_db(tmp_path / "hoc.db", ["11"]), [pick()])
    got = lb.study(conn, gateway, pick(), product="tai nghe", cfg=load_eval_config())
    assert got.status == "graded" and got.cqi == pytest.approx(0.5)
    ev = conn.execute("SELECT * FROM video_evals").fetchone()
    assert ev["eval_label"] == "MAU_HOC" and ev["cqi_advisory"] == 1 and ev["paid_reference"] == 1
    assert "3 giây" in json.loads(ev["scores_json"])["C-1"]["evidence"]
    bp = build_blueprint(conn, gateway, "11", "hopsac", embedder=far_apart)
    assert bp.review_status == "pending" and bp.source_video_ids == ["11"]
    assert {t.id for t in bp.target_criteria} >= {"C-1", "C-2", "C-4"}


def test_video_with_too_few_scores_waits_for_a_person(
    conn: sqlite3.Connection, gateway: AskGateway, tmp_path: Path
) -> None:
    lb.import_learning(conn, learned_db(tmp_path / "hoc.db", ["11"]), [pick()])
    gateway.answers["ScrapedScore"] = score_answer(skip=("C-1", "C-2", "C-4", "E-1"))
    got = lb.study(conn, gateway, pick(), product="tai nghe", cfg=load_eval_config())
    assert got.status == "needs_review"
    assert conn.execute("SELECT COUNT(*) FROM video_evals").fetchone()[0] == 0


def test_blueprints_are_listed_by_match_then_cqi_and_built_once(
    conn: sqlite3.Connection, gateway: AskGateway, tmp_path: Path
) -> None:
    ids = ["11", "12", "14"]
    picks = [pick("14", "equivalent_match"), pick("11"), pick("12")]
    src = learned_db(tmp_path / "hoc.db", ids)
    lb.import_learning(conn, src, picks)
    gateway.answers["StepTags"] = tags("mo_dau", "chi_tiet", "keu_goi")
    levels = iter([0, 1, 2])
    gateway.answers["ScrapedScore"] = lambda _p: score_answer(next(levels))
    kw: dict[str, Any] = {"product": "tai nghe", "cfg": short_outline(), "embedder": far_apart}
    built = lb.prepare(conn, gateway, picks, "hopsac", want=3, **kw)
    assert [b.source_video_ids[0] for b in lb.listing(conn, "hopsac")] == ["14", "12", "11"]
    assert len(built) == 3
    asked = len(gateway.asked)
    assert lb.prepare(conn, gateway, picks, "hopsac", want=3, **kw) == []
    assert len(gateway.asked) == asked


# ---------------------------------------------------------------- dàn ý lấy từ lời có mốc giây của video nguồn


def test_outline_keeps_the_order_of_the_source_speech() -> None:
    """Chạy thật 23/12: L5 tự chọn thì hai video khác nhau ra cùng một dàn ý, đúng thứ tự danh mục."""
    segments = [{"start": float(i), "end": float(i + 1)} for i in range(8)]
    said = {
        1: "gia_uu_dai",
        2: "gia_uu_dai",
        3: "chi_tiet",
        4: "loi_ich",
        5: "chi_tiet",
        6: "trong_hop",
        7: "keu_goi",
        8: "keu_goi",
    }
    assert lb.outline(said, segments, most=7) == ["chi_tiet", "loi_ich", "trong_hop"]  # hai đoạn đầu là câu mở đầu
    assert lb.outline(said | {2: "van_de"}, segments, most=7) == ["van_de", "chi_tiet", "loi_ich", "trong_hop"]
    longer = [*segments[:3], {"start": 3.0, "end": 9.0}, *segments[4:]]
    assert lb.outline(said, longer, most=2) == ["chi_tiet", "loi_ich"]  # quá số bước thì giữ bước nói lâu hơn


def test_blueprint_takes_its_sequence_from_the_source_video(
    conn: sqlite3.Connection, gateway: AskGateway, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    picks = [pick("11"), pick("12"), pick("14")]
    lb.import_learning(conn, learned_db(tmp_path / "hoc.db", ["11", "12", "14"]), picks)
    cfg = load_eval_config()
    cfg["blueprint"]["learned"] |= {"min_steps": 2}
    outlines = iter([["van_de", "chi_tiet"], ["chi_tiet"], ["cach_dung", "gia_uu_dai"]])
    monkeypatch.setattr(lb, "source_steps", lambda *_a: next(outlines))
    heard: list[str] = []
    lb.prepare(
        conn, gateway, picks, "hopsac", want=2, product="tai nghe", cfg=cfg, embedder=far_apart, say=heard.append
    )
    got = [b.body.sequence for b in lb.listing(conn, "hopsac")]
    assert got == [["van_de", "chi_tiet"], ["cach_dung", "gia_uu_dai"]]
    assert any("dàn ý quá ngắn" in h for h in heard)
    studied = {r["video_id"] for r in conn.execute("SELECT video_id FROM video_features")}
    assert studied == {"11", "14"}  # xem dàn ý trước vì chỉ mất vài giây, học kỹ mất vài phút


def test_steps_are_asked_with_a_closed_list_and_timed_lines(
    conn: sqlite3.Connection, gateway: AskGateway, tmp_path: Path
) -> None:
    lb.import_learning(conn, learned_db(tmp_path / "hoc.db", ["11"]), [pick()])
    gateway.answers["StepTags"] = tags("mo_dau", "chi_tiet", "keu_goi")
    assert lb.source_steps(conn, gateway, "11", load_eval_config()) == ["chi_tiet"]
    prompt = next(p for name, p in gateway.asked if name == "StepTags")
    assert "gia_uu_dai" in prompt and "3. (8 giây)" in prompt
    gateway.answers["StepTags"] = None
    assert lb.source_steps(conn, gateway, "11", load_eval_config()) == []


def test_APPR_01_approval_needs_a_reviewer_and_rejection_frees_the_place(
    conn: sqlite3.Connection, gateway: AskGateway, tmp_path: Path
) -> None:
    picks = [pick("11"), pick("12")]
    lb.import_learning(conn, learned_db(tmp_path / "hoc.db", ["11", "12"]), picks)
    kw: dict[str, Any] = {"product": "tai nghe", "cfg": short_outline(), "embedder": far_apart}
    lb.prepare(conn, gateway, picks[:1], "hopsac", want=1, **kw)
    first = lb.listing(conn, "hopsac")[0]
    with pytest.raises(ApprovalError, match="reviewer"):
        approve_blueprint(conn, first.blueprint_id, "người lạ", team_cfg())
    reject_blueprint(conn, first.blueprint_id, "dung", team_cfg())
    assert lb.listing(conn, "hopsac") == []
    lb.prepare(conn, gateway, picks, "hopsac", want=1, **kw)
    assert [b.source_video_ids[0] for b in lb.listing(conn, "hopsac")] == ["12"]


def test_excluded_claims_follow_the_facts_declared_later(conn: sqlite3.Connection) -> None:
    bp = lb.Blueprint.model_validate(
        {
            **L5_OK, "blueprint_id": "BP1_11", "product_id": "hopsac", "source_video_ids": ["11"],
            "target_criteria": [],
            "source_eval": [{"video_id": "11", "eval_label": "MAU_HOC", "profile_id": "p", "profile_version": "1"}],
            "claims_excluded": [{"tom_luoc": "pin lâu", "claim_type": "thong_so", "reason": "unverified_g3"}],
        }
    )  # fmt: skip
    assert lb.still_excluded(conn, bp) == bp.claims_excluded
    conn.execute(
        "INSERT INTO product_claims (claim_id, product_id, claim_type, claim_value, verification_status) "
        "VALUES ('c1', 'hopsac', 'thong_so', 'pin 6 giờ', 'verified')"
    )
    assert lb.still_excluded(conn, bp) == []


def test_real_learning_list_gives_enough_sources() -> None:
    """Bộ học thật trong repo: đủ video bán tốt, cùng loại hàng, để dựng blueprint."""
    cfg = load_eval_config()["blueprint"]["learned"]
    with (Path(__file__).resolve().parents[1] / cfg["csv"]).open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    got = lb.pick_sources(rows, {r["video_id"]: 100 for r in rows}, cfg)
    assert len(got) >= cfg["study"] and len(got) <= 10
