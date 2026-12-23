"""Đăng TikTok bằng Content Posting API chính thức (OAuth). Không giả lập app, không tự đăng nhập bằng mật khẩu.

Hai đường:
- `nhap`: gửi vào hộp thư nháp (video.upload). Người dùng mở app TikTok, gắn giỏ, bật nhãn AI rồi bấm đăng.
- `thang`: đăng thẳng (video.publish). App chưa qua kiểm duyệt của TikTok thì chỉ đăng được ở chế độ riêng tư.

Khóa và token nằm trong Windows Credential Manager (thư viện keyring), không ghi ra file.
"""

from __future__ import annotations

import hashlib
import json
import secrets
import time
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import urlencode

import httpx

DANG_NHAP = "https://www.tiktok.com/v2/auth/authorize/"
API = "https://open.tiktokapis.com"
QUYEN = "user.info.basic,video.upload,video.publish"
KHUC = 10_000_000
KHUC_NHO_NHAT = 5 * 1024 * 1024
DICH_VU = "xuong-dung-tiktok"
LOI_VI = {
    "unaudited_client_can_only_post_to_private_accounts":
        "App TikTok của bạn chưa được duyệt: chỉ đăng thẳng được khi tài khoản đang để riêng tư. Hãy dùng Gửi vào nháp.",
    "spam_risk_too_many_pending_share": "Đang có 5 bản nháp chưa đăng trong 24 giờ. Vào app TikTok đăng hoặc xóa bớt.",
    "spam_risk_too_many_posts": "Tài khoản đã đăng quá số video cho phép trong 24 giờ qua API.",
    "spam_risk_user_banned_from_posting": "TikTok đang chặn tài khoản này đăng video.",
    "scope_not_authorized": "Tài khoản chưa cấp đủ quyền. Bấm kết nối lại TikTok.",
    "access_token_invalid": "Phiên TikTok hết hạn. Bấm kết nối lại TikTok.",
    "privacy_level_option_mismatch": "Chế độ xem này tài khoản không cho phép. Chọn lại.",
    "rate_limit_exceeded": "Gửi quá nhanh, đợi một phút rồi thử lại.",
}  # fmt: skip


class TikTokLoi(RuntimeError):
    pass


class KetBiMat(Protocol):
    def get_password(self, dich_vu: str, ten: str) -> str | None: ...
    def set_password(self, dich_vu: str, ten: str, gia_tri: str) -> None: ...
    def delete_password(self, dich_vu: str, ten: str) -> None: ...


def chia_khuc(co: int, khuc: int = KHUC) -> tuple[int, list[tuple[int, int]]]:
    """(chunk_size, các khoảng byte [đầu, cuối]). Số khúc = co // khuc, phần lẻ dồn vào khúc cuối."""
    if co <= 0:
        raise TikTokLoi("File video rỗng.")
    if co < max(khuc, KHUC_NHO_NHAT):
        return co, [(0, co - 1)]
    n = co // khuc
    return khuc, [(i * khuc, co - 1 if i == n - 1 else (i + 1) * khuc - 1) for i in range(n)]


