"""Helper dùng chung cho test T9 (Director, Writer, Validator, Guard, Critic, nhãn, trần chi phí, duyệt theo mẫu).

Hợp đồng giao diện: xem thư mục scratchpad của phiên (t9_contract.md). Mọi dữ liệu ở đây là DỮ LIỆU GIẢ (D-034):
phản hồi model ghi vào thư mục của provider `fake` (tmp_path, mỗi file có `_note`); media sinh trong tmp_path
bằng ffmpeg lavfi; không gọi mạng, không gọi model thật. Dùng lại `tests/t7_helpers.py` và `tests/t8_helpers.py`
(không sửa). File này không import module T9 chưa có, để lỗi import nằm ở file test.

Khóa cấu hình GIẢ ĐỊNH (cfg["director"], cfg["writer"], cfg["guards"], cfg["critic"], cfg["repair"]) được dựng ở
`t9_cfg()`; nếu code dùng tên khác thì sửa ở một chỗ này.
"""

from __future__ import annotations

import copy
import json
import sqlite3
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from src.analysis.blueprint_schema import Blueprint
from src.core.schemas import EvalProfile
from src.evaluation.j8b import persist_profile
from src.evaluation.profile import build_eval_profile
from tests.t7_helpers import (
    PILOT_PRODUCT,
    insert_claim,
    make_gateway,
    prod_cfg,
    seed_pipeline_db,
    write_fake,
)

__all__ = [
    "BODY_TXT",
    "BP_ID",
    "CTA_TXT",
    "HOOK_TXT",
    "OVER_TXT",
    "PILOT_PRODUCT",
    "REPAIR_TXT",
    "UNDER_TXT",
    "CountingTTS",
    "blueprint_obj",
    "call_vars",
    "calls_of",
    "grade_inputs",
    "guard_verdict",
    "insert_genome",
    "insert_run",
    "install_fakes",
    "l6_response",
    "l7_response",
    "l8_response",
    "own_profile",
    "persona",
    "seed_t9",
    "store_blueprint",
    "t9_cfg",
    "team_cfg",
    "use_json_prompts",
]

BP_ID = "bp_t9"
NOTE = "DỮ LIỆU GIẢ cho test T9 (D-034); không phải phản hồi model thật."

# Lời thoại thử: mỗi câu đúng 11 âm tiết (đếm tay, không có chữ số nên không phụ thuộc cách đọc số).
# Khoảng ngân sách theo configs/production.yaml speech.syllables_per_sec {3.5; 5.2}:
#   slot 3,0 giây → [10,5; 15,6]; 2,5 giây → [8,75; 13,0]. 11 âm tiết nằm trong cả hai khoảng.
HOOK_TXT = "Điện thoại nóng ran khi chơi game thì sao đây nhỉ"  # 11
BODY_TXT = "Pin dùng được cả ngày thoải mái luôn nhé bạn ơi"  # 11
CTA_TXT = "Chạm vào giỏ hàng góc dưới để rinh về nhé bạn"  # 11
REPAIR_TXT = "Pin dùng thoải mái cả ngày dài luôn đó bạn ơi"  # 11
UNDER_TXT = "Mua ngay"  # 2 âm tiết < 10,5 (slot 3 giây)
OVER_TXT = f"{HOOK_TXT} {BODY_TXT}"  # 22 âm tiết > 15,6 (slot 3 giây)


# ---------------------------------------------------------------- cấu hình


