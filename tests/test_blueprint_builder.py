"""Blueprint one_to_one (đặc tả mục 8.2, 8.5, 16.2; ANAL-01, PILOT-03; D-014, D-032, D-037).

Video: id/metadata thật từ CSV pilot (K50/K51/K52, D-019). Lời thoại nguồn, features, điểm chấm, phản hồi L5,
véc-tơ embedding: DỮ LIỆU GIẢ (D-025). `models qualify --task L5` và golden D2 chờ chạy thật.
"""

from __future__ import annotations

import copy
import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any

import pytest

from src.analysis.blueprint_builder import (
    BlueprintError,
    CopyDetected,
    NotEligible,
    StoryboardPending,
    build_blueprint,
    build_pilot_blueprints,
    qa_blueprint,
)
from src.analysis.blueprint_schema import Blueprint, L5Output
from src.core.db import open_db
from src.core.schemas import CriterionScore
from src.discovery.product_store import upsert_product
from src.evaluation.j8b import GradeContext, L2EvalBlock, grade_scraped_video
from src.models.gateway import ModelGateway
from src.models.task_registry import TASK_SCHEMAS
from tests.j8a_fake_data import L2_OPERATOR_FEATURES, PILOT_PRODUCT, SEGMENTS, VID, VID2, seed_video
from tests.test_j8b import GOOD, all_pass, full_block, profile
from tests.test_reference_analyzer import make_gateway, write_responses

PRODUCT_NAME = "Quạt tản nhiệt điện thoại sò lạnh từ tính K50/K51/K52/K56/K62"
COPIED = "bấm vào giỏ hàng bên dưới để mua ngay nha"  # ≥ 8 âm tiết của SEGMENTS[2]

L5_OK: dict[str, Any] = {
    "format_family": "demo_dung_thu",
    "recommended_pipeline": "ai_image",
    "hook": {
        "pattern": "neu_van_de",
        "purpose": "nêu vấn đề máy nóng rồi lộ sản phẩm",
        "target_duration_sec": [1.5, 3.0],
        "spoken_hook_required": True,
    },
    "body": {
        "sequence": ["van_de", "lap_san_pham", "ket_qua"],
        "proof_requirements": ["thao tác kẹp quạt vào lưng máy"],
        "objection_targets": [],
    },
    "voiceover": {"style": "casual_review", "tone": "tu_nhien", "speech_density": "medium"},
    "pacing": {"target_asl_sec": [2.0, 4.0], "cut_density": "medium"},
    "cta": {"type": "truc_tiep", "placement": "final_segment"},
    "transfer_notes": ["giữ nhịp mở bằng vấn đề rồi lộ sản phẩm ở giây thứ ba"],
    "do_not_copy": ["lời thoại gốc", "hình ảnh gốc"],
    "confidence": 0.8,
}


def l5(**patch: Any) -> dict[str, Any]:
    out = copy.deepcopy(L5_OK)
    out.update(patch)
    return out


def prepare(conn: sqlite3.Connection, vid: str, *, label_ctx: GradeContext | None = None, **seed: Any) -> None:
    """Video đã qua J8a (storyboard operator) và J8b (MAU_HOC, hồ sơ preset dien_tu)."""
    seed_video(conn, vid, download_status="deleted", segments=SEGMENTS)
    feats = {
        **copy.deepcopy(L2_OPERATOR_FEATURES),
        "video_id": vid,
        "schema_version": "j8a-v1",
        "storyboard_source": "operator",
        "transcript_has_timestamps": True,
        "keyframe_count": 4,
        **seed,
    }
    conn.execute(
        "INSERT OR REPLACE INTO video_features (video_id, schema_version, sample_role, features_json) "
        "VALUES (?, 'j8a-v1', 'product_lookup', ?)",
        (vid, json.dumps(feats, ensure_ascii=False)),
    )
    conn.commit()
    p = profile()
    grade_scraped_video(
        conn, vid, p, eval_block=full_block(p), verdicts=all_pass(p), ctx=label_ctx or GradeContext(is_top=True)
    )


def new_db() -> sqlite3.Connection:
    c = open_db(":memory:")
    upsert_product(c, product_id=PILOT_PRODUCT, sku_code="K50", product_name=PRODUCT_NAME, profile={"rating": 4.5})
    return c


@pytest.fixture
def conn() -> sqlite3.Connection:
    c = new_db()
    prepare(c, VID)
    return c


