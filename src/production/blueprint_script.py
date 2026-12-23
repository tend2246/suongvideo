"""Kịch bản Plan A theo blueprint đã duyệt: dàn ý → chọn hình theo vai → việc của từng câu (mục 8.2, 11.4; D-084).

`scene_script` viết, kiểm và sửa lời; ở đây chỉ quyết định câu nào làm việc gì và đi với cảnh nào. Code chốt thứ tự
cảnh, model L6 chỉ gợi ý. Bước cần thông tin chưa khai thì thay bước khác; bước thiếu loại hình thì dùng cảnh gần nhất
và báo cần quay thêm gì, không tự nhận là hình có thứ đó.
"""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from src.analysis.blueprint_schema import Blueprint
from src.analysis.blueprint_steps import known_step, load_steps, plain
from src.analysis.trend_report import script_similarity
from src.assets.own_label import LabelError, ask_json
from src.evaluation.profile import load_core, load_preset
from src.models.gateway import SourceTextLeak
from src.production import facts as fx
from src.production.config import load_production_config

PROMPTS = Path(__file__).resolve().parents[2] / "prompts"
ORDER_PROMPT = PROMPTS / "L6" / "blueprint_order_v1.md"
LINES_PROMPT = PROMPTS / "L7" / "blueprint_lines_v1.md"
FIX_PROMPT = PROMPTS / "L9" / "blueprint_lines_fix_v1.md"
UNSURE = "chưa có thông tin này trong ô THONG_TIN"


class StepScene(BaseModel):
    buoc: int
    canh: int
    y: str = Field(max_length=200)


class StepOrder(BaseModel):
    tieu_de: str = Field(max_length=80)
    chon: list[StepScene] = Field(min_length=1, max_length=20)


def _rules() -> dict[str, Any]:
    rules: dict[str, Any] = load_production_config()["own_source"]["script"]
    return rules


def least_steps() -> int:
    return int(_rules()["min_beats"])


# ---------------------------------------------------------------- dàn ý


def _allowed(need: str | None, facts: str) -> bool:
    if not need:
        return True
    if need == "so_lieu":
        return any(f.strip() and not f.strip().lower().startswith("giá") for f in facts.split(";"))
    return re.search(need, facts.lower()) is not None


def _declared(idea: str, facts: str) -> bool:
    """Ý của L5 có con số hay lời hứa thì phải có trong thông tin đã khai: thứ lạ là của video nguồn (8.2, 17.6)."""
    low, known = idea.lower(), facts.lower()
    needs = [*_rules()["needs_fact"], *load_steps()["y_can_khai"]]
    return all(any(fx.supports(f, n, u) for f in facts.split(";")) for n, u in fx.pairs(idea)) and not any(
        re.search(rf"\b{re.escape(w)}\b", low) and w not in known for w in needs
    )


def _step(code: str, bp: Blueprint, facts: str = "") -> dict[str, Any]:
    known: dict[str, Any] = load_steps()["steps"].get(code) or {
        "ten": code.replace("_", " "), "viec": f"nói ý “{code.replace('_', ' ')}” của dàn ý, gắn với sản phẩm này",
        "vai": [], "tieu_chi": [],
    }  # fmt: skip
    ideas = {"bang_chung": bp.body.proof_requirements, "go_ban_khoan": bp.body.objection_targets}.get(code, [])
    return {**known, "ma": code, "y_goc": "; ".join(i for i in ideas if _declared(i, facts))}


def _hook(bp: Blueprint, facts: str) -> tuple[dict[str, Any], list[str]]:
    cfg = load_steps()
    kinds, notes = cfg["hooks"], list[str]()
    pattern = plain(bp.hook.pattern) if plain(bp.hook.pattern) in kinds else "khac"
    idea = bp.hook.purpose
    if not _allowed(kinds[pattern].get("can"), facts):
        notes.append(f"Mở đầu “{pattern.replace('_', ' ')}”: {UNSURE}, đổi sang mở bằng vấn đề của người mua")
        pattern, idea = cfg["hook_thay"], ""
    if not _declared(idea, facts):
        idea = ""
    kind = kinds[pattern]
    return {**cfg["hook"], "ma": "mo_dau", "viec": kind["viec"], "kieu": kind.get("kieu", ""), "y_goc": idea}, notes


