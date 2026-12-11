"""T7: QA trước render – các điều kiện chặn (đặc tả mục 16.4; mục 24 PIPE-A-01, REF-04).

Edit plan dựng bằng EditPlan + slot_details; footage lavfi 2 giây trong tmp_path; DB :memory:.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

import pytest

from src.qa.preflight import run_preflight
from tests.t7_helpers import (
    NOW,
    db_with_product,
    edit_plan_dict,
    insert_asset,
    insert_claim,
    insert_clip,
    make_footage,
    make_wav,
    prod_cfg,
)

SPECS: list[dict[str, Any]] = [
    {"clip_id": "c1", "text": "Mở đầu thử"},
    {"clip_id": "c2", "text": "Pin 5000mAh cả ngày", "claims": ["c_pin"]},
    {"clip_id": "c3", "text": "Bấm giỏ hàng nhé"},
]


class Env:
    def __init__(self, tmp_path: Path) -> None:
        self.tmp = tmp_path
        self.conn: sqlite3.Connection = db_with_product()
        insert_claim(self.conn, "c_pin", claim_type="thong_so", status="verified")
        self.files: dict[str, Path] = {}
        for cid, roles in [("c1", ["hook_visual"]), ("c2", ["demo_action"]), ("c3", ["cta_product"])]:
            f = make_footage(tmp_path / f"{cid}.mp4", seconds=2.0, size=(160, 284), audio=False)
            self.files[cid] = f
            insert_asset(self.conn, f"a_{cid}", f, rights="owned")
            insert_clip(self.conn, cid, f"a_{cid}", f, roles=roles, end_ms=2000)
        self.voice = make_wav(tmp_path / "voice.wav", 4.5, amplitude=0.3)

    def run(self, plan: dict[str, Any] | None = None, **kw: Any) -> dict[str, Any]:
        cfg = kw.pop("cfg", None) or prod_cfg()
        kw.setdefault("voice_path", self.voice)
        return run_preflight(
            self.conn,
            plan if plan is not None else edit_plan_dict(SPECS),
            cfg=cfg,
            now=NOW,
            cache_dir=self.tmp / "reference_cache",
            **kw,
        )


@pytest.fixture
def env(tmp_path: Path) -> Env:
    return Env(tmp_path)


def assert_blocked(res: dict[str, Any]) -> None:
    assert res["status"] == "block", res
    assert res["violations"]


def test_PIPE_A_01_preflight_clean_plan_passes(env: Env) -> None:
    res = env.run()
    assert res["status"] == "pass" and res["violations"] == []


def test_PIPE_A_01_preflight_campaign_null_is_warning_only(env: Env) -> None:
    """Mục 16.4 + S-023: khoảng thời lượng campaign chưa cấu hình (null) → cảnh báo, không chặn."""
    res = env.run()
    assert res["status"] == "pass"
    assert res["warnings"]


def test_PIPE_A_01_preflight_duration_outside_campaign_range(env: Env) -> None:
    cfg = prod_cfg()
    cfg["campaign"]["duration_sec"] = {"min": 10.0, "max": 20.0}  # video thử dài khoảng 4,5 giây
    assert_blocked(env.run(cfg=cfg))
    cfg["campaign"]["duration_sec"] = {"min": 1.0, "max": 3.0}
    assert_blocked(env.run(cfg=cfg))
    cfg["campaign"]["duration_sec"] = {"min": 4.0, "max": 6.0}
    assert env.run(cfg=cfg)["status"] == "pass"


def test_PIPE_A_01_preflight_blocks_missing_clip_file(env: Env) -> None:
    env.files["c2"].unlink()
    assert_blocked(env.run())


def test_PIPE_A_01_preflight_blocks_corrupt_clip_file(env: Env) -> None:
    env.files["c2"].write_bytes(b"day khong phai mp4")
    assert_blocked(env.run())


@pytest.mark.parametrize("status", ["unverified", "disputed", "rejected"])
def test_PIPE_A_01_preflight_blocks_unverified_claim(env: Env, status: str) -> None:
    env.conn.execute("UPDATE product_claims SET verification_status = ?", (status,))
    env.conn.commit()
    assert_blocked(env.run())


def test_PIPE_A_01_preflight_blocks_expired_claim(env: Env) -> None:
    env.conn.execute("UPDATE product_claims SET expires_at = '2026-12-01 00:00:00'")
    env.conn.commit()
    assert_blocked(env.run())


def test_PIPE_A_01_preflight_blocks_unknown_claim_ref(env: Env) -> None:
    specs = [dict(s) for s in SPECS]
    specs[1]["claims"] = ["c_khong_ton_tai"]
    assert_blocked(env.run(edit_plan_dict(specs)))


def test_PIPE_A_01_preflight_blocks_same_clip_in_two_slots(env: Env) -> None:
    specs = [dict(s) for s in SPECS]
    specs[2]["clip_id"] = "c1"
    assert_blocked(env.run(edit_plan_dict(specs)))


def test_PIPE_A_01_preflight_blocks_unresolved_fallback_fit(env: Env) -> None:
    """Audio dài hơn khả năng footage mà chưa có clip thay (fit.mode == fallback) → chặn (mục 16.4)."""
    specs = [dict(s) for s in SPECS]
    specs[1]["mode"] = "fallback"
    assert_blocked(env.run(edit_plan_dict(specs)))


def test_PIPE_A_01_preflight_blocks_reference_only_clip(env: Env) -> None:
    """REF-04: asset nguồn reference_only không được vào production, kể cả qua Pipeline A."""
    env.conn.execute("UPDATE media_assets SET rights_status = 'reference_only' WHERE asset_id = 'a_c2'")
    env.conn.commit()
    assert_blocked(env.run())


def test_PIPE_A_01_preflight_blocks_clip_in_reference_cache(env: Env) -> None:
    cache_file = env.tmp / "data" / "reference_cache" / "v1" / "v1.mp4"
    cache_file.parent.mkdir(parents=True)
    cache_file.write_bytes(env.files["c2"].read_bytes())
    env.conn.execute("UPDATE clips SET file_path = ? WHERE clip_id = 'c2'", (str(cache_file),))
    env.conn.commit()
    assert_blocked(env.run())


def test_PIPE_A_01_preflight_blocks_silent_voice(env: Env) -> None:
    silent = make_wav(env.tmp / "silent.wav", 4.5, amplitude=0.0)
    assert_blocked(env.run(voice_path=silent))


def test_PIPE_A_01_preflight_blocks_clipping_voice(env: Env) -> None:
    loud = make_wav(env.tmp / "loud.wav", 4.5, amplitude=1.0)  # chạm 0 dBFS, vượt max_voice_peak_db
    assert_blocked(env.run(voice_path=loud))


def test_PIPE_A_01_preflight_voice_optional(env: Env) -> None:
    assert env.run(voice_path=None)["status"] == "pass"


def test_PIPE_A_01_preflight_blocks_label_huy(env: Env) -> None:
    """Mục 7.10, 16.4: nhãn trước đăng ở tầng plan là HUY thì không render."""
    assert_blocked(env.run(label="HUY"))
    assert env.run(label="DANG")["status"] == "pass"


def test_PIPE_A_01_preflight_blocks_cost_over_cap(env: Env) -> None:
    """Mục 22.13, D-012: chi phí ước tính vượt trần/video thì chặn."""
    assert_blocked(env.run(est_cost_vnd=6000.0, cost_cap_vnd=5000.0))
    assert env.run(est_cost_vnd=4000.0, cost_cap_vnd=5000.0)["status"] == "pass"
    assert env.run(est_cost_vnd=6000.0, cost_cap_vnd=None)["status"] == "pass"


def test_PIPE_A_01_preflight_reports_all_violations(env: Env) -> None:
    env.conn.execute("UPDATE product_claims SET verification_status = 'disputed'")
    env.conn.commit()
    res = env.run(label="HUY")
    assert res["status"] == "block" and len(res["violations"]) >= 2


def _zero_duration_plan() -> dict[str, Any]:
    """Edit plan chạy sớm trước TTS: chưa có thời lượng thoại nên mọi slot có thời lượng 0."""
    plan = edit_plan_dict(SPECS)
    for d in plan["slot_details"]:
        d["audio_duration_sec"] = 0.0
        d.pop("slot_duration_sec", None)
    return plan


def test_PIPE_A_01_preflight_before_tts_zero_duration_is_warning_not_violation(env: Env) -> None:
    """T12 (S-023): chạy sớm trước TTS, tổng thời lượng slot = 0 và campaign.duration_sec.min = 15 → chỉ cảnh báo,
    không báo vi phạm thời lượng (kiểm lại ở lượt sau khi có audio)."""
    cfg = prod_cfg()
    cfg["campaign"]["duration_sec"] = {"min": 15.0, "max": 60.0}
    res = env.run(_zero_duration_plan(), cfg=cfg, voice_path=None)
    assert not any("thời lượng" in v for v in res["violations"]), res
    assert res["status"] == "pass", res
    assert any("thời lượng" in w for w in res["warnings"])


def test_PIPE_A_01_preflight_real_duration_below_min_still_violates(env: Env) -> None:
    """Có thời lượng thật (3 slot × 1,5 s = 4,5 s) < min 15 s → vẫn là vi phạm."""
    cfg = prod_cfg()
    cfg["campaign"]["duration_sec"] = {"min": 15.0, "max": 60.0}
    res = env.run(cfg=cfg)
    assert res["status"] == "block"
    assert any("ngắn hơn tối thiểu" in v for v in res["violations"]), res
