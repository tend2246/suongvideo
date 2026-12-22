"""Dán nhãn từng đoạn clip tự quay bằng V1 qua Model Gateway (D-079).

Model hay tự tin quá mức (Xuan và cộng sự, EMNLP 2025) nên không dùng điểm tự chấm. Mỗi đoạn được hỏi hai lần với hai bộ
khung hình khác nhau; độ tin cậy là mức hai lần trả lời giống nhau.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal, TypeVar

import cv2
import numpy as np
from pydantic import BaseModel, Field

from src.models.gateway import ModelGateway
from src.models.prompts import render

ROLES = {
    "hook_visual": "hình bắt mắt, lạ hoặc chuyển động mạnh, hợp mở đầu",
    "product_reveal": "sản phẩm vừa được đưa ra hoặc lộ ra",
    "unboxing": "mở hộp, bóc gói, lấy sản phẩm ra",
    "product_overview": "thấy trọn sản phẩm",
    "closeup_detail": "cận cảnh chi tiết, chất liệu, chữ, cổng, nút",
    "how_to_use": "các bước dùng, kết nối, đeo, lắp",
    "demo_action": "sản phẩm đang được thao tác hoặc đang chạy",
    "proof_visual": "thấy kết quả: màn hình báo, số đo, trước và sau",
    "comparison": "đặt cạnh nhau để so sánh",
    "lifestyle_context": "dùng trong đời thường, ngoài trời, bàn làm việc",
    "cta_product": "sản phẩm đứng yên, rõ, gọn, hợp chốt đơn",
}
Role = Literal[
    "hook_visual", "product_reveal", "unboxing", "product_overview", "closeup_detail", "how_to_use", "demo_action",
    "proof_visual", "comparison", "lifestyle_context", "cta_product",
]  # fmt: skip
FRAMES = ((0.10, 0.37, 0.63, 0.90), (0.22, 0.48, 0.74, 0.97))  # hai lần hỏi, hai bộ khung khác nhau
PROMPTS = Path(__file__).resolve().parents[2] / "prompts" / "V1"
FLAGS = ("shot_type", "product_visible", "has_human_face", "has_text_overlay")


class OwnTag(BaseModel):
    action_vi: str = Field(min_length=1)
    role_tags: list[Role] = Field(min_length=1, max_length=3)
    shot_type: Literal["can", "trung", "toan", "pov", "man_hinh"]
    objects: list[str] = Field(max_length=6)
    product_visible: bool
    has_human_face: bool
    has_text_overlay: bool


class OwnView(BaseModel):
    """Câu hỏi có/không: model nhỏ trả lời đúng hơn hẳn so với bảo nó tự mô tả cho khác nhau (D-083)."""

    chu_in: bool
    cong_nut: bool
    dang_mo: bool
    cam_day: bool
    tay_cam: bool


class EmptyFrame(BaseModel):
    vat_o_gan: str
    co_tay: bool
    chi_co_nen: bool


class LabelError(RuntimeError):
    """Model không trả lời được cho một đoạn; lần chạy sau thử lại."""


M = TypeVar("M", bound=BaseModel)


def ask_json(
    gateway: ModelGateway, task_id: str, schema: type[M], prompt: Path, variables: dict[str, Any], **kw: Any
) -> M:
    """Gọi tác vụ có sẵn với prompt riêng; giữ model và giới hạn của tác vụ, thử lại một lần."""
    task = gateway.task(task_id)
    text = render(prompt, variables)[0]
    status = ""
    for _ in range(2):
        res = gateway.json_prompt(
            task_id, schema, text, temperature=task.temperature, max_tokens=task.max_tokens, num_ctx=task.num_ctx,
            timeout_s=task.timeout_s, **kw,
        )  # fmt: skip
        if res.output is not None:
            return schema.model_validate(res.output)
        status = res.status
    raise LabelError(f"{task_id} không trả lời được ({status})")


def _frame(cap: Any, sec: float) -> Any:
    cap.set(cv2.CAP_PROP_POS_MSEC, sec * 1000)
    ok, frame = cap.read()
    return frame if ok else None


def _fit(frame: Any, side: int) -> Any:
    k = side / max(frame.shape[:2])
    return cv2.resize(frame, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)


def _jpg(image: Any) -> bytes:
    data: bytes = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tobytes()
    return data


def contact_sheet(video: Path, start: float, end: float, ratios: tuple[float, ...], cell: int = 448) -> bytes:
    cap = cv2.VideoCapture(str(video))
    cells = []
    for r in ratios:
        frame = _frame(cap, start + (end - start) * r)
        if frame is None:
            continue
        small = _fit(frame, cell)
        box = np.zeros((cell, cell, 3), np.uint8)
        y, x = (cell - small.shape[0]) // 2, (cell - small.shape[1]) // 2
        box[y : y + small.shape[0], x : x + small.shape[1]] = small
        cells.append(box)
    cap.release()
    if not cells:
        raise LabelError(f"không lấy được khung hình ở giây {start:.1f}")
    cells += [np.zeros_like(cells[0])] * (4 - len(cells))
    return _jpg(np.vstack([np.hstack(cells[:2]), np.hstack(cells[2:4])]))


def empty_checker(video: Path, gateway: ModelGateway) -> Callable[[float], bool]:
    """Hỏi một khung có phải chỉ có nền không. Không nhắc tên sản phẩm: nhắc thì model thấy cả ở khung trống."""

    def is_empty(sec: float) -> bool:
        cap = cv2.VideoCapture(str(video))
        frame = _frame(cap, sec)
        cap.release()
        if frame is None:
            return False
        seen = ask_json(
            gateway, "V1", EmptyFrame, PROMPTS / "empty_frame_v1.md", {}, images=[_jpg(_fit(frame, 640))],
            subject_ref=f"{video.stem}@{sec:.1f}",
        )  # fmt: skip
        return seen.chi_co_nen and not seen.co_tay

    return is_empty


def agreement(a: dict[str, Any], b: dict[str, Any]) -> float:
    ra, rb = set(a["role_tags"]), set(b["role_tags"])
    flags = sum(a[k] == b[k] for k in FLAGS) / len(FLAGS)
    return float(round(0.6 * len(ra & rb) / len(ra | rb) + 0.4 * flags, 3))


def label(video: Path, seg: dict[str, Any], gateway: ModelGateway, *, product: str, hint: str = "") -> dict[str, Any]:
    variables = {
        "product": product, "hint": hint, "camera": seg["camera"], "duration": round(seg["end"] - seg["start"], 1),
        "roles": ROLES,
    }  # fmt: skip
    a, b = (
        ask_json(
            gateway, "V1", OwnTag, PROMPTS / "own_label_v1.md", variables, subject_ref=seg["id"],
            images=[contact_sheet(video, seg["start"], seg["end"], ratios)],
        ).model_dump()
        for ratios in FRAMES
    )  # fmt: skip
    both = [r for r in a["role_tags"] if r in b["role_tags"]]
    out = dict(a)
    out["role_tags"] = both or list(dict.fromkeys(a["role_tags"]))
    for k in ("has_human_face", "has_text_overlay"):  # cờ rủi ro: một trong hai lần thấy là tính có
        out[k] = a[k] or b[k]
    out["product_visible"] = a["product_visible"] and b["product_visible"]
    out["confidence"] = agreement(a, b)
    return out


def look(video: Path, seg: dict[str, Any], gateway: ModelGateway, *, product: str) -> dict[str, Any]:
    sheet = contact_sheet(video, seg["start"], seg["end"], FRAMES[0])
    view = ask_json(
        gateway, "V1", OwnView, PROMPTS / "own_view_v1.md", {"product": product}, images=[sheet], subject_ref=seg["id"]
    )
    return view.model_dump()


def scene_text(tag: dict[str, Any], view: dict[str, Any] | None) -> str:
    """Mô tả cảnh kèm chi tiết thấy được, để các cảnh "cầm và xoay hộp" không còn giống hệt nhau."""
    text = str(tag["action_vi"]).strip().rstrip(".")
    if not view:
        return text
    seen = [
        ("cam_day", "đang cắm dây", "cắm dây"), ("dang_mo", "đang mở nắp, thấy bên trong", "mở nắp"),
        ("cong_nut", "thấy cổng cắm hoặc nút", "cổng"), ("chu_in", "thấy chữ in trên sản phẩm", "chữ"),
    ]  # fmt: skip
    extra = [say for key, say, word in seen if view[key] and word not in text.lower()]
    return "; ".join([text, *extra])


__all__ = [
    "FRAMES",
    "ROLES",
    "LabelError",
    "OwnTag",
    "agreement",
    "ask_json",
    "contact_sheet",
    "empty_checker",
    "label",
    "look",
    "scene_text",
]