def t9_cfg() -> dict[str, Any]:
    """production.yaml (qua `prod_cfg`) cộng các khối GIẢ ĐỊNH của T9 (khóa chưa có trong configs/)."""
    cfg = prod_cfg()
    cfg["director"] = {"body_roles": ["demo_action", "closeup_detail"]}
    cfg["writer"] = {"max_rewrites": 2}
    cfg["guards"] = {
        "sensitive_claim_types": ["cong_dung", "ket_qua"],
        "absolute_phrases": ["tuyệt đối an toàn", "cam kết 100%"],  # G-3: claim tuyệt đối
        "self_use_phrases": ["mình đã dùng", "tôi đã dùng"],  # G-5: tự xưng đã dùng
        "price_phrases": ["giá chỉ còn", "tặng kèm quà", "vòng quay may mắn"],  # G-6: giá, quà may rủi
    }
    cfg["critic"] = {"weights": {"alignment": 0.55, "naturalness": 0.45}, "tech_ok_min": 7, "max_frames": 6}
    cfg["repair"] = {"max_rounds": 2}
    return cfg


def team_cfg(pct: float = 10) -> dict[str, Any]:
    """configs/team.yaml thu nhỏ: `id` và `name` giống nhau để không phụ thuộc cách khớp tên người duyệt."""
    return {
        "members": [
            {"id": "dung", "name": "dung", "roles": ["reviewer", "operator"]},
            {"id": "phong", "name": "phong", "roles": []},
        ],
        "approval": {
            "blueprint": 100,
            "first_video_per_blueprint": 100,
            "random_sample_pct": pct,
            "special_category_pct": 100,
        },
    }


def persona() -> dict[str, Any]:
    return {"persona_id": "default", "style": "tự nhiên", "address": "mình - bạn", "voice_id": "voice-test"}


def own_profile(
    status: str = "preset", preset: str = "dien_tu", gates: list[str] | None = None, profile_id: str = "t9_prof"
) -> EvalProfile:
    """Hồ sơ đánh giá của video tự làm. Mặc định chỉ giữ bốn cổng G-3, G-5, G-6, G-7 mà `GuardVerdict` cấp
    (nguồn phán quyết G-1, G-2, G-4 và cổng ngành cho video tự làm chưa có trong hợp đồng; D-044 coi
    `unverified` là trượt nên phải thu gọn để các test nhãn không HUY vì lý do khác)."""
    p = build_eval_profile(preset, profile_id=profile_id, status=status)  # type: ignore[arg-type]
    return p.model_copy(update={"gates": gates if gates is not None else ["G-3", "G-5", "G-6", "G-7"]})


# ---------------------------------------------------------------- blueprint


def blueprint_obj(
    *, review: str = "approved", sequence: list[str] | None = None, product_id: str = PILOT_PRODUCT, **patch: Any
) -> Blueprint:
    """Blueprint one_to_one hợp lệ. `claims_excluded` theo dạng thật của blueprint_builder (tom_luoc, claim_type)."""
    data: dict[str, Any] = {
        "format_family": "demo_dung_thu",
        "recommended_pipeline": "real_footage",
        "hook": {
            "pattern": "neu_van_de",
            "purpose": "nêu vấn đề máy nóng rồi lộ sản phẩm",
            "target_duration_sec": [1.5, 3.0],
            "spoken_hook_required": True,
        },
        "body": {
            "sequence": sequence or ["lap_san_pham"],
            "proof_requirements": ["thao tác kẹp quạt vào lưng máy"],
            "objection_targets": [],
        },
        "voiceover": {"style": "casual_review", "tone": "tu_nhien", "speech_density": "medium"},
        "pacing": {"target_asl_sec": [2.0, 4.0], "cut_density": "medium"},
        "cta": {"type": "truc_tiep", "placement": "final_segment"},
        "transfer_notes": ["giữ nhịp mở bằng vấn đề"],
        "do_not_copy": ["lời thoại gốc"],
        "confidence": 0.8,
        "blueprint_id": BP_ID,
        "product_id": product_id,
        "blueprint_mode": "one_to_one",
        "source_video_ids": ["7691614911352343815"],
        "source_eval": [
            {
                "video_id": "7691614911352343815",
                "eval_label": "MAU_HOC",
                "trend_label": "NONE",
                "cqi": 0.8,
                "profile_id": "t9_prof",
                "profile_version": "1.0.0",
                "paid_reference": False,
                "strong_criteria": ["C-1"],
            }
        ],
        "target_criteria": [
            {"id": "C-1", "weight": 5.0, "how_to_reach_level_2": "nêu đúng một thông số đã xác minh"},
            {"id": "A-4", "weight": 3.0, "how_to_reach_level_2": None},
        ],
        "claims_excluded": [{"tom_luoc": "giảm giá sốc hôm nay", "claim_type": "gia", "reason": "unverified_g3"}],
        "review_status": review,
    }
    data.update(patch)
    return Blueprint.model_validate(data)


