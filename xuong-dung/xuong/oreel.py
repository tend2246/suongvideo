"""Đổi gói tách lớp thành gói dự án của OpenReel (OREELPACK01) để mở thẳng trong trình sửa.

Cấu trúc file: 12 byte chữ ký, 4 byte độ dài manifest (little endian), manifest JSON, rồi các file media nối tiếp.
Xem `apps/web/src/services/project-package.ts` của OpenReel.
"""

from __future__ import annotations

import json
import struct
import time
import uuid
from pathlib import Path
from typing import Any

from xuong.auto_edit import dung_tu_dong
from xuong.media import thong_tin

CHU_KY = b"OREELPACK01\n"
BAN_SCHEMA = "1.2.0"
FONT = Path(__file__).parent / "phong" / "BeVietnamPro-Bold.ttf"
TEN_FONT = "Be Vietnam Pro"
# Cỡ chữ trong file .ass là chiều cao dòng (winAscent + winDescent của font), còn OpenReel tính theo cỡ em.
CAO_DONG_ASS = {"Be Vietnam Pro": 1.526, "DejaVu Sans": 1.164}
LE_NGANG_PHU_DE = 0.85  # phần bề ngang khung mà một dòng phụ đề được chiếm
MIME = {".mp4": "video/mp4", ".mov": "video/quicktime", ".wav": "audio/wav", ".mp3": "audio/mpeg", ".m4a": "audio/mp4",
        ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}  # fmt: skip


def _id() -> str:
    return str(uuid.uuid4())


def _bien_doi(x: float = 0, y: float = 0, vua: str = "cover") -> dict[str, Any]:
    return {"position": {"x": round(x, 2), "y": round(y, 2)}, "scale": {"x": 1, "y": 1}, "rotation": 0,
            "anchor": {"x": 0.5, "y": 0.5}, "opacity": 1, "fitMode": vua}  # fmt: skip


def _lech_tam(tam: list[float], rong: int, cao: int, khung: dict[str, Any]) -> tuple[float, float]:
    """Dời hình sao cho vùng cần xem nằm giữa khung mà không hở viền (giống bước crop của renderer cũ)."""
    if not rong or not cao:
        return 0.0, 0.0
    he_so = max(khung["rong"] / rong, khung["cao"] / cao)
    ra = []
    for t, canh, k in ((tam[0], rong * he_so, khung["rong"]), (tam[1], cao * he_so, khung["cao"])):
        du = (canh - k) / 2
        ra.append(min(max((0.5 - t) * canh, -du), du))
    return ra[0], ra[1]


def _chu(track: str, bat_dau: float, dai: float, chu: str, y: float, kieu: dict[str, Any], **them: Any) -> dict:
    return {"id": _id(), "trackId": track, "startTime": round(bat_dau, 4), "duration": round(dai, 4), "text": chu,
            "style": {"fontFamily": TEN_FONT, "fontWeight": "bold", "fontStyle": "normal", "color": "#FFFFFF",
                      "textAlign": "center", "verticalAlign": "middle", "lineHeight": 1.2, "letterSpacing": 0} | kieu,
            "transform": {"position": {"x": 0.5, "y": round(y, 4)}, "scale": {"x": 1, "y": 1}, "rotation": 0,
                          "anchor": {"x": 0.5, "y": 0.5}, "opacity": 1},
            "keyframes": [], **them}  # fmt: skip


def _phu_de(d: dict[str, Any], track: str, clip_canh: dict[int, str]) -> list[dict[str, Any]]:
    """Mỗi dòng phụ đề là một khối chữ trên lớp Phụ đề, gắn với cảnh của nó để dời cảnh thì phụ đề đi theo."""
    k, cao = d["kieu_phu_de"], d["khung"]["cao"]
    kieu = {"fontSize": round(k["co"] / CAO_DONG_ASS.get(k["font"], 1.2)), "color": k["mau"],
            "strokeColor": k["vien"], "strokeWidth": k["day_vien"] * 2}  # fmt: skip
    y = (cao - k["le_duoi"] - k["co"] / 2) / cao
    ra = []
    for p in d["phu_de"]:
        canh = max((c for c in d["canh"] if c["bat_dau"] <= p["bat_dau"] + 0.05), key=lambda c: c["bat_dau"],
                   default=None)  # fmt: skip
        them: dict[str, Any] = {"metadata": {"captionSource": "manual", "wrapWidthRatio": LE_NGANG_PHU_DE}}
        if canh:
            them["metadata"]["captionSourceClipId"] = clip_canh[canh["so"]]
        manh = p.get("nhan_manh")
        if manh and manh in p["chu"]:
            truoc, sau = p["chu"].split(manh, 1)
            them["runs"] = [{"text": t, "style": s} for t, s in
                            ((truoc, {}), (manh, {"color": k["mau_nhan"]}), (sau, {})) if t]  # fmt: skip
        ra.append(_chu(track, p["bat_dau"], p["ket_thuc"] - p["bat_dau"], p["chu"], y, kieu, **them))
    return ra


