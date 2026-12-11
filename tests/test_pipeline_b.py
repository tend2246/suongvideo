"""T8 PIPE-B-01, PIPE-B-02: Pipeline B bậc B-ảnh (đặc tả mục 13.1–13.6, 9.4, 9.5, 7.5 G-7, 11.10 điểm 5, 22.13).

- PIPE-B-01 Character consistency: mọi ảnh của lô dùng cùng prompt prefix và cùng ảnh nhân vật; V2 báo
  `character_match`; khác/không chắc thì gắn cờ review.
- PIPE-B-02 Product fidelity: V2 `fidelity_ok False` thì bỏ ảnh, tạo lại, vẫn lỗi thì loại.
- G-7: V2 `g7_violations` chặn ảnh; `g7_suspect` gắn `g7_review`; V2 chưa qualified thì mọi ảnh phải review.
Backend giả (FakeImageBackend), gateway provider `fake` (phản hồi V2 giả có `_note`), TTS giả; không mạng.
Phản hồi V2 là chuỗi tuần tự trong default.json nên các test chuỗi dùng đúng 1 shot cho thứ tự xác định.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from src.adapters.image_backend import FakeImageBackend, ImageRequest
from src.adapters.tts_backend import FakeTTSBackend
from src.production.character import CharacterNotApproved
from src.production.pipeline_b import V2Output, generate_images, run_pipeline_b
from src.production.product_reference import ReferencePackError
from tests.t7_helpers import NOW, PILOT_PRODUCT, PLAN_SLOTS, prod_cfg, small_style, stream_of
from tests.t8_helpers import (
    CHARACTER_ID,
    V2_CHARACTER_DIFF,
    V2_CHARACTER_UNSURE,
    V2_FIDELITY_BAD,
    V2_G7_SUSPECT,
    V2_G7_VIOLATION,
    V2_OK,
    cfg_b,
    cost_cfg,
    insert_library_image,
    insert_product_image,
    make_png,
    make_shots,
    seed_b,
    v2_calls,
    v2_gateway,
)

ONE_IMAGE = 0.034 * 1.3 * 27068  # = 1.196,4 đ (xem tests/test_cost_b.py)
RAW_IMAGE = 0.034 * 27068  # = 920,3 đ: giá thật một ảnh Batch 1K, chưa nhân hệ số làm lại 1,3


def gen(
    tmp_path: Path,
    conn: Any,
    shots: list[dict[str, Any]],
    gateway: Any,
    backend: Any = None,
    **over: Any,
) -> Any:
    kwargs: dict[str, Any] = {
        "product_id": PILOT_PRODUCT,
        "character_id": CHARACTER_ID,
        "shots": shots,
        "backend": backend or FakeImageBackend(tmp_path / "img"),
        "gateway": gateway,
        "out_dir": tmp_path / "gen",
        "cfg": cfg_b(),
        "cost_cfg": cost_cfg(),
        "sleep": lambda _s: None,
        "base_dir": tmp_path / "character",
    }
    kwargs.update(over)
    return generate_images(conn, **kwargs)


# ---------------------------------------------------------------- điều kiện đầu vào


def test_PIPE_B_01_unapproved_character_stops_before_backend(tmp_path: Path, fake_cfg: dict[str, Any]) -> None:
    conn, _ = seed_b(tmp_path, approve=False)
    gw, fake = v2_gateway(fake_cfg, conn, [V2_OK])
    backend = FakeImageBackend(tmp_path / "img")
    with pytest.raises(CharacterNotApproved):
        gen(tmp_path, conn, make_shots(1), gw, backend)
    assert backend.submitted == [] and v2_calls(fake) == 0


def test_PIPE_B_01_gene_outside_approved_set_stops_before_backend(tmp_path: Path, fake_cfg: dict[str, Any]) -> None:
    conn, _ = seed_b(tmp_path)
    gw, _ = v2_gateway(fake_cfg, conn, [V2_OK])
    shots = make_shots(1)
    shots[0]["pose_id"] = "p_chua_duyet"
    backend = FakeImageBackend(tmp_path / "img")
    with pytest.raises(ValueError, match="p_chua_duyet"):
        gen(tmp_path, conn, shots, gw, backend)
    assert backend.submitted == []


def test_PIPE_B_02_missing_rights_product_images_stops_before_backend(tmp_path: Path, fake_cfg: dict[str, Any]) -> None:
    """Q-010: thiếu ảnh sản phẩm có quyền thì dừng, không tạo ảnh."""
    conn, _ = seed_b(tmp_path, n_product_images=0)
    insert_product_image(conn, "ref_only", make_png(tmp_path / "ref.png"), rights="reference_only")
    gw, _ = v2_gateway(fake_cfg, conn, [V2_OK])
    backend = FakeImageBackend(tmp_path / "img")
    with pytest.raises(ReferencePackError):
        gen(tmp_path, conn, make_shots(1), gw, backend)
    assert backend.submitted == []


def test_PIPE_B_01_at_most_three_new_images(tmp_path: Path, fake_cfg: dict[str, Any]) -> None:
    conn, _ = seed_b(tmp_path)
    gw, _ = v2_gateway(fake_cfg, conn, [V2_OK])
    shots = make_shots(3)
    shots.append({**shots[0], "shot_id": "shot_4", "scene_id": "s2", "pose_id": "p2"})
    backend = FakeImageBackend(tmp_path / "img")
    with pytest.raises(ValueError, match="3"):
        gen(tmp_path, conn, shots, gw, backend)
    assert backend.submitted == []


# ---------------------------------------------------------------- PIPE-B-01: nhất quán nhân vật, batch, 1K


def test_PIPE_B_01_batch_shares_prefix_and_character_refs_1k(tmp_path: Path, fake_cfg: dict[str, Any]) -> None:
    conn, base = seed_b(tmp_path)
    gw, _ = v2_gateway(fake_cfg, conn, [V2_OK])
    backend = FakeImageBackend(tmp_path / "img")
    res = gen(tmp_path, conn, make_shots(3), gw, backend)
    reqs: list[ImageRequest] = backend.submitted
    assert len(reqs) == 3 and res.requests_made == 3
    assert {r.resolution for r in reqs} == {"1K"}
    # cùng ảnh tham chiếu nhân vật ở mọi yêu cầu (mục 13.1, 13.6)
    char_refs = [{str(base / "char_refs" / "ref_0.png"), str(base / "char_refs" / "ref_1.png")}]
    for r in reqs:
        assert char_refs[0] <= {str(p) for p in r.reference_images}
    ref_sets = [tuple(sorted(str(p) for p in r.reference_images)) for r in reqs]
    assert len(set(ref_sets)) == 1
    # cùng prompt prefix (mục 13.6): tiền tố chung dài đáng kể, phần khác nhau ở cuối
    prefix = reqs[0].prompt
    for r in reqs[1:]:
        k = 0
        while k < min(len(prefix), len(r.prompt)) and prefix[k] == r.prompt[k]:
            k += 1
        prefix = prefix[:k]
    assert len(prefix) >= 40
    assert len({r.prompt for r in reqs}) == 3  # phần đổi theo shot nằm sau tiền tố


def test_PIPE_B_01_accepted_images_registered_as_ai_assets(tmp_path: Path, fake_cfg: dict[str, Any]) -> None:
    """D-046: ghi media_assets đủ metadata để tái lập và dùng lại."""
    conn, _ = seed_b(tmp_path)
    gw, _ = v2_gateway(fake_cfg, conn, [V2_OK], qualified=True)
    res = gen(tmp_path, conn, make_shots(2), gw)
    assert len(res.accepted) == 2 and res.dropped == [] and res.reused == []
    for a in res.accepted:
        assert a.review is False and a.flags == []
        assert a.path.is_file() and str(a.path).startswith(str(tmp_path / "gen"))
        row = conn.execute("SELECT * FROM media_assets WHERE asset_id = ?", (a.asset_id,)).fetchone()
        assert row["asset_type"] == "ai_image" and row["rights_status"] == "owned"
        assert row["source_type"] == "ai_generated" and row["product_id"] == PILOT_PRODUCT
        meta = json.loads(row["metadata_json"])
        for key in (
            "model_version",
            "seed",
            "prompt_version",
            "reference_asset_ids",
            "character_id",
            "identity_version",
            "scene_id",
            "pose_id",
            "wardrobe_id",
            "review_status",
        ):
            assert key in meta, key
        assert meta["character_id"] == CHARACTER_ID and meta["identity_version"] == 1
        assert meta["model_version"] == "fake-image-1" and meta["review_status"] == "approved"
        assert set(meta["reference_asset_ids"]) >= {"img_prod_0", "img_prod_1"}


def test_PIPE_B_01_library_image_reused_without_new_request(tmp_path: Path, fake_cfg: dict[str, Any]) -> None:
    conn, _ = seed_b(tmp_path)
    lib = make_png(tmp_path / "lib" / "s1_p1.png")
    insert_library_image(conn, "lib_1", lib, scene_id="s1", pose_id="p1", wardrobe_id="w1")
    gw, fake = v2_gateway(fake_cfg, conn, [V2_OK])
    backend = FakeImageBackend(tmp_path / "img")
    shots = make_shots(3)  # shot_1 = (s1, p1, w1) trùng thư viện; shot_2, shot_3 là (s2,p2), (s1,p2)
    res = gen(tmp_path, conn, shots, gw, backend)
    assert [a.shot_id for a in res.reused] == ["shot_1"] and res.reused[0].asset_id == "lib_1"
    assert len(backend.submitted) == 2 and res.requests_made == 2
    assert {a.shot_id for a in res.accepted} == {"shot_2", "shot_3"}
    assert v2_calls(fake) == 2  # ảnh thư viện đã qua V2 từ trước, không chấm lại
    assert res.est_cost_vnd == pytest.approx(2 * ONE_IMAGE, abs=1.0)


@pytest.mark.parametrize(
    "over",
    [
        {"identity_version": 2},
        {"character_id": "char_khac"},
        {"scene_id": "s2"},
        {"pose_id": "p2"},
        {"wardrobe_id": "w2"},
        {"review_status": "rejected"},
        {"product_id": "999"},
    ],
)
def test_PIPE_B_01_library_image_not_matching_is_not_reused(
    tmp_path: Path, fake_cfg: dict[str, Any], over: dict[str, Any]
) -> None:
    conn, _ = seed_b(tmp_path)
    if over.get("product_id") == "999":
        from src.discovery.product_store import upsert_product

        upsert_product(conn, product_id="999", sku_code="K99", product_name="Khác")
        conn.commit()
    insert_library_image(conn, "lib_x", make_png(tmp_path / "lib.png"), **over)
    gw, _ = v2_gateway(fake_cfg, conn, [V2_OK])
    backend = FakeImageBackend(tmp_path / "img")
    res = gen(tmp_path, conn, make_shots(1), gw, backend)  # shot_1 = (s1, p1, w1)
    assert res.reused == [] and len(backend.submitted) == 1


@pytest.mark.parametrize("resp", [V2_CHARACTER_DIFF, V2_CHARACTER_UNSURE], ids=["khac", "khong_chac"])
def test_PIPE_B_01_character_mismatch_flags_review(
    tmp_path: Path, fake_cfg: dict[str, Any], resp: dict[str, Any]
) -> None:
    conn, _ = seed_b(tmp_path)
    gw, _ = v2_gateway(fake_cfg, conn, [resp], qualified=True)
    res = gen(tmp_path, conn, make_shots(1), gw)
    (a,) = res.accepted
    assert a.review is True and "character_review" in a.flags
    meta = json.loads(
        conn.execute("SELECT metadata_json FROM media_assets WHERE asset_id = ?", (a.asset_id,)).fetchone()[0]
    )
    assert meta["review_status"] == "review"


# ---------------------------------------------------------------- PIPE-B-02: product fidelity


def test_PIPE_B_02_fidelity_failure_regenerates_then_accepts(tmp_path: Path, fake_cfg: dict[str, Any]) -> None:
    conn, _ = seed_b(tmp_path)
    gw, fake = v2_gateway(fake_cfg, conn, [V2_FIDELITY_BAD, V2_OK], qualified=True)
    backend = FakeImageBackend(tmp_path / "img")
    res = gen(tmp_path, conn, make_shots(1), gw, backend)
    assert len(res.accepted) == 1 and res.dropped == []
    assert len(backend.submitted) == 2 and res.requests_made == 2
    seeds = [r.seed for r in backend.submitted]
    assert seeds[0] != seeds[1]  # tạo lại bằng seed mới
    assert v2_calls(fake) == 2
    # chi phí thật tính cả lần tạo lại (2 ảnh × giá thật = 1.840đ); ước tính 1 ảnh = 1.196đ → lệch 54% > 30% → cảnh báo
    assert res.est_cost_vnd == pytest.approx(ONE_IMAGE, abs=1.0)
    assert res.actual_cost_vnd == pytest.approx(2 * RAW_IMAGE, abs=1.0)  # 2 ảnh đã tạo, giá thật không có hệ số 1,3
    assert res.warnings


def test_PIPE_B_02_fidelity_failure_after_regen_is_dropped(tmp_path: Path, fake_cfg: dict[str, Any]) -> None:
    conn, _ = seed_b(tmp_path)
    gw, _ = v2_gateway(fake_cfg, conn, [V2_FIDELITY_BAD], qualified=True)
    backend = FakeImageBackend(tmp_path / "img")
    res = gen(tmp_path, conn, make_shots(1), gw, backend)
    assert res.accepted == []
    assert res.dropped == [{"shot_id": "shot_1", "reason": "fidelity"}]
    assert len(backend.submitted) == 2  # max_regen_per_image = 1
    assert conn.execute("SELECT COUNT(*) FROM media_assets WHERE asset_type = 'ai_image'").fetchone()[0] == 0


def test_PIPE_B_02_no_regen_means_single_attempt(tmp_path: Path, fake_cfg: dict[str, Any]) -> None:
    conn, _ = seed_b(tmp_path)
    gw, _ = v2_gateway(fake_cfg, conn, [V2_FIDELITY_BAD], qualified=True)
    backend = FakeImageBackend(tmp_path / "img")
    res = gen(tmp_path, conn, make_shots(1), gw, backend, cfg={**cfg_b(), "max_regen_per_image": 0})
    assert len(backend.submitted) == 1 and res.dropped[0]["reason"] == "fidelity"


# ---------------------------------------------------------------- G-7 (mục 7.5) và V2 chưa qualified (11.10 điểm 5)


def test_G7_violation_blocks_image_after_regen(tmp_path: Path, fake_cfg: dict[str, Any]) -> None:
    conn, _ = seed_b(tmp_path)
    gw, _ = v2_gateway(fake_cfg, conn, [V2_G7_VIOLATION], qualified=True)
    res = gen(tmp_path, conn, make_shots(1), gw)
    assert res.accepted == []
    assert res.dropped == [{"shot_id": "shot_1", "reason": "g7_violation"}]


def test_G7_violation_then_clean_regen_is_accepted(tmp_path: Path, fake_cfg: dict[str, Any]) -> None:
    conn, _ = seed_b(tmp_path)
    gw, _ = v2_gateway(fake_cfg, conn, [V2_G7_VIOLATION, V2_OK], qualified=True)
    res = gen(tmp_path, conn, make_shots(1), gw)
    assert len(res.accepted) == 1 and res.dropped == []


def test_G7_suspect_flags_g7_review(tmp_path: Path, fake_cfg: dict[str, Any]) -> None:
    conn, _ = seed_b(tmp_path)
    gw, _ = v2_gateway(fake_cfg, conn, [V2_G7_SUSPECT], qualified=True)
    res = gen(tmp_path, conn, make_shots(1), gw)
    (a,) = res.accepted
    assert a.review is True and "g7_review" in a.flags


def test_G7_unqualified_v2_forces_review_on_every_image(tmp_path: Path, fake_cfg: dict[str, Any]) -> None:
    conn, _ = seed_b(tmp_path)
    gw, _ = v2_gateway(fake_cfg, conn, [V2_OK], qualified=False)
    assert gw.effective_status("V2") == "trial"
    res = gen(tmp_path, conn, make_shots(2), gw)
    assert len(res.accepted) == 2
    for a in res.accepted:
        assert a.review is True and {"v2_unqualified", "g7_review"} <= set(a.flags)


def test_G7_no_gateway_forces_review(tmp_path: Path) -> None:
    conn, _ = seed_b(tmp_path)
    res = gen(tmp_path, conn, make_shots(1), None)
    (a,) = res.accepted
    assert a.review is True and {"v2_unqualified", "g7_review"} <= set(a.flags)


def test_G7_v2_failed_flags_v2_failed(tmp_path: Path, fake_cfg: dict[str, Any]) -> None:
    conn, _ = seed_b(tmp_path)
    # phản hồi không đúng schema → gateway trả output None (status failed)
    gw, _ = v2_gateway(fake_cfg, conn, [{"khong_hop_le": True}], qualified=True)
    res = gen(tmp_path, conn, make_shots(1), gw)
    (a,) = res.accepted
    assert a.review is True and {"v2_failed", "g7_review"} <= set(a.flags)


def test_V2_output_schema_validates() -> None:
    out = V2Output.model_validate(V2_OK)
    assert out.g7_violations == [] and out.character_match == "dong_nhat"
    with pytest.raises(ValueError):
        V2Output.model_validate({**V2_OK, "character_match": "la"})
    with pytest.raises(ValueError):
        V2Output.model_validate({**V2_OK, "confidence": 1.5})


# ---------------------------------------------------------------- tạo ảnh lỗi, poll


def test_PIPE_B_01_generation_error_is_dropped(tmp_path: Path, fake_cfg: dict[str, Any]) -> None:
    conn, _ = seed_b(tmp_path)
    gw, fake = v2_gateway(fake_cfg, conn, [V2_OK], qualified=True)

    class FailAll(FakeImageBackend):
        def collect(self, job_id: str) -> Any:
            status = super().collect(job_id)
            for r in status.results:
                r.status, r.path, r.error = "error", None, "lỗi giả"
            return status

    res = gen(tmp_path, conn, make_shots(2), gw, FailAll(tmp_path / "img"))
    assert res.accepted == []
    assert {d["reason"] for d in res.dropped} == {"generation_error"}
    assert {d["shot_id"] for d in res.dropped} == {"shot_1", "shot_2"}
    assert v2_calls(fake) == 0  # ảnh lỗi không đi qua V2


def test_PIPE_B_01_polls_until_done(tmp_path: Path, fake_cfg: dict[str, Any]) -> None:
    conn, _ = seed_b(tmp_path)
    gw, _ = v2_gateway(fake_cfg, conn, [V2_OK], qualified=True)
    sleeps: list[float] = []
    backend = FakeImageBackend(tmp_path / "img", pending_polls=2)
    res = gen(tmp_path, conn, make_shots(1), gw, backend, sleep=sleeps.append)
    assert len(res.accepted) == 1
    assert len(sleeps) == 2  # chờ sau mỗi lần pending


def test_PIPE_B_01_poll_timeout_raises(tmp_path: Path, fake_cfg: dict[str, Any]) -> None:
    conn, _ = seed_b(tmp_path)
    gw, _ = v2_gateway(fake_cfg, conn, [V2_OK], qualified=True)
    clock = {"t": 0.0}

    def fake_sleep(s: float) -> None:
        clock["t"] += 10.0  # mỗi lần chờ tốn 10 giây giả; poll_timeout_sec = 5

    backend = FakeImageBackend(tmp_path / "img", pending_polls=10**6)
    cfg = {**cfg_b(), "poll_interval_sec": 1}
    with pytest.raises(TimeoutError):
        gen(tmp_path, conn, make_shots(1), gw, backend, cfg=cfg, sleep=fake_sleep)


# ---------------------------------------------------------------- run_pipeline_b


def plan_input() -> dict[str, Any]:
    import copy

    return {
        "genome_id": "g_t8_run",
        "variant_code": "V_T8_RUN",
        "product_id": PILOT_PRODUCT,
        "blueprint_ids": ["bp_t8"],
        "title_internal": "so lanh pipeline b",
        "music_mood": "upbeat",
        "slots": copy.deepcopy(PLAN_SLOTS),
    }


def run_b(tmp_path: Path, conn: Any, gateway: Any, **over: Any) -> dict[str, Any]:
    kwargs: dict[str, Any] = {
        "plan_input": plan_input(),
        "shots": make_shots(3),
        "character_id": CHARACTER_ID,
        "backend": FakeImageBackend(tmp_path / "img"),
        "gateway": gateway,
        "tts": FakeTTSBackend(tmp_path / "tts"),
        "voice_id": "voice-test",
        "out_root": tmp_path / "runs",
        "cfg_b": cfg_b(),
        "cfg": prod_cfg(),
        "styles": small_style(),
        "cost_cfg": cost_cfg(),
        "include_review": True,
        "has_footage": False,
        "now": NOW,
        "sleep": lambda _s: None,
    }
    kwargs.update(over)
    return run_pipeline_b(conn, **kwargs)


def test_PIPE_B_01_run_end_to_end_qualified_v2_complete(tmp_path: Path, fake_cfg: dict[str, Any]) -> None:
    conn, _ = seed_b(tmp_path)
    gw, _ = v2_gateway(fake_cfg, conn, [V2_OK], qualified=True)
    res = run_b(tmp_path, conn, gw)
    assert res["status"] == "complete", res
    assert res["aigc_label_required"] is True
    assert len(res["images"].accepted) == 3
    run_dir = Path(res["run_dir"])
    # render ra mp4 đúng profile (mục 15.3)
    final = run_dir / "final.mp4"
    assert final.is_file()
    v = stream_of(final, "video")
    assert (v["codec_name"], v["width"], v["height"], v["pix_fmt"]) == ("h264", 360, 640, "yuv420p")
    assert stream_of(final, "audio")["codec_name"] == "aac"
    # edit_plan: gắn nhãn AIGC (mục 13.5)
    plan = json.loads((run_dir / "edit_plan.json").read_text(encoding="utf-8"))
    assert plan["pipeline_type"] == "ai_character"
    assert plan["aigc_status"] == "substantial" and plan["disclosure_required"] is True
    # manifest có aigc_label_required (QA phải chặn xuất bản khi thiếu nhãn)
    manifest = json.loads((run_dir / "run_manifest.json").read_text(encoding="utf-8"))
    assert manifest["aigc_label_required"] is True
    assert manifest["pipeline_type"] == "ai_character"
    # motion clip được đăng ký cho từng ảnh, role_tags = role của shot
    rows = conn.execute("SELECT role_tags_json FROM clips").fetchall()
    assert sorted(json.loads(r[0])[0] for r in rows) == ["cta_product", "demo_action", "hook_visual"]


def test_PIPE_B_01_run_with_flagged_images_needs_review(tmp_path: Path, fake_cfg: dict[str, Any]) -> None:
    conn, _ = seed_b(tmp_path)
    gw, _ = v2_gateway(fake_cfg, conn, [V2_G7_SUSPECT], qualified=True)
    res = run_b(tmp_path, conn, gw)
    assert res["status"] == "needs_review", res
    assert res["aigc_label_required"] is True


def test_PIPE_B_01_run_unqualified_v2_never_complete(tmp_path: Path, fake_cfg: dict[str, Any]) -> None:
    conn, _ = seed_b(tmp_path)
    gw, _ = v2_gateway(fake_cfg, conn, [V2_OK], qualified=False)
    res = run_b(tmp_path, conn, gw)
    assert res["status"] == "needs_review"


def test_PIPE_B_01_run_review_images_blocked_when_review_excluded(tmp_path: Path, fake_cfg: dict[str, Any]) -> None:
    """include_review False: Pipeline A chặn clip đang chờ duyệt → không được "complete", không có final.mp4."""
    conn, _ = seed_b(tmp_path)
    gw, _ = v2_gateway(fake_cfg, conn, [V2_G7_SUSPECT], qualified=True)
    res = run_b(tmp_path, conn, gw, include_review=False)
    assert res["status"] != "complete"
    assert not (Path(res["run_dir"]) / "final.mp4").exists()


def test_PIPE_B_02_run_dropped_images_leave_slot_blocked(tmp_path: Path, fake_cfg: dict[str, Any]) -> None:
    conn, _ = seed_b(tmp_path)
    gw, _ = v2_gateway(fake_cfg, conn, [V2_FIDELITY_BAD], qualified=True)
    res = run_b(tmp_path, conn, gw)
    assert res["status"] == "blocked", res
    assert len(res["images"].dropped) == 3
    assert conn.execute("SELECT COUNT(*) FROM clips").fetchone()[0] == 0  # ảnh bị loại không có clip
    assert not (Path(res["run_dir"]) / "final.mp4").exists()


def test_COST_01_run_cancelled_without_calling_backend_or_tts(tmp_path: Path, fake_cfg: dict[str, Any]) -> None:
    conn, _ = seed_b(tmp_path)
    gw, fake = v2_gateway(fake_cfg, conn, [V2_OK], qualified=True)
    cfg = cost_cfg()
    cfg["cost_cap_vnd_per_video"] = 500  # 1 ảnh = 1.196đ vượt trần; thư viện trống → HUY
    backend = FakeImageBackend(tmp_path / "img")
    tts = FakeTTSBackend(tmp_path / "tts")
    res = run_b(tmp_path, conn, gw, cost_cfg=cfg, backend=backend, tts=tts)
    assert res["status"] == "cancelled" and res["label"] == "HUY" and res["reason"] == "cost_cap"
    assert backend.submitted == [] and tts.calls == [] and v2_calls(fake) == 0


def test_COST_01_run_switches_to_pipeline_a_when_footage(tmp_path: Path, fake_cfg: dict[str, Any]) -> None:
    conn, _ = seed_b(tmp_path)
    gw, _ = v2_gateway(fake_cfg, conn, [V2_OK], qualified=True)
    cfg = cost_cfg()
    cfg["cost_cap_vnd_per_video"] = 500
    backend = FakeImageBackend(tmp_path / "img")
    res = run_b(tmp_path, conn, gw, cost_cfg=cfg, backend=backend, has_footage=True)
    assert res["status"] == "switch_pipeline_a"
    assert backend.submitted == []


def test_COST_01_run_unapproved_character_raises(tmp_path: Path, fake_cfg: dict[str, Any]) -> None:
    conn, _ = seed_b(tmp_path, approve=False)
    gw, _ = v2_gateway(fake_cfg, conn, [V2_OK], qualified=True)
    backend = FakeImageBackend(tmp_path / "img")
    with pytest.raises(CharacterNotApproved):
        run_b(tmp_path, conn, gw, backend=backend)
    assert backend.submitted == []