@pytest.fixture
def l5_cfg(fake_cfg: dict[str, Any]) -> dict[str, Any]:
    fake_cfg["tasks"]["L5"]["prompt"] = None  # prompt = JSON biến, test đọc lại
    return fake_cfg


def call_vars(fake: Any, n: int = -1) -> dict[str, Any]:
    calls = [c for c in fake.calls if c.task_id == "L5"]
    return json.loads(calls[n].prompt)  # type: ignore[no-any-return]


def one_hot(v: str) -> list[float]:
    """Véc-tơ giả cố định theo chuỗi: 32 chiều từ sha256, trung tâm hóa; hai chuỗi khác nhau gần như trực giao."""
    return [(b - 127.5) / 127.5 for b in hashlib.sha256(v.encode()).digest()]


@pytest.fixture(autouse=True)
def fake_embeddings(monkeypatch: pytest.MonkeyPatch) -> None:
    """E1 mặc định của gateway giả (băm 8 chiều dương) có thể cho độ giống cao ngẫu nhiên; dùng véc-tơ trực giao."""
    monkeypatch.setattr(ModelGateway, "embed", lambda self, texts, task_id="E1": [one_hot(t) for t in texts])


def test_L5_schema_registered() -> None:
    assert TASK_SCHEMAS["L5"] is L5Output


def test_ANAL_01_builds_full_blueprint_and_stores_it(conn: sqlite3.Connection, l5_cfg: dict[str, Any]) -> None:
    write_responses(l5_cfg, "L5", VID, [l5()])
    gw, fake = make_gateway(l5_cfg, conn)

    bp = build_blueprint(conn, gw, VID, PILOT_PRODUCT)

    assert isinstance(bp, Blueprint)
    assert bp.blueprint_mode == "one_to_one" and bp.source_video_ids == [VID]
    assert bp.reference_usage == "analysis_only" and bp.product_id == PILOT_PRODUCT
    assert bp.hook.pattern and bp.body.sequence and bp.voiceover.style and bp.pacing.cut_density and bp.cta.type
    assert bp.do_not_copy and bp.transfer_notes
    (se,) = bp.source_eval
    assert se.video_id == VID and se.eval_label == "MAU_HOC" and se.profile_version == "1.0.0"
    assert se.cqi == pytest.approx(1.0) and se.paid_reference is False and "A-2" in se.strong_criteria
    # target_criteria = mọi tiêu chí trọng số ≥ 3 của hồ sơ, kèm cách đạt mức 2 (neo lõi mục 7.6)
    ids = {t.id for t in bp.target_criteria}
    p = profile()
    assert ids == {c.id for c in p.criteria if c.weight >= 3}
    c2 = next(t for t in bp.target_criteria if t.id == "C-2")
    assert c2.weight == 5.0 and "Thao tác dùng thật" in (c2.how_to_reach_level_2 or "")
    assert bp.profile_status == "preset" and bp.review_status == "pending"
    row = conn.execute("SELECT * FROM creative_blueprints WHERE blueprint_id = ?", (bp.blueprint_id,)).fetchone()
    assert row["blueprint_mode"] == "one_to_one" and row["profile_status"] == "preset"
    assert json.loads(row["source_video_ids_json"]) == [VID] and row["paid_reference"] == 0
    assert Blueprint.model_validate_json(row["blueprint_json"]) == bp
    assert len([c for c in fake.calls if c.task_id == "L5"]) == 1


def test_REF_06_prompt_has_no_transcript_or_caption(conn: sqlite3.Connection, l5_cfg: dict[str, Any]) -> None:
    write_responses(l5_cfg, "L5", VID, [l5()])
    gw, fake = make_gateway(l5_cfg, conn)
    build_blueprint(conn, gw, VID, PILOT_PRODUCT)
    prompt = fake.calls[-1].prompt
    for seg in SEGMENTS:
        assert seg["text"] not in prompt
    caption = conn.execute("SELECT caption FROM discovered_videos WHERE video_id = ?", (VID,)).fetchone()[0]
    assert not caption or caption not in prompt
    v = json.loads(prompt)
    assert "transcript" not in v and "caption" not in v
    assert json.loads(v["source_features"])["storyboard"]  # giữ trình tự cảnh từ storyboard J8a


