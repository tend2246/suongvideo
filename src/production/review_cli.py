"""Nhóm lệnh `eval` và `approval` (mục 21, 16.6): xem phiếu chấm video tự làm, duyệt theo mẫu."""

from __future__ import annotations

import argparse
import json
from typing import Any

import yaml

from src.core.db import DEFAULT_DB_PATH, open_db
from src.production.config import REPO_ROOT


def add_eval_parser(sub: Any) -> None:
    p = sub.add_parser("eval", help="Phiếu chấm video tự làm (mục 7.10, 11.7)")
    ss = p.add_subparsers(dest="eval_cmd", required=True)
    s = ss.add_parser("score", help="In nhãn trước đăng, CQI và điểm kỹ thuật mới nhất của một genome")
    s.add_argument("--genome", required=True)
    s.add_argument("--db", default=str(DEFAULT_DB_PATH))


def add_approval_parser(sub: Any) -> None:
    p = sub.add_parser("approval", help="Duyệt theo mẫu trước hàng chờ đăng (mục 16.6)")
    ss = p.add_subparsers(dest="approval_cmd", required=True)
    for name, help_text in (
        ("status", "Xem video có cần người duyệt không"),
        ("approve", "Duyệt video"),
        ("reject", "Loại video (buộc duyệt mọi video còn lại của blueprint)"),
    ):
        c = ss.add_parser(name, help=help_text)
        c.add_argument("--variant-code", required=True)
        c.add_argument("--db", default=str(DEFAULT_DB_PATH))
        if name != "status":
            c.add_argument("--by", required=True, help="id hoặc tên người duyệt trong configs/team.yaml")
        if name == "reject":
            c.add_argument("--note", default="")


def load_team() -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load((REPO_ROOT / "configs" / "team.yaml").read_text(encoding="utf-8"))
    return data


def cmd_score(args: argparse.Namespace) -> int:
    conn = open_db(args.db)
    try:
        ev = conn.execute(
            "SELECT * FROM video_evals WHERE subject_type = 'own' AND genome_id = ? "
            "ORDER BY scored_at DESC, rowid DESC LIMIT 1",
            (args.genome,),
        ).fetchone()
        if ev is None:
            print(f"Chưa có phiếu chấm cho genome {args.genome}")
            return 1
        run = conn.execute("SELECT * FROM production_runs WHERE genome_id = ?", (args.genome,)).fetchone()
        tech = run["technical_score"] if run else None
        print(f"Nhãn trước đăng: {ev['eval_label']}")
        print(f"CQI: {ev['cqi']} (đủ dữ liệu {ev['cqi_completeness']}), tư vấn: {bool(ev['cqi_advisory'])}")
        print(f"Điểm kỹ thuật: {tech}")
        failed = json.loads(ev["gates_failed_json"] or "[]")
        if failed:
            print(f"Cổng trượt: {', '.join(failed)}")
        return 0
    finally:
        conn.close()


def cmd_status(args: argparse.Namespace) -> int:
    from src.production.approval import review_requirement, stored_review_reasons

    conn = open_db(args.db)
    try:
        row = conn.execute(
            "SELECT r.*, g.seed_blueprint_ids_json AS seeds FROM production_runs r "
            "JOIN creative_genomes g ON g.genome_id = r.genome_id WHERE r.variant_code = ?",
            (args.variant_code,),
        ).fetchone()
        if row is None:
            print(f"Không có video {args.variant_code}")
            return 1
        bp = (json.loads(row["seeds"] or "[]") or [""])[0]
        need = review_requirement(
            conn,
            variant_code=args.variant_code,
            blueprint_id=bp,
            team_cfg=load_team(),
            reasons=stored_review_reasons(conn, args.variant_code),
        )
        print(
            f"Nhãn trước đăng: {row['pre_publish_label']}; duyệt: {row['review_status'] or 'chưa'}; "
            f"người duyệt: {row['approved_by'] or '-'}"
        )
        print(f"Cần người duyệt: {'có' if need['required'] else 'không'} ({need['why']})")
        return 0
    finally:
        conn.close()


def cmd_decide(args: argparse.Namespace) -> int:
    from src.production.approval import ApprovalError, approve_run, reject_run

    conn = open_db(args.db)
    try:
        try:
            if args.approval_cmd == "approve":
                approve_run(conn, args.variant_code, args.by, load_team())
            else:
                reject_run(conn, args.variant_code, args.by, load_team(), note=args.note)
        except ApprovalError as exc:
            print(f"Dừng: {exc}")
            return 2
        print(f"Đã ghi: {args.variant_code} → {args.approval_cmd}")
        return 0
    finally:
        conn.close()


def run_eval(args: argparse.Namespace) -> int:
    return {"score": cmd_score}[args.eval_cmd](args)


def run_approval(args: argparse.Namespace) -> int:
    handler = {"status": cmd_status, "approve": cmd_decide, "reject": cmd_decide}[args.approval_cmd]
    return handler(args)
