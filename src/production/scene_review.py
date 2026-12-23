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
from src.core.schemas import CriterionScore
from src.evaluation.profile import build_eval_profile
from src.evaluation.scoring import compute_cqi
from src.production.critic import tech_ok, technical_score, watch_video

PROMPTS = Path(__file__).resolve().parents[2] / "prompts"
LINES_PROMPT = PROMPTS / "L10" / "scene_lines_v1.md"
SCORE_PROMPT = PROMPTS / "L8" / "scene_script_v1.md"
BLUEPRINT_SCORE_PROMPT = PROMPTS / "L8" / "blueprint_script_v1.md"  # câu có `viec`: chấm theo việc của câu (D-084)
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


class ScriptScore(BaseModel):
    tra_loi: dict[str, bool]
    visual_audio_alignment: float = Field(ge=0, le=10)
    naturalness_pacing: float = Field(ge=0, le=10)
    weak_slots: list[int] = Field(default_factory=list)
    g7_suspect: bool = False


def _facts(facts: str) -> list[str]:
    return [f.strip() for f in facts.split(";") if f.strip()]


def _lines(beats: list[dict[str, Any]], seen: dict[str, str]) -> list[dict[str, Any]]:
    return [
        {"so": i, "loi_thoai": b["loi_thoai"], "hinh": seen.get(str(b.get("clip_id")), "không rõ")}
        | ({"viec": b["viec"]} if b.get("viec") else {})
        for i, b in enumerate(beats, 1)
    ]


def _score_prompt(beats: list[dict[str, Any]]) -> Path:
    return BLUEPRINT_SCORE_PROMPT if all(b.get("viec") for b in beats) else SCORE_PROMPT


def line_errors(
    gateway: Any, beats: list[dict[str, Any]], seen: dict[str, str], *, product: str, facts: str
) -> dict[int, str]:
    """Lỗi theo số thứ tự câu trong `beats`; `seen` là mô tả hình theo `clip_id`. Không kiểm được cũng là lỗi."""
    variables = {"product": product, "facts": _facts(facts), "beats": _lines(beats, seen)}
    try:
        got = ask_json(gateway, "L10", LineVerdicts, LINES_PROMPT, variables)
    except LabelError as exc:
        return {i: f"chưa kiểm được lời theo nghĩa: {exc}" for i in range(1, len(beats) + 1)}
    by_no = {v.so: v for v in got.cau}
    out: dict[int, str] = {}
    for i in range(1, len(beats) + 1):
        v = by_no.get(i)
        if v is None:
            out[i] = "chưa được kiểm theo nghĩa"
        elif v.loai in WRONG:
            out[i] = f"{WRONG[v.loai]} ({v.ly_do})"
    return out


def check_meaning(
    gateway: Any, beats: list[dict[str, Any]], seen: dict[str, str], *, product: str, facts: str
) -> list[str]:
    found = line_errors(gateway, beats, seen, product=product, facts=facts)
    return [f"câu {i}: {e}" for i, e in found.items()]


def _on_ten(align: float, natural: float) -> tuple[float, float]:
    """Model 9b có lúc chấm theo thang 0–1 (0,75 và 0,8) dù được dặn thang 10. Chỉ đổi khi cả hai ≤ 1 và có số lẻ."""
    if max(align, natural) <= 1 and (align % 1 or natural % 1):
        return align * 10, natural * 10
    return align, natural


def _grade(
    align: float,
    natural: float,
    weak: list[int],
    g7: bool,
    scores: dict[str, CriterionScore],
    cfg: dict[str, Any],
    n: int,
) -> dict[str, Any]:
    align, natural = _on_ten(align, natural)
    technical = technical_score(align, natural, cfg)
    cqi = compute_cqi(build_eval_profile(cfg["own_source"]["script"]["preset"], profile_id="plan_a"), scores).cqi
    return {
        "ky_thuat": round(technical, 1), "dat": tech_ok(technical, cfg), "cqi": None if cqi is None else round(cqi, 2),
        "khop_hinh": align, "tu_nhien": natural, "cau_yeu": sorted({w for w in weak if 1 <= w <= n}),
        "tieu_chi": {k: v.score for k, v in scores.items()}, "nghi_nhay_cam": g7,
    }  # fmt: skip


