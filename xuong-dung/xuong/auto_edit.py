"""Áp hiệu ứng OpenReel lên timeline mới, trước khi đóng gói OREELPACK01."""

from __future__ import annotations

import uuid
from itertools import pairwise

# Tên và đơn vị theo packages/core/src/video/transition-default-params.ts của OpenReel.
SHOP = (
    ("zoom", 0.23, {"scale": 1.55, "center": {"x": 0.5, "y": 0.5}}),
    ("whipPan", 0.20, {"direction": "right", "blurIntensity": 0.65}),
    ("colorSplit", 0.17, {"maxOffset": 10, "angle": 0}),
    ("push", 0.23, {"direction": "left"}),
    ("filmBurn", 0.27, {"intensity": 0.45, "warmth": 0.7}),
    ("whipPan", 0.20, {"direction": "left", "blurIntensity": 0.65}),
    ("crossZoom", 0.27, {"center": {"x": 0.5, "y": 0.5}, "intensity": 0.6}),
    ("crossfade", 0.23, {"curve": "ease"}),
)
NHE = (
    ("crossfade", 0.30, {"curve": "ease"}),
    ("wipe", 0.27, {"direction": "left", "softness": 0.4}),
    ("slide", 0.25, {"direction": "left", "pushOut": False}),
)


def dung_tu_dong(project: dict, mau: str) -> None:
    """Chỉ sửa lớp hình. Các cửa sổ chuyển cảnh cùng dùng tối đa 1/3 mỗi đầu clip."""
    track = next(t for t in project["timeline"]["tracks"] if t["type"] == "video")
    clips = track["clips"]
    if not clips or track["transitions"] or any(c["effects"] for c in clips):
        return
    fps = project["settings"]["frameRate"]
    if fps <= 0:
        return
    nhe = mau == "nhe"
    mau_cat = NHE if nhe else SHOP
    for clip in clips:
        for loai, gia_tri in (("contrast", 1.02 if nhe else 1.06), ("saturation", 1.03 if nhe else 1.08)):
            clip["effects"].append(
                {"id": str(uuid.uuid4()), "type": loai, "enabled": True, "params": {"value": gia_tri}}
            )

    def them(clip: dict, loai: str, giay: float, params: dict, sau: dict | None = None, *, canh: str = "") -> None:
        ngan = min(clip["duration"], sau["duration"]) if sau else clip["duration"]
        frames = min(round(giay * fps), int(ngan * fps / 3))
        if frames < 2:
            return
        lien_ket = {"clipBId": sau["id"]} if sau else {"edge": canh}
        track["transitions"].append(
            {
                "id": str(uuid.uuid4()),
                "clipAId": clip["id"],
                **lien_ket,
                "type": loai,
                "duration": frames / fps,
                "params": dict(params),
            }
        )

    them(clips[0], "crossfade", 0.17, {"curve": "ease"}, canh="in")
    for i, (truoc, sau) in enumerate(pairwise(clips)):
        # Colab làm tròn riêng thời điểm và độ dài đến mili giây.
        lech = sau["startTime"] - (truoc["startTime"] + truoc["duration"])
        if abs(round(lech, 4)) <= 0.001:
            them(truoc, *mau_cat[i % len(mau_cat)], sau=sau)
    them(clips[-1], "crossfade", 0.30, {"curve": "ease"}, canh="out")
