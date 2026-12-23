"""Xuất kết quả của Plan A / Plan B thành GÓI TÁCH LỚP để sửa ngoài Colab.

Chỉ đọc kết quả đã có, không sửa quy trình cũ. Chỉ dùng thư viện chuẩn và ffmpeg nên dán thẳng vào Colab được.

Gói là một file `<mã>.zip`:
    du_an.json          timeline: từng cảnh, lời, phụ đề, nhạc, nhãn AI
    lop/canh_01.mp4     hình của từng cảnh, KHÔNG có phụ đề, còn dư đầu đuôi để kéo dài
    lop/giong_01.wav    giọng đọc của từng cảnh
    lop/nhac.*          nhạc nền (nếu có)
    ban_ghep.mp4        bản ghép sẵn để xem nhanh
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import shutil
import sqlite3
import subprocess
import tempfile
import unicodedata
import urllib.request
import zipfile
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

DINH_DANG = "xuong-dung/1"
RONG, CAO, FPS = 1080, 1920, 30
DU_GIAY = 1.0  # phần dư mỗi đầu cảnh, để kéo dài cảnh khi sửa
KIEU_PHU_DE = {"font": "Be Vietnam Pro", "co": 64, "mau": "#FFFFFF", "mau_nhan": "#FFE500", "vien": "#000000",
               "day_vien": 4, "le_duoi": 420}  # fmt: skip


# Cùng phông với Xưởng và Plan A (giấy phép OFL). Cỡ chữ trong file .ass là chiều cao dòng, nên đổi phông phải đổi cỡ.
PHONG = "Be Vietnam Pro"
PHONG_URL = "https://raw.githubusercontent.com/google/fonts/main/ofl/bevietnampro/BeVietnamPro-Bold.ttf"
PHONG_SHA256 = "7f738fe5c43c8872807b20e2d30d42163618de8a4daf7f48a939adac32c16847"
THU_MUC_PHONG = Path("/usr/local/share/fonts")
CAO_DONG = {"Be Vietnam Pro": 1.526, "DejaVu Sans": 1.164}
TEP_DUYET = "duyet_tu_xuong.txt"


class XuatLoi(RuntimeError):
    pass


def _chay(cmd: list[str]) -> str:
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    if p.returncode:
        raise XuatLoi(f"{cmd[0]} lỗi: {p.stderr[-600:]}")
    return p.stdout


def do_dai(path: Path) -> float:
    out = _chay(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)])
    return float(out.strip())


def _ma_an_toan(text: str) -> str:
    text = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"[^A-Za-z0-9_-]+", "-", text).strip("-_")[:80] or "video"


def cat_canh(nguon: Path, dich: Path, bat_dau: float, dai: float, can: float) -> None:
    """Cắt hình một cảnh, bỏ tiếng. Nguồn ngắn hơn `can` giây thì giữ khung cuối cho đủ."""
    he_so = f"min(1,max({RONG}/iw,{CAO}/ih))"  # chỉ thu nhỏ, giữ nguyên cả khung hình để còn chỉnh bố cục
    vf = f"scale=w='2*trunc(iw*{he_so}/2)':h='2*trunc(ih*{he_so}/2)',fps={FPS},setsar=1"
    if can > dai:
        vf += f",tpad=stop_mode=clone:stop_duration={can - dai:.3f}"
    _chay(["ffmpeg", "-y", "-v", "error", "-ss", f"{bat_dau:.3f}", "-t", f"{dai:.3f}", "-i", str(nguon), "-an",
           "-vf", vf, "-t", f"{max(dai, can):.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "17",
           "-g", str(FPS), "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(dich)])  # fmt: skip


def cat_giong(nguon: Path, dich: Path, bat_dau: float, dai: float) -> None:
    """Đệm im lặng cho dài đúng bằng cảnh. Giọng ngắn hơn hình thì khi xóa hay cắt cảnh, trình sửa khép hai lớp lệch nhau."""
    _chay(["ffmpeg", "-y", "-v", "error", "-ss", f"{bat_dau:.3f}", "-t", f"{dai:.3f}", "-i", str(nguon), "-af", "apad",
           "-t", f"{dai:.3f}", "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", str(dich)])  # fmt: skip


def _giay(ts: str) -> float:
    h, m, s = ts.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def _mau_ass(ma: str) -> str:
    """&HAABBGGRR → #RRGGBB"""
    so = ma.strip().strip("&").lstrip("Hh").rjust(8, "0")[-6:]
    return f"#{so[4:6]}{so[2:4]}{so[0:2]}".upper()


