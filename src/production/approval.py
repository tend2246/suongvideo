"""Duyệt theo mẫu trước hàng chờ đăng (đặc tả mục 16.6; APPR-01; D-050).

Blueprint duyệt 100% (ghi `review_status` vào `blueprint_json`, S-021). Video đầu tiên của mỗi blueprint duyệt 100%;
phần còn lại lấy mẫu tất định theo `sha256(variant_code)` so với `random_sample_pct`; một video bị loại thì mọi video
còn lại của blueprint đó bắt buộc duyệt. Ngành đặc biệt (T4 = dac_biet), claim nhạy cảm, quyền chưa rõ, nghi G-7,
`cqi_completeness < 0,7`, ảnh AI có cờ review, QA sau render ở mức `review`, dùng clip chờ duyệt chất lượng (D-077):
bắt buộc duyệt.
Người duyệt phải có vai `reviewer` trong team.yaml.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from typing import Any

from src.evaluation.eval_config import load_eval_config
from src.evaluation.labels import can_enter_publish_queue


class ApprovalError(ValueError):
    pass


def required_review_reasons(
    *,
    t4: str,
    cqi_completeness: float | None,
    g7_review: bool,
    sensitive_claim: bool,
    rights_unclear: bool,
    ai_image_flags: list[str],
    qa_review: bool = False,
    clip_review: bool = False,
) -> list[str]:
    reasons: list[str] = []
    floor = float(load_eval_config()["scoring"]["completeness_review_below"])
    if t4 == "dac_biet":
        reasons.append("t4_special")
    if cqi_completeness is None or cqi_completeness < floor:
        reasons.append("completeness_lt_0_7")
    if g7_review:
        reasons.append("g7_review")
    if sensitive_claim:
        reasons.append("claim_sensitive_or_unproven")
    if rights_unclear:
        reasons.append("rights_unclear")
    if ai_image_flags:
        reasons.append("ai_image_review")
    if qa_review:
        reasons.append("qa_review")
    if clip_review:
        reasons.append("clip_review")
    return reasons


def sample_selected(variant_code: str, pct: float) -> bool:
    """Băm tất định (D-050): int(sha256(variant_code)[:8 hex], 16) % 10000 < pct × 100."""
    digest = hashlib.sha256(variant_code.encode("utf-8")).hexdigest()
    return int(digest[:8], 16) % 10000 < pct * 100


def _seed_blueprints(conn: sqlite3.Connection, genome_id: str) -> list[str]:
    row = conn.execute(
        "SELECT seed_blueprint_ids_json FROM creative_genomes WHERE genome_id = ?", (genome_id,)
    ).fetchone()
    if row is None or not row[0]:
        return []
    return [str(x) for x in json.loads(row[0])]


def _runs_of_blueprint(conn: sqlite3.Connection, blueprint_id: str) -> list[sqlite3.Row]:
    rows = conn.execute(
        "SELECT r.*, g.seed_blueprint_ids_json AS seeds FROM production_runs r "
        "JOIN creative_genomes g ON g.genome_id = r.genome_id ORDER BY r.created_at, r.run_id"
    ).fetchall()
    return [r for r in rows if blueprint_id in json.loads(r["seeds"] or "[]")]


def review_requirement(
    conn: sqlite3.Connection, *, variant_code: str, blueprint_id: str, team_cfg: dict[str, Any], reasons: list[str]
) -> dict[str, Any]:
    if reasons:
        return {"required": True, "why": "mandatory:" + ",".join(reasons)}
    runs = _runs_of_blueprint(conn, blueprint_id)
    me = next((r for r in runs if r["variant_code"] == variant_code), None)
    others = [r for r in runs if r["variant_code"] != variant_code]
    if me is None or all((r["created_at"], r["run_id"]) > (me["created_at"], me["run_id"]) for r in others):
        return {"required": True, "why": "first_of_blueprint"}
    if any(r["review_status"] == "rejected" for r in others):
        return {"required": True, "why": "blueprint_has_rejection"}
    if sample_selected(variant_code, float(team_cfg["approval"]["random_sample_pct"])):
        return {"required": True, "why": "sampled"}
    return {"required": False, "why": "not_selected"}


def _check_reviewer(by: str, team_cfg: dict[str, Any]) -> str:
    for m in team_cfg.get("members") or []:
        if by and by in (m.get("id"), m.get("name")) and "reviewer" in (m.get("roles") or []):
            return str(m["id"])
    raise ApprovalError(f"{by!r} không có vai reviewer trong configs/team.yaml")


def approve_blueprint(conn: sqlite3.Connection, blueprint_id: str, by: str, team_cfg: dict[str, Any]) -> None:
    _review_blueprint(conn, blueprint_id, by, team_cfg, "approved")


def reject_blueprint(conn: sqlite3.Connection, blueprint_id: str, by: str, team_cfg: dict[str, Any]) -> None:
    _review_blueprint(conn, blueprint_id, by, team_cfg, "rejected")


def _review_blueprint(
    conn: sqlite3.Connection, blueprint_id: str, by: str, team_cfg: dict[str, Any], status: str
) -> None:
    who = _check_reviewer(by, team_cfg)
    row = conn.execute(
        "SELECT blueprint_json FROM creative_blueprints WHERE blueprint_id = ?", (blueprint_id,)
    ).fetchone()
    if row is None:
        raise ApprovalError(f"không có blueprint {blueprint_id}")
    data = json.loads(row["blueprint_json"])
    data["review_status"] = status
    data["approved_by"] = who if status == "approved" else None
    conn.execute(
        "UPDATE creative_blueprints SET blueprint_json = ? WHERE blueprint_id = ?",
        (json.dumps(data, ensure_ascii=False), blueprint_id),
    )
    conn.commit()


def _set_review(
    conn: sqlite3.Connection, variant_code: str, by: str, team_cfg: dict[str, Any], status: str, note: str
) -> None:
    who = _check_reviewer(by, team_cfg)
    cur = conn.execute(
        "UPDATE production_runs SET review_status = ?, approved_by = ?, review_note = ? WHERE variant_code = ?",
        (status, who if status == "approved" else None, note or None, variant_code),
    )
    if cur.rowcount == 0:
        raise ApprovalError(f"không có video {variant_code}")
    conn.commit()


def approve_run(conn: sqlite3.Connection, variant_code: str, by: str, team_cfg: dict[str, Any]) -> None:
    _set_review(conn, variant_code, by, team_cfg, "approved", "")


def reject_run(conn: sqlite3.Connection, variant_code: str, by: str, team_cfg: dict[str, Any], note: str = "") -> None:
    _set_review(conn, variant_code, by, team_cfg, "rejected", note)


def ready_for_queue(
    conn: sqlite3.Connection, variant_code: str, *, t4: str, team_cfg: dict[str, Any] | None = None
) -> bool:
    """Chỉ DANG và đã qua duyệt (khi bắt buộc) mới vào hàng chờ đăng (EVAL-07, APPR-01)."""
    row = conn.execute("SELECT * FROM production_runs WHERE variant_code = ?", (variant_code,)).fetchone()
    if row is None or row["review_status"] == "rejected" or row["qa_status"] == "fail":
        return False
    if team_cfg is None:
        from src.production.review_cli import load_team

        team_cfg = load_team()
    reasons = list(
        dict.fromkeys(stored_review_reasons(conn, variant_code) + (["t4_special"] if t4 == "dac_biet" else []))
    )
    need = False
    for bp in _seed_blueprints(conn, row["genome_id"]) or [""]:
        need = need or bool(
            review_requirement(conn, variant_code=variant_code, blueprint_id=bp, team_cfg=team_cfg, reasons=reasons)[
                "required"
            ]
        )
    approved_by = row["approved_by"]
    if (need or reasons) and not approved_by:
        return False
    return can_enter_publish_queue(row["pre_publish_label"] or "", t4=t4, reviewed_by=approved_by)


def stored_review_reasons(conn: sqlite3.Connection, variant_code: str) -> list[str]:
    """Lý do bắt buộc duyệt tính từ phiếu chấm đã lưu của video (cqi_completeness, g7_review, T4 của hồ sơ)."""
    row = conn.execute(
        "SELECT e.cqi_completeness, e.gates_json, p.axes_json, r.qa_status FROM production_runs r "
        "LEFT JOIN video_evals e ON e.production_run_id = r.run_id "
        "LEFT JOIN eval_profiles p ON p.profile_id = e.profile_id AND p.version = e.profile_version "
        "WHERE r.variant_code = ? ORDER BY e.scored_at DESC, e.rowid DESC LIMIT 1",
        (variant_code,),
    ).fetchone()
    if row is None:
        return []
    qa_review = row["qa_status"] == "review"
    if row["gates_json"] is None:
        return ["qa_review"] if qa_review else []
    gates = json.loads(row["gates_json"])
    axes = json.loads(row["axes_json"]) if row["axes_json"] else {}
    return required_review_reasons(
        t4=str(axes.get("T4") or ""),
        cqi_completeness=row["cqi_completeness"],
        g7_review=bool(gates.get("g7_review")),
        sensitive_claim=bool(gates.get("guard_review")),
        rights_unclear=False,
        ai_image_flags=[],
        qa_review=qa_review,
        clip_review=bool(gates.get("clip_review")),
    )
