"""T9 Policy Guard và Claim Guard (L10; đặc tả mục 11.6, 7.5, 7.8; LLM-02, EVAL-01).

Lớp tất định (claim_ref, cụm từ khóa, cổng ngành TPBVSK) chạy trước; lớp ngữ nghĩa L10 qua Model Gateway
(provider `fake`, phản hồi giả D-034). Tên khóa danh sách cụm trong cfg["guards"] là GIẢ ĐỊNH (xem t9_cfg).
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

import pytest

from src.evaluation.profile import load_preset
from src.production.guards import GuardVerdict, L10Output, L10Violation, run_text_guards
from tests.t7_helpers import NOW
from tests.t9_helpers import BODY_TXT, CTA_TXT, HOOK_TXT, install_fakes, own_profile, seed_t9, t9_cfg

PRODUCT = "1737346155651237176"


@pytest.fixture
def conn(tmp_path: Path) -> sqlite3.Connection:
    return seed_t9(tmp_path)


def slots(
    texts: tuple[str, str, str] = (HOOK_TXT, BODY_TXT, CTA_TXT), refs: list[str] | None = None
) -> list[dict[str, Any]]:
    return [
        {"slot_id": 1, "voiceover_vi": texts[0], "claim_refs": []},
        {"slot_id": 2, "voiceover_vi": texts[1], "claim_refs": refs if refs is not None else ["c_pin"]},
        {"slot_id": 3, "voiceover_vi": texts[2], "claim_refs": []},
    ]


def guard(
    conn: sqlite3.Connection,
    fake_cfg: dict[str, Any],
    *,
    texts: tuple[str, str, str] = (HOOK_TXT, BODY_TXT, CTA_TXT),
    refs: list[str] | None = None,
    l10: list[Any] | None = None,
    profile: Any = None,
    no_gateway: bool = False,
) -> tuple[GuardVerdict, Any]:
    gw, fake = install_fakes(fake_cfg, conn, l10=l10)
    used = refs if refs is not None else ["c_pin"]
    verdict = run_text_guards(
        conn,
        product_id=PRODUCT,
        slots=slots(texts, refs),
        claim_ids_used=used,
        profile=profile or own_profile(),
        gateway=None if no_gateway else gw,
        cfg=t9_cfg(),
        now=NOW,
    )
    return verdict, fake


# ---------------------------------------------------------------- claim grounding (LLM-02)


def test_LLM_02_verified_claim_with_source_passes(conn: sqlite3.Connection, fake_cfg: dict[str, Any]) -> None:
    v, _ = guard(conn, fake_cfg)
    assert v.gates["G-3"] == "pass" and v.blocked is False
    assert v.violations == [] and v.review_required is False


@pytest.mark.parametrize("ref", ["c_ma_gia", "c_unver", "c_expired"])
def test_LLM_02_claim_without_source_is_blocked(conn: sqlite3.Connection, fake_cfg: dict[str, Any], ref: str) -> None:
    """Không có trong product_claims, chưa verified, hoặc hết hạn → G-3 fail và chặn."""
    v, _ = guard(conn, fake_cfg, refs=[ref])
    assert v.gates["G-3"] == "fail"
    assert v.blocked is True


def test_LLM_02_sensitive_claim_without_evidence_needs_review_not_block(
    conn: sqlite3.Connection, fake_cfg: dict[str, Any]
) -> None:
    """c_cd: công dụng (loại nhạy cảm theo cfg) đã verified nhưng thiếu evidence_path và source_url → review."""
    v, _ = guard(conn, fake_cfg, refs=["c_cd"])
    assert v.review_required is True and "claim_evidence_missing" in v.reasons
    assert v.gates["G-3"] == "pass" and v.blocked is False


def test_LLM_02_sensitive_claim_with_evidence_is_clean(conn: sqlite3.Connection, fake_cfg: dict[str, Any]) -> None:
    v, _ = guard(conn, fake_cfg, refs=["c_cd_ev"])
    assert "claim_evidence_missing" not in v.reasons and v.review_required is False


def test_LLM_02_non_sensitive_claim_without_evidence_is_clean(
    conn: sqlite3.Connection, fake_cfg: dict[str, Any]
) -> None:
    """c_pin loại thong_so không thuộc sensitive_claim_types nên thiếu bằng chứng không bắt review."""
    conn.execute("UPDATE product_claims SET evidence_path = NULL, source_url = NULL WHERE claim_id = 'c_pin'")
    conn.commit()
    v, _ = guard(conn, fake_cfg)
    assert v.review_required is False and "claim_evidence_missing" not in v.reasons


# ---------------------------------------------------------------- cụm từ khóa (G-3, G-5, G-6)


def test_EVAL_01_absolute_phrase_fails_g3(conn: sqlite3.Connection, fake_cfg: dict[str, Any]) -> None:
    v, _ = guard(conn, fake_cfg, texts=(HOOK_TXT, "Sản phẩm này tuyệt đối an toàn cho máy bạn nhé", CTA_TXT))
    assert v.gates["G-3"] == "fail" and v.blocked is True


def test_EVAL_01_self_use_phrase_fails_g5(conn: sqlite3.Connection, fake_cfg: dict[str, Any]) -> None:
    v, _ = guard(conn, fake_cfg, texts=("Mình đã dùng cái này cả tháng rồi đó bạn ơi", BODY_TXT, CTA_TXT))
    assert v.gates["G-5"] == "fail" and v.blocked is True
    assert v.gates["G-3"] == "pass"


def test_EVAL_01_price_or_gift_phrase_fails_g6(conn: sqlite3.Connection, fake_cfg: dict[str, Any]) -> None:
    v, _ = guard(conn, fake_cfg, texts=(HOOK_TXT, BODY_TXT, "Mua hôm nay tặng kèm quà cho bạn đó nhé bạn"))
    assert v.gates["G-6"] == "fail" and v.blocked is True
    assert v.gates["G-5"] == "pass"


# ---------------------------------------------------------------- ngữ nghĩa L10


def test_LLM_02_l10_violation_is_merged_and_blocks(conn: sqlite3.Connection, fake_cfg: dict[str, Any]) -> None:
    out = {"violations": [{"gate": "G-6", "slot_id": 3, "detail": "hứa quà may rủi"}], "review_required": False}
    v, fake = guard(conn, fake_cfg, l10=[out])
    assert v.gates["G-6"] == "fail" and v.blocked is True
    assert any(x["gate"] == "G-6" and x["slot_id"] == 3 for x in v.violations)
    assert [c.task_id for c in fake.calls if c.task_id == "L10"] != []
    assert L10Output(violations=[L10Violation(gate="G-6", slot_id=3, detail="x")]).review_required is False


def test_LLM_02_l10_review_required_is_propagated(conn: sqlite3.Connection, fake_cfg: dict[str, Any]) -> None:
    v, _ = guard(conn, fake_cfg, l10=[{"violations": [], "review_required": True}])
    assert v.review_required is True and v.blocked is False


def test_LLM_02_l10_unavailable_without_gateway_is_unverified_and_review(
    conn: sqlite3.Connection, fake_cfg: dict[str, Any]
) -> None:
    v, _ = guard(conn, fake_cfg, no_gateway=True)
    assert v.review_required is True and "l10_unavailable" in v.reasons
    assert "unverified" in v.gates.values()


def test_LLM_02_l10_failed_output_is_unverified_and_review(conn: sqlite3.Connection, fake_cfg: dict[str, Any]) -> None:
    v, _ = guard(conn, fake_cfg, l10=["không phải JSON"])
    assert v.review_required is True and "l10_unavailable" in v.reasons
    assert "unverified" in v.gates.values()


# ---------------------------------------------------------------- cổng ngành (TPBVSK)


def tpbvsk_texts(*, with_phrases: bool) -> tuple[str, str, str]:
    phrases = load_preset("tpbvsk")["phrases"]
    cta = f"{phrases['ten_loai']}. {phrases['khuyen_cao']}" if with_phrases else CTA_TXT
    return (HOOK_TXT, BODY_TXT, cta)


def test_EVAL_08_tpbvsk_missing_mandatory_phrases_fails_category_gates(
    conn: sqlite3.Connection, fake_cfg: dict[str, Any]
) -> None:
    from src.evaluation.profile import build_eval_profile

    p = build_eval_profile("tpbvsk", profile_id="t9_tp", status="preset")
    v, _ = guard(conn, fake_cfg, texts=tpbvsk_texts(with_phrases=False), profile=p)
    assert v.gates["TPBVSK-CUM-TEN-LOAI"] == "fail"
    assert v.gates["TPBVSK-KHUYEN-CAO-KHONG-PHAI-THUOC"] == "fail"
    assert v.blocked is True


def test_EVAL_08_tpbvsk_with_mandatory_phrases_passes_deterministic_gates(
    conn: sqlite3.Connection, fake_cfg: dict[str, Any]
) -> None:
    from src.evaluation.profile import build_eval_profile

    p = build_eval_profile("tpbvsk", profile_id="t9_tp", status="preset")
    v, _ = guard(conn, fake_cfg, texts=tpbvsk_texts(with_phrases=True), profile=p)
    assert v.gates["TPBVSK-CUM-TEN-LOAI"] == "pass"
    assert v.gates["TPBVSK-KHUYEN-CAO-KHONG-PHAI-THUOC"] == "pass"