def doc_ass(text: str) -> tuple[list[dict[str, Any]], dict[str, Any], str | None]:
    """(phụ đề, kiểu chữ, chữ của nhãn AI). Dòng kiểu `Nhan` là nhãn chạy suốt video, không phải lời đọc."""
    kieu = dict(KIEU_PHU_DE)
    phu_de: list[dict[str, Any]] = []
    nhan: str | None = None
    cot: list[str] = []
    for line in text.splitlines():
        if line.startswith("Format:") and "Fontname" in line:
            cot = [c.strip() for c in line.removeprefix("Format:").split(",")]
        elif line.startswith("Style:"):
            st = dict(zip(cot, [v.strip() for v in line.removeprefix("Style:").split(",")], strict=False))
            if st.get("Name") == "Default":
                kieu |= {"font": st["Fontname"], "co": float(st["Fontsize"]), "mau": _mau_ass(st["PrimaryColour"]),
                         "vien": _mau_ass(st["OutlineColour"]), "day_vien": float(st["Outline"]),
                         "le_duoi": float(st["MarginV"])}  # fmt: skip
        elif line.startswith("Dialogue:"):
            o = line.removeprefix("Dialogue:").split(",", 9)
            tho = o[9]
            m = re.search(r"\{\\c(&H[0-9A-Fa-f]+)&?\}(.*?)\{\\r\}", tho)
            chu = re.sub(r"\s+", " ", re.sub(r"\{[^}]*\}", "", tho).replace(r"\N", " ")).strip()
            if o[3].strip() == "Nhan":
                nhan = chu
                continue
            cue: dict[str, Any] = {"bat_dau": _giay(o[1].strip()), "ket_thuc": _giay(o[2].strip()), "chu": chu}
            if m:
                cue["nhan_manh"] = re.sub(r"\s+", " ", m.group(2).replace(r"\N", " ")).strip()
                kieu["mau_nhan"] = _mau_ass(m.group(1))
            phu_de.append(cue)
    return phu_de, kieu, nhan


def _doc_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def _dong_goi(tam: Path, du_an: dict[str, Any], thu_muc_ra: Path) -> Path:
    (tam / "du_an.json").write_text(json.dumps(du_an, ensure_ascii=False, indent=1), encoding="utf-8")
    thu_muc_ra.mkdir(parents=True, exist_ok=True)
    dich = thu_muc_ra / f"{du_an['ma']}.zip"
    with tempfile.TemporaryDirectory() as t:
        zip_tam = Path(t) / "goi.zip"
        with zipfile.ZipFile(zip_tam, "w", zipfile.ZIP_STORED) as zf:  # media đã nén sẵn
            for f in sorted(p for p in tam.rglob("*") if p.is_file()):
                zf.write(f, f.relative_to(tam).as_posix())
        dang_chep = dich.with_name(dich.name + ".dang_chep")  # máy đang chờ nhận sẽ không đọc file chép dở
        shutil.copyfile(zip_tam, dang_chep)
        dang_chep.replace(dich)
    return dich


def thu_xuat(ham: Callable[..., Any], *a: Any, **k: Any) -> None:
    """Gọi ngay sau bước dựng: xuất lỗi thì chỉ báo, không che lỗi của bước dựng và không dừng notebook."""
    print("\nĐang xuất gói tách lớp cho Xưởng Dựng…")
    try:
        ham(*a, **k)
    except Exception as exc:  # noqa: BLE001
        print(f"CHƯA XUẤT ĐƯỢC GÓI: {exc}\nMuốn xuất lại: tick XUAT_LAI ở ô cuối cùng rồi chạy ô đó.")
    else:
        print("Gói nằm ở Drive: suongvideo/xuong_dung/. Mở Xưởng Dựng trên máy để nhận và sửa.")


