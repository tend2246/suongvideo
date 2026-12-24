"""Máy chủ chạy trên máy người dùng: http://localhost:8765/xuong/ là màn quản lý, / là trình sửa OpenReel."""

from __future__ import annotations

import asyncio
import contextlib
import os
import re
import tempfile
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import keyring
from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from pydantic import BaseModel

from xuong import t17
from xuong.kho import GOC_APP, Kho, KhoLoi, bay_gio
from xuong.media import MediaLoi, thong_tin
from xuong.tiktok import TikTok, TikTokLoi

CONG = int(os.environ.get("XUONG_CONG", "8765"))
KHO = Kho(Path(os.environ.get("XUONG_KHO", GOC_APP / "kho")))
TIKTOK = TikTok(keyring, f"http://localhost:{CONG}/tiktok/callback/")
EDITOR = GOC_APP / "editor_dist"
WEB = Path(__file__).parent / "web"
QUET_MOI_GIAY = 20


async def _quet_dinh_ky() -> None:
    while True:
        with contextlib.suppress(Exception):  # Drive có thể tạm mất, lần sau quét lại
            await asyncio.to_thread(KHO.quet)
        await asyncio.sleep(QUET_MOI_GIAY)


@contextlib.asynccontextmanager
async def _song(_: FastAPI) -> AsyncIterator[None]:
    viec = asyncio.create_task(_quet_dinh_ky())
    yield
    viec.cancel()


app = FastAPI(title="Xưởng Dựng", lifespan=_song)


@app.middleware("http")
async def _chi_may_nay(request: Request, call_next: Any) -> Response:
    """Chỉ nhận yêu cầu từ chính máy này: chặn trang web lạ gọi vào máy chủ qua trình duyệt."""
    hop_le = {f"localhost:{CONG}", f"127.0.0.1:{CONG}"}
    if request.headers.get("host") not in hop_le:
        return JSONResponse({"detail": "Host không hợp lệ"}, 403)
    origin = request.headers.get("origin")
    if origin and origin.removeprefix("http://") not in hop_le:
        return JSONResponse({"detail": "Origin không hợp lệ"}, 403)
    if request.method not in ("GET", "HEAD") and request.headers.get("sec-fetch-site", "same-origin") != "same-origin":
        return JSONResponse({"detail": "Yêu cầu từ trang khác"}, 403)
    r: Response = await call_next(request)
    if not request.url.path.startswith(("/xuong", "/tiktok")):  # OpenReel cần cách ly để xuất video nhiều luồng
        r.headers["Cross-Origin-Opener-Policy"] = "same-origin"
        r.headers["Cross-Origin-Embedder-Policy"] = "require-corp"
        r.headers["Cross-Origin-Resource-Policy"] = "same-origin"
    if request.url.path.startswith("/api") or request.url.path in ("/", "/index.html") or "/xuong" in request.url.path:
        r.headers["Cache-Control"] = "no-store"
    return r


@app.exception_handler(KhoLoi)
@app.exception_handler(MediaLoi)
@app.exception_handler(TikTokLoi)
async def _loi(_: Request, exc: Exception) -> JSONResponse:
    return JSONResponse({"detail": str(exc)}, 400)


async def _luu_tam(request: Request) -> Path:
    fd, ten = tempfile.mkstemp(dir=KHO.goc, prefix=".tai-")
    with os.fdopen(fd, "wb") as f:
        async for khuc in request.stream():
            await asyncio.to_thread(f.write, khuc)
    return Path(ten)


# ---------------------------------------------------------------- dự án


@app.get("/api/du-an")
def ds() -> dict[str, Any]:
    c = KHO.cau_hinh()
    return {"du_an": KHO.danh_sach(), "thu_muc_nhan": c["thu_muc_nhan"], "loi_nhan": KHO.loi_nhan,
            "co_trinh_sua": (EDITOR / "index.html").is_file()}  # fmt: skip


@app.post("/api/du-an")
def nhap(tep: UploadFile) -> dict[str, str]:
    ten = tep.filename or "video.mp4"
    if ten.lower().endswith(".zip"):
        return {"ma": KHO.nhan_goi(tep.file)}
    if not ten.lower().endswith((".mp4", ".mov")):
        raise KhoLoi("Chỉ nhận gói .zip từ Colab, hoặc video .mp4, .mov.")
    fd, tam = tempfile.mkstemp(dir=KHO.goc, prefix=".tai-", suffix=Path(ten).suffix)
    try:
        with os.fdopen(fd, "wb") as f:
            while khuc := tep.file.read(1 << 20):
                f.write(khuc)
        return {"ma": KHO.nhan_video(Path(tam), ten)}
    finally:
        Path(tam).unlink(missing_ok=True)


