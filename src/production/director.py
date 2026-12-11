"""Visual Director (L6; đặc tả mục 11.2–11.4): chọn clip cho từng slot từ shortlist, ghi genome gốc.

Pipeline A chọn hình trước, lời viết sau. Schema đầu ra của L6 dựng động, khóa `clip_id` vào danh sách ứng viên
của đúng slot (mục 11.3) nên model không thể trả clip ngoài shortlist. Biến gửi model chỉ có cấu trúc blueprint
và ứng viên; không có lời thoại nguồn (REF-06).
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, create_model

from src.analysis.blueprint_schema import Blueprint
from src.assets.clip_retriever import retrieve_clips

MAX_SLOTS = 20  # EditPlan tối đa 20 slot (mục 19.3)


class DirectorError(RuntimeError):
    pass


class BlueprintNotApproved(DirectorError):
    pass


class VisualSlot(BaseModel):
    slot_id: int
    module_block: Literal["HOOK", "BODY", "CTA"]
    role: str
    clip_id: str
    visual_action: str | None = None
    target_duration_sec: float | None = None
    fallback_clip_ids: list[str] = []


class VisualPlan(BaseModel):
    genome_id: str
    variant_code: str
    product_id: str
    blueprint_id: str
    pipeline_type: Literal["real_footage", "ai_character"]
    slots: list[VisualSlot]


def load_blueprint(conn: sqlite3.Connection, blueprint_id: str) -> Blueprint:
    row = conn.execute(
        "SELECT blueprint_json FROM creative_blueprints WHERE blueprint_id = ?", (blueprint_id,)
    ).fetchone()
    if row is None:
        raise KeyError(blueprint_id)
    return Blueprint.model_validate_json(row["blueprint_json"])


def build_slot_skeleton(bp: Blueprint, cfg: dict[str, Any]) -> list[dict[str, Any]]:
    """HOOK 1 slot (hook_visual), mỗi mục body.sequence một slot BODY, CTA 1 slot (cta_product); tối đa 20 slot."""
    body_roles = list((cfg.get("director") or {}).get("body_roles") or ["demo_action"])
    asl = sum(bp.pacing.target_asl_sec) / 2
    hook_len = float(bp.hook.target_duration_sec[1])
    body = bp.body.sequence[: MAX_SLOTS - 2]
    slots: list[dict[str, Any]] = [
        {"slot_id": 1, "module_block": "HOOK", "role": "hook_visual", "target_duration_sec": hook_len}
    ]
    for i, _step in enumerate(body):
        role = body_roles[i] if i < len(body_roles) else body_roles[0]
        slots.append({"slot_id": i + 2, "module_block": "BODY", "role": role, "target_duration_sec": asl})
    slots.append({"slot_id": len(slots) + 1, "module_block": "CTA", "role": "cta_product", "target_duration_sec": asl})
    return slots


def build_l6_schema(candidates: dict[int, list[str]]) -> type[BaseModel]:
    """Pydantic động: slot i chỉ nhận clip_id thuộc candidates[i] (mục 11.3)."""
    items: list[type[BaseModel]] = []
    for sid in sorted(candidates):
        fields: dict[str, Any] = {
            "slot_id": (Literal[sid], ...),
            "clip_id": (Literal[tuple(candidates[sid])], ...),
            "visual_action": (str | None, None),
        }
        items.append(create_model(f"L6Slot{sid}", __config__=ConfigDict(extra="ignore"), **fields))
    slots_type: Any = tuple.__class_getitem__(tuple(items))
    return create_model("L6Output", __config__=ConfigDict(extra="ignore"), slots=(slots_type, ...))


def plan_visuals(
    conn: sqlite3.Connection,
    blueprint_id: str,
    *,
    gateway: Any,
    cfg: dict[str, Any],
    genome_id: str,
    variant_code: str,
    include_review: bool = False,
) -> VisualPlan:
    bp = load_blueprint(conn, blueprint_id)
    if bp.review_status != "approved":
        raise BlueprintNotApproved(f"blueprint {blueprint_id} chưa duyệt (review_status={bp.review_status})")
    skeleton = build_slot_skeleton(bp, cfg)
    shortlist: dict[int, list[dict[str, Any]]] = {}
    for s in skeleton:
        found = retrieve_clips(conn, bp.product_id, s["role"], include_review=include_review)
        if not found:
            raise DirectorError(f"slot {s['slot_id']} (vai trò {s['role']}) không có clip hợp lệ trong thư viện")
        shortlist[s["slot_id"]] = found
    schema = build_l6_schema({sid: [c["clip_id"] for c in cl] for sid, cl in shortlist.items()})
    variables = {
        "hook_pattern": bp.hook.pattern,
        "hook_purpose": bp.hook.purpose,
        "body_sequence": bp.body.sequence,
        "cta_type": bp.cta.type,
        "slots": [
            {
                **s,
                "candidates": [
                    {
                        "clip_id": c["clip_id"],
                        "action_vi": c.get("action_vi"),
                        "role_tags": c.get("role_tags") or [],
                        "duration_sec": c.get("duration_sec"),
                    }
                    for c in shortlist[s["slot_id"]]
                ],
            }
            for s in skeleton
        ],
    }
    result = gateway.json("L6", schema, variables, subject_ref=genome_id)
    if result.output is None:
        raise DirectorError(f"L6 thất bại (status={result.status})")
    chosen = {int(x["slot_id"]): x for x in result.output["slots"]}
    slots: list[VisualSlot] = []
    for s in skeleton:
        pick = chosen[s["slot_id"]]
        clip_id = str(pick["clip_id"])
        clip = next(c for c in shortlist[s["slot_id"]] if c["clip_id"] == clip_id)
        slots.append(
            VisualSlot(
                slot_id=s["slot_id"],
                module_block=s["module_block"],
                role=s["role"],
                clip_id=clip_id,
                visual_action=clip.get("action_vi") or pick.get("visual_action"),
                target_duration_sec=s["target_duration_sec"],
                fallback_clip_ids=[c["clip_id"] for c in shortlist[s["slot_id"]] if c["clip_id"] != clip_id],
            )
        )
    pipeline: Literal["real_footage", "ai_character"] = (
        "ai_character" if bp.recommended_pipeline == "ai_character" else "real_footage"
    )
    return VisualPlan(
        genome_id=genome_id,
        variant_code=variant_code,
        product_id=bp.product_id,
        blueprint_id=blueprint_id,
        pipeline_type=pipeline,
        slots=slots,
    )


def record_genome(conn: sqlite3.Connection, plan: VisualPlan, *, generation: int = 1) -> None:
    genes = {
        "asset_gene": {"clip_ids": [s.clip_id for s in plan.slots]},
        "slots": [s.model_dump() for s in plan.slots],
    }
    conn.execute(
        "INSERT OR REPLACE INTO creative_genomes (genome_id, product_id, pipeline_type, generation, "
        "seed_blueprint_ids_json, genes_json, operation, status) VALUES (?, ?, ?, ?, ?, ?, 'seed', 'planned')",
        (
            plan.genome_id,
            plan.product_id,
            plan.pipeline_type,
            generation,
            json.dumps([plan.blueprint_id]),
            json.dumps(genes, ensure_ascii=False),
        ),
    )
    conn.commit()