def steps_of(bp: Blueprint, scenes: Sequence[dict[str, Any]], facts: str) -> tuple[list[dict[str, Any]], list[str]]:
    """Mở đầu + `body.sequence` + kêu gọi. Trả thêm các chỗ phải khác blueprint và lý do."""
    cfg = load_steps()
    hook, notes = _hook(bp, facts)
    wanted = [c for c in map(known_step, bp.body.sequence) if c not in ("mo_dau", "keu_goi")]
    body: list[str] = []
    for code in wanted:
        step = _step(code, bp)
        if _allowed(step.get("can"), facts):
            body.append(code)
            continue
        spare = next((c for c in cfg["thay"] if c not in (*wanted, *body)), None)
        swap = f", thay bằng “{cfg['steps'][spare]['ten']}”" if spare else ", bỏ bước này"
        notes.append(f"Bước “{step['ten']}”: {UNSURE}{swap}")
        if spare:
            body.append(spare)
    most = int(_rules()["max_beats"])
    room = min(most, len(scenes)) - 2
    why = f"chỉ có {len(scenes)} cảnh" if len(scenes) < most else f"kịch bản tối đa {most} câu"
    while len(body) > room:  # nhiều bước hơn số cảnh: bỏ bước lặp trước, rồi tới bước cuối
        twice = [i for i, c in enumerate(body) if c in body[:i]]
        gone = body.pop(twice[-1] if twice else -1)
        notes.append(f"Bỏ bước “{_step(gone, bp)['ten']}”: {why}")
    return [hook, *(_step(c, bp, facts) for c in body), {**cfg["cta"], "ma": "keu_goi", "y_goc": ""}], notes


# ---------------------------------------------------------------- chọn hình theo vai


def _rank(step: dict[str, Any], scene: dict[str, Any]) -> int | None:
    """Cảnh hợp bước tới đâu: 0 là hợp nhất, None là không hợp."""
    for i, role in enumerate(step["vai"]):
        if role in scene["roles"]:
            return i
    return len(step["vai"]) if step.get("hinh") and re.search(step["hinh"], scene["hinh"].lower()) else None


def _shows(step: dict[str, Any], scene: dict[str, Any]) -> bool:
    """Cảnh có cho thấy được ý chứng minh không; xoay hộp thì không chứng minh được đèn sáng."""
    return not step.get("can_canh") or any(role in scene["roles"] for role in step["can_canh"])


