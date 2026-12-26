"""Kho, gói OpenReel, TikTok (máy chủ giả) và API. Không cần mạng."""

import hashlib
import io
import json
import subprocess
import sys
import zipfile
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import itertools

from xuong import app as may_chu
from xuong import media, oreel
from xuong.kho import Kho, KhoLoi
from xuong.tiktok import API, TikTok, TikTokLoi, chia_khuc


@pytest.fixture(scope="session")
def lop(tmp_path_factory: pytest.TempPathFactory) -> Path:
    d = tmp_path_factory.mktemp("lop")
    for ten, vao in {
        "hinh.mp4": ["-f", "lavfi", "-i", "testsrc2=s=540x960:r=30:d=4", "-pix_fmt", "yuv420p"],
        "anh.jpg": ["-f", "lavfi", "-i", "testsrc2=s=600x600", "-frames:v", "1"],
        "giong.wav": ["-f", "lavfi", "-i", "sine=f=300:d=2"],
        "nhac.mp3": ["-f", "lavfi", "-i", "sine=f=200:d=3"],
    }.items():
        subprocess.run(["ffmpeg", "-y", "-v", "error", *vao, str(d / ten)], check=True)
    return d


def goi(lop: Path, ma: str = "thu_1", doi: dict | None = None, them: dict[str, bytes] | None = None) -> io.BytesIO:
    d = {
        "dinh_dang": "xuong-dung/1", "ma": ma, "ten": "Thử", "plan": "B", "san_pham": "sp", "tao_luc": "2026-12-23",
        "khung": {"rong": 1080, "cao": 1920, "fps": 30}, "thoi_luong": 4.0, "can_nhan_ai": True,
        "chu_nhan_ai": "Nhân vật do AI tạo", "nhac": {"file": "lop/nhac.mp3", "am_luong": 0.2}, "ban_ghep": "ban_ghep.mp4",
        "kieu_phu_de": {"font": "Be Vietnam Pro", "co": 64.0, "mau": "#FFFFFF", "mau_nhan": "#FFE500", "vien": "#000000",
                        "day_vien": 4.0, "le_duoi": 420.0},
        "phu_de": [{"bat_dau": 0.0, "ket_thuc": 1.5, "chu": "Giá chỉ 99k thôi", "nhan_manh": "99k"},
                   {"bat_dau": 2.0, "ket_thuc": 3.5, "chu": "Xem nhé"}],
        "canh": [
            {"so": 1, "bat_dau": 0.0, "dai": 2.0, "loi": "Giá chỉ 99k thôi", "vai_tro": "", "mo_ta": "",
             "hinh": {"file": "lop/anh.jpg", "loai": "anh", "vua": "nen_mo", "phong": [1.0, 1.05]},
             "giong": {"file": "lop/giong.wav", "dai": 2.0}},
            {"so": 2, "bat_dau": 2.0, "dai": 2.0, "loi": "Xem nhé", "vai_tro": "", "mo_ta": "",
             "hinh": {"file": "lop/hinh.mp4", "loai": "video", "vao": 1.0, "toc_do": 0.8, "tam": [0.9, 0.5]},
             "giong": {"file": "lop/giong.wav", "dai": 2.0}},
        ],
    } | (doi or {})  # fmt: skip
    ra = io.BytesIO()
    with zipfile.ZipFile(ra, "w") as zf:
        zf.writestr("du_an.json", json.dumps(d))
        zf.write(lop / "hinh.mp4", "ban_ghep.mp4")
        for f in lop.iterdir():
            zf.write(f, f"lop/{f.name}")
        for ten, noi_dung in (them or {}).items():
            zf.writestr(ten, noi_dung)
    ra.seek(0)
    return ra


@pytest.fixture
def kho(tmp_path: Path) -> Kho:
    return Kho(tmp_path / "kho")


# ---------------------------------------------------------------- kho