@pytest.mark.parametrize("label_case", ["gate", "not_top", "no_eval"])
def test_ANAL_01_ineligible_sources_rejected(l5_cfg: dict[str, Any], label_case: str) -> None:
    """Mục 8.5 điều 7: LOAI_CONG, LOAI, THANG_NGOAI_NOI_DUNG, CHUA_PHAN_PHOI (1:1) không làm nguồn."""
    c = new_db()
    seed_video(c, VID, download_status="deleted", segments=SEGMENTS)
    feats = {
        **copy.deepcopy(L2_OPERATOR_FEATURES),
        "video_id": VID,
        "storyboard_source": "operator",
        "transcript_has_timestamps": True,
        "keyframe_count": 4,
    }
    c.execute(
        "INSERT INTO video_features (video_id, schema_version, sample_role, features_json) VALUES (?, 'j8a-v1', "
        "'product_lookup', ?)",
        (VID, json.dumps(feats, ensure_ascii=False)),
    )
    c.commit()
    p = profile()
    if label_case == "gate":
        grade_scraped_video(
            c, VID, p, eval_block=full_block(p), verdicts={**all_pass(p), "G-2": "fail"}, ctx=GradeContext(True)
        )
    elif label_case == "not_top":
        blk = L2EvalBlock(scores={x.id: CriterionScore(score=0, evidence=GOOD, by="llm") for x in p.criteria})
        grade_scraped_video(c, VID, p, eval_block=blk, verdicts=all_pass(p), ctx=GradeContext(is_top=False))
    gw, fake = make_gateway(l5_cfg, c)
    with pytest.raises(NotEligible):
        build_blueprint(c, gw, VID, PILOT_PRODUCT)
    assert fake.calls == []


def test_D032_source_under_10_seconds_not_used(conn: sqlite3.Connection, l5_cfg: dict[str, Any]) -> None:
    conn.execute("UPDATE discovered_videos SET duration_sec = 8 WHERE video_id = ?", (VID,))
    gw, fake = make_gateway(l5_cfg, conn)
    with pytest.raises(NotEligible, match="10"):
        build_blueprint(conn, gw, VID, PILOT_PRODUCT)
    assert fake.calls == []


def test_PILOT_03_blueprint_waits_for_storyboard(conn: sqlite3.Connection, l5_cfg: dict[str, Any]) -> None:
    conn.execute("UPDATE video_features SET features_json = ?", (json.dumps({"video_id": VID, "storyboard": []}),))
    conn.commit()
    gw, fake = make_gateway(l5_cfg, conn)
    with pytest.raises(StoryboardPending):
        build_blueprint(conn, gw, VID, PILOT_PRODUCT)
    assert fake.calls == []


def test_D037_paid_reference_carried(l5_cfg: dict[str, Any]) -> None:
    c = new_db()
    prepare(c, VID, label_ctx=GradeContext(is_top=True, trend_label="PAID_DRIVEN", ad_share=0.9))
    write_responses(l5_cfg, "L5", VID, [l5()])
    gw, _ = make_gateway(l5_cfg, c)
    bp = build_blueprint(c, gw, VID, PILOT_PRODUCT)
    assert bp.paid_reference is True and bp.source_eval[0].paid_reference is True
    assert c.execute("SELECT paid_reference FROM creative_blueprints").fetchone()[0] == 1


def test_claims_unverified_go_to_claims_excluded(conn: sqlite3.Connection, l5_cfg: dict[str, Any]) -> None:
    """Mục 8.2: claim chưa xác minh ở G-3 vào claims_excluded; claim cùng loại đã có bản verified ở D5 thì không."""
    claims = [
        {"tom_luoc": "làm mát nhanh xuống rất sâu", "claim_type": "cong_dung", "giay": 4.0},
        {"tom_luoc": "bảo hành một đổi một", "claim_type": "bao_hanh", "giay": 8.0},
    ]
    conn.execute(
        "UPDATE video_features SET features_json = json_set(features_json, '$.claims', json(?))",
        (json.dumps(claims),),
    )
    conn.execute(
        "INSERT INTO product_claims (claim_id, product_id, claim_type, claim_value, verification_status) "
        "VALUES ('c1', ?, 'bao_hanh', '12 tháng', 'verified')",
        (PILOT_PRODUCT,),
    )
    conn.commit()
    write_responses(l5_cfg, "L5", VID, [l5()])
    gw, _ = make_gateway(l5_cfg, conn)
    bp = build_blueprint(conn, gw, VID, PILOT_PRODUCT)
    assert [c["claim_type"] for c in bp.claims_excluded] == ["cong_dung"]
    assert bp.claims_excluded[0]["reason"] == "unverified_g3"