class TikTok:
    def __init__(self, ket: KetBiMat, redirect_uri: str, http: httpx.Client | None = None) -> None:
        self.ket, self.redirect_uri = ket, redirect_uri
        self.http = http or httpx.Client(timeout=60)
        self.cho: dict[str, str] = {}  # state → code_verifier

    # ---------------------------------------------------------------- khóa và đăng nhập

    def _doc(self, ten: str) -> dict[str, Any]:
        return json.loads(self.ket.get_password(DICH_VU, ten) or "{}")

    def _ghi(self, ten: str, data: dict[str, Any]) -> None:
        self.ket.set_password(DICH_VU, ten, json.dumps(data))

    def dat_khoa(self, client_key: str, client_secret: str) -> None:
        if not client_key.strip() or not client_secret.strip():
            raise TikTokLoi("Điền đủ Client key và Client secret.")
        self._ghi("app", {"client_key": client_key.strip(), "client_secret": client_secret.strip()})

    def tinh_trang(self) -> dict[str, Any]:
        t = self._doc("token")
        return {"co_khoa": bool(self._doc("app")), "da_noi": bool(t), "quyen": t.get("scope", ""),
                "redirect_uri": self.redirect_uri}  # fmt: skip

    def link_dang_nhap(self) -> str:
        app = self._doc("app")
        if not app:
            raise TikTokLoi("Chưa điền Client key và Client secret.")
        state, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(64)[:86]
        self.cho = {state: verifier}
        return DANG_NHAP + "?" + urlencode({
            "client_key": app["client_key"], "scope": QUYEN, "response_type": "code",
            "redirect_uri": self.redirect_uri, "state": state,
            "code_challenge": hashlib.sha256(verifier.encode()).hexdigest(),  # TikTok bản máy tính dùng hex, không base64
            "code_challenge_method": "S256",
        })  # fmt: skip

    def _token(self, **them: str) -> dict[str, Any]:
        app = self._doc("app")
        r = self.http.post(f"{API}/v2/oauth/token/", data={**app, **them})
        d = r.json()
        if "access_token" not in d:
            raise TikTokLoi(
                f"TikTok từ chối đăng nhập: {d.get('error_description') or d.get('error') or r.status_code}"
            )
        t = {k: d.get(k) for k in ("access_token", "refresh_token", "open_id", "scope")}
        t |= {"het_han": time.time() + int(d.get("expires_in") or 0)}
        self._ghi("token", t)
        return t

    def nhan_ma(self, code: str, state: str) -> None:
        verifier = self.cho.pop(state, None)
        if verifier is None:
            raise TikTokLoi("Phiên đăng nhập không khớp. Bấm kết nối lại.")
        self._token(code=code, grant_type="authorization_code", redirect_uri=self.redirect_uri, code_verifier=verifier)

    def ngat(self) -> None:
        t = self._doc("token")
        if t:
            self.http.post(f"{API}/v2/oauth/revoke/", data={**self._doc("app"), "token": t["access_token"]})
            self.ket.delete_password(DICH_VU, "token")

    def _access(self) -> str:
        t = self._doc("token")
        if not t:
            raise TikTokLoi("Chưa kết nối TikTok.")
        if t["het_han"] < time.time() + 120:
            t = self._token(grant_type="refresh_token", refresh_token=t["refresh_token"])
        return str(t["access_token"])

    # ---------------------------------------------------------------- API

    def _goi(self, duong: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        r = self.http.post(API + duong, json=body or {}, headers={
            "Authorization": f"Bearer {self._access()}", "Content-Type": "application/json; charset=UTF-8"})  # fmt: skip
        try:
            d = r.json()
        except ValueError as exc:
            raise TikTokLoi(f"TikTok trả lời lạ (HTTP {r.status_code}).") from exc
        loi = d.get("error") or {}
        if loi.get("code") not in ("ok", None) or r.status_code >= 400:
            ma = str(loi.get("code") or r.status_code)
            raise TikTokLoi(LOI_VI.get(ma) or f"TikTok báo lỗi {ma}: {loi.get('message', '')}")
        return d.get("data") or {}

    def nguoi_dang(self) -> dict[str, Any]:
        return self._goi("/v2/post/publish/creator_info/query/")

    def _gui_file(self, upload_url: str, video: Path, khoang: list[tuple[int, int]]) -> None:
        co = video.stat().st_size
        with video.open("rb") as f:
            for dau, cuoi in khoang:
                f.seek(dau)
                r = self.http.put(upload_url, content=f.read(cuoi - dau + 1), timeout=600, headers={
                    "Content-Type": "video/mp4", "Content-Range": f"bytes {dau}-{cuoi}/{co}"})  # fmt: skip
                if r.status_code not in (200, 201, 206):
                    raise TikTokLoi(f"Tải video lên TikTok lỗi (HTTP {r.status_code}).")

    def gui_nhap(self, video: Path) -> str:
        return self._gui(video, "/v2/post/publish/inbox/video/init/", {})

    def dang_thang(self, video: Path, bai: dict[str, Any], *, dai: float, can_nhan_ai: bool) -> str:
        nguoi = self.nguoi_dang()
        if bai.get("che_do_xem") not in nguoi["privacy_level_options"]:
            raise TikTokLoi("Chọn ai được xem video.")
        if dai > nguoi["max_video_post_duration_sec"]:
            raise TikTokLoi(f"Video dài hơn mức tài khoản được đăng ({nguoi['max_video_post_duration_sec']} giây).")
        if bai.get("noi_dung_thuong_mai") and not (bai.get("thuong_hieu_minh") or bai.get("hop_tac_tra_phi")):
            raise TikTokLoi("Đã bật nội dung thương mại thì chọn ít nhất một loại.")
        if bai.get("hop_tac_tra_phi") and bai["che_do_xem"] == "SELF_ONLY":
            raise TikTokLoi("Nội dung hợp tác trả phí không đăng riêng tư được.")
        return self._gui(video, "/v2/post/publish/video/init/", {"post_info": {
            "title": str(bai.get("mo_ta") or "")[:2200], "privacy_level": bai["che_do_xem"],
            "disable_comment": nguoi.get("comment_disabled", False) or not bai.get("cho_binh_luan"),
            "disable_duet": nguoi.get("duet_disabled", False) or not bai.get("cho_duet"),
            "disable_stitch": nguoi.get("stitch_disabled", False) or not bai.get("cho_stitch"),
            "brand_organic_toggle": bool(bai.get("thuong_hieu_minh")),
            "brand_content_toggle": bool(bai.get("hop_tac_tra_phi")),
            "is_aigc": can_nhan_ai or bool(bai.get("nhan_ai")),  # video có nhân vật hoặc giọng AI thì không tắt được
        }})  # fmt: skip

    def _gui(self, video: Path, duong: str, body: dict[str, Any]) -> str:
        co = video.stat().st_size
        khuc, khoang = chia_khuc(co)
        d = self._goi(duong, body | {"source_info": {
            "source": "FILE_UPLOAD", "video_size": co, "chunk_size": khuc, "total_chunk_count": len(khoang)}})  # fmt: skip
        self._gui_file(d["upload_url"], video, khoang)
        return str(d["publish_id"])

    def trang_thai(self, publish_id: str) -> dict[str, Any]:
        d = self._goi("/v2/post/publish/status/fetch/", {"publish_id": publish_id})
        return {"trang_thai": d.get("status"), "ly_do": d.get("fail_reason") or "",
                "video_id": [str(x) for x in d.get("publicaly_available_post_id") or []]}  # fmt: skip