def test_nhan_goi_roi_khong_ghi_de_ban_dang_sua(kho: Kho, lop: Path) -> None:
    ma = kho.nhan_goi(goi(lop))
    assert kho.danh_sach()[0]["so_canh"] == 2 and kho.trang_thai(ma)["buoc"] == "moi"
    assert all((kho.goc / ma / "anh" / x).is_file() for x in ("01.jpg", "02.jpg"))  # cảnh 1 là ảnh, cảnh 2 là video
    with pytest.raises(KhoLoi, match="đã có trong kho"):
        kho.nhan_goi(goi(lop))
    assert [p.name for p in kho.goc.iterdir()] == [ma]  # không để lại thư mục tạm


@pytest.mark.parametrize("ten", ["../ra_ngoai.txt", "lop/../../x", "C:/x.txt", "xuat/x.mp4"])
def test_goi_co_file_la_bi_tu_choi(kho: Kho, lop: Path, ten: str) -> None:
    with pytest.raises(KhoLoi, match="file lạ"):
        kho.nhan_goi(goi(lop, them={ten: b"x"}))
    assert not kho.danh_sach()


@pytest.mark.parametrize("doi", [{"ma": "../x"}, {"dinh_dang": "khac"}, {"canh": []}])
def test_goi_sai_dinh_dang(kho: Kho, lop: Path, doi: dict) -> None:
    with pytest.raises(KhoLoi):
        kho.nhan_goi(goi(lop, doi=doi))


def test_quet_thu_muc_chi_nhan_moi_goi_mot_lan(kho: Kho, lop: Path, tmp_path: Path) -> None:
    drive = tmp_path / "drive"
    drive.mkdir()
    (drive / "a.zip").write_bytes(goi(lop).getvalue())
    (drive / "b.zip").write_bytes(b"dang tai do")
    kho.dat_thu_muc_nhan([str(drive)])
    assert kho.quet() == ["thu_1"] and "b.zip" in kho.loi_nhan
    kho.bo_vao_thung_rac("thu_1")
    assert kho.quet() == [] and list((kho.goc / "_thung_rac").iterdir())
    (drive / "b.zip").write_bytes(goi(lop, "thu_2").getvalue())  # Drive tải xong
    assert kho.quet() == ["thu_2"] and not kho.loi_nhan


def test_ban_xuat_moi_nhat_la_ban_se_dang(kho: Kho, lop: Path, tmp_path: Path) -> None:
    ma = kho.nhan_goi(goi(lop))
    assert kho.video_dang(ma, None).name == "ban_ghep.mp4"
    for _ in range(2):
        f = tmp_path / "x"
        f.write_bytes((lop / "hinh.mp4").read_bytes())
        t = kho.nhan_ban_xuat(ma, f)
    assert t["buoc"] == "san_sang" and kho.video_dang(ma, None).name == "ban_02.mp4"
    assert kho.video_dang(ma, 1).name == "ban_01.mp4" and kho.video_dang(ma, 0).name == "ban_ghep.mp4"
    assert any("ngoài khoảng" in x for x in t["ban_xuat"][-1]["nhac_nho"])


def test_ban_xuat_co_duoi_den_thi_nhac(tmp_path: Path) -> None:
    f = tmp_path / "den.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=720x1280:r=30:d=1", "-f", "lavfi", "-i",
                    "color=black:s=720x1280:r=30:d=1", "-filter_complex", "[0][1]concat", str(f)], check=True)  # fmt: skip
    assert [(round(a), round(b)) for a, b in media.doan_den(f)] == [(1, 1)]
    assert any("Màn hình đen" in x for x in media.kiem_ban_xuat(f))


# ---------------------------------------------------------------- gói OpenReel


