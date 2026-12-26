"""Kho dự án trên máy: nhận gói từ Colab, giữ trạng thái, bản sửa và bản xuất. Mỗi dự án là một thư mục trong kho/."""

from __future__ import annotations

import json
import os
import re
import shutil
import string
import tempfile
import threading
import zipfile
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Any, BinaryIO

from xuong import oreel
from xuong.media import MediaLoi, anh_nho, kiem_ban_xuat, thong_tin

GOC_APP = Path(__file__).resolve().parents[1]
MA_HOP_LE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}")
TEP_HOP_LE = re.compile(r"(?:du_an\.json|ban_ghep\.mp4|lop/[A-Za-z0-9_.-]+)")
TRANG_THAI = ("moi", "dang_sua", "san_sang", "da_dang")
GOI_TOI_DA = 4 * 1024**3
TEP_DUYET = "duyet_tu_xuong.txt"  # Plan A đọc file này, xem nhan_duyet trong loi_colab/xuat_tach_lop.py


class KhoLoi(ValueError):
    pass


def bay_gio() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _ghi_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tam = path.with_name(path.name + ".tam")
    tam.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tam.replace(path)


def kiem_du_an(d: Any) -> dict[str, Any]:
    if not isinstance(d, dict) or d.get("dinh_dang") != "xuong-dung/1":
        raise KhoLoi("Gói không đúng định dạng xuong-dung/1.")
    if not MA_HOP_LE.fullmatch(str(d.get("ma") or "")):
        raise KhoLoi("Mã dự án trong gói không hợp lệ.")
    if not d.get("canh"):
        raise KhoLoi("Gói không có cảnh nào.")
    for khoa in ("ten", "plan", "khung", "thoi_luong", "phu_de", "kieu_phu_de"):
        if khoa not in d:
            raise KhoLoi(f"Gói thiếu mục {khoa}.")
    return d