class _Du_An:
    def __init__(self, goc: Path, du_an: dict[str, Any]) -> None:
        self.goc, self.d, self.media, self.tep = goc, du_an, [], []

    def them_media(self, file: str, ten: str, loai: str) -> tuple[str, dict[str, Any]]:
        path = (self.goc / file).resolve()
        if not path.is_relative_to(self.goc.resolve()) or not path.is_file():
            raise ValueError(f"Gói thiếu file {file}")
        t = thong_tin(path)
        ma = _id()
        self.media.append({
            "id": ma, "name": ten, "type": loai, "fileHandle": None, "blob": None, "thumbnailUrl": None,
            "waveformData": None,
            "metadata": {"duration": 0 if loai == "image" else t["dai"], "width": t["rong"], "height": t["cao"],
                         "frameRate": 0 if loai == "image" else round(t["fps"], 3),
                         "codec": t["ma_tieng"] if loai == "audio" else t["ma_hinh"], "sampleRate": t["tan_so"],
                         "channels": t["kenh"], "fileSize": t["co"], "hasVideo": loai == "video",
                         "hasAudio": t["co_tieng"]},
        })  # fmt: skip
        self.tep.append((ma, path, MIME.get(path.suffix.lower(), "application/octet-stream")))
        return ma, t


def _clip(media: str, track: str, bat_dau: float, dai: float, vao: float = 0, toc_do: float = 1, **them: Any) -> dict:
    return {"id": _id(), "mediaId": media, "trackId": track, "startTime": round(bat_dau, 4), "duration": round(dai, 4),
            "inPoint": round(vao, 4), "outPoint": round(vao + dai * toc_do, 4), "effects": [], "audioEffects": [],
            "transform": _bien_doi(), "volume": 1, "keyframes": [],
            **({"speed": round(toc_do, 6)} if abs(toc_do - 1) > 1e-4 else {}), **them}  # fmt: skip


def _track(ten: str, loai: str, vai: str) -> dict[str, Any]:
    return {"id": _id(), "type": loai, "mode": "standard", "role": vai, "name": ten, "clips": [], "transitions": [],
            "locked": False, "hidden": False, "muted": False, "solo": False}  # fmt: skip