@app.post("/api/quet")
def quet() -> dict[str, Any]:
    return {"moi": KHO.quet(), "loi_nhan": KHO.loi_nhan}


@app.get("/api/duyet")
def duyet() -> dict[str, Any]:
    tu_gui = any(Path(x).name == "xuong_dung" for x in KHO.cau_hinh()["thu_muc_nhan"])
    return {"chu": KHO.ket_qua_duyet(), "tu_gui": tu_gui}


class ThuMuc(BaseModel):
    thu_muc: list[str]


@app.put("/api/thu-muc-nhan")
def thu_muc_nhan(x: ThuMuc) -> dict[str, Any]:
    KHO.loi_nhan.clear()
    return KHO.dat_thu_muc_nhan(x.thu_muc)


@app.get("/api/du-an/{ma}")
def chi_tiet(ma: str) -> dict[str, Any]:
    return KHO.chi_tiet(ma)


@app.get("/api/du-an/{ma}/t17")
def mau_t17(ma: str) -> dict[str, Any]:
    return t17.danh_sach(KHO, ma)


@app.post("/api/du-an/{ma}/t17")
def dung_t17(ma: str, x: t17.YeuCau) -> dict[str, Any]:
    return t17.dung(KHO, ma, x)


@app.get("/api/du-an/{ma}/t17/{ban}")
def xem_t17(ma: str, ban: str) -> FileResponse:
    folder = KHO.thu_muc(ma) / "t17"
    path = folder / ban / "preview.mp4"
    if not re.fullmatch(r"[0-9a-f]{32}", ban) or not path.resolve().is_relative_to(folder.resolve()) or not path.is_file():
        raise HTTPException(404)
    return FileResponse(path, media_type="video/mp4")


class CapNhat(BaseModel):
    ten: str | None = None
    buoc: str | None = None
    mo_ta_dang: str | None = None
    ghi_chu: str | None = None


@app.patch("/api/du-an/{ma}")
def cap_nhat(ma: str, x: CapNhat) -> dict[str, Any]:
    return KHO.cap_nhat(ma, **x.model_dump(exclude_none=True))


@app.delete("/api/du-an/{ma}")
def xoa(ma: str) -> dict[str, bool]:
    KHO.bo_vao_thung_rac(ma)
    return {"ok": True}


@app.get("/api/du-an/{ma}/tep/{loai}/{duong:path}")
def tep(ma: str, loai: str, duong: str) -> FileResponse:
    goc = KHO.thu_muc(ma) / loai
    path = (goc / duong).resolve()
    if loai not in ("goc", "xuat", "anh") or not path.is_relative_to(goc.resolve()) or not path.is_file():
        raise HTTPException(404)
    return FileResponse(path)


@app.get("/api/du-an/{ma}/oreel")
def oreel_doc(ma: str, goc: bool = False) -> FileResponse:
    return FileResponse(KHO.goi_oreel(ma, goc), media_type="application/octet-stream")


@app.put("/api/du-an/{ma}/oreel")
async def oreel_luu(ma: str, request: Request) -> dict[str, Any]:
    KHO.thu_muc(ma)
    tam = await _luu_tam(request)
    try:
        return await asyncio.to_thread(KHO.luu_ban_sua, ma, tam)
    except ValueError as exc:
        raise KhoLoi(str(exc)) from exc
    finally:
        tam.unlink(missing_ok=True)


@app.put("/api/du-an/{ma}/xuat")
async def xuat(ma: str, request: Request) -> dict[str, Any]:
    KHO.thu_muc(ma)
    tam = await _luu_tam(request)
    try:
        return await asyncio.to_thread(KHO.nhan_ban_xuat, ma, tam)
    finally:
        tam.unlink(missing_ok=True)


# ---------------------------------------------------------------- TikTok


class Khoa(BaseModel):
    client_key: str
    client_secret: str


@app.get("/api/tiktok")
def tk_tinh_trang() -> dict[str, Any]:
    return TIKTOK.tinh_trang()


@app.put("/api/tiktok/khoa")
def tk_khoa(x: Khoa) -> dict[str, Any]:
    TIKTOK.dat_khoa(x.client_key, x.client_secret)
    return TIKTOK.tinh_trang()