def test_goi_oreel_tach_lop_theo_canh(kho: Kho, lop: Path) -> None:
    ma = kho.nhan_goi(goi(lop))
    m = oreel.doc_manifest(kho.goi_oreel(ma))
    p = json.loads(m["projectJson"])["project"]
    lop_ = {t["name"]: t for t in p["timeline"]["tracks"]}
    assert list(lop_) == ["Nhãn AI", "Phụ đề", "Cảnh", "Giọng đọc", "Nhạc nền"]
    c1, c2 = lop_["Cảnh"]["clips"]
    assert c1["transform"]["fitMode"] == "contain" and [k["value"] for k in c1["keyframes"]] == [1.0, 1.05] * 2
    assert (c2["inPoint"], c2["outPoint"], c2["speed"]) == (1.0, 2.6, 0.8)
    assert [c["metadata"]["xuongCanh"] for c in (c1, c2, *lop_["Giọng đọc"]["clips"])] == [1, 2, 1, 2]
    nhac = lop_["Nhạc nền"]["clips"]  # nhạc 3 s lặp cho đủ video 4 s
    assert sum(c["duration"] for c in nhac) == pytest.approx(4, abs=0.1) and nhac[0]["volume"] == 0.2
    chu = [t for t in p["textClips"] if t["trackId"] == lop_["Phụ đề"]["id"]]
    assert [t["metadata"]["captionSourceClipId"] for t in chu] == [c1["id"], c2["id"]]
    assert chu[0]["runs"][1] == {"text": "99k", "style": {"color": "#FFE500"}}
    nhan = [t for t in p["textClips"] if t["trackId"] == lop_["Nhãn AI"]["id"]]
    assert [t["metadata"]["captionSourceClipId"] for t in nhan] == [c1["id"], c2["id"]]
    assert sum(t["duration"] for t in nhan) == pytest.approx(4) and lop_["Nhạc nền"]["syncLock"] is False
    assert "".join(r["text"] for r in chu[0]["runs"]) == chu[0]["text"] and chu[0]["style"]["fontSize"] == 42


@pytest.mark.parametrize("plan", ["A", "B"])
def test_auto_edit_giu_moc_va_ban_sua(kho: Kho, lop: Path, monkeypatch: pytest.MonkeyPatch, plan: str) -> None:
    ma = kho.nhan_goi(goi(lop, doi={"plan": plan}))

    def doc(goc=False):
        return json.loads(oreel.doc_manifest(kho.goi_oreel(ma, goc))["projectJson"])["project"]

    def hinh(p):
        return next(t for t in p["timeline"]["tracks"] if t["type"] == "video")

    def moc(p):
        return [(c["startTime"], c["duration"]) for t in p["timeline"]["tracks"] for c in t["clips"]] + [
            (c["startTime"], c["duration"]) for c in p["textClips"]
        ]

    monkeypatch.delenv("XUONG_AUTO_EDIT", raising=False)
    auto, goc = doc(), doc(True)
    assert moc(auto) == moc(goc)
    assert not hinh(goc)["transitions"] and not any(c["effects"] for c in hinh(goc)["clips"])
    a, b = hinh(auto)["clips"]
    vao, giua, ra = hinh(auto)["transitions"]
    assert vao["edge"] == "in" and ra["edge"] == "out"
    assert (giua["clipAId"], giua["clipBId"], giua["type"]) == (a["id"], b["id"], "zoom")
    assert [e["type"] for e in a["effects"]] == ["contrast", "saturation"]
    monkeypatch.setenv("XUONG_AUTO_EDIT", "nhe")
    assert hinh(doc())["transitions"][1]["type"] == "crossfade"
    kho.luu_ban_sua(ma, kho.goi_oreel(ma))
    monkeypatch.setenv("XUONG_AUTO_EDIT", "off")
    assert hinh(doc())["transitions"][1]["type"] == "crossfade"
    assert hinh(doc(True))["transitions"] == []


def test_auto_edit_khong_noi_qua_khoang_trong_va_canh_ngan() -> None:
    clips = [
        {"id": str(i), "startTime": start, "duration": dai, "effects": []}
        for i, (start, dai) in enumerate([(0, 1), (1.001, 1), (3, 1), (4, 0.04)])
    ]
    track = {"type": "video", "clips": clips, "transitions": []}
    p = {"settings": {"frameRate": 30}, "timeline": {"tracks": [track]}}
    for _ in range(2):
        oreel.dung_tu_dong(p, "shop")
    assert [t.get("clipBId") for t in track["transitions"]] == [None, "1"]
    assert all(len(c["effects"]) == 2 for c in clips)


