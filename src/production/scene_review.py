"""Kiểm lời theo nghĩa (L10) và chấm điểm (L8) cho kịch bản, video của notebook Plan A (D-081; mục 11.6, 11.7).

L10 xếp loại từng câu thay vì tự tìm vi phạm: câu nào không có trên hình và chưa được người bán xác nhận thì bị trả lại.
L8 chấm hai lần: lời kèm mô tả hình trước khi dựng, khung hình sau khi dựng. Hồ sơ đánh giá còn ở mức `preset` nên CQI
chỉ để tham khảo.
Không ghi `video_evals`: notebook chưa kiểm trùng lặp (G-1) nên đây chưa phải nhãn trước đăng của 7.10.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from src.assets.own_label import LabelError, ask_json
from src.evaluation.profile import build_eval_profile, load_core
from src.evaluation.scoring import compute_cqi
from src.production.critic import L8Output, criterion_scores, tech_ok, technical_score, watch_video

PROMPTS = Path(__file__).resolve().parents[2] / "prompts"
LINES_PROMPT = PROMPTS / "L10" / "scene_lines_v1.md"
SCORE_PROMPT = PROMPTS / "L8" / "scene_script_v1.md"
Kind = Literal["thay_tren_hinh", "co_trong_thong_tin", "cau_dan", "khong_co_can_cu", "tu_nhan_da_dung"]
WRONG = {
    "khong_co_can_cu": "nói điều hình không cho thấy và chưa có trong thông tin",
    "tu_nhan_da_dung": "tự nhận đã dùng sản phẩm",
}


class LineVerdict(BaseModel):
    so: int
    ly_do: str = Field(max_length=200)
    loai: Kind


class LineVerdicts(BaseModel):
    cau: list[LineVerdict]


def _facts(facts: str) -> list[str]:
    return [f.strip() for f in facts.split(";") if f.strip()]


def _lines(beats: list[dict[str, Any]], seen: dict[str, str]) -> list[dict[str, Any]]:
    return [
        {"so": i, "loi_thoai": b["loi_thoai"], "hinh": seen.get(str(b.get("clip_id")), "không rõ")}
        for i, b in enumerate(beats, 1)
    ]


def check_meaning(
    gateway: Any, beats: list[dict[str, Any]], seen: dict[str, str], *, product: str, facts: str
) -> list[str]:
    """Lỗi theo từng câu; `seen` là mô tả hình theo `clip_id`. Model không trả lời được cũng là lỗi."""
    variables = {"product": product, "facts": _facts(facts), "beats": _lines(beats, seen)}
    try:
        got = ask_json(gateway, "L10", LineVerdicts, LINES_PROMPT, variables)
    except LabelError as exc:
        return [f"chưa kiểm được lời theo nghĩa: {exc}"]
    by_no = {v.so: v for v in got.cau}
    out = []
    for i in range(1, len(beats) + 1):
        v = by_no.get(i)
        if v is None:
            out.append(f"câu {i}: chưa được kiểm theo nghĩa")
        elif v.loai in WRONG:
            out.append(f"câu {i}: {WRONG[v.loai]} ({v.ly_do})")
    return out


def _grade(out: L8Output, profile: Any, cfg: dict[str, Any], n: int) -> dict[str, Any]:
    technical = technical_score(out.visual_audio_alignment, out.naturalness_pacing, cfg)
    scores = criterion_scores(out, profile)
    cqi = compute_cqi(profile, scores)
    return {
        "ky_thuat": round(technical, 1), "dat": tech_ok(technical, cfg),
        "cqi": None if cqi.cqi is None else round(cqi.cqi, 2),
        "khop_hinh": out.visual_audio_alignment, "tu_nhien": out.naturalness_pacing,
        "cau_yeu": sorted({w for w in out.weak_slots if 1 <= w <= n}),
        "tieu_chi": {k: v.score for k, v in scores.items()}, "nghi_nhay_cam": out.g7_suspect,
    }  # fmt: skip


def score_script(
    gateway: Any, beats: list[dict[str, Any]], seen: dict[str, str], *, product: str, cfg: dict[str, Any]
) -> dict[str, Any] | None:
    rules = cfg["own_source"]["script"]
    profile = build_eval_profile(rules["preset"], profile_id="plan_a")
    names = {c["id"]: c["name"] for c in load_core()["criteria"]}
    criteria = [
        {"id": c.id, "name": names[c.id], "anchors": c.anchors or {}}
        for c in profile.criteria
        if c.id in rules["text_criteria"]
    ]
    variables = {"product": product, "criteria": criteria, "beats": _lines(beats, seen)}
    try:
        out = ask_json(gateway, "L8", L8Output, SCORE_PROMPT, variables)
    except LabelError:
        return None
    asked = {c["id"] for c in criteria}
    out = out.model_copy(update={"criteria": {k: v for k, v in out.criteria.items() if k in asked}})
    return _grade(out, profile, cfg, len(beats))


def score_video(
    gateway: Any, video: Path, slots: list[dict[str, Any]], *, cfg: dict[str, Any], ref: str
) -> dict[str, Any] | None:
    """Điểm kỹ thuật L8 trên khung hình video đã dựng, cùng prompt với `grade_own_video`. Không chấm được thì None.

    Bỏ CQI: prompt L8/v1 chỉ đưa mã tiêu chí, không đưa tên, nên model 9b chấm phần nội dung gần như toàn 0."""
    profile = build_eval_profile(cfg["own_source"]["script"]["preset"], profile_id="plan_a")
    out = watch_video(gateway, video, slots, profile=profile, cfg=cfg, ref=ref)
    return None if out is None else _grade(out, profile, cfg, len(slots)) | {"cqi": None, "tieu_chi": {}}


def fingerprint(beats: list[dict[str, Any]], seen: dict[str, str], *, product: str, facts: str) -> str:
    """Đổi lời, cảnh, mô tả cảnh, thông tin hay prompt thì phải kiểm lại."""
    prompts = LINES_PROMPT.read_text(encoding="utf-8") + SCORE_PROMPT.read_text(encoding="utf-8")
    data = json.dumps([_lines(beats, seen), product.strip(), _facts(facts), prompts], ensure_ascii=False)
    return hashlib.sha256(data.encode()).hexdigest()[:16]


def rank(script: dict[str, Any]) -> tuple[Any, ...]:
    """Khóa sắp xếp: hết lỗi trước (điểm không bù cho lỗi, 11.7), rồi điểm kỹ thuật.

    CQI chỉ để phân bản bằng điểm: thử với qwen3.5:9b, phần nội dung gần như luôn 0 nên chưa xếp hạng được."""
    d = script.get("diem") or {}
    return (bool(script.get("loi_can_sua")), not d.get("dat"), -(d.get("ky_thuat") or 0), -(d.get("cqi") or 0))


def describe(d: dict[str, Any] | None) -> str:
    if d is None:
        return "chưa chấm được điểm"
    cqi = "" if d["cqi"] is None else f", nội dung {d['cqi']:.2f}/1"
    weak = f", câu yếu: {', '.join(map(str, d['cau_yeu']))}" if d["cau_yeu"] else ""
    return f"kỹ thuật {d['ky_thuat']}/10{cqi}{weak}"


__all__ = ["LineVerdicts", "check_meaning", "describe", "fingerprint", "rank", "score_script", "score_video"]