def dung_project(goc: Path, d: dict[str, Any], ma_project: str) -> tuple[dict[str, Any], list[tuple[str, Path, str]]]:
    kho = _Du_An(goc, d)
    khung = d["khung"]
    hinh, giong, nhac = _track("Cảnh", "video", "general"), _track("Giọng đọc", "audio", "dialogue"), None
    clip_canh: dict[int, str] = {}
    for c in d["canh"]:
        so, h = c["so"], c["hinh"]
        ten = f"Cảnh {so:02d}"
        anh = h["loai"] == "anh"
        ma, t = kho.them_media(h["file"], ten, "image" if anh else "video")
        vua = "contain" if h.get("vua") == "nen_mo" else "cover"
        x, y = _lech_tam(h.get("tam") or [0.5, 0.5], t["rong"], t["cao"], khung) if vua == "cover" else (0, 0)
        noi = {"xuongCanh": so}  # hình và giọng của một cảnh đi cùng nhau khi dời, cắt, xóa (xem editor/va.py)
        clip = _clip(ma, hinh["id"], c["bat_dau"], c["dai"], h.get("vao") or 0, h.get("toc_do") or 1, metadata=noi)
        clip_canh[so] = clip["id"]
        clip["transform"] = _bien_doi(x, y, vua)
        clip["volume"] = 0 if not anh and not t["co_tieng"] else 1
        if h.get("phong"):
            for truc in ("scale.x", "scale.y"):
                for giay, gia_tri in zip((0, c["dai"]), h["phong"], strict=True):
                    clip["keyframes"].append({"id": _id(), "time": round(giay, 4), "property": truc, "value": gia_tri,
                                              "easing": "linear"})  # fmt: skip
        hinh["clips"].append(clip)
        if c.get("giong"):
            ma, _ = kho.them_media(c["giong"]["file"], f"Giọng {so:02d}", "audio")
            giong["clips"].append(_clip(ma, giong["id"], c["bat_dau"], min(c["dai"], c["giong"]["dai"]),
                                        audioType="dialogue", metadata=noi))  # fmt: skip
    if d.get("nhac"):
        nhac = _track("Nhạc nền", "audio", "music") | {"syncLock": False}  # để xóa cảnh khép khoảng trống không bị chặn
        ma, t = kho.them_media(d["nhac"]["file"], "Nhạc nền", "audio")
        moc = 0.0
        while t["dai"] > 0 and moc < d["thoi_luong"] - 0.05:  # nhạc ngắn hơn video thì lặp lại, như renderer cũ
            clip = _clip(ma, nhac["id"], moc, min(t["dai"], d["thoi_luong"] - moc), audioType="music")
            clip["volume"] = d["nhac"].get("am_luong", 0.15)
            clip["metadata"] = {"liveDucking": {"enabled": True, "amountDb": 10, "attackMs": 120, "releaseMs": 350,
                                                "holdMs": 150}}  # fmt: skip
            nhac["clips"].append(clip)
            moc += t["dai"]
    tracks = [hinh, giong, *([nhac] if nhac else [])]
    text_clips = []
    if d["phu_de"]:
        phu_de = _track("Phụ đề", "text", "captions")
        tracks.insert(0, phu_de)
        text_clips += _phu_de(d, phu_de["id"], clip_canh)
    if d.get("chu_nhan_ai"):
        nhan = _track("Nhãn AI", "text", "general")
        tracks.insert(0, nhan)
        # Mỗi cảnh một khối nhãn gắn với cảnh đó, để xóa cảnh rồi khép khoảng trống thì nhãn không dài quá video.
        het = [c["bat_dau"] for c in d["canh"][1:]] + [d["thoi_luong"]]
        text_clips += [_chu(nhan["id"], c["bat_dau"], h - c["bat_dau"], d["chu_nhan_ai"], 0.05,
                            {"fontSize": 30, "backgroundColor": "rgba(0,0,0,0.5)"},
                            metadata={"captionSourceClipId": clip_canh[c["so"]]})
                       for c, h in zip(d["canh"], het, strict=True)]  # fmt: skip
    gio = int(time.time() * 1000)
    project = {
        "id": ma_project, "name": d["ten"], "createdAt": gio, "modifiedAt": gio,
        "settings": {"width": khung["rong"], "height": khung["cao"], "frameRate": khung["fps"], "sampleRate": 48000,
                     "channels": 2},
        "mediaLibrary": {"items": kho.media},
        "timeline": {"tracks": tracks, "subtitles": [], "duration": d["thoi_luong"], "markers": [],
                     "backgroundFillMode": "blur"},
        "textClips": text_clips,
    }  # fmt: skip
    return project, kho.tep


def ghi_goi(goc: Path, d: dict[str, Any], ma_project: str, dich: Path, *, mau: str = "goc") -> Path:
    project, tep = dung_project(goc, d, ma_project)
    if mau != "goc":
        dung_tu_dong(project, mau)
    return dong_goi(project, tep, dich)


def dong_goi(project: dict, tep: list[tuple[str, Path, str]], dich: Path) -> Path:
    font = FONT.read_bytes()
    manifest = {
        "version": 1,
        "projectJson": json.dumps({"version": BAN_SCHEMA, "project": project}, ensure_ascii=False),
        "assets": [{"id": ma, "size": p.stat().st_size, "type": loai} for ma, p, loai in tep],
        "fonts": [{"family": TEN_FONT, "status": "embedded", "size": len(font), "type": "font/ttf"}],
    }
    raw = json.dumps(manifest, ensure_ascii=False).encode()
    dich.parent.mkdir(parents=True, exist_ok=True)
    tam = dich.with_suffix(".tam")
    with tam.open("wb") as f:
        f.write(CHU_KY + struct.pack("<I", len(raw)) + raw)
        for _, p, _ in tep:
            f.write(p.read_bytes())
        f.write(font)
    tam.replace(dich)
    return dich


def doc_manifest(path: Path) -> dict[str, Any]:
    with path.open("rb") as f:
        dau = f.read(16)
        if dau[:12] != CHU_KY:
            raise ValueError("Không phải gói dự án OpenReel.")
        dai = struct.unpack("<I", dau[12:])[0]
        manifest = json.loads(f.read(dai))
    can = (
        16
        + dai
        + sum(a["size"] for a in manifest["assets"])
        + sum(x.get("size") or 0 for x in manifest.get("fonts") or [])
    )
    if can != path.stat().st_size:
        raise ValueError("Gói dự án bị thiếu dữ liệu.")
    return manifest