def test_luu_ban_sua_giu_ban_truoc_va_van_mo_duoc_ban_goc(kho: Kho, lop: Path, tmp_path: Path) -> None:
    ma = kho.nhan_goi(goi(lop))
    goc = kho.goi_oreel(ma)
    for _ in range(2):
        sua = tmp_path / "sua"
        sua.write_bytes(goc.read_bytes())
        kho.luu_ban_sua(ma, sua)
    assert kho.goi_oreel(ma).parent.name == "sua" and kho.goi_oreel(ma, ban_goc=True).parent.name == "tam"
    assert (kho.goc / ma / "sua" / "du_an.truoc").is_file() and kho.trang_thai(ma)["buoc"] == "dang_sua"
    cut = tmp_path / "cut"
    cut.write_bytes(goc.read_bytes()[:-10])
    with pytest.raises(ValueError, match="thiếu dữ liệu"):
        kho.luu_ban_sua(ma, cut)


# ---------------------------------------------------------------- TikTok


class KetGia(dict):
    def get_password(self, dv: str, ten: str) -> str | None:
        return self.get((dv, ten))

    def set_password(self, dv: str, ten: str, v: str) -> None:
        self[dv, ten] = v

    def delete_password(self, dv: str, ten: str) -> None:
        del self[dv, ten]


class TikTokGia:
    """Đóng vai máy chủ TikTok, ghi lại những gì nhận được."""

    def __init__(self) -> None:
        self.nhan: list[httpx.Request] = []
        self.loi: str | None = None
        self.video = b""

    def __call__(self, r: httpx.Request) -> httpx.Response:
        self.nhan.append(r)
        if r.url.path == "/v2/oauth/token/":
            return httpx.Response(200, json={"access_token": f"tok{len(self.nhan)}", "refresh_token": "ref",
                                             "expires_in": 86400, "open_id": "o", "scope": "video.upload"})  # fmt: skip
        if r.method == "PUT":
            self.video += r.content
            return httpx.Response(201 if r.headers["content-range"].split("-")[1].split("/")[0] == str(
                int(r.headers["content-range"].split("/")[1]) - 1) else 206)  # fmt: skip
        if self.loi:
            return httpx.Response(403, json={"error": {"code": self.loi, "message": "x"}})
        data = {
            "/v2/post/publish/creator_info/query/": {
                "privacy_level_options": ["SELF_ONLY", "PUBLIC_TO_EVERYONE"], "max_video_post_duration_sec": 60,
                "comment_disabled": False, "duet_disabled": True, "stitch_disabled": False},
            "/v2/post/publish/status/fetch/": {"status": "PUBLISH_COMPLETE", "publicaly_available_post_id": [7]},
        }.get(r.url.path, {"publish_id": "p1", "upload_url": "https://upload.example/x"})  # fmt: skip
        return httpx.Response(200, json={"data": data, "error": {"code": "ok"}})


@pytest.fixture
def tk() -> tuple[TikTok, TikTokGia]:
    gia = TikTokGia()
    t = TikTok(KetGia(), "http://localhost:8765/tiktok/callback/", httpx.Client(transport=httpx.MockTransport(gia)))
    t.dat_khoa("khoa", "mat")
    q = parse_qs(urlparse(t.link_dang_nhap()).query)
    verifier = t.cho[q["state"][0]]
    assert q["code_challenge"] == [hashlib.sha256(verifier.encode()).hexdigest()]
    t.nhan_ma("ma", q["state"][0])
    gia.nhan.clear()
    return t, gia


def than(r: httpx.Request) -> dict:
    return json.loads(r.content)