def score_script(
    gateway: Any,
    beats: list[dict[str, Any]],
    seen: dict[str, str],
    *,
    product: str,
    cfg: dict[str, Any],
    questions: dict[str, list[str]] | None = None,
) -> dict[str, Any] | None:
    """Mỗi tiêu chí là hai câu hỏi có/không, số câu "có" là điểm 0–2. Hỏi thẳng mức 0/1/2 thì model 9b gần như chỉ
    trả 0 (D-081); chấm bằng danh sách câu hỏi nhị phân theo CheckEval (EMNLP 2025)."""
    questions = questions or cfg["own_source"]["script"]["questions"]
    asked = {f"{cid}.{i}": text for cid, texts in questions.items() for i, text in enumerate(texts, 1)}
    listed = [{"id": k, "text": v} for k, v in asked.items()]
    variables = {"product": product, "questions": listed, "beats": _lines(beats, seen)}
    try:
        out = ask_json(gateway, "L8", ScriptScore, _score_prompt(beats), variables)
    except LabelError:
        return None
    scores = {}
    for cid in questions:
        got = [out.tra_loi.get(f"{cid}.{i}") for i in (1, 2)]
        if None not in got:  # thiếu câu trả lời thì để trống tiêu chí, không coi là 0
            level = sum(map(bool, got))
            scores[cid] = CriterionScore.model_validate({"score": level, "evidence": f"{level}/2 câu có", "by": "llm"})
    graded = _grade(
        out.visual_audio_alignment, out.naturalness_pacing, out.weak_slots, out.g7_suspect, scores, cfg, len(beats)
    )
    return graded | {"thieu": [k for k in asked if out.tra_loi.get(k) is False]}


def score_video(
    gateway: Any, video: Path, slots: list[dict[str, Any]], *, cfg: dict[str, Any], ref: str
) -> dict[str, Any] | None:
    """Điểm kỹ thuật L8 trên khung hình video đã dựng, cùng prompt với `grade_own_video`. Không chấm được thì None.

    Bỏ CQI: prompt L8/v1 chỉ đưa mã tiêu chí, không đưa tên, nên model 9b chấm phần nội dung gần như toàn 0."""
    profile = build_eval_profile(cfg["own_source"]["script"]["preset"], profile_id="plan_a")
    out = watch_video(gateway, video, slots, profile=profile, cfg=cfg, ref=ref)
    if out is None:
        return None
    return _grade(
        out.visual_audio_alignment, out.naturalness_pacing, out.weak_slots, out.g7_suspect, {}, cfg, len(slots)
    )


RULES = "2"  # tăng khi thêm luật kiểm lời bằng code, để kịch bản đã kiểm theo luật cũ được kiểm lại


def fingerprint(beats: list[dict[str, Any]], seen: dict[str, str], *, product: str, facts: str) -> str:
    """Đổi lời, cảnh, mô tả cảnh, thông tin hay prompt thì phải kiểm lại."""
    prompts = LINES_PROMPT.read_text(encoding="utf-8") + _score_prompt(beats).read_text(encoding="utf-8")
    data = json.dumps([_lines(beats, seen), product.strip(), _facts(facts), prompts, RULES], ensure_ascii=False)
    return hashlib.sha256(data.encode()).hexdigest()[:16]


def rank(script: dict[str, Any]) -> tuple[Any, ...]:
    """Khóa sắp xếp: hết lỗi trước (điểm không bù cho lỗi, 11.7), rồi điểm kỹ thuật. + điểm nội dung."""
    d = script.get("diem") or {}
    return (bool(script.get("loi_can_sua")), not d.get("dat"), -(d.get("ky_thuat") or 0) / 10 - (d.get("cqi") or 0))


def describe(d: dict[str, Any] | None) -> str:
    if d is None:
        return "chưa chấm được điểm"
    cqi = "" if d["cqi"] is None else f", nội dung {d['cqi']:.2f}/1"
    weak = f", câu yếu: {', '.join(map(str, d['cau_yeu']))}" if d["cau_yeu"] else ""
    return f"kỹ thuật {d['ky_thuat']}/10{cqi}{weak}"


__all__ = ["LineVerdicts", "check_meaning", "describe", "fingerprint", "rank", "score_script", "score_video"]