def store_blueprint(conn: sqlite3.Connection, bp: Blueprint) -> None:
    conn.execute(
        "INSERT INTO creative_blueprints (blueprint_id, product_id, format_family, recommended_pipeline, "
        "source_video_ids_json, blueprint_mode, blueprint_json) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            bp.blueprint_id,
            bp.product_id,
            bp.format_family,
            bp.recommended_pipeline,
            json.dumps(bp.source_video_ids),
            bp.blueprint_mode,
            bp.model_dump_json(),
        ),
    )
    conn.commit()


# ---------------------------------------------------------------- DB


def seed_t9(
    tmp_path: Path, *, approved: bool = True, db_path: str | Path = ":memory:", profile: EvalProfile | None = None
) -> sqlite3.Connection:
    """DB của `seed_pipeline_db` (sản phẩm, claim c_pin thông số đã xác minh, 4 clip footage owned) thêm:
    - claim c_gia (loại `gia`, verified; bị loại vì trùng loại trong claims_excluded của blueprint),
    - c_unver (chưa xác minh), c_expired (hết hạn), c_cd (công dụng, verified, thiếu bằng chứng),
      c_cd_ev (công dụng, verified, có evidence_path);
    - mô tả hành động cho clip; hồ sơ đánh giá (cho khóa ngoại video_evals); blueprint đã lưu."""
    conn, _ = seed_pipeline_db(tmp_path, db_path)
    insert_claim(conn, "c_gia", claim_type="gia", value="freeship toàn quốc")
    insert_claim(conn, "c_unver", status="unverified", value="pin 9000mAh")
    insert_claim(conn, "c_expired", expires_at="2026-01-01 00:00:00", value="pin 6000mAh")
    insert_claim(conn, "c_cd", claim_type="cong_dung", value="làm mát máy nhanh")
    insert_claim(conn, "c_cd_ev", claim_type="cong_dung", value="giảm nóng khi chơi game")
    conn.execute("UPDATE product_claims SET evidence_path = 'evidence/cd.png' WHERE claim_id = 'c_cd_ev'")
    actions = {
        "c_hook": "Cầm điện thoại nóng ran khi chơi game",
        "c_demo": "Tay gắn sò lạnh vào lưng điện thoại",
        "c_demo_b": "Cận cảnh sò lạnh bám chắc lưng máy",
        "c_cta": "Màn hình giỏ hàng sản phẩm",
    }
    for cid, act in actions.items():
        conn.execute("UPDATE clips SET action_vi = ? WHERE clip_id = ?", (act, cid))
    conn.commit()
    persist_profile(conn, profile or own_profile())
    store_blueprint(conn, blueprint_obj(review="approved" if approved else "pending"))
    return conn


def insert_genome(
    conn: sqlite3.Connection, genome_id: str, *, seeds: list[str] | None = None, product_id: str = PILOT_PRODUCT
) -> None:
    conn.execute(
        "INSERT OR IGNORE INTO creative_genomes (genome_id, product_id, pipeline_type, generation, "
        "seed_blueprint_ids_json, genes_json, operation, status) "
        "VALUES (?, ?, 'real_footage', 1, ?, ?, 'seed', 'planned')",
        (genome_id, product_id, json.dumps(seeds if seeds is not None else [BP_ID]), json.dumps({"_note": NOTE})),
    )
    conn.commit()