@pytest.mark.parametrize("co", [1, 5_000_000, 9_999_999, 10_000_000, 25_000_001, 640_000_000])
def test_chia_khuc_phu_kin_file_va_dung_cach_tinh_cua_tiktok(co: int) -> None:
    khuc, khoang = chia_khuc(co)
    assert khoang[0][0] == 0 and khoang[-1][1] == co - 1
    assert all(a[1] + 1 == b[0] for a, b in itertools.pairwise(khoang))
    assert len(khoang) == max(1, co // khuc) and all(b - a + 1 == khuc for a, b in khoang[:-1])


def test_gui_nhap_tai_du_file(tk: tuple[TikTok, TikTokGia], tmp_path: Path) -> None:
    t, gia = tk
    v = tmp_path / "v.mp4"
    v.write_bytes(bytes(range(256)) * 90_000)  # 23 MB, 2 khúc
    assert t.gui_nhap(v) == "p1" and gia.video == v.read_bytes()
    assert than(gia.nhan[0])["source_info"]["total_chunk_count"] == 2
    assert all("authorization" not in r.headers for r in gia.nhan if r.method == "PUT")


def test_dang_thang_ep_nhan_ai_va_ton_trong_cai_dat_tai_khoan(tk: tuple[TikTok, TikTokGia], tmp_path: Path) -> None:
    t, gia = tk
    v = tmp_path / "v.mp4"
    v.write_bytes(b"x")
    bai = {"mo_ta": "Thử", "che_do_xem": "SELF_ONLY", "cho_duet": True, "nhan_ai": False}
    t.dang_thang(v, bai, dai=20, can_nhan_ai=True)
    info = than(next(r for r in gia.nhan if r.url.path == "/v2/post/publish/video/init/"))["post_info"]
    assert info["is_aigc"] and info["disable_duet"] and info["disable_comment"]
    with pytest.raises(TikTokLoi, match="ai được xem"):
        t.dang_thang(v, bai | {"che_do_xem": "MUTUAL"}, dai=20, can_nhan_ai=False)
    with pytest.raises(TikTokLoi, match="dài hơn"):
        t.dang_thang(v, bai, dai=61, can_nhan_ai=False)


def test_loi_tiktok_doc_duoc_va_token_het_han_tu_doi(tk: tuple[TikTok, TikTokGia]) -> None:
    t, gia = tk
    gia.loi = "unaudited_client_can_only_post_to_private_accounts"
    with pytest.raises(TikTokLoi, match="chưa được duyệt"):
        t.nguoi_dang()
    gia.loi = None
    t._ghi("token", t._doc("token") | {"het_han": 0})
    gia.nhan.clear()
    t.nguoi_dang()
    assert b"grant_type=refresh_token" in gia.nhan[0].content
    assert gia.nhan[1].headers["authorization"] == "Bearer tok1"


def test_state_la_bi_tu_choi(tk: tuple[TikTok, TikTokGia]) -> None:
    with pytest.raises(TikTokLoi, match="không khớp"):
        tk[0].nhan_ma("ma", "state_la")


# ---------------------------------------------------------------- API


@pytest.fixture
def web(kho: Kho, tk: tuple[TikTok, TikTokGia], monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setattr(may_chu, "KHO", kho)
    monkeypatch.setattr(may_chu, "TIKTOK", tk[0])
    return TestClient(may_chu.app, base_url=f"http://localhost:{may_chu.CONG}")


def test_luong_nhan_sua_xuat_gui_nhap(web: TestClient, tk: tuple[TikTok, TikTokGia], lop: Path) -> None:
    ma = web.post("/api/du-an", files={"tep": ("a.zip", goi(lop))}).json()["ma"]
    pack = web.get(f"/api/du-an/{ma}/oreel").content
    assert web.put(f"/api/du-an/{ma}/oreel", content=pack).json()["buoc"] == "dang_sua"
    video = (lop / "hinh.mp4").read_bytes()
    assert web.put(f"/api/du-an/{ma}/xuat", content=video).json()["buoc"] == "san_sang"
    r = web.post(f"/api/du-an/{ma}/dang", json={"duong": "nhap", "ban_xuat": 1, "mo_ta": "Mô tả"}).json()
    assert r["dang"][0]["publish_id"] == "p1" and tk[1].video == video and r["mo_ta_dang"] == "Mô tả"
    assert web.post(f"/api/du-an/{ma}/dang/kiem").json()["buoc"] == "da_dang"
    assert not list(Path(may_chu.KHO.goc).glob(".tai-*"))


@pytest.mark.parametrize(("plan", "can"), [("A", True), ("B", True), ("MP4", False)])
def test_plan_a_luon_bat_nhan_ai(
    web: TestClient, tk: tuple[TikTok, TikTokGia], lop: Path, plan: str, can: bool
) -> None:
    g = goi(lop, "a1", {"plan": plan, "can_nhan_ai": plan == "B", "chu_nhan_ai": None})  # Plan A ghi là không cần
    web.post("/api/du-an", files={"tep": ("a.zip", g)})
    assert web.get("/api/du-an/a1").json()["can_nhan_ai"] is can
    bai = {"duong": "thang", "ban_xuat": 0, "mo_ta": "x", "che_do_xem": "SELF_ONLY", "nhan_ai": False}
    assert web.post("/api/du-an/a1/dang", json=bai).status_code == 200
    r = next(r for r in tk[1].nhan if r.url.path == "/v2/post/publish/video/init/")
    assert than(r)["post_info"]["is_aigc"] is can


def test_mo_ta_va_ket_qua_duyet(web: TestClient, lop: Path) -> None:
    assert web.get("/api/duyet").json() == {"chu": "", "tu_gui": False}
    for ma, plan in (("a1", "A"), ("a2", "A"), ("a3", "A"), ("b1", "B")):
        web.post("/api/du-an", files={"tep": ("a.zip", goi(lop, ma, {"plan": plan, "mo_ta_dang": "Xem nhé\n#tai"}))})
    assert web.get("/api/du-an/a1").json()["trang_thai"]["mo_ta_dang"] == "Xem nhé\n#tai"
    for ma, buoc in (("a1", "san_sang"), ("a2", "da_dang"), ("b1", "san_sang")):
        web.patch(f"/api/du-an/{ma}", json={"buoc": buoc})
    for ma in ("a2", "a3"):  # bỏ sau khi đăng chỉ là dọn kho
        web.delete(f"/api/du-an/{ma}")
    assert web.get("/api/duyet").json()["chu"] == "dat: a1, a2; bo: a3"
    web.post("/api/du-an", files={"tep": ("a.zip", goi(lop, "a3", {"plan": "A"}))})  # nhập lại thì duyệt lại từ đầu
    assert web.get("/api/duyet").json()["chu"] == "dat: a1, a2"


def test_nhan_mp4_ghep_san(web: TestClient, lop: Path) -> None:
    ma = web.post("/api/du-an", files={"tep": ("Video của tôi.mp4", (lop / "hinh.mp4").read_bytes())}).json()["ma"]
    assert web.get(f"/api/du-an/{ma}/oreel").status_code == 200
    assert web.post("/api/du-an", files={"tep": ("a.exe", b"x")}).status_code == 400


@pytest.mark.parametrize("dau", [{"host": "evil.example"}, {"origin": "https://evil.example"},
                                 {"sec-fetch-site": "cross-site"}])  # fmt: skip
def test_trang_la_khong_goi_duoc(web: TestClient, dau: dict[str, str]) -> None:
    assert web.post("/api/quet", headers=dau).status_code == 403


def test_khong_doc_duoc_file_ngoai_kho(web: TestClient, lop: Path) -> None:
    ma = web.post("/api/du-an", files={"tep": ("a.zip", goi(lop))}).json()["ma"]
    assert web.get(f"/api/du-an/{ma}/tep/goc/ban_ghep.mp4").status_code == 200
    for x in (f"/api/du-an/{ma}/tep/goc/..%2Ftrang_thai.json", f"/api/du-an/{ma}/tep/sua/du_an.oreel", "/xuong/..%2Fapp.py",
              "/api/du-an/..%2F..", "/..%2Fpyproject.toml"):  # fmt: skip
        assert web.get(x).status_code in (400, 404), x


def test_bi_mat_khong_lo_qua_api(web: TestClient) -> None:
    r = web.get("/api/tiktok")
    assert r.json()["da_noi"] and "mat" not in r.text and "tok" not in r.text.replace("tiktok", "")
    assert API.startswith("https://")


def test_t17_giu_nguyen_du_an(web: TestClient, kho: Kho, lop: Path) -> None:
    """T17 reads original Plan A layers. Its preview cannot change publication or editor state."""
    goi_a = io.BytesIO()
    giong = lop / "am_t17.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(lop / "giong.wav"), "-ar", "48000", str(giong)], check=True
    )
    try:
        with zipfile.ZipFile(goi_a, "w") as z:
            d = {
                "ma": "goi_a",
                "ten": "Video A",
                "dinh_dang": "xuong-dung/1",
                "plan": "A",
                "thoi_luong": 2,
                "khung": {"rong": 1080, "cao": 1920, "fps": 30},
                "phu_de": [],
                "kieu_phu_de": {},
                "canh": [
                    {
                        "so": 1,
                        "bat_dau": 0,
                        "dai": 2,
                        "loi": "Mở hộp",
                        "vai_tro": "closeup_detail",
                        "hinh": {"file": "lop/canh_01.mp4", "loai": "video"},
                        "giong": {"file": "lop/giong_01.wav", "dai": 2},
                    }
                ],
            }
            z.writestr("du_an.json", json.dumps(d))
            z.write(lop / "hinh.mp4", "lop/canh_01.mp4")
            z.write(giong, "lop/giong_01.wav")
    finally:
        giong.unlink()
    goi_a.seek(0)
    ma = kho.nhan_goi(goi_a)
    api = f"/api/du-an/{ma}/t17"
    truoc = kho.trang_thai(ma)
    assert "aero_review" in web.get(api).json()["mau"]
    assert web.post(api, json={"mau": "aero_review"}).status_code == 422
    yeu_cau = {"mau": "aero_review", "quyen": "owned", "nguon": "testsrc2"}
    assert web.post(api, json=yeu_cau | {"mau": "../bad"}).status_code == 400
    kq = web.post(api, json=yeu_cau)
    assert kq.status_code == 200, kq.text
    ban = kq.json()
    assert ban["coverage"]["complete"] and ban["coverage"]["captions"]
    assert web.get(api).json()["ban"][0] == ban
    assert web.get(f"{api}/{ban['id']}").headers["content-type"] == "video/mp4"
    assert web.get(f"{api}/bad").status_code == 404
    assert kho.trang_thai(ma) == truoc
    ma_b = kho.nhan_goi(goi(lop, "goi_b"))
    assert web.post(f"/api/du-an/{ma_b}/t17", json=yeu_cau).status_code == 400


def test_storm_goi_doc_lap(lop: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from xuong import auto_xuat
    from xuong.weather import strikes

    monkeypatch.setattr(auto_xuat, "GOC_APP", tmp_path)
    source = tmp_path / "input.zip"
    source.write_bytes(goi(lop).getvalue())
    pack = auto_xuat.export(source, "storm", True)
    manifest = oreel.doc_manifest(pack)
    project = json.loads(manifest["projectJson"])["project"]
    tracks = {t["name"]: t for t in project["timeline"]["tracks"]}
    rain = tracks["Mưa và sét"]["clips"][0]
    thunder = tracks["Mưa và tiếng sấm"]["clips"][0]
    assert rain["blendMode"] == "screen" and rain["volume"] == 0
    assert rain["duration"] == thunder["duration"] == project["timeline"]["duration"] == 4
    assert 0 < thunder["volume"] < 1
    assert len(tracks["Cảnh"]["transitions"]) == 3
    assert len(tracks["Giọng đọc"]["clips"]) == 2
    assert [t["name"] for t in project["timeline"]["tracks"]][:3] == ["Nhãn AI", "Phụ đề", "Mưa và sét"]
    assert len(manifest["assets"]) == len(project["mediaLibrary"]["items"]) == 7
    assert len(strikes(8, [0, 1, 2, 3, 4, 6, 7.9])) == 3
    assert strikes(0.5, [0]) == []