class Kho:
    def __init__(self, goc: Path) -> None:
        self.goc = Path(goc)
        self.goc.mkdir(parents=True, exist_ok=True)
        self.khoa = threading.RLock()
        self.loi_nhan: dict[str, str] = {}

    # ---------------------------------------------------------------- cấu hình

    def cau_hinh(self) -> dict[str, Any]:
        path = self.goc / "cau_hinh.json"
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8"))
        return {"thu_muc_nhan": [str(p) for p in tim_thu_muc_drive()], "da_nhan": []}

    def dat_thu_muc_nhan(self, ds: list[str]) -> dict[str, Any]:
        sach = []
        for s in (x.strip().strip('"') for x in ds):
            if not s:
                continue
            if not Path(s).is_dir():
                raise KhoLoi(f"Không thấy thư mục {s}")
            sach.append(str(Path(s)))
        with self.khoa:
            c = self.cau_hinh() | {"thu_muc_nhan": sach}
            _ghi_json(self.goc / "cau_hinh.json", c)
        return c

    # ---------------------------------------------------------------- đọc

    def thu_muc(self, ma: str) -> Path:
        if not MA_HOP_LE.fullmatch(ma) or not (self.goc / ma / "trang_thai.json").is_file():
            raise KhoLoi(f"Không có dự án {ma}")
        return self.goc / ma

    def trang_thai(self, ma: str) -> dict[str, Any]:
        return json.loads((self.thu_muc(ma) / "trang_thai.json").read_text(encoding="utf-8"))

    def du_an(self, ma: str) -> dict[str, Any]:
        d = json.loads((self.thu_muc(ma) / "goc" / "du_an.json").read_text(encoding="utf-8"))
        # Plan A ghi là không cần nhãn, nhưng giọng đọc là giọng AI: chủ kênh chọn luôn bật nhãn (23/12/2026)
        return d | {"can_nhan_ai": bool(d.get("can_nhan_ai")) or d["plan"] == "A"}

    def chi_tiet(self, ma: str) -> dict[str, Any]:
        return self.du_an(ma) | {"trang_thai": self.trang_thai(ma)}

    def danh_sach(self) -> list[dict[str, Any]]:
        ra = []
        for p in self.goc.iterdir():
            if not MA_HOP_LE.fullmatch(p.name) or not (p / "trang_thai.json").is_file():
                continue
            d, t = self.du_an(p.name), self.trang_thai(p.name)
            ra.append({k: d.get(k) for k in ("ma", "plan", "san_pham", "thoi_luong", "tao_luc", "can_nhan_ai")}
                      | {"ten": t["ten"], "so_canh": len(d["canh"]), "qa": (d.get("qa") or {}).get("status"),
                         "buoc": t["buoc"], "nhan_luc": t["nhan_luc"], "co_ban_xuat": bool(t["ban_xuat"])})  # fmt: skip
        return sorted(ra, key=lambda x: x["nhan_luc"], reverse=True)

    # ---------------------------------------------------------------- nhận

    def nhan_goi(self, nguon: Path | BinaryIO) -> str:
        """Giải nén vào chỗ tạm, kiểm đủ file rồi mới đưa vào kho. Trùng mã thì báo, không ghi đè bản đang sửa."""
        with tempfile.TemporaryDirectory(dir=self.goc, prefix=".nhan-") as t:
            tam = Path(t) / "goc"
            try:
                with zipfile.ZipFile(nguon) as zf:
                    muc = [i for i in zf.infolist() if not i.is_dir()]
                    if sum(i.file_size for i in muc) > GOI_TOI_DA:
                        raise KhoLoi("Gói lớn hơn 4 GB.")
                    for i in muc:
                        if not TEP_HOP_LE.fullmatch(i.filename) or ".." in PurePosixPath(i.filename).parts:
                            raise KhoLoi(f"Gói có file lạ: {i.filename}")
                        zf.extract(i, tam)
                d = kiem_du_an(json.loads((tam / "du_an.json").read_text(encoding="utf-8")))
            except (zipfile.BadZipFile, json.JSONDecodeError, FileNotFoundError) as exc:
                raise KhoLoi("File ZIP hỏng hoặc không phải gói tách lớp.") from exc
            for f in [c["hinh"]["file"] for c in d["canh"]] + [c["giong"]["file"] for c in d["canh"] if c.get("giong")]:
                if not (tam / f).is_file():
                    raise KhoLoi(f"Gói thiếu file {f}")
            return self._dua_vao(d, tam)

    def nhan_video(self, nguon: Path, ten: str) -> str:
        """MP4 đã ghép sẵn (không tách lớp): vào kho thành dự án một cảnh, vẫn cắt và thêm chữ, nhạc được."""
        t = thong_tin(nguon)
        if not t["rong"]:
            raise KhoLoi("File không có hình.")
        ma = re.sub(r"[^A-Za-z0-9_-]+", "-", Path(ten).stem).strip("-")[:60] or "video"
        d = {
            "dinh_dang": "xuong-dung/1", "ma": ma, "ten": Path(ten).stem, "plan": "MP4", "san_pham": "",
            "tao_luc": bay_gio(), "khung": {"rong": 1080, "cao": 1920, "fps": 30}, "thoi_luong": round(t["dai"], 3),
            "can_nhan_ai": False, "chu_nhan_ai": None, "phu_de": [], "nhac": None, "ban_ghep": "ban_ghep.mp4",
            "kieu_phu_de": {"font": "Be Vietnam Pro", "co": 64, "mau": "#FFFFFF", "mau_nhan": "#FFE500",
                            "vien": "#000000", "day_vien": 4, "le_duoi": 420}, "qa": None, "diem": None,
            "canh": [{"so": 1, "bat_dau": 0, "dai": round(t["dai"], 3), "vai_tro": "", "loi": "", "mo_ta": "",
                      "hinh": {"file": "ban_ghep.mp4", "loai": "video", "vao": 0, "toc_do": 1, "vua": "nen_mo"},
                      "giong": None}],
        }  # fmt: skip
        with tempfile.TemporaryDirectory(dir=self.goc, prefix=".nhan-") as tam:
            goc = Path(tam) / "goc"
            goc.mkdir()
            shutil.copyfile(nguon, goc / "ban_ghep.mp4")
            _ghi_json(goc / "du_an.json", d)
            return self._dua_vao(d, goc)

    def _dua_vao(self, d: dict[str, Any], tam: Path) -> str:
        ma = d["ma"]
        with self.khoa:
            dich = self.goc / ma
            if dich.exists():
                raise KhoLoi(f"Dự án {ma} đã có trong kho.")
            self._anh_canh(tam, d)
            _ghi_json(tam.parent / "trang_thai.json", {
                "ten": d["ten"], "buoc": "moi", "nhan_luc": bay_gio(), "sua_luc": None, "ban_xuat": [],
                "mo_ta_dang": str(d.get("mo_ta_dang") or "")[:2200], "dang": [], "ghi_chu": "",
            })  # fmt: skip
            tam_du_an = self.goc / f".vao-{ma}"
            shutil.rmtree(tam_du_an, ignore_errors=True)
            tam_du_an.mkdir()
            for con in list(tam.parent.iterdir()):
                shutil.move(str(con), tam_du_an / con.name)
            tam_du_an.rename(dich)
        return ma

    @staticmethod
    def _anh_canh(goc: Path, d: dict[str, Any]) -> None:
        for c in d["canh"]:
            h = c["hinh"]
            anh_nho(goc / h["file"], goc.parent / "anh" / f"{c['so']:02d}.jpg",
                    0 if h["loai"] == "anh" else (h.get("vao") or 0) + c["dai"] / 2)  # fmt: skip

    def quet(self) -> list[str]:
        """Nhận các gói ZIP mới trong thư mục theo dõi. Mỗi file chỉ nhận một lần, kể cả khi đã xóa khỏi kho."""
        moi: list[str] = []
        with self.khoa:
            c = self.cau_hinh()
            da = set(c.get("da_nhan") or [])
            for thu_muc in c["thu_muc_nhan"]:
                try:
                    tep = sorted(Path(thu_muc).glob("*.zip"))
                except OSError as exc:
                    self.loi_nhan[thu_muc] = str(exc)
                    continue
                for f in tep:
                    try:
                        st = f.stat()
                        dau = f"{f.name}|{st.st_size}"
                        if dau in da:
                            continue
                        ma = self.nhan_goi(f)
                    except (KhoLoi, MediaLoi, OSError) as exc:
                        self.loi_nhan[f.name] = str(exc)
                        if "đã có trong kho" not in str(exc):
                            continue  # có thể Drive chưa tải xong, lần quét sau thử lại
                        self.loi_nhan.pop(f.name)
                    else:
                        moi.append(ma)
                        self.loi_nhan.pop(f.name, None)
                    da.add(dau)
            if da != set(c.get("da_nhan") or []):
                _ghi_json(self.goc / "cau_hinh.json", self.cau_hinh() | {"da_nhan": sorted(da)})
            self._gui_ket_qua_duyet(c["thu_muc_nhan"])
        return moi

    # ---------------------------------------------------------------- duyệt video Plan A

    def ket_qua_duyet(self) -> str:
        """Dòng `dat: a, b; bo: c` cho sổ video của Plan A.

        Từ bước Sẵn sàng đăng trở đi là đã duyệt. Bỏ dự án là bỏ video, trừ khi video đã đăng (chỉ là dọn kho)."""
        kq: dict[str, str] = {}
        rac = sorted((self.goc / "_thung_rac").glob("*__*"), key=lambda p: p.name.rsplit("__", 1)[1])
        for p in [*rac, *(x for x in self.goc.iterdir() if MA_HOP_LE.fullmatch(x.name))]:
            if not (p / "trang_thai.json").is_file():
                continue
            d = json.loads((p / "goc" / "du_an.json").read_text(encoding="utf-8"))
            buoc = json.loads((p / "trang_thai.json").read_text(encoding="utf-8"))["buoc"]
            if d["plan"] != "A":
                continue
            if p.parent.name == "_thung_rac":
                kq[d["ma"]] = "dat" if buoc == "da_dang" else "bo"
            elif buoc in ("san_sang", "da_dang"):
                kq[d["ma"]] = "dat"
            else:  # nhập lại sau khi bỏ, chưa duyệt
                kq.pop(d["ma"], None)
        nhom = [(k, sorted(ma for ma, v in kq.items() if v == k)) for k in ("dat", "bo")]
        return "; ".join(f"{k}: {', '.join(ds)}" for k, ds in nhom if ds)

    def _gui_ket_qua_duyet(self, thu_muc_nhan: list[str]) -> None:
        """Ghi vào thư mục `xuong_dung` trên Drive để Plan A tự đọc. Thư mục khác thì không ghi gì."""
        dich = [Path(x) / TEP_DUYET for x in thu_muc_nhan if Path(x).name == "xuong_dung"]
        chu = self.ket_qua_duyet() if dich else ""
        for f in dich:
            try:
                if chu and (not f.is_file() or f.read_text(encoding="utf-8") != chu):
                    f.write_text(chu, encoding="utf-8")
            except OSError as exc:
                self.loi_nhan[f.name] = str(exc)
            else:
                self.loi_nhan.pop(f.name, None)

    # ---------------------------------------------------------------- sửa, xuất

    def cap_nhat(self, ma: str, **doi: Any) -> dict[str, Any]:
        with self.khoa:
            t = self.trang_thai(ma)
            if "buoc" in doi and doi["buoc"] not in TRANG_THAI:
                raise KhoLoi(f"Bước {doi['buoc']} không hợp lệ")
            t |= doi
            _ghi_json(self.thu_muc(ma) / "trang_thai.json", t)
        return t

    def goi_oreel(self, ma: str, ban_goc: bool = False) -> Path:
        thu_muc = self.thu_muc(ma)
        da_sua = thu_muc / "sua" / "du_an.oreel"
        with self.khoa:
            if da_sua.is_file() and not ban_goc:
                return da_sua
            d = self.du_an(ma) | {"ten": self.trang_thai(ma)["ten"]}
            mau = os.environ.get("XUONG_AUTO_EDIT", "shop").strip().lower()
            if ban_goc or d["plan"] not in ("A", "B") or mau not in ("shop", "nhe"):
                mau = "goc"
            dich = thu_muc / "tam" / f"{mau}.oreel"
            return oreel.ghi_goi(thu_muc / "goc", d, f"xuong-{ma}", dich, mau=mau)

    def luu_ban_sua(self, ma: str, tam: Path) -> dict[str, Any]:
        oreel.doc_manifest(tam)
        dich = self.thu_muc(ma) / "sua" / "du_an.oreel"
        dich.parent.mkdir(exist_ok=True)
        with self.khoa:
            if dich.is_file():
                dich.replace(dich.with_suffix(".truoc"))  # giữ một bản trước để quay lại
            shutil.move(str(tam), dich)
            t = self.trang_thai(ma)
            return self.cap_nhat(ma, sua_luc=bay_gio(), buoc="dang_sua" if t["buoc"] == "moi" else t["buoc"])

    def nhan_ban_xuat(self, ma: str, tam: Path) -> dict[str, Any]:
        t = thong_tin(tam)
        if not t["rong"] or t["dai"] <= 0:
            raise KhoLoi("Bản xuất không phải video.")
        thu_muc = self.thu_muc(ma)
        with self.khoa:
            tt = self.trang_thai(ma)
            so = max((b["so"] for b in tt["ban_xuat"]), default=0) + 1
            ten = f"ban_{so:02d}.mp4"
            (thu_muc / "xuat").mkdir(exist_ok=True)
            shutil.move(str(tam), thu_muc / "xuat" / ten)
            ban = {"so": so, "file": ten, "luc": bay_gio(), "dai": round(t["dai"], 2), "co": t["co"],
                   "khung": [t["rong"], t["cao"]],
                   "nhac_nho": kiem_ban_xuat(thu_muc / "xuat" / ten)}  # fmt: skip
            return self.cap_nhat(ma, ban_xuat=[*tt["ban_xuat"], ban], buoc="san_sang")

    def video_dang(self, ma: str, so: int | None) -> Path:
        """File sẽ đăng: bản xuất `so`, 0 là bản ghép của Colab. Không chọn thì bản xuất mới nhất, nếu có."""
        t = self.trang_thai(ma)
        if so:
            ban = next((b for b in t["ban_xuat"] if b["so"] == so), None)
            if ban is None:
                raise KhoLoi(f"Không có bản xuất {so}")
            return self.thu_muc(ma) / "xuat" / ban["file"]
        if so is None and t["ban_xuat"]:
            return self.thu_muc(ma) / "xuat" / t["ban_xuat"][-1]["file"]
        goc = self.thu_muc(ma) / "goc" / "ban_ghep.mp4"
        if not goc.is_file():
            raise KhoLoi("Dự án chưa có video nào để đăng. Mở trình sửa và bấm Xuất trước.")
        return goc

    def bo_vao_thung_rac(self, ma: str) -> None:
        nguon = self.thu_muc(ma)
        dich = self.goc / "_thung_rac" / f"{ma}__{datetime.now():%Y%m%d-%H%M%S}"
        dich.parent.mkdir(exist_ok=True)
        with self.khoa:
            shutil.move(str(nguon), dich)


def tim_thu_muc_drive() -> list[Path]:
    """Thư mục gói của Colab khi máy có Google Drive for Desktop."""
    if os.name != "nt":
        return []
    ra = []
    for o in string.ascii_uppercase[3:]:
        for ten in ("My Drive", "Drive của tôi"):
            p = Path(f"{o}:/{ten}/suongvideo")
            try:
                if p.is_dir():
                    ra.append(p / "xuong_dung" if (p / "xuong_dung").is_dir() else p)
            except OSError:
                continue
    return [p for p in ra if p.name == "xuong_dung"]