def test_copy_check_rewrites_then_succeeds(conn: sqlite3.Connection, l5_cfg: dict[str, Any]) -> None:
    """Mục 16.2, 17.6: câu chép ≥ 8 âm tiết lời thoại nguồn → gọi lại L5 kèm yêu cầu viết lại (không nêu đoạn chép)."""
    bad = l5(transfer_notes=[f"nhắc khán giả {COPIED}"])
    write_responses(l5_cfg, "L5", VID, [bad, l5()])
    gw, fake = make_gateway(l5_cfg, conn)
    bp = build_blueprint(conn, gw, VID, PILOT_PRODUCT)
    calls = [c for c in fake.calls if c.task_id == "L5"]
    assert len(calls) == 2
    assert not call_vars(fake, 0)["rewrite_note"] and call_vars(fake, 1)["rewrite_note"]
    assert COPIED not in calls[1].prompt
    assert COPIED not in bp.model_dump_json()


def test_copy_check_gives_up_after_max_rewrites(conn: sqlite3.Connection, l5_cfg: dict[str, Any]) -> None:
    write_responses(l5_cfg, "L5", VID, [l5(transfer_notes=[f"nhắc {COPIED}"])] * 3)
    gw, fake = make_gateway(l5_cfg, conn)
    with pytest.raises(CopyDetected):
        build_blueprint(conn, gw, VID, PILOT_PRODUCT)
    assert len([c for c in fake.calls if c.task_id == "L5"]) == 3  # 1 + max_rewrites (2)
    assert conn.execute("SELECT COUNT(*) FROM creative_blueprints").fetchone()[0] == 0


def test_copy_check_embedding_catches_paraphrase_of_source_sentence(
    conn: sqlite3.Connection, l5_cfg: dict[str, Any]
) -> None:
    """E1: câu diễn giải sát nghĩa (không trùng chuỗi) có độ giống ≥ 0,85 với câu nguồn → viết lại."""
    near = "mời mọi người nhấn giỏ hàng phía dưới mua liền nha"
    source_sentence = SEGMENTS[2]["text"]
    write_responses(l5_cfg, "L5", VID, [l5(transfer_notes=[near]), l5()])
    gw, fake = make_gateway(l5_cfg, conn)

    def embedder(texts: list[str]) -> list[list[float]]:
        return [one_hot("same") if t in (near, source_sentence) else one_hot(t) for t in texts]

    bp = build_blueprint(conn, gw, VID, PILOT_PRODUCT, embedder=embedder)
    assert len([c for c in fake.calls if c.task_id == "L5"]) == 2
    assert near not in bp.model_dump_json()


def test_qa_16_2_excluded_claim_not_in_body_or_cta() -> None:
    bp = Blueprint.model_validate(
        {
            **L5_OK,
            "blueprint_id": "BP_x",
            "product_id": "p",
            "source_video_ids": ["v"],
            "source_eval": [{"video_id": "v", "eval_label": "MAU_HOC", "profile_id": "p", "profile_version": "1"}],
            "target_criteria": [],
            "claims_excluded": [{"tom_luoc": "làm mát nhanh xuống rất sâu", "claim_type": "cong_dung"}],
        }
    )
    assert qa_blueprint(bp) == []
    bad = bp.model_copy(deep=True)
    bad.body.proof_requirements = ["chứng minh làm mát nhanh xuống rất sâu"]
    assert any("claims_excluded" in i for i in qa_blueprint(bad))
    empty = bp.model_copy(deep=True)
    empty.source_video_ids = []
    assert qa_blueprint(empty)


def test_build_is_idempotent_per_source_and_profile_version(conn: sqlite3.Connection, l5_cfg: dict[str, Any]) -> None:
    write_responses(l5_cfg, "L5", VID, [l5()])
    gw, fake = make_gateway(l5_cfg, conn)
    first = build_blueprint(conn, gw, VID, PILOT_PRODUCT)
    again = build_blueprint(conn, gw, VID, PILOT_PRODUCT)
    assert again.blueprint_id == first.blueprint_id
    assert len([c for c in fake.calls if c.task_id == "L5"]) == 1
    assert conn.execute("SELECT COUNT(*) FROM creative_blueprints").fetchone()[0] == 1


def test_pilot_batch_prefers_creator_videos(conn: sqlite3.Connection, l5_cfg: dict[str, Any]) -> None:
    """D-032 (b): video creator làm trước video tài khoản shop/thương hiệu."""
    prepare(conn, VID2)
    conn.execute("UPDATE discovered_videos SET is_brand_official = 1 WHERE video_id = ?", (VID,))
    conn.execute("UPDATE discovered_videos SET is_brand_official = 0 WHERE video_id = ?", (VID2,))
    conn.commit()
    write_responses(l5_cfg, "L5", VID, [l5()])
    write_responses(l5_cfg, "L5", VID2, [l5()])
    gw, _ = make_gateway(l5_cfg, conn)
    results = build_pilot_blueprints(conn, gw, PILOT_PRODUCT)
    assert [r.video_id for r in results] == [VID2, VID]
    assert [r.status for r in results] == ["built", "built"]