def _khung(ma: str, ten: str, plan: str, san_pham: str) -> dict[str, Any]:
    return {
        "dinh_dang": DINH_DANG, "ma": _ma_an_toan(ma), "ten": ten, "plan": plan, "san_pham": san_pham,
        "tao_luc": datetime.now().astimezone().isoformat(timespec="seconds"),
        "khung": {"rong": RONG, "cao": CAO, "fps": FPS},
        "thoi_luong": 0.0, "can_nhan_ai": plan == "B", "chu_nhan_ai": None,
        "canh": [], "phu_de": [], "kieu_phu_de": dict(KIEU_PHU_DE), "nhac": None,
        "ban_ghep": None, "qa": None, "diem": None, "trung": [], "chung_canh": [], "mo_ta_dang": "",
    }  # fmt: skip


def soan_mo_ta(loi: list[str], the: str, ten: str) -> str:
    """Mô tả đăng: câu mở đầu, câu mời cuối và hashtag. Chỉ dùng lời đã có trong video nên không nói thêm tính năng nào.

    `the` để trống thì lấy tên sản phẩm làm hashtag."""
    cau = [c.strip() for c in loi if c.strip()]
    chon = [cau[0], cau[-1]] if len(cau) > 1 else cau
    chu = " ".join(c if c[-1] in ".!?…" else f"{c}." for c in chon)
    if the.strip():
        tu = the.split("#") if "#" in the else re.split(r"[\s,;]+", the)
        nhan = [re.sub(r"[^\w]+", "", x) for x in tu]
    else:
        nhan = [_ma_an_toan(ten).replace("-", "").lower()] if ten.strip() else []
    return f"{chu}\n{' '.join(f'#{x}' for x in dict.fromkeys(nhan) if x)}".strip()


# ---------------------------------------------------------------- Plan A