@app.get("/tiktok/dang-nhap")
def tk_dang_nhap() -> RedirectResponse:
    return RedirectResponse(TIKTOK.link_dang_nhap())


@app.get("/tiktok/callback/")
def tk_callback(code: str = "", state: str = "", error: str = "", error_description: str = "") -> RedirectResponse:
    from urllib.parse import quote

    try:
        if error or not code:
            raise TikTokLoi(error_description or error or "TikTok không trả mã đăng nhập.")
        TIKTOK.nhan_ma(code, state)
    except TikTokLoi as exc:
        return RedirectResponse(f"/xuong/?loi={quote(str(exc))}")
    return RedirectResponse("/xuong/?tiktok=ok")


@app.delete("/api/tiktok")
def tk_ngat() -> dict[str, Any]:
    TIKTOK.ngat()
    return TIKTOK.tinh_trang()


@app.get("/api/tiktok/nguoi-dang")
def tk_nguoi_dang() -> dict[str, Any]:
    return TIKTOK.nguoi_dang()


class BaiDang(BaseModel):
    duong: str  # "nhap" | "thang"
    ban_xuat: int | None = None
    mo_ta: str = ""
    che_do_xem: str = ""
    cho_binh_luan: bool = False
    cho_duet: bool = False
    cho_stitch: bool = False
    noi_dung_thuong_mai: bool = False
    thuong_hieu_minh: bool = False
    hop_tac_tra_phi: bool = False
    nhan_ai: bool = False


@app.post("/api/du-an/{ma}/dang")
def dang(ma: str, x: BaiDang) -> dict[str, Any]:
    d = KHO.du_an(ma)
    video = KHO.video_dang(ma, x.ban_xuat)
    if x.duong == "nhap":
        pid = TIKTOK.gui_nhap(video)
    elif x.duong == "thang":
        pid = TIKTOK.dang_thang(video, x.model_dump(), dai=thong_tin(video)["dai"], can_nhan_ai=bool(d["can_nhan_ai"]))
    else:
        raise KhoLoi("Chọn Gửi vào nháp hoặc Đăng thẳng.")
    lan = {"publish_id": pid, "duong": x.duong, "luc": bay_gio(), "file": video.name, "trang_thai": "PROCESSING_UPLOAD",
           "ly_do": "", "video_id": []}  # fmt: skip
    return KHO.cap_nhat(ma, mo_ta_dang=x.mo_ta, dang=[*KHO.trang_thai(ma)["dang"], lan])


@app.post("/api/du-an/{ma}/dang/kiem")
def kiem_dang(ma: str) -> dict[str, Any]:
    """Hỏi TikTok trạng thái các lần gửi chưa xong."""
    t = KHO.trang_thai(ma)
    for lan in t["dang"]:
        if lan["trang_thai"] not in ("PUBLISH_COMPLETE", "FAILED"):
            lan |= TIKTOK.trang_thai(lan["publish_id"])
    xong = any(x["trang_thai"] == "PUBLISH_COMPLETE" for x in t["dang"])
    return KHO.cap_nhat(ma, dang=t["dang"], buoc="da_dang" if xong else t["buoc"])


# ---------------------------------------------------------------- giao diện


@app.get("/xuong")
def xuong_goc() -> RedirectResponse:
    return RedirectResponse("/xuong/")


@app.get("/xuong/{duong:path}")
def xuong_web(duong: str) -> FileResponse:
    path = (WEB / (duong or "index.html")).resolve()
    if not path.is_relative_to(WEB) or not path.is_file():
        raise HTTPException(404)
    return FileResponse(path)


@app.get("/{duong:path}")
def trinh_sua(duong: str, request: Request) -> Response:
    if duong == "sw.js":  # không cho trình sửa cài service worker: nó sẽ giữ bản cũ của cả màn quản lý
        raise HTTPException(404)
    if duong in ("", "index.html") and "xuong" not in request.query_params:
        return RedirectResponse("/xuong/")
    path = (EDITOR / (duong or "index.html")).resolve()
    if not path.is_relative_to(EDITOR.resolve()) or not path.is_file():
        raise HTTPException(404, "Chưa có trình sửa. Chạy CAI_DAT.bat.")
    return FileResponse(path)


def main() -> None:
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=CONG, log_level="warning")


if __name__ == "__main__":
    main()