def test_pilot_batch_reports_waiting_storyboard_without_stopping(
    conn: sqlite3.Connection, l5_cfg: dict[str, Any]
) -> None:
    prepare(conn, VID2)
    conn.execute("UPDATE video_features SET features_json = '{}' WHERE video_id = ?", (VID2,))
    conn.commit()
    write_responses(l5_cfg, "L5", VID, [l5()])
    gw, _ = make_gateway(l5_cfg, conn)
    results = build_pilot_blueprints(conn, gw, PILOT_PRODUCT)
    assert {r.video_id: r.status for r in results} == {VID2: "waiting_storyboard", VID: "built"}
    assert issubclass(CopyDetected, BlueprintError)


def test_real_prompt_L5_renders_without_source_text(
    conn: sqlite3.Connection, fake_cfg: dict[str, Any], tmp_path: Any
) -> None:
    """prompts/L5/v1.md: có tên sản phẩm, cấu trúc nguồn, tiêu chí đích; không có lời thoại nguồn."""

    fake_cfg["tasks"]["L5"]["prompt"] = str(Path(__file__).resolve().parents[1] / "prompts" / "L5" / "v1.md")
    write_responses(fake_cfg, "L5", VID, [l5()])
    gw, fake = make_gateway(fake_cfg, conn)
    build_blueprint(conn, gw, VID, PILOT_PRODUCT)
    prompt = fake.calls[-1].prompt
    assert PRODUCT_NAME in prompt and "storyboard" in prompt and "C-2" in prompt
    assert "rewrite" not in prompt and "Lưu ý:" not in prompt
    for seg in SEGMENTS:
        assert seg["text"] not in prompt


def test_blueprint_cli_dry_run_prints_plan(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from tests.test_reference_analyzer import run_cli

    db = tmp_path / "factory.db"
    c = new_db_at(db)
    prepare(c, VID)
    c.close()
    assert run_cli(["blueprint", "build", "--product-id", PILOT_PRODUCT, "--db", str(db)]) == 0
    out = capsys.readouterr().out
    assert VID in out and "Chế độ thử" in out
    c = open_db(db)
    assert c.execute("SELECT COUNT(*) FROM model_calls").fetchone()[0] == 0
    assert c.execute("SELECT COUNT(*) FROM creative_blueprints").fetchone()[0] == 0


def new_db_at(path: Path) -> sqlite3.Connection:
    c = open_db(path)
    upsert_product(c, product_id=PILOT_PRODUCT, sku_code="K50", product_name=PRODUCT_NAME)
    return c


def test_REF_06_features_copying_source_are_scrubbed_before_prompt(
    conn: sqlite3.Connection, l5_cfg: dict[str, Any]
) -> None:
    """J8a sót chữ chép nguồn trong storyboard → builder lọc lại trước khi đưa vào prompt L5."""
    leaked = "bấm vào giỏ hàng bên dưới để mua ngay nha mọi người"
    conn.execute("UPDATE video_features SET features_json = json_set(features_json, '$.hook_dien_giai', ?)", (leaked,))
    conn.commit()
    write_responses(l5_cfg, "L5", VID, [l5()])
    gw, fake = make_gateway(l5_cfg, conn)
    build_blueprint(conn, gw, VID, PILOT_PRODUCT)
    assert "bấm vào giỏ hàng bên dưới" not in fake.calls[-1].prompt


def test_pilot_batch_embedder_failure_does_not_stop_batch(conn: sqlite3.Connection, l5_cfg: dict[str, Any]) -> None:
    prepare(conn, VID2)
    write_responses(l5_cfg, "L5", VID, [l5()])
    write_responses(l5_cfg, "L5", VID2, [l5()])
    gw, _ = make_gateway(l5_cfg, conn)

    def boom(texts: list[str]) -> list[list[float]]:
        raise ConnectionError("ollama tắt")

    results = build_pilot_blueprints(conn, gw, PILOT_PRODUCT, embedder=boom)
    assert [r.status for r in results] == ["failed", "failed"]
    assert conn.execute("SELECT COUNT(*) FROM creative_blueprints").fetchone()[0] == 0