def settle(
    picks: Sequence[dict[str, Any]],
    steps: Sequence[dict[str, Any]],
    scenes: Sequence[dict[str, Any]],
    *,
    hi: int,
    avoid: Sequence[int] = (),
    need: int = 0,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Mỗi bước một cảnh riêng, đúng thứ tự blueprint; thiếu chữ cho đủ độ dài thì một bước được thêm cảnh.
    Trả (thứ tự cảnh với `buoc` đếm từ 0, các loại cảnh cần quay thêm)."""
    by_no = {s["so"]: s for s in scenes}
    fit = [[s["so"] for s in scenes if _rank(step, s) is not None] for step in steps]
    apt = [sum(_shows(step, by_no[n]) for n in fit[i]) for i, step in enumerate(steps)]
    order = sorted(range(len(steps)), key=lambda i: (apt[i], i))  # bước ít cảnh hợp được chọn trước
    got: dict[int, list[int]] = {}

    def free() -> list[dict[str, Any]]:
        taken = {n for ns in got.values() for n in ns}
        return [s for s in scenes if s["so"] not in taken]

    def opens_twice(i: int, n: int) -> bool:  # các kịch bản không nên mở bằng cùng một cảnh
        return i == 0 and n in avoid

    for i in order:
        if len(fit[i]) == 1 and by_no[fit[i][0]] in free() and not opens_twice(i, fit[i][0]):
            got[i] = [fit[i][0]]
    ideas: dict[int, str] = {}
    for p in picks:
        i, n = p["buoc"] - 1, p["canh"]
        if 0 <= i < len(steps):
            ideas.setdefault(i, str(p.get("y") or ""))
            usable = n in by_no and by_no[n] in free() and (n in fit[i] or not fit[i]) and not opens_twice(i, n)
            if i not in got and usable:
                got[i] = [n]

    def cost(i: int, s: dict[str, Any]) -> tuple[Any, ...]:
        rank = _rank(steps[i], s)
        beside = {by_no[n]["hinh"] for j in (i - 1, i, i + 1) for n in got.get(j, [])}
        return (opens_twice(i, s["so"]), 99 if rank is None else rank, s["hinh"] in beside, -s["sec"])

    for i in order:
        if i not in got and free():
            got[i] = [min(free(), key=lambda s, i=i: cost(i, s))["so"]]  # type: ignore[misc]
    body = [i for i in sorted(got) if 0 < i < len(steps) - 1]
    while (
        body
        and free()
        and sum(map(len, got.values())) < hi
        and sum(by_no[n].get("budget", 0) for ns in got.values() for n in ns) < need
    ):
        i, extra = min(
            ((i, s) for i in body for s in free()),
            key=lambda c: (_rank(steps[c[0]], c[1]) is None, len(got[c[0]]), *cost(*c)),
        )
        got[i].append(extra["so"])
    missing = []
    for i, step in enumerate(steps):
        if step.get("quay") and not any(n in fit[i] for n in got.get(i, [])):
            missing.append(f"Bước “{step['ten']}”: chưa có cảnh hợp, nên quay thêm {step['quay']}")
        elif step.get("y_goc") and not any(_shows(step, by_no[n]) for n in got.get(i, [])):
            missing.append(f"Bước “{step['ten']}”: chưa có cảnh cho thấy được, nên quay thêm: {step['y_goc']}")
    return [{"buoc": i, "canh": n, "y": ideas.get(i, "")} for i in sorted(got) for n in got[i]], missing


# ---------------------------------------------------------------- công thức cho `scene_script`


def _criteria(bp: Blueprint) -> list[dict[str, str]]:
    known = [*load_core()["criteria"], *(load_preset(_rules()["preset"]).get("extra_criteria") or [])]
    names = {c["id"]: c["name"] for c in known}
    return [
        {"id": t.id, "ten": names.get(t.id, t.id), "cach": t.how_to_reach_level_2}
        for t in bp.target_criteria
        if t.how_to_reach_level_2
    ]


def recipe(
    script_id: str,
    bp: Blueprint,
    scenes: Sequence[dict[str, Any]],
    facts: str,
    excluded: Sequence[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Công thức một kịch bản. `excluded`: claim nguồn vẫn chưa xác minh, không được xuất hiện trong lời (8.2)."""
    steps, notes = steps_of(bp, scenes, facts)
    barred = bp.claims_excluded if excluded is None else excluded
    return {
        "script_id": script_id, "genes": {"mo_dau": plain(bp.hook.pattern)},
        "outline": {
            "blueprint_id": bp.blueprint_id, "steps": steps, "notes": notes, "criteria": _criteria(bp),
            "objections": bp.body.objection_targets, "voice": f"{bp.voiceover.style}, {bp.voiceover.tone}",
            "barred": [str(c["tom_luoc"]) for c in barred if c.get("tom_luoc")],
        },
    }  # fmt: skip


def choose(
    gateway: Any,
    outline: dict[str, Any],
    scenes: Sequence[dict[str, Any]],
    base: dict[str, Any],
    *,
    hi: int,
    need: int,
    avoid: Sequence[int],
) -> tuple[str, list[dict[str, Any]], list[str]]:
    """(tên kịch bản, các câu cần viết kèm cảnh và việc của câu, cảnh nên quay thêm)."""
    title, picks, steps = "", list[dict[str, Any]](), outline["steps"]
    shown = [{"so": i, "ten": s["ten"], "viec": s["viec"]} for i, s in enumerate(steps, 1)]
    try:
        got = ask_json(
            gateway, "L6", StepOrder, ORDER_PROMPT, base | {"scenes": scenes, "steps": shown, "avoid": avoid}
        )
        title, picks = got.tieu_de, [p.model_dump() for p in got.chon]
    except (LabelError, SourceTextLeak) as exc:
        print(f"  Model chưa chọn được hình ({exc}), lấy cảnh theo vai của từng bước")
    order, missing = settle(picks, steps, scenes, hi=hi, avoid=avoid, need=need)
    by_no = {s["so"]: s for s in scenes}
    slots: list[dict[str, Any]] = []
    for so, o in enumerate(order, 1):
        step = steps[o["buoc"]]
        again = bool(slots) and slots[-1]["thu_tu"] == o["buoc"]
        slots.append(
            by_no[o["canh"]] | {
                "so": so, "canh": o["canh"], "y": "" if again else o["y"], "thu_tu": o["buoc"], "buoc": step["ma"],
                "ten_buoc": step["ten"],
                "viec": f"nói tiếp bước này bằng một ý khác: {step['viec']}" if again else step["viec"],
                "y_goc": "" if again or not _shows(step, by_no[o["canh"]]) else step["y_goc"],
                "tieu_chi": step["tieu_chi"], "kieu": step.get("kieu", ""),
            }
        )  # fmt: skip
    return title, slots, missing


def word_ranges(slots: Sequence[dict[str, Any]], need: int) -> list[tuple[int, int]]:
    """Khoảng số từ của từng câu: vừa cảnh của nó, cộng lại đủ độ dài video. Câu ở cảnh ngắn được phép ngắn."""
    total = sum(s["budget"] for s in slots) or 1
    share = [math.ceil(need * s["budget"] / total) for s in slots]
    return [
        (max(1, min(s["budget"], max(n, math.ceil(s["budget"] / 2)))), s["budget"])
        for s, n in zip(slots, share, strict=True)
    ]


def off_screen(text: str, slot: dict[str, Any]) -> list[str]:
    """Câu có việc nói về thao tác thì chỉ nhắc thao tác đang thấy ở cảnh của nó."""
    cfg = load_steps()
    if slot["buoc"] not in cfg["theo_hinh"]:
        return []
    said, seen = text.lower(), slot["hinh"].lower()
    odd = [w for w in cfg["thao_tac"] if re.search(rf"\b{w}\b", said) and not re.search(rf"\b{w}\b", seen)]
    return [f"hình không có thao tác “{', '.join(odd)}”, chỉ nói thao tác đang thấy"] if odd else []


def repeats(text: str, others: Sequence[str]) -> list[str]:
    limit = float(load_steps()["lap_y"])
    twin = next((o for o in others if o and script_similarity(text, o) >= limit), None)
    return [f"lặp ý câu “{twin}”, nói ý khác đúng việc của câu này"] if twin else []


def barred_claims(text: str, outline: dict[str, Any]) -> list[str]:
    """Claim của video nguồn mà sản phẩm này chưa xác minh (mục 8.2 `claims_excluded`)."""
    said = " ".join(re.findall(r"\w+", text.lower()))
    phrases = [" ".join(re.findall(r"\w+", c.lower())) for c in outline["barred"]]
    return (
        ["nhắc lại lời quảng cáo của video nguồn, sản phẩm này chưa xác minh"]
        if any(p and p in said for p in phrases)
        else []
    )


def questions() -> dict[str, list[str]]:
    """Câu hỏi chấm lời: bộ chung cộng phần riêng của kịch bản theo blueprint."""
    return {**_rules()["questions"], **load_steps()["questions"]}


def unmet(score: dict[str, Any], slots: Sequence[dict[str, Any]], outline: dict[str, Any]) -> dict[int, list[str]]:
    """Tiêu chí đích chưa đạt mức 2 → câu có việc phục vụ tiêu chí đó (mục 11.4 bước 5–6)."""
    target = {c["id"] for c in outline["criteria"]}
    out: dict[int, list[str]] = {}
    for key in score.get("thieu") or []:
        cid, _, n = key.partition(".")
        if cid not in target:
            continue
        for s in slots:
            if cid in s["tieu_chi"]:
                ask = questions()[cid][int(n) - 1]
                out.setdefault(s["so"], []).append(f"viết lại để trả lời được “có” cho câu hỏi: {ask}")
    return out


# ---------------------------------------------------------------- cho người duyệt đọc


def describe(
    number: int, bp: Blueprint, scenes: Sequence[dict[str, Any]], facts: str, *, url: str = "", sold: str = ""
) -> str:
    """Blueprint viết bằng chữ thường để người duyệt đọc được (16.6)."""
    steps, notes = steps_of(bp, scenes, facts)
    missing = settle([], steps, scenes, hi=int(_rules()["max_beats"]))[1] if scenes else []
    source = bp.source_eval[0]
    states = {"pending": "CHỜ DUYỆT", "approved": f"đã duyệt ({bp.approved_by})", "rejected": "đã bỏ"}
    facts_line = [
        f"\nBlueprint {number} · {states[bp.review_status]} · {bp.blueprint_id}",
        f"  Học từ: {url}{f' · {sold}' if sold else ''}{' · có chạy quảng cáo' if bp.paid_reference else ''}",
        f"  Điểm nội dung của video nguồn: {source.cqi:.2f}/1 (máy chấm)" if source.cqi is not None else "",
        f"  Mở đầu: {steps[0]['viec']}" + (f" ({steps[0]['y_goc']})" if steps[0]["y_goc"] else ""),
        f"  Các bước: {' → '.join(s['ten'] for s in steps)}",
        f"  Cần cho thấy: {'; '.join(bp.body.proof_requirements)}" if bp.body.proof_requirements else "",
        f"  Băn khoăn cần gỡ: {'; '.join(bp.body.objection_targets)}" if bp.body.objection_targets else "",
        *(f"  Lưu ý: {n}" for n in [*notes, *missing]),
    ]
    return "\n".join(line for line in facts_line if line)


def seconds_to_words(cfg: dict[str, Any]) -> int:
    """Số từ tối thiểu để video đủ `campaign.duration_sec.min`."""
    return math.ceil(float(cfg["campaign"]["duration_sec"]["min"] or 0) * float(cfg["own_source"]["script"]["pace"]))


__all__ = [
    "barred_claims", "choose", "describe", "least_steps", "off_screen", "questions", "recipe", "repeats",
    "seconds_to_words", "settle", "steps_of", "unmet", "word_ranges",
]  # fmt: skip
