"""Viết kịch bản từ công thức gen, thông tin đã khai và các cảnh tự quay đã dán nhãn (D-079, D-083).

Bốn bước như mục 11.4: L6 chọn và xếp cảnh theo công thức; L7 viết đúng một câu cho mỗi cảnh; code và L10 tìm câu hỏng;
L9 chỉ viết lại câu hỏng, câu đã đạt giữ nguyên. Sửa hết lượt vẫn hỏng thì bỏ câu đó, hoặc nhãn SUA.
Công thức có `outline` (blueprint đã duyệt, D-084) thì mỗi câu có một việc riêng: xem `blueprint_script`.
Kết quả cùng định dạng `scripts/latest.json`, thêm `clip_id` cho mỗi câu và `genes` cho mỗi kịch bản.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from src.analysis.trend_report import script_similarity
from src.assets.own_label import LabelError, ask_json, scene_text
from src.assets.own_scan import CLIP_PREFIX, merge_review
from src.evaluation.anti_copy import verbatim_overlaps
from src.evolution.verifier import load_evolution_config
from src.models.gateway import SourceTextLeak
from src.production import blueprint_script as bs
from src.production import facts as fx
from src.production import gene_recipe as gr
from src.production import plan_a_log
from src.production import scene_review as sr

PROMPTS = Path(__file__).resolve().parents[2] / "prompts"
ORDER_PROMPT = PROMPTS / "L6" / "scene_order_v1.md"
LINES_PROMPT = PROMPTS / "L7" / "scene_lines_v1.md"
FIX_PROMPT = PROMPTS / "L9" / "scene_lines_fix_v1.md"
BUDGET = 0.8  # báo cho model 80% số từ thật vì nó hay viết quá tay
_JUNK = re.compile(r"^\s*(?:\[[^\]]*\]|cảnh \d+\s*:)\s*|[\"“”]+", re.IGNORECASE)
_SHARED_ADVICE = "đăng cả hai dễ bị coi là video lặp lại, nên quay thêm cảnh hoặc chỉ dựng một bản"
_TOO_LONG = re.compile(r"\d+ từ, cảnh ")  # đầu câu báo lỗi của check_line khi lời dài hơn cảnh
_WORD_NUMBER = re.compile(
    r"\b(?:một|hai|ba|bốn|năm|sáu|bảy|tám|chín|mười|mươi|trăm|nghìn|ngàn|triệu|vài|nửa)\s+"
    r"(?:giờ|tiếng|phút|giây|ngày|tháng|năm|nghìn|ngàn|triệu|trăm|mét|phần trăm|đồng|lần)\b"
)


class ScenePick(BaseModel):
    canh: int
    y: str = Field(default="", max_length=200)


class SceneOrder(BaseModel):
    tieu_de: str = Field(max_length=80)
    canh: list[ScenePick] = Field(min_length=1, max_length=20)


class SceneLine(BaseModel):
    so: int
    loi_thoai: str = Field(max_length=200)


class SceneLines(BaseModel):
    cau: list[SceneLine] = Field(min_length=1, max_length=20)


class SceneScriptError(RuntimeError):
    pass


def scenes_from(data: dict[str, Any], edits: dict[str, Any], cfg: dict[str, Any]) -> list[dict[str, Any]]:
    """Cảnh dùng được sau khi áp phần người duyệt; số cảnh bắt đầu từ 1."""
    proof = set(cfg["validator"]["proof_roles"])
    out: list[dict[str, Any]] = []
    for _, _, s in merge_review(data, edits):
        tag = s["tag"]
        if s["status"] not in ("usable", "approved") or not tag["action_vi"] or tag["has_human_face"]:
            continue
        words = int((s["end"] - s["start"]) * cfg["own_source"]["script"]["words_per_sec"])
        out.append(
            {
                "so": len(out) + 1, "clip_id": f"{CLIP_PREFIX}{s['id']}", "sec": round(s["end"] - s["start"], 1),
                "words": words, "budget": int(words * BUDGET), "hinh": scene_text(tag, s.get("view")),
                "roles": tag["role_tags"], "vat": tag["objects"],
                "proof": bool(proof & set(tag["role_tags"])),
            }
        )  # fmt: skip
    return out


def tidy(text: str) -> str:
    """Bỏ rác model hay chèn vào lời: số cảnh, ngoặc kép."""
    return _JUNK.sub("", text).strip()


def shape_errors(text: str, *, first: bool, last: bool, opening: str, cfg: dict[str, Any]) -> list[str]:
    """Câu đầu đúng kiểu mở đầu, câu cuối có lời mời, không câu nào tả video thay vì nói về sản phẩm."""
    shape = cfg["own_source"]["script"]["shape"]
    low, out = text.lower(), []
    if hit := re.search(shape["meta"], low):
        out.append(f"“{hit.group()}” là tả video, hãy nói về sản phẩm")
    if first and opening in shape["hook"] and not re.search(shape["hook"][opening], low):
        out.append(f"câu đầu phải {gr.label(opening)}")
    if last and not re.search(shape["cta"], low):
        out.append("câu cuối phải mời người xem bấm giỏ hàng")
    return out


def spoken_name(product: str, cfg: dict[str, Any]) -> str:
    """Cách gọi ngắn của sản phẩm để tìm trong lời: “tai nghe hổ vằn” → “tai nghe”. Chỉ có mã thư mục thì trả rỗng."""
    if re.fullmatch(r"[a-z0-9_-]+", product.strip()):
        return ""
    return " ".join(product.lower().split()[: int(cfg["own_source"]["script"]["name"]["words"])])


def unnamed(texts: Sequence[str], product: str, cfg: dict[str, Any]) -> str | None:
    """Mấy câu đầu phải cho biết đang bán gì: TikTok Shop hạn chế video không quảng bá sản phẩm rõ ràng (D-085)."""
    name, within = spoken_name(product, cfg), int(cfg["own_source"]["script"]["name"]["within"])
    if not name or any(re.search(rf"\b{re.escape(name)}\b", t.lower()) for t in texts[:within]):
        return None
    return f"{within} câu đầu chưa gọi tên “{name}”"


def copied(text: str, sources: Sequence[str]) -> list[str]:
    """Chống chép: cụm từ dài trùng lời video học (D-014, 8.2)."""
    limit = int(load_evolution_config()["verifier"]["max_verbatim_words"])
    return [f"trùng {limit} từ liền với lời một video học"] if verbatim_overlaps(text, list(sources), limit) else []


def check_line(
    beat: dict[str, Any], scenes: dict[int, dict[str, Any]], facts: str, cfg: dict[str, Any], product: str = ""
) -> list[str]:
    text = str(beat["loi_thoai"]).strip()
    low, known = text.lower(), f"{product}; {facts}".lower()
    out = [] if text else ["lời trống"]
    scene = scenes.get(beat["canh"])
    if scene is None:
        out.append(f"không có cảnh số {beat['canh']}")
    elif len(text.split()) > scene["words"]:
        out.append(f"{len(text.split())} từ, cảnh {beat['canh']} chỉ vừa {scene['words']} từ")
    # Pipeline A chặn thông số khi cảnh không có vai trò chứng minh; giá thì không cần (validate_slot_text)
    specs = [f for f in facts.lower().split(";") if not f.strip().startswith("giá")]
    names = set(fx.NUMBER.findall(product))  # số trong tên sản phẩm không phải thông số
    numbers = [(n, u) for n, u in fx.pairs(text) if n not in names]
    said = [n for n, u in numbers if any(fx.supports(f, n, u) for f in specs)]
    if scene and said and not scene["proof"]:
        out.append(f"thông số {', '.join(said)} phải nói ở cảnh khác, cảnh {beat['canh']} không chứng minh được")
    out += [f"số {fx.show(n, u)} không có trong thông tin" for n, u in numbers if not fx.supports(facts, n, u)]
    out += [f"“{m}” là con số viết bằng chữ" for m in _WORD_NUMBER.findall(low) if m not in known]
    rules = cfg["own_source"]["script"]
    out += [
        f"“{w}” không có trong thông tin"
        for w in rules["needs_fact"]
        if re.search(rf"\b{re.escape(w)}\b", low) and w not in known
    ]
    out += [f"từ cấm “{w}”" for w in rules["banned"] if w in low]
    if any(re.search(rf"\b{re.escape(w)}\b", low) for w in rules["self_use"]):
        out.append("tự nhận đã dùng sản phẩm")
    return out


def check(
    script: dict[str, Any], scenes: list[dict[str, Any]], facts: str, cfg: dict[str, Any], product: str = ""
) -> list[str]:
    by_no = {s["so"]: s for s in scenes}
    beats = script["beats"]
    out = [f"câu {i}: {e}" for i, b in enumerate(beats, 1) for e in check_line(b, by_no, facts, cfg, product)]
    used = [b["canh"] for b in beats]
    out += [f"cảnh {n} bị dùng {used.count(n)} lần" for n in sorted(set(used)) if used.count(n) > 1]
    least = min(cfg["own_source"]["script"]["min_beats"], len(scenes))
    if len(beats) < least:
        out.append(f"chỉ có {len(beats)} câu, cần ít nhất {least}")
    if why := unnamed([str(b["loi_thoai"]) for b in beats], product, cfg):
        out.append(why)
    return out


def _matches(value: str, scene: dict[str, Any]) -> bool:
    roles, words = gr.SCENE_FOR.get(value, (set[str](), None))
    return bool(roles & set(scene["roles"]) or (words and re.search(words, scene["hinh"].lower())))


def settle(
    picks: list[dict[str, Any]],
    scenes: list[dict[str, Any]],
    demo: str,
    lo: int,
    hi: int,
    avoid: Sequence[int] = (),
    need: int = 0,
) -> list[dict[str, Any]]:
    """Sửa thứ tự cảnh model chọn cho hợp lệ: cảnh có thật, không lặp, đủ số, có cảnh đúng kiểu hình của công thức,
    cảnh cuối thấy rõ sản phẩm. Model nhỏ hay sai mấy luật này nên code chốt, không hỏi lại."""
    by_no = {s["so"]: s for s in scenes}
    order: list[dict[str, Any]] = []
    for p in picks:
        if p["canh"] in by_no and p["canh"] not in {o["canh"] for o in order}:
            order.append({"canh": p["canh"], "y": str(p.get("y") or "")})
    order = order[:hi]

    def unused(*, not_like: str = "") -> list[int]:
        taken = {o["canh"] for o in order}
        texts = [by_no[n]["hinh"] for n in taken]
        free = [s for s in scenes if s["so"] not in taken]
        return [s["so"] for s in sorted(free, key=lambda s: (s["hinh"] == not_like, texts.count(s["hinh"]), -s["sec"]))]

    if demo in gr.SCENE_FOR and not any(_matches(demo, by_no[o["canh"]]) for o in order):
        fit = [n for n in unused() if _matches(demo, by_no[n])]
        if fit:
            order.insert(min(1, len(order)), {"canh": fit[0], "y": ""})
            if len(order) > hi:
                order.pop(-2)

    def enough() -> bool:  # đủ cảnh, và các cảnh đủ dài để chứa số từ tối thiểu của video
        return len(order) >= lo and sum(by_no[o["canh"]].get("budget", 0) for o in order) >= need

    while (
        not enough()
        and len(order) < hi
        and (free := unused(not_like=by_no[order[-1]["canh"]]["hinh"] if order else ""))
    ):
        order.insert(max(len(order) - 1, 0), {"canh": free[0], "y": ""})
    if order and "cta_product" not in by_no[order[-1]["canh"]]["roles"]:
        inside = [i for i, o in enumerate(order[1:-1], 1) if "cta_product" in by_no[o["canh"]]["roles"]]
        outside = [n for n in unused() if "cta_product" in by_no[n]["roles"]]
        if inside:
            order.append(order.pop(inside[-1]))
        elif outside:
            order[-1] = {"canh": outside[0], "y": "mời xem giỏ hàng"}
    if order and order[0]["canh"] in avoid:  # các kịch bản không nên mở bằng cùng một cảnh
        other = [i for i, o in enumerate(order[1:-1], 1) if o["canh"] not in avoid]
        if other:
            order[0], order[other[0]] = order[other[0]], order[0]
    return order


def _write_one(
    gateway: Any, recipe: dict[str, Any], scenes: list[dict[str, Any]], *, product: str, facts: str,
    cfg: dict[str, Any], sources: Sequence[str], openings: list[int],
) -> dict[str, Any]:  # fmt: skip
    """Chọn hình → viết lời theo hình → tìm câu hỏng → chỉ viết lại câu hỏng → chấm điểm."""
    rules, plan_cfg = cfg["own_source"]["script"], load_evolution_config()
    genes, outline = recipe["genes"], recipe.get("outline")
    beats_range = [rules["min_beats"], rules["max_beats"]] if outline else plan_cfg["plan_a"]["beats"][genes["do_dai"]]
    lo, hi = (min(n, len(scenes)) for n in beats_range)
    need = bs.seconds_to_words(cfg)  # dưới mức này phần dựng video sẽ chặn vì quá ngắn
    base = {
        "product": product, "facts": [f.strip() for f in facts.split(";") if f.strip()],
        "genes": {k: gr.label(v) for k, v in genes.items()}, "ten_goi": spoken_name(product, cfg),
        "ten_trong": rules["name"]["within"],
    }  # fmt: skip
    title, picks, missing = "", list[dict[str, Any]](), list[str]()
    by_no = {s["so"]: s for s in scenes}
    if outline:
        base |= {"criteria": outline["criteria"], "objections": outline["objections"]}
        title, slots, missing = bs.choose(gateway, outline, scenes, base, hi=hi, need=need, avoid=openings)
    else:
        try:
            got = ask_json(
                gateway,
                "L6",
                SceneOrder,
                ORDER_PROMPT,
                base | {"scenes": scenes, "lo": lo, "hi": hi, "avoid": openings},
            )
            title, picks = got.tieu_de, [p.model_dump() for p in got.canh]
        except LabelError as exc:
            print(f"  {recipe['script_id']}: model chưa chọn được hình ({exc}), lấy thứ tự mặc định")
        order = settle(picks, scenes, genes["kieu_demo"], lo, hi, openings, need)
        slots = [by_no[o["canh"]] | {"so": i, "canh": o["canh"], "y": o["y"]} for i, o in enumerate(order, 1)]
    openings.append(slots[0]["canh"])
    count, opening = len(slots), slots[0]["kieu"] if outline else genes["mo_dau"]
    if outline:
        slots = [s | {"it_nhat": lo} for s, (lo, _) in zip(slots, bs.word_ranges(slots, need), strict=True)]
    lines_prompt, fix_prompt = (bs.LINES_PROMPT, bs.FIX_PROMPT) if outline else (LINES_PROMPT, FIX_PROMPT)
    got_lines = ask_json(
        gateway, "L7", SceneLines, lines_prompt, base | {"slots": slots, "each": math.ceil(need / len(slots))}
    )
    text = {c.so: fx.digits(tidy(c.loi_thoai), facts) for c in got_lines.cau}
    seen = {s["clip_id"]: s["hinh"] for s in scenes}
    verdict: dict[int, tuple[str, list[str]]] = {}  # câu → (lời đã kiểm, lỗi); câu không đổi thì không kiểm lại

    def inspect() -> dict[int, list[str]]:
        fresh = [s for s in slots if s["so"] not in verdict or verdict[s["so"]][0] != text.get(s["so"], "")]
        errors: dict[int, list[str]] = {}
        redone = {s["so"] for s in fresh}
        for s in fresh:
            beat = {"canh": s["canh"], "loi_thoai": text.get(s["so"], "")}
            errors[s["so"]] = (
                check_line(beat, by_no, facts, cfg, product)
                + copied(beat["loi_thoai"], sources)
                + shape_errors(beat["loi_thoai"], first=s["so"] == 1, last=s["so"] == count, opening=opening, cfg=cfg)
            )
            if outline:
                others = [text.get(o["so"], "") for o in slots if o["so"] < s["so"] or o["so"] not in redone]
                errors[s["so"]] += [
                    *bs.barred_claims(beat["loi_thoai"], outline),
                    *bs.off_screen(beat["loi_thoai"], s),
                    *bs.repeats(beat["loi_thoai"], others),
                ]
        clean_ones = [s for s in fresh if not errors[s["so"]]]
        if clean_ones:
            beats = [{"loi_thoai": text[s["so"]], "clip_id": s["clip_id"]} for s in clean_ones]
            for i, wrong in sr.line_errors(gateway, beats, seen, product=product, facts=facts).items():
                errors[clean_ones[i - 1]["so"]].append(wrong)
        for n, found in errors.items():
            verdict[n] = (text.get(n, ""), found)
        wrong_lines = {n: list(e) for n, (_, e) in verdict.items() if e}
        for n, why in [*too_short().items(), *no_name().items()]:
            wrong_lines.setdefault(n, []).append(why)
        return wrong_lines

    def length(n: int) -> int:
        return len(text.get(n, "").split())

    def too_short() -> dict[int, str]:
        """Thiếu từ thì giao phần thiếu cho các câu còn nhiều chỗ nhất."""
        missing, out = need - sum(length(s["so"]) for s in slots), dict[int, str]()
        for s in sorted(slots, key=lambda s: length(s["so"]) - s["budget"]):
            room = s["budget"] - length(s["so"])
            if missing <= 0 or room <= 0:
                break
            more = "nói rõ hơn đúng việc của câu" if outline else "thêm chi tiết thấy được"
            out[s["so"]] = f"câu ngắn làm video quá ngắn, viết dài {s['budget']} từ bằng cách {more}"
            missing -= room
        if missing > 0:  # các cảnh đã chọn không đủ dài
            out.setdefault(slots[0]["so"], f"cả kịch bản thiếu {missing} từ, video sẽ quá ngắn")
        return out

    def no_name() -> dict[int, str]:
        """Giao việc gọi tên cho câu giới thiệu, không có thì câu còn nhiều chỗ nhất trong mấy câu đầu."""
        why = unnamed([text.get(s["so"], "") for s in slots], product, cfg)
        early = slots[: int(rules["name"]["within"])]
        last = slots[-1]["so"]  # câu mời mua đã có việc riêng, chỉ nhận khi không còn câu nào khác
        best = min(early, key=lambda s: (s.get("buoc") != "gioi_thieu", s["so"] == last, length(s["so"]) - s["budget"]))
        return {best["so"]: f"{why}, hãy gọi tên trong câu này"} if why else {}

    def rewrite(bad: dict[int, list[str]]) -> None:
        full = []
        for s in slots:
            now = text.get(s["so"], "")  # câu chép lời video học không được quay lại prompt (REF-06)
            shown = "(viết câu khác hẳn)" if copied(now, sources) else now
            why = bad.get(s["so"], [])
            full.append(s | {"loi_thoai": shown, "loi": why, "chi_dai": all(_TOO_LONG.match(w) for w in why)})
        try:
            fixed = ask_json(gateway, "L9", SceneLines, fix_prompt, base | {"slots": full})
        except (LabelError, SourceTextLeak):
            return
        for c in fixed.cau:
            if c.so in bad:
                text[c.so] = fx.digits(tidy(c.loi_thoai), facts)

    bad = inspect()
    for _ in range(int(rules["tries"]) - 1):
        if not bad:
            break
        rewrite(bad)
        bad = inspect()
    for n in sorted(bad, reverse=True):  # câu giữa sửa mãi không được thì bỏ, video vẫn đủ ý
        left = sum(length(s["so"]) for s in slots) - length(n)
        if verdict[n][1] and 1 < n < count and len(slots) > min(rules["min_beats"], lo) and left >= need:
            slots = [s for s in slots if s["so"] != n]
            del bad[n], verdict[n]
            for m, unsaid in no_name().items():  # câu vừa bỏ là câu có tên sản phẩm
                if not any(unsaid in es for es in bad.values()):
                    bad.setdefault(m, []).append(unsaid)

    def result() -> dict[str, Any]:
        last = len(slots) - 1
        beats = [
            {"phan": "hook" if i == 0 else "cta" if i == last else "body", "loi_thoai": text.get(s["so"], ""),
             "clip_id": s["clip_id"]}
            | ({k: s[k] for k in ("buoc", "ten_buoc", "viec")} if outline else {})
            for i, s in enumerate(slots)
        ]  # fmt: skip
        place = {s["so"]: i for i, s in enumerate(slots, 1)}
        return {
            "script_id": recipe["script_id"], "tieu_de": tidy(title) or beats[0]["loi_thoai"][:60], "genes": genes,
            "beats": beats, "loi_can_sua": [f"câu {place[n]}: {e}" for n, es in sorted(bad.items()) for e in es],
        } | (
            {"blueprint_id": outline["blueprint_id"], "luu_y": [*outline["notes"], *missing]} if outline else {}
        )  # fmt: skip

    script = result()
    grade(script, seen, product=product, facts=facts, cfg=cfg, gateway=gateway)
    score = script["diem"]
    fixes: dict[int, list[str]] = {}
    if not bad and score and not score["dat"]:  # 11.7: dưới mức đạt thì sửa câu yếu một lượt
        fixes = {slots[w - 1]["so"]: ["câu gượng, lặp ý hoặc chưa khớp hình"] for w in score["cau_yeu"]}
    if not bad and score and outline:  # 11.4: tiêu chí đích chưa đạt thì sửa câu có việc đó
        for n, why in bs.unmet(score, slots, outline).items():
            fixes[n] = [*fixes.get(n, []), *why]
    if fixes:
        rewrite(fixes)
        bad = inspect()
        again = result()
        grade(again, seen, product=product, facts=facts, cfg=cfg, gateway=gateway)
        script = min(script, again, key=sr.rank)
    return script


def note_shared(scripts: Sequence[dict[str, Any]], cfg: dict[str, Any]) -> None:
    """Báo các kịch bản dùng chung nhiều cảnh trước khi tốn công dựng (D-085). Chỉ báo, không chặn."""
    clips = [(str(s["script_id"]), [str(b.get("clip_id")) for b in s["beats"]]) for s in scripts]
    for i, s in enumerate(scripts):
        s["chung_canh"] = plan_a_log.shared(clips[i][1], clips[:i], cfg)
        if s["chung_canh"]:
            print(f"  {s['script_id']} {plan_a_log.describe_shared(s['chung_canh'])}: {_SHARED_ADVICE}")


def write_scripts(
    scenes: list[dict[str, Any]], recipes: list[dict[str, Any]], *, product: str, facts: str, cfg: dict[str, Any],
    gateway: Any, sources: Sequence[str] = (),
) -> list[dict[str, Any]]:  # fmt: skip
    """Một kịch bản cho mỗi công thức gen; bản tốt nhất đứng đầu. `sources`: lời video học, chỉ để chặn chép lời."""
    if len(scenes) < 3:
        raise SceneScriptError(f"mới có {len(scenes)} cảnh dùng được, cần ít nhất 3. Quay thêm hoặc duyệt thêm cảnh.")
    specs = [f.strip() for f in facts.split(";") if fx.NUMBER.search(f) and not f.strip().lower().startswith("giá")]
    if specs and not any(s["proof"] for s in scenes):
        print(f"Chưa có cảnh chứng minh cho: {'; '.join(specs)}. Quay thêm cận cảnh hoặc cảnh đang dùng.")
    limit = float(load_evolution_config()["verifier"]["intra_batch_similarity_max"])
    out: list[dict[str, Any]] = []
    openings: list[int] = []
    for recipe in recipes:
        script = _write_one(
            gateway, recipe, scenes, product=product, facts=facts, cfg=cfg, sources=sources, openings=openings
        )
        words = " ".join(b["loi_thoai"] for b in script["beats"])
        twin = [
            o["script_id"]
            for o in out
            if script_similarity(words, " ".join(b["loi_thoai"] for b in o["beats"])) >= limit
        ]
        if twin:
            script["loi_can_sua"].append(f"lời gần giống {', '.join(twin)}")
            script["status"] = "SUA"
        out.append(script)
        print(
            f"  {script['script_id']} [{script['status']}] {script['tieu_de']}: {sr.describe(script['diem'])}",
            flush=True,
        )
    ranked = sorted(out, key=sr.rank)
    note_shared(ranked, cfg)
    return ranked


def grade(
    script: dict[str, Any], seen: dict[str, str], *, product: str, facts: str, cfg: dict[str, Any], gateway: Any
) -> None:
    """Chấm điểm rồi gắn nhãn: DANG khi hết lỗi và điểm kỹ thuật đạt (11.7)."""
    questions = bs.questions() if script.get("blueprint_id") else None
    script["diem"] = d = sr.score_script(gateway, script["beats"], seen, product=product, cfg=cfg, questions=questions)
    script["status"] = "DANG" if not script["loi_can_sua"] and d is not None and d["dat"] else "SUA"
    script["da_kiem"] = sr.fingerprint(script["beats"], seen, product=product, facts=facts)


def review_existing(
    scripts: list[dict[str, Any]],
    scenes: list[dict[str, Any]],
    *,
    product: str,
    facts: str,
    cfg: dict[str, Any],
    gateway: Callable[[], Any],
) -> list[dict[str, Any]] | None:
    """Kiểm và chấm kịch bản có sẵn chưa kiểm, hoặc đã đổi lời, cảnh, thông tin. Không có gì mới thì None."""
    seen = {s["clip_id"]: s["hinh"] for s in scenes}
    old = [s for s in scripts if s.get("da_kiem") != sr.fingerprint(s["beats"], seen, product=product, facts=facts)]
    if not old:
        return None
    number = {s["clip_id"]: s["so"] for s in scenes}
    gw = gateway()
    for s in old:
        beats = [{"canh": number.get(str(b.get("clip_id")), 0), "loi_thoai": b["loi_thoai"]} for b in s["beats"]]
        wrong = check({"beats": beats}, scenes, facts, cfg, product)
        s["loi_can_sua"] = wrong + sr.check_meaning(gw, s["beats"], seen, product=product, facts=facts)
        grade(s, seen, product=product, facts=facts, cfg=cfg, gateway=gw)
        print(f"  {s['script_id']} [{s['status']}] {s['tieu_de']}: {sr.describe(s['diem'])}", flush=True)
    ranked = sorted(scripts, key=sr.rank)
    note_shared(ranked, cfg)
    return ranked


def to_markdown(scripts: Sequence[dict[str, Any]]) -> str:
    lines = ["# Kịch bản\n"]
    for s in scripts:
        lines.append(f"\n## {s['script_id']} · {s['status']} · {s['tieu_de']}\n\n")
        if "diem" in s:
            lines.append(f"Điểm máy chấm, chỉ để tham khảo: {sr.describe(s['diem'])}\n\n")
        if s.get("blueprint_id"):
            lines.append(f"Theo blueprint {s['blueprint_id']}\n\n")
        elif s.get("genes"):
            lines.append(f"Công thức: {' + '.join(gr.label(v) for v in s['genes'].values())}\n\n")
        lines += [f"- **{b.get('ten_buoc') or b['phan']}**: {b['loi_thoai']}\n" for b in s["beats"]]
        if s.get("chung_canh"):
            lines.append(f"\nLưu ý: {plan_a_log.describe_shared(s['chung_canh'])}, {_SHARED_ADVICE}.\n")
        if s.get("luu_y"):
            lines.append("\nNên quay thêm hoặc khai thêm:\n\n" + "".join(f"- {n}\n" for n in s["luu_y"]))
        if s.get("loi_can_sua"):
            lines.append("\nCần sửa:\n\n" + "".join(f"- {e}\n" for e in s["loi_can_sua"]))
    return "".join(lines)


__all__ = [
    "SceneLines",
    "SceneOrder",
    "SceneScriptError",
    "check",
    "check_line",
    "copied",
    "grade",
    "note_shared",
    "review_existing",
    "scenes_from",
    "settle",
    "shape_errors",
    "spoken_name",
    "tidy",
    "to_markdown",
    "unnamed",
    "write_scripts",
]
