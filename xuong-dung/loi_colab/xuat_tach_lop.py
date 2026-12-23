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

import json
import re
import shutil
import sqlite3
import subprocess
import tempfile
import unicodedata
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any

DINH_DANG = "xuong-dung/1"
RONG, CAO, FPS = 1080, 1920, 30
DU_GIAY = 1.0  # phần dư mỗi đầu cảnh, để kéo dài cảnh khi sửa
KIEU_PHU_DE = {"font": "Be Vietnam Pro", "co": 64, "mau": "#FFFFFF", "mau_nhan": "#FFE500", "vien": "#000000",
               "day_vien": 4, "le_duoi": 420}  # fmt: skip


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
    return re.sub(r"[^A-Za-z0-9_-]+", "-", text).strip("-")[:80] or "video"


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


def _khung(ma: str, ten: str, plan: str, san_pham: str) -> dict[str, Any]:
    return {
        "dinh_dang": DINH_DANG, "ma": _ma_an_toan(ma), "ten": ten, "plan": plan, "san_pham": san_pham,
        "tao_luc": datetime.now().astimezone().isoformat(timespec="seconds"),
        "khung": {"rong": RONG, "cao": CAO, "fps": FPS},
        "thoi_luong": 0.0, "can_nhan_ai": plan == "B", "chu_nhan_ai": None,
        "canh": [], "phu_de": [], "kieu_phu_de": dict(KIEU_PHU_DE), "nhac": None,
        "ban_ghep": None, "qa": None, "diem": None,
    }  # fmt: skip


# ---------------------------------------------------------------- Plan A


def xuat_plan_a(
    run_dir: Path, db: Path, thu_muc_ra: Path, *, ten: str = "", nhac: Path | None = None, diem: Path | None = None
) -> Path:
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
        return _dong_goi(tam, du_an, Path(thu_muc_ra))


def _tam(raw: str | None) -> list[float]:
    """Tâm vùng cần giữ khi cắt khung, giống `_focus_center` của renderer cũ."""
    try:
        x, y, w, h = (float(v) for v in json.loads(raw or ""))
    except (TypeError, ValueError):
        return [0.5, 0.5]
    return [min(max(x + w / 2, 0.0), 1.0), min(max(y + h / 2, 0.0), 1.0)]


def xuat_tat_ca_plan_a(work_root: Path, drive: Path, san_pham: str, *, ten: str = "") -> list[Path]:
    """Mọi video Plan A đã dựng trong phiên Colab này, kể cả bản không đạt QA (để sửa tay thay vì bỏ)."""
    work = Path(work_root) / san_pham
    ra = Path(drive) / "xuong_dung"
    xong: list[Path] = []
    runs = sorted(
        p.parent for p in (work / "plan_a" / "runs").glob("*/edit_plan.json") if (p.parent / "final.mp4").is_file()
    )
    if not runs:
        raise XuatLoi(f"chưa có video nào trong {work / 'plan_a' / 'runs'}. Chạy phần dựng video (A7) trước.")
    for run in runs:
        diem = Path(drive) / "out" / san_pham / "plan_a" / "videos" / f"{run.name}_diem.json"
        goi = xuat_plan_a(run, work / "footage.db", ra, ten=f"{ten} · {run.name[-11:]}" if ten else "", diem=diem)
        print(f"✔ {goi.name} ({goi.stat().st_size / 1e6:.1f} MB)")
        xong.append(goi)
    return xong


# ---------------------------------------------------------------- Plan B


def xuat_plan_b(
    canh: list[dict[str, Any]], khoang_lang: float, ass: Path, ban_ghep: Path, thu_muc_ra: Path,
    *, ten: str, san_pham: str,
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
        shutil.copyfile(ban_ghep, tam / "ban_ghep.mp4")
        du_an["ban_ghep"] = "ban_ghep.mp4"
        goi = _dong_goi(tam, du_an, Path(thu_muc_ra))
    print(f"✔ {goi.name} ({goi.stat().st_size / 1e6:.1f} MB)")
    return goi