def insert_run(
    conn: sqlite3.Connection,
    variant_code: str,
    *,
    genome_id: str | None = None,
    seeds: list[str] | None = None,
    label: str | None = "DANG",
    created_at: str = "2026-12-10 10:00:00",
    review_status: str | None = None,
    approved_by: str | None = None,
) -> str:
    """production_runs của `variant_code` (và genome seed theo `seeds`). Trả run_id."""
    genome_id = genome_id or f"g_{variant_code}"
    insert_genome(conn, genome_id, seeds=seeds)
    run_id = f"run_{variant_code}"
    conn.execute(
        "INSERT INTO production_runs (run_id, genome_id, variant_code, product_id, pre_publish_label, created_at, "
        "review_status, approved_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (run_id, genome_id, variant_code, PILOT_PRODUCT, label, created_at, review_status, approved_by),
    )
    conn.commit()
    return run_id


# ---------------------------------------------------------------- phản hồi model giả


def l6_response(choices: dict[int, str]) -> dict[str, Any]:
    """Phản hồi L6 giả: mỗi slot chọn một clip (khóa `slots[*].slot_id, clip_id, visual_action`; GIẢ ĐỊNH)."""
    return {
        "slots": [
            {"slot_id": sid, "clip_id": cid, "visual_action": f"hành động của {cid}"}
            for sid, cid in sorted(choices.items())
        ]
    }


def l7_response(texts: dict[int, str], refs: dict[int, list[str]] | None = None) -> dict[str, Any]:
    refs = refs or {}
    return {
        "slots": [
            {"slot_id": sid, "voiceover_vi": txt, "claim_refs": refs.get(sid, []), "caption_highlight": None}
            for sid, txt in sorted(texts.items())
        ]
    }


DEFAULT_L7 = l7_response({1: HOOK_TXT, 2: BODY_TXT, 3: CTA_TXT}, {2: ["c_pin"]})
DEFAULT_L6 = l6_response({1: "c_hook", 2: "c_demo", 3: "c_cta"})
L10_OK: dict[str, Any] = {"violations": [], "review_required": False}


def l8_response(
    profile: EvalProfile,
    *,
    a: int | None = 2,
    c: int | None = 2,
    align: float = 8.0,
    nat: float = 8.0,
    weak: list[int] | None = None,
    g7_suspect: bool = False,
) -> dict[str, Any]:
    """Phản hồi L8 giả: mọi tiêu chí nhóm A có điểm `a`, nhóm C có điểm `c` (đều nhau nên CQI tính tay được:
    A = a/2, C = c/2, CQI = α·A + (1−α)·C với α = `profile.alpha`)."""
    crit = {
        cr.id: {
            "score": a if cr.group == "A" else c,
            "evidence": f"0–2s: mô tả bằng lời của mình cho tiêu chí {cr.id}",
        }
        for cr in profile.criteria
    }
    return {
        "criteria": crit,
        "visual_audio_alignment": align,
        "naturalness_pacing": nat,
        "weak_slots": weak or [],
        "g7_suspect": g7_suspect,
    }


def use_json_prompts(cfg: dict[str, Any], tasks: tuple[str, ...] = ("L6", "L7", "L8", "L9", "L10")) -> None:
    """Đặt `prompt = None` để prompt gửi provider là JSON của biến (test đọc lại bằng `call_vars`)."""
    for t in tasks:
        cfg["tasks"][t]["prompt"] = None


