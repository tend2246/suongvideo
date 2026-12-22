"""Viết kịch bản từ thông tin sản phẩm đã khai và các cảnh tự quay đã dán nhãn, không cần video của người khác (D-079).

L7 viết từng câu cho một cảnh cụ thể nên lời luôn có hình đi kèm. Code kiểm từng câu: cảnh có thật và không lặp, lời vừa
độ dài cảnh, con số và tính năng phải có trong thông tin đã khai. Sai thì viết lại; hết lượt vẫn sai thì nhãn SUA.
Kết quả cùng định dạng `scripts/latest.json`, thêm `clip_id` cho mỗi câu.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from src.assets.own_scan import CLIP_PREFIX, merge_review
from src.models.gateway import ModelGateway
from src.production import facts as fx
from src.production import scene_review as sr

PROMPT = Path(__file__).resolve().parents[2] / "prompts" / "L7" / "scene_script_v1.md"
ANGLES = [
    "đặt câu hỏi về một tình huống quen thuộc của người mua",
    "chỉ thẳng vào chi tiết lạ nhất trên hình",
    "nói ngay thông tin đáng chú ý nhất",
    "rủ người xem cùng xem kỹ sản phẩm",
]
BUDGET = 0.8  # báo cho model 80% số từ thật vì nó hay viết quá tay
_JUNK = re.compile(r"^\s*(?:\[[^\]]*\]|cảnh \d+\s*:)\s*|[\"“”]+", re.IGNORECASE)
_WORD_NUMBER = re.compile(
    r"\b(?:một|hai|ba|bốn|năm|sáu|bảy|tám|chín|mười|mươi|trăm|nghìn|ngàn|triệu|vài|nửa)\s+"
    r"(?:giờ|tiếng|phút|giây|ngày|tháng|năm|nghìn|ngàn|triệu|trăm|mét|phần trăm|đồng|lần)\b"
)


class SceneLine(BaseModel):
    canh: int
    loi_thoai: str = Field(max_length=200)


class SceneScript(BaseModel):
    tieu_de: str = Field(max_length=80)
    beats: list[SceneLine] = Field(min_length=3, max_length=12)


Write = Callable[[dict[str, Any]], dict[str, Any]]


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
                "words": words, "budget": int(words * BUDGET), "hinh": tag["action_vi"], "vat": tag["objects"],
                "proof": bool(proof & set(tag["role_tags"])),
            }
        )  # fmt: skip
    return out


def clean(script: dict[str, Any]) -> dict[str, Any]:
    """Bỏ rác model hay chèn vào lời; vai trò câu theo vị trí, không hỏi model."""
    last = len(script["beats"]) - 1
    beats = [
        b
        | {
            "phan": "hook" if i == 0 else "cta" if i == last else "body",
            "loi_thoai": _JUNK.sub("", b["loi_thoai"]).strip(),
        }
        for i, b in enumerate(script["beats"])
    ]
    return script | {"tieu_de": _JUNK.sub("", script["tieu_de"]).strip(), "beats": beats}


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
    return out


def write_scripts(
    scenes: list[dict[str, Any]],
    *,
    product: str,
    facts: str,
    cfg: dict[str, Any],
    write: Write,
    gateway: Any = None,
) -> list[dict[str, Any]]:
    """Có `gateway` thì lời phải qua cả kiểm theo nghĩa (L10) và được chấm điểm (L8); bản tốt nhất đứng đầu."""
    rules = cfg["own_source"]["script"]
    if len(scenes) < 3:
        raise SceneScriptError(f"mới có {len(scenes)} cảnh dùng được, cần ít nhất 3. Quay thêm hoặc duyệt thêm cảnh.")
    fact_list = [f.strip() for f in facts.split(";") if f.strip()]
    specs = [f for f in fact_list if fx.NUMBER.search(f) and not f.lower().startswith("giá")]
    if specs and not any(s["proof"] for s in scenes):
        print(f"Chưa có cảnh chứng minh cho: {'; '.join(specs)}. Quay thêm cận cảnh hoặc cảnh đang dùng.")
    base = {
        "product": product, "facts": fact_list, "scenes": scenes,
        "min_beats": min(rules["min_beats"], len(scenes)), "max_beats": min(rules["max_beats"], len(scenes)),
    }  # fmt: skip
    clip_of = {s["so"]: s["clip_id"] for s in scenes}
    seen = {s["clip_id"]: s["hinh"] for s in scenes}
    out = []
    for n in range(int(rules["count"])):
        best: tuple[dict[str, Any], list[str]] | None = None
        previous, errors = "", list[str]()
        for _ in range(int(rules["tries"])):
            turn = {"number": n + 1, "angle": ANGLES[n % len(ANGLES)], "previous": previous, "errors": errors}
            script = clean(write(base | turn))
            errors = check(script, scenes, facts, cfg, product)
            if not errors and gateway is not None:
                lines = [b | {"clip_id": clip_of[b["canh"]]} for b in script["beats"]]
                errors = sr.check_meaning(gateway, lines, seen, product=product, facts=facts)
            if best is None or len(errors) < len(best[1]):
                best = (script, errors)
            if not errors:
                break
            previous = json.dumps(
                [{"canh": b["canh"], "loi_thoai": b["loi_thoai"]} for b in script["beats"]], ensure_ascii=False
            )
        assert best is not None
        script, wrong = best
        beats = [
            {"phan": b["phan"], "loi_thoai": b["loi_thoai"], "clip_id": clip_of.get(b["canh"])} for b in script["beats"]
        ]
        out.append(
            {
                "script_id": f"KB{n + 1:02d}", "status": "SUA" if wrong else "DANG", "tieu_de": script["tieu_de"],
                "beats": beats, "loi_can_sua": wrong,
            }
        )  # fmt: skip
        if gateway is not None:
            grade(out[-1], seen, product=product, facts=facts, cfg=cfg, gateway=gateway)
        print(f"  {out[-1]['script_id']} [{out[-1]['status']}] {script['tieu_de']}", flush=True)
    return sorted(out, key=sr.rank) if gateway is not None else out


def grade(
    script: dict[str, Any], seen: dict[str, str], *, product: str, facts: str, cfg: dict[str, Any], gateway: Any
) -> None:
    """Chấm điểm rồi gắn nhãn: DANG khi hết lỗi và điểm kỹ thuật đạt (11.7)."""
    script["diem"] = d = sr.score_script(gateway, script["beats"], seen, product=product, cfg=cfg)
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
    return sorted(scripts, key=sr.rank)


def gateway_writer(gateway: ModelGateway) -> Write:
    from src.assets.own_label import ask_json

    return lambda variables: ask_json(gateway, "L7", SceneScript, PROMPT, variables).model_dump()


def to_markdown(scripts: Sequence[dict[str, Any]]) -> str:
    lines = ["# Kịch bản\n"]
    for s in scripts:
        lines.append(f"\n## {s['script_id']} · {s['status']} · {s['tieu_de']}\n\n")
        if "diem" in s:
            lines.append(f"Điểm máy chấm, chỉ để tham khảo: {sr.describe(s['diem'])}\n\n")
        lines += [f"- **{b['phan']}**: {b['loi_thoai']}\n" for b in s["beats"]]
        if s.get("loi_can_sua"):
            lines.append("\nCần sửa:\n\n" + "".join(f"- {e}\n" for e in s["loi_can_sua"]))
    return "".join(lines)


__all__ = ["SceneScript", "SceneScriptError", "check", "check_line", "clean", "gateway_writer", "grade",
           "review_existing", "scenes_from", "to_markdown", "write_scripts"]  # fmt: skip