def xuat_plan_a(
    run_dir: Path, db: Path, thu_muc_ra: Path, *, ten: str = "", nhac: Path | None = None, diem: Path | None = None,
    trung: list[str] | None = None, chung_canh: list[dict[str, Any]] | None = None, the: str = "",
    ten_san_pham: str = "",
) -> Path:  # fmt: skip
    """`run_dir` là thư mục của `run_pipeline_a`; `db` là footage.db (chỉ mở để đọc)."""
    run_dir = Path(run_dir)
    plan = _doc_json(run_dir / "edit_plan.json")
    if not plan or not (run_dir / "voice_master.wav").is_file():
        raise XuatLoi(f"{run_dir} thiếu edit_plan.json hoặc voice_master.wav")
    du_an = _khung(run_dir.name, ten or plan.get("title_internal") or run_dir.name, "A", str(plan["product_id"]))
    ai = plan.get("pipeline_type") == "ai_character" or bool(plan.get("disclosure_required"))
    du_an["can_nhan_ai"] = ai
    du_an["chu_nhan_ai"] = "Nội dung do AI tạo" if ai else None
    conn = sqlite3.connect(f"{Path(db).resolve().as_uri()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    slots = {int(s["slot_id"]): s for s in plan["slots"]}
    with tempfile.TemporaryDirectory() as t:
        tam = Path(t)
        (tam / "lop").mkdir()
        moc = 0.0
        try:
            for so, d in enumerate(plan["slot_details"], 1):
                clip = conn.execute("SELECT * FROM clips WHERE clip_id = ?", (d["clip_id"],)).fetchone()
                if clip is None:
                    raise XuatLoi(f"không thấy cảnh {d['clip_id']} trong {db}")
                dai = float(d.get("slot_duration_sec") or d["audio_duration_sec"])
                toc_do = 1.0 / float((d.get("fit") or {}).get("stretch") or 1.0)
                vao = float(d["clip_start_sec"])
                dau = max(float(clip["start_ms"]) / 1000, vao - DU_GIAY)
                can_nguon = dai * toc_do
                cuoi = min(float(clip["end_ms"]) / 1000, vao + can_nguon + DU_GIAY)
                hinh = f"lop/canh_{so:02d}.mp4"
                cat_canh(Path(clip["file_path"]), tam / hinh, dau, cuoi - dau, vao - dau + can_nguon)
                canh: dict[str, Any] = {
                    "so": so, "bat_dau": round(moc, 3), "dai": round(dai, 3), "vai_tro": str(d.get("role") or
                    slots.get(int(d["slot_id"]), {}).get("role") or ""), "loi": str(d.get("voiceover_vi") or ""),
                    "mo_ta": d.get("visual_action") or "",
                    "hinh": {"file": hinh, "loai": "video", "vao": round(vao - dau, 3), "toc_do": round(toc_do, 6),
                             "vua": "phu", "tam": _tam(clip["focus_region_json"])},
                    "giong": None,
                }  # fmt: skip
                if canh["loi"].strip():
                    giong = f"lop/giong_{so:02d}.wav"
                    cat_giong(run_dir / "voice_master.wav", tam / giong, moc, dai)
                    canh["giong"] = {"file": giong, "dai": canh["dai"]}
                du_an["canh"].append(canh)
                moc += dai
        finally:
            conn.close()
        du_an["thoi_luong"] = round(moc, 3)
        ass = run_dir / "subtitles.ass"
        if ass.is_file():
            du_an["phu_de"], du_an["kieu_phu_de"], _ = doc_ass(ass.read_text(encoding="utf-8"))
        if nhac:
            ten_nhac = f"lop/nhac{Path(nhac).suffix.lower()}"
            shutil.copyfile(nhac, tam / ten_nhac)
            du_an["nhac"] = {"file": ten_nhac, "am_luong": 0.15}
        if (run_dir / "final.mp4").is_file():
            shutil.copyfile(run_dir / "final.mp4", tam / "ban_ghep.mp4")
            du_an["ban_ghep"] = "ban_ghep.mp4"
        du_an["qa"] = _doc_json(run_dir / "qa_report.json")
        du_an["diem"] = _doc_json(Path(diem)) if diem else None
        du_an["trung"] = list(trung or [])
        du_an["chung_canh"] = list(chung_canh or [])
        du_an["mo_ta_dang"] = soan_mo_ta([c["loi"] for c in du_an["canh"]], the, ten_san_pham)
        return _dong_goi(tam, du_an, Path(thu_muc_ra))


def _tam(raw: str | None) -> list[float]:
    """Tâm vùng cần giữ khi cắt khung, giống `_focus_center` của renderer cũ."""
    try:
        x, y, w, h = (float(v) for v in json.loads(raw or ""))
    except (TypeError, ValueError):
        return [0.5, 0.5]
    return [min(max(x + w / 2, 0.0), 1.0), min(max(y + h / 2, 0.0), 1.0)]


def _so_video(drive: Path, san_pham: str) -> dict[str, dict[str, Any]]:
    """Sổ video của Plan A (`plan_a_log.py`): tên video → dòng sổ. Video không đạt QA không có trong sổ."""
    so = _doc_json(Path(drive) / "out" / san_pham / "plan_a" / "so_video.json") or []
    return {str(r["video"]): r for r in so}


def xuat_tat_ca_plan_a(
    work_root: Path, drive: Path, san_pham: str, *, ten: str = "", the: str = "", xuat_lai: bool = True
) -> list[Path]:
    """Mọi video Plan A đã dựng trong phiên Colab này, kể cả bản không đạt QA (để sửa tay thay vì bỏ).

    Video đã bỏ ở A9 thì không xuất. `xuat_lai=False`: gói đã có trên Drive thì để nguyên."""
    work = Path(work_root) / san_pham
    ra = Path(drive) / "xuong_dung"
    so = _so_video(drive, san_pham)
    xong: list[Path] = []
    loi: list[str] = []
    runs = sorted(
        p.parent for p in (work / "plan_a" / "runs").glob("*/edit_plan.json") if (p.parent / "final.mp4").is_file()
    )
    if not runs:
        raise XuatLoi("phiên này chưa dựng được video nào. Xem dòng CHẶN hoặc Dừng ở phần A7.")
    for run in runs:
        dong = so.get(run.name, {})
        if dong.get("duyet") == "bo":
            print(f"– {run.name}: đã bỏ ở A9, không xuất")
            continue
        goi = ra / f"{_ma_an_toan(run.name)}.zip"
        if not xuat_lai and goi.is_file() and goi.stat().st_mtime >= (run / "final.mp4").stat().st_mtime:
            print(f"– {goi.name}: đã có trên Drive")
            continue
        # PA_<sản phẩm>_<kịch bản>_<giờ>: các video dựng cùng một lượt có chung giờ, chỉ khác mã kịch bản
        kich_ban_va_gio = run.name.removeprefix(f"PA_{san_pham}_").rsplit("_", 1)
        diem = Path(drive) / "out" / san_pham / "plan_a" / "videos" / f"{run.name}_diem.json"
        try:
            goi = xuat_plan_a(run, work / "footage.db", ra, ten=" · ".join([ten, *kich_ban_va_gio]) if ten else "",
                              diem=diem, trung=dong.get("trung"), chung_canh=dong.get("chung_canh"), the=the,
                              ten_san_pham=ten)  # fmt: skip
        except (XuatLoi, OSError) as exc:  # một video lỗi thì vẫn xuất các video còn lại
            loi.append(f"{run.name}: {exc}")
            continue
        print(f"✔ {goi.name} ({goi.stat().st_size / 1e6:.1f} MB)")
        xong.append(goi)
    if loi:
        raise XuatLoi("; ".join(loi))
    return xong


def nhan_duyet(drive: Path, san_pham: str, plan_a: Callable[..., None], phan: str, dan: str = "") -> None:
    """Ghi kết quả duyệt trong Xưởng vào sổ video, bằng đúng lệnh `duyet` của Plan A.

    `dan` là dòng chép từ Xưởng (`dat: a, b; bo: c`); để trống thì đọc file Xưởng ghi vào thư mục Drive."""
    tep = Path(drive) / "xuong_dung" / TEP_DUYET
    chu = dan.strip() or (tep.read_text(encoding="utf-8") if tep.is_file() else "")
    so = {_ma_an_toan(video): dong for video, dong in _so_video(drive, san_pham).items()}
    moi: dict[str, list[str]] = {"dat": [], "bo": []}
    for m in re.finditer(r"\b(dat|bo):([^;]*)", chu):
        for ma in (x.strip() for x in m[2].split(",")):
            if ma in so and so[ma].get("duyet") != m[1]:  # video không đạt QA không có trong sổ
                moi[m[1]].append(so[ma]["video"])
    if not any(moi.values()):
        print("Xưởng Dựng: không có kết quả duyệt mới.")
        return
    try:
        plan_a("duyet", phan, "--approve", ",".join(moi["dat"]), "--reject", ",".join(moi["bo"]),
               "--note", "Duyệt trong Xưởng Dựng")  # fmt: skip
    except RuntimeError as exc:
        print(f"Chưa ghi được kết quả duyệt của Xưởng Dựng: {exc}")
    dong_bo_duyet(drive, san_pham)


def dong_bo_duyet(drive: Path, san_pham: str) -> None:
    """Sau A9: gói của video đã bỏ chuyển vào `xuong_dung/da_bo/` để Xưởng không nhận; duyệt lại thì đưa trở ra."""
    ra = Path(drive) / "xuong_dung"
    for video, dong in _so_video(drive, san_pham).items():
        ten = f"{_ma_an_toan(video)}.zip"
        ngoai, trong = ra / ten, ra / "da_bo" / ten
        tu, den = (ngoai, trong) if dong.get("duyet") == "bo" else (trong, ngoai)
        if tu.is_file():
            den.parent.mkdir(parents=True, exist_ok=True)
            tu.replace(den)
            print(f"Gói {ten} → {den.parent.name}/")


# ---------------------------------------------------------------- Plan B


def cai_phong() -> None:
    """Cài phông phụ đề của Xưởng lên máy Colab. Không tải được thì ô 8 giữ phông cũ."""
    dich = THU_MUC_PHONG / "BeVietnamPro-Bold.ttf"
    try:
        with urllib.request.urlopen(PHONG_URL, timeout=60) as r:
            data = r.read()
        if hashlib.sha256(data).hexdigest() != PHONG_SHA256:
            raise XuatLoi("file tải về không đúng bản đã kiểm")
        dich.parent.mkdir(parents=True, exist_ok=True)
        dich.write_bytes(data)
        _chay(["fc-cache", "-f", str(dich.parent)])
    except (OSError, XuatLoi) as exc:
        dich.unlink(missing_ok=True)
        print(f"Chưa cài được phông {PHONG}, phụ đề dùng phông cũ: {exc}")


def doi_phong(ass: list[str]) -> list[str]:
    """Đổi các dòng `Style:` sang phông, cỡ và chỗ đặt nhãn giống Xưởng. Chưa cài được phông thì giữ nguyên."""
    if not (THU_MUC_PHONG / "BeVietnamPro-Bold.ttf").is_file():
        return ass
    cot: list[str] = []
    ra = []
    for dong in ass:
        if dong.startswith("Format:") and "Fontname" in dong:
            cot = [c.strip() for c in dong.removeprefix("Format:").split(",")]
        elif dong.startswith("Style:"):
            st = dict(zip(cot, [v.strip() for v in dong.removeprefix("Style:").split(",")], strict=True))
            st["Fontsize"] = str(round(float(st["Fontsize"]) * CAO_DONG[PHONG] / CAO_DONG.get(st["Fontname"], 1.2)))
            st |= {"Fontname": PHONG, "Bold": "1"}
            if st["Name"] == "Nhan":  # nhãn AI: giữa, trên cùng
                st["Alignment"] = "8"
            dong = f"Style: {','.join(st.values())}"
        ra.append(dong)
    return ra


def so_khung(can: int, du_giay: float, toi_da: int, fps: int = 24) -> int:
    """Số khung LTX (dạng 8k+1) cho một clip: đủ `can` khung, thêm phần dư để kéo dài cảnh, phần dư không vượt `toi_da`."""

    def tron(n: int) -> int:
        return ((n - 1 + 7) // 8) * 8 + 1

    return max(tron(can), min(toi_da, tron(can + math.ceil(du_giay * fps))))


def _do_to(wav: list[Path]) -> float:
    """Độ to (LUFS) của các file nối liền nhau."""
    vao = [x for f in wav for x in ("-i", str(f))]
    loc = "".join(f"[{i}:a]" for i in range(len(wav))) + f"concat=n={len(wav)}:v=0:a=1,loudnorm=print_format=json"
    p = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", *vao, "-filter_complex", loc, "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)  # fmt: skip
    m = re.search(r'"input_i"\s*:\s*"(-?[\d.]+)"', p.stderr)  # im lặng hoàn toàn thì ffmpeg ghi -inf
    if p.returncode or not m:
        raise XuatLoi(f"không đo được độ to: {p.stderr[-300:]}")
    return float(m[1])


def can_do_to(wav: list[Path], dich: float = -14.0) -> None:
    """Đưa giọng về độ to của Plan A (-14 LUFS). Mọi cảnh tăng cùng một mức nên các câu vẫn to nhỏ như lúc đọc.

    Ghi đè file giọng ở đúng độ dài cũ. Lỗi thì giữ giọng cũ và báo, không dừng notebook."""
    try:
        truoc = _do_to(wav)
        with tempfile.TemporaryDirectory() as t:
            moi = [Path(t) / f.name for f in wav]
            for f, m in zip(wav, moi, strict=True):
                _chay(["ffmpeg", "-y", "-v", "error", "-i", str(f), "-af",
                       f"volume={dich - truoc:.2f}dB,alimiter=limit=0.8:level=false:attack=1:release=50",
                       "-c:a", "pcm_s16le", str(m)])  # fmt: skip
            sau = _do_to(moi)
            for f, m in zip(wav, moi, strict=True):
                shutil.copyfile(m, f)
    except (OSError, XuatLoi) as exc:
        print(f"Chưa cân được độ to, giữ giọng như cũ: {exc}")
    else:
        print(f"Độ to giọng: {truoc:.1f} → {sau:.1f} LUFS")


def xuat_plan_b(
    canh: list[dict[str, Any]], khoang_lang: float, ass: Path, ban_ghep: Path, thu_muc_ra: Path,
    *, ten: str, san_pham: str, the: str = "",
) -> Path:  # fmt: skip
    """`canh` là danh sách CANH của notebook kịch bản Vy sau khi đã ghép xong."""
    ban_ghep = Path(ban_ghep)
    du_an = _khung(ban_ghep.stem, ten, "B", san_pham)
    with tempfile.TemporaryDirectory() as t:
        tam = Path(t)
        (tam / "lop").mkdir()
        moc = 0.0
        for c in canh:
            so = int(c["n"])
            dai = float(c["dur"]) + khoang_lang
            if c["mode"] == "clip":
                hinh = f"lop/canh_{so:02d}.mp4"
                cat_canh(Path(c["clip"]), tam / hinh, 0.0, do_dai(Path(c["clip"])), dai)
                lop: dict[str, Any] = {"file": hinh, "loai": "video", "vao": 0.0, "toc_do": 1.0, "vua": "phu"}
            else:
                anh = Path(c["anh"])
                hinh = f"lop/canh_{so:02d}{anh.suffix.lower()}"
                shutil.copyfile(anh, tam / hinh)
                # notebook cũ phóng 0,0008 mỗi khung, tối đa 1,25
                lop = {"file": hinh, "loai": "anh", "vua": "nen_mo" if c["mode"] == "that" else "phu",
                       "phong": [1.0, round(min(1.25, 1 + 0.0008 * dai * FPS), 4)]}  # fmt: skip
            giong = f"lop/giong_{so:02d}.wav"
            cat_giong(Path(c["wav"]), tam / giong, 0.0, dai)
            du_an["canh"].append({
                "so": so, "bat_dau": round(moc, 3), "dai": round(dai, 3), "vai_tro": c["mode"], "loi": c["text"],
                "mo_ta": c.get("scene") or c.get("action") or "", "hinh": lop,
                "giong": {"file": giong, "dai": round(dai, 3)},
            })  # fmt: skip
            moc += dai
        du_an["thoi_luong"] = round(moc, 3)
        du_an["phu_de"], du_an["kieu_phu_de"], nhan = doc_ass(Path(ass).read_text(encoding="utf-8"))
        du_an["chu_nhan_ai"] = nhan or "Nội dung do AI tạo"
        du_an["mo_ta_dang"] = soan_mo_ta([c["text"] for c in canh], the, san_pham)
        shutil.copyfile(ban_ghep, tam / "ban_ghep.mp4")
        du_an["ban_ghep"] = "ban_ghep.mp4"
        goi = _dong_goi(tam, du_an, Path(thu_muc_ra))
    print(f"✔ {goi.name} ({goi.stat().st_size / 1e6:.1f} MB)")
    return goi


def luu_canh_plan_b(
    canh: list[dict[str, Any]], khoang_lang: float, ass: Path, ban_ghep: Path, drive: Path,
    *, ten: str, san_pham: str, the: str = "",
) -> Path:  # fmt: skip
    """Ghi danh sách cảnh và phụ đề cạnh video trên Drive, để phiên sau xuất lại gói mà không cần GPU."""
    ban_ghep, goc = Path(ban_ghep), Path(drive)
    ds = []
    for c in canh:
        file = ("anh", "wav", *(["clip"] if c["mode"] == "clip" else []))
        ds.append({k: c.get(k) for k in ("n", "text", "scene", "action", "mode", "dur")}
                  | {k: Path(c[k]).relative_to(goc).as_posix() for k in file})  # fmt: skip
    shutil.copyfile(ass, ban_ghep.with_name(f"{ban_ghep.stem}_phu_de.ass"))
    dich = ban_ghep.with_name(f"{ban_ghep.stem}_canh.json")
    data = {"ten": ten, "san_pham": san_pham, "khoang_lang": khoang_lang, "the": the, "canh": ds}
    dich.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return dich


def xuat_lai_plan_b(drive: Path, video: str = "") -> Path:
    """Xuất lại từ những gì đã lưu trên Drive. `video` là tên file MP4, để trống thì lấy video mới nhất."""
    goc = Path(drive)
    ds = sorted((goc / "out" / "kich_ban_vy").glob("*/*_canh.json"), key=lambda p: p.stat().st_mtime)
    if video:
        ds = [p for p in ds if p.name == f"{video.strip().removesuffix('.mp4')}_canh.json"]
    if not ds:
        raise XuatLoi("chưa thấy danh sách cảnh trên Drive. Video dựng bằng notebook bản trước thì phải chạy lại ô 8.")
    luu, stem = ds[-1], ds[-1].name.removesuffix("_canh.json")
    d = _doc_json(luu)
    canh = [c | {k: goc / c[k] for k in ("anh", "wav", "clip") if c.get(k)} for c in d["canh"]]
    for c in canh:
        if abs(do_dai(c["wav"]) - float(c["dur"])) > 0.05:
            raise XuatLoi(f"giọng cảnh {c['n']} đã được đọc lại sau khi dựng {stem}, không còn khớp. Chạy lại ô 8.")
    return xuat_plan_b(canh, float(d["khoang_lang"]), luu.with_name(f"{stem}_phu_de.ass"), luu.with_name(f"{stem}.mp4"),
                       goc / "xuong_dung", ten=d["ten"], san_pham=d["san_pham"], the=d.get("the", ""))  # fmt: skip
