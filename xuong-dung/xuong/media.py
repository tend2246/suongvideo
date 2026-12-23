"""Đọc thông tin media bằng ffprobe và làm ảnh thu nhỏ."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from typing import Any


class MediaLoi(ValueError):
    pass


def _chay(cmd: list[str], lay_nhat_ky: bool = False) -> str:
    try:
        p = subprocess.run(
            cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300, check=False
        )
    except FileNotFoundError as exc:
        raise MediaLoi(f"Máy chưa cài {cmd[0]}. Chạy lại CAI_DAT.bat.") from exc
    if p.returncode:
        raise MediaLoi(p.stderr.strip()[-400:] or f"{cmd[0]} lỗi")
    return p.stderr if lay_nhat_ky else p.stdout


def thong_tin(path: Path) -> dict[str, Any]:
    raw = json.loads(_chay(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)]))
    hinh = next((s for s in raw["streams"] if s["codec_type"] == "video"), None)
    tieng = next((s for s in raw["streams"] if s["codec_type"] == "audio"), None)
    out: dict[str, Any] = {
        "dai": float(raw["format"].get("duration") or 0), "co": path.stat().st_size,
        "rong": 0, "cao": 0, "fps": 0.0, "ma_hinh": "", "co_tieng": tieng is not None,
        "tan_so": int(tieng["sample_rate"]) if tieng else 0, "kenh": int(tieng["channels"]) if tieng else 0,
        "ma_tieng": tieng["codec_name"] if tieng else "",
    }  # fmt: skip
    if hinh:
        tu, mau = (int(v) for v in hinh.get("avg_frame_rate", "0/1").split("/"))
        rong, cao = int(hinh["width"]), int(hinh["height"])
        quay = next((abs(int(d.get("rotation", 0))) for d in hinh.get("side_data_list", []) if "rotation" in d), 0)
        if quay in (90, 270):
            rong, cao = cao, rong
        out |= {"rong": rong, "cao": cao, "fps": tu / mau if mau else 0.0, "ma_hinh": hinh["codec_name"]}
    return out


def anh_nho(nguon: Path, dich: Path, giay: float = 0.0, rong: int = 240) -> None:
    dich.parent.mkdir(parents=True, exist_ok=True)
    tua = ["-ss", f"{giay:.2f}"] if giay > 0 else []  # ảnh JPG mà có -ss thì ffmpeg không ra khung nào
    _chay(["ffmpeg", "-y", "-v", "error", *tua, "-i", str(nguon), "-frames:v", "1", "-vf", f"scale={rong}:-2",
           str(dich)])  # fmt: skip


def doan_den(path: Path) -> list[tuple[float, float]]:
    """Các đoạn màn hình đen từ 0,3 giây, dạng (bắt đầu, dài). Thu nhỏ trước khi dò cho nhanh."""
    ra = _chay(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-an", "-vf",
                "scale=90:-2,blackdetect=d=0.3:pic_th=0.96:pix_th=0.06", "-f", "null", "-"], lay_nhat_ky=True)  # fmt: skip
    return [(float(a), float(b)) for a, b in re.findall(r"black_start:([\d.]+) .*?black_duration:([\d.]+)", ra)]


def kiem_ban_xuat(path: Path, can_nhan_ai: bool) -> list[str]:
    """Những điều nên xem lại trước khi đăng. Chỉ nhắc, không chặn."""
    t = thong_tin(path)
    nhac: list[str] = []
    if not t["rong"]:
        return ["File không có hình."]
    if abs(t["rong"] / t["cao"] - 9 / 16) > 0.02:
        nhac.append(f"Khung {t['rong']}×{t['cao']} không phải khổ dọc 9:16.")
    if min(t["rong"], t["cao"]) < 1080:
        nhac.append(f"Độ phân giải thấp ({t['rong']}×{t['cao']}), nên xuất 1080×1920.")
    if not t["co_tieng"]:
        nhac.append("Video không có tiếng.")
    if not 15 <= t["dai"] <= 60:
        nhac.append(f"Dài {t['dai']:.0f} giây, ngoài khoảng 15–60 giây của quy trình.")
    for bat_dau, dai in doan_den(path):
        nhac.append(f"Màn hình đen {dai:.1f} giây từ giây {bat_dau:.1f}: kiểm tra khoảng trống hoặc nhạc dài hơn hình.")
    if can_nhan_ai:
        nhac.append("Video có nhân vật AI: phải bật nhãn nội dung AI khi đăng.")
    return nhac