def install_fakes(
    fake_cfg: dict[str, Any],
    conn: sqlite3.Connection,
    *,
    l6: list[Any] | None = None,
    l7: list[Any] | None = None,
    l8: list[Any] | None = None,
    l9: list[Any] | None = None,
    l10: list[Any] | None = None,
) -> tuple[Any, Any]:
    """Ghi phản hồi giả và dựng gateway `fake`. Mỗi tác vụ nhận danh sách phản hồi TUẦN TỰ (lệnh gọi thứ n lấy
    phần tử n; hết thì lặp phần tử cuối). Trả (gateway, fake_provider)."""
    use_json_prompts(fake_cfg)
    defaults: dict[str, list[Any]] = {
        "L6": l6 or [DEFAULT_L6],
        "L7": l7 or [DEFAULT_L7],
        "L8": l8 or [l8_response(own_profile())],
        "L9": l9 or [{"slot": {"slot_id": 2, "voiceover_vi": REPAIR_TXT, "claim_refs": ["c_pin"]}}],
        "L10": l10 or [L10_OK],
    }
    for task, responses in defaults.items():
        write_fake(fake_cfg, task, "default", responses)
    write_fake(fake_cfg, "S1", "default", [{"segments": [{"start": 0.0, "end": 2.0, "text": "gắn sò lạnh"}]}])
    return make_gateway(fake_cfg, conn)


def calls_of(fake: Any, task_id: str) -> list[Any]:
    return [c for c in fake.calls if c.task_id == task_id]


def call_vars(fake: Any, task_id: str, n: int = -1) -> dict[str, Any]:
    """Biến gửi vào lệnh gọi thứ n của tác vụ (prompt = JSON biến khi `use_json_prompts`)."""
    out: dict[str, Any] = json.loads(calls_of(fake, task_id)[n].prompt)
    return out


# ---------------------------------------------------------------- guard, chấm


def guard_verdict(
    profile: EvalProfile, overrides: dict[str, str] | None = None, *, review_required: bool = False
) -> Any:
    """GuardVerdict giả: mọi cổng của hồ sơ `pass`, trừ `overrides`. Import trong hàm để lỗi import nằm ở test."""
    from src.production.guards import GuardVerdict

    gates = {g: "pass" for g in profile.gates} | (overrides or {})
    blocked = "fail" in gates.values()
    return GuardVerdict(gates=gates, violations=[], review_required=review_required, reasons=[], blocked=blocked)


def grade_inputs(
    conn: sqlite3.Connection,
    tmp_path: Path,
    *,
    genome_id: str = "g_t9_grade",
    run: bool = False,
) -> dict[str, Any]:
    """kwargs chung cho `grade_own_video` (không gồm profile, guard, gateway, cfg, eval_cfg).

    Có sẵn genome trong DB, một video mp4 nhỏ trong tmp_path và edit_plan 3 slot. `run=True` thêm production_runs."""
    from tests.t7_helpers import edit_plan_dict, make_video

    insert_genome(conn, genome_id)
    run_id = insert_run(conn, "V_T9_GRADE", genome_id=genome_id, label=None) if run else None
    video = make_video(tmp_path / "grade" / "final.mp4", seconds=2.0, size=(180, 320))
    specs = [
        {"clip_id": "c_hook", "text": HOOK_TXT},
        {"clip_id": "c_demo", "text": BODY_TXT, "claims": ["c_pin"]},
        {"clip_id": "c_cta", "text": CTA_TXT},
    ]
    plan = edit_plan_dict(specs, genome_id=genome_id)
    return {"genome_id": genome_id, "production_run_id": run_id, "video_path": video, "edit_plan": plan}


class CountingTTS:
    """TTS giả đếm số lần gọi (bọc FakeTTSBackend) để kiểm "không gọi TTS khi bị chặn/hủy"."""

    def __init__(self, out_dir: Path) -> None:
        from src.adapters.tts_backend import FakeTTSBackend

        self.inner = FakeTTSBackend(out_dir)
        self.model_version = "fake"

    @property
    def calls(self) -> list[str]:
        return self.inner.calls

    def synthesize(self, text: str, voice_id: str, style: str | None = None) -> str:
        return self.inner.synthesize(text, voice_id, style)


def clone(obj: Any) -> Any:
    return copy.deepcopy(obj)


def ns(**kw: Any) -> SimpleNamespace:
    return SimpleNamespace(**kw)
