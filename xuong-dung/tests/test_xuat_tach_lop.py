"""Bộ xuất tách lớp: dữ liệu giả bằng ffmpeg lavfi, không cần GPU, không cần mạng."""

import io
import json
import shutil
import sqlite3
import subprocess
import sys
import types
import zipfile
from pathlib import Path

import pytest

GOC = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(GOC / "loi_colab"), str(GOC)]
import xuat_tach_lop as x

from xuong.kho import Kho

ASS = r"""[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Be Vietnam Pro,64,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,1,0,0,0,100,100,0,0,1,4,0,2,90,90,420,1
[Events]
Dialogue: 0,0:00:00.00,0:00:01.50,Default,,0,0,0,,Giá chỉ {\c&H0000E5FF}1.709.000đ{\r},\Nrẻ lắm
Dialogue: 1,0:00:00.00,0:00:04.00,Nhan,,0,0,0,,Nhân vật do AI tạo
"""


def ff(*a: str) -> None:
    subprocess.run(["ffmpeg", "-y", "-v", "error", *a], check=True)


def hinh(p: Path, giay: float, co: str = "540x960") -> Path:
    ff("-f", "lavfi", "-i", f"testsrc2=s={co}:r=30:d={giay}", "-pix_fmt", "yuv420p", str(p))
    return p


def tieng(p: Path, giay: float) -> Path:
    ff("-f", "lavfi", "-i", f"sine=f=300:d={giay}", str(p))
    return p


@pytest.fixture
def plan_a(tmp_path: Path) -> tuple[Path, Path]:
    run = tmp_path / "PA_hop_KB01"
    run.mkdir()
    nguon = hinh(tmp_path / "nguon.mp4", 8)
    db = tmp_path / "footage.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE clips (clip_id, file_path, start_ms, end_ms, focus_region_json)")
    c.execute("INSERT INTO clips VALUES ('c1', ?, 1000, 7000, '[0.6, 0.2, 0.2, 0.2]')", (str(nguon),))
    c.execute("INSERT INTO clips VALUES ('c2', ?, 0, 2000, NULL)", (str(nguon),))
    c.commit()
    c.close()
    chi_tiet = [
        {"slot_id": 1, "clip_id": "c1", "voiceover_vi": "Câu một", "clip_start_sec": 3.0, "clip_end_sec": 5.0,
         "audio_duration_sec": 1.8, "slot_duration_sec": 2.0, "fit": {"stretch": 1.25}},
        {"slot_id": 2, "clip_id": "c2", "voiceover_vi": "Câu hai", "clip_start_sec": 0.0, "clip_end_sec": 2.0,
         "audio_duration_sec": 2.5, "slot_duration_sec": 2.5, "fit": {"stretch": 1.0}},
    ]  # fmt: skip
    plan = {"product_id": "hop", "title_internal": "Hộp sạc", "pipeline_type": "real_footage",
            "slots": [{"slot_id": 1, "role": "hook_visual"}, {"slot_id": 2, "role": "cta_product"}],
            "slot_details": chi_tiet}  # fmt: skip
    (run / "edit_plan.json").write_text(json.dumps(plan), encoding="utf-8")
    (run / "subtitles.ass").write_text(ASS, encoding="utf-8")
    tieng(run / "voice_master.wav", 4.5)
    hinh(run / "final.mp4", 4.5)
    return run, db


def mo(goi: Path, ra: Path) -> dict:
    with zipfile.ZipFile(goi) as zf:
        assert zf.testzip() is None
        zf.extractall(ra)
    return json.loads((ra / "du_an.json").read_text(encoding="utf-8"))


def giong_dai_bang_canh(d: dict, thu_muc: Path) -> None:
    for c in d["canh"]:
        assert c["giong"]["dai"] == c["dai"]
        assert x.do_dai(thu_muc / c["giong"]["file"]) == pytest.approx(c["dai"], abs=0.002)


def test_plan_a_tach_tung_canh_co_phan_du_va_dung_toc_do(plan_a: tuple[Path, Path], tmp_path: Path) -> None:
    run, db = plan_a
    d = mo(x.xuat_plan_a(run, db, tmp_path / "ra"), tmp_path / "mo")
    assert [c["bat_dau"] for c in d["canh"]] == [0.0, 2.0] and d["thoi_luong"] == 4.5
    h1 = d["canh"][0]["hinh"]
    assert h1["vao"] == 1.0 and h1["toc_do"] == 0.8 and h1["tam"] == [0.7, pytest.approx(0.3)]
    # 1 s dư đầu + 2 s × 0,8 + 1 s dư cuối
    assert x.do_dai(tmp_path / "mo" / h1["file"]) == pytest.approx(3.6, abs=0.1)
    # nguồn chỉ có 2 s mà cảnh cần 2,5 s: giữ khung cuối như bản ghép cũ
    assert x.do_dai(tmp_path / "mo" / d["canh"][1]["hinh"]["file"]) == pytest.approx(2.5, abs=0.1)
    giong_dai_bang_canh(d, tmp_path / "mo")
    assert d["canh"][0]["vai_tro"] == "hook_visual" and not d["can_nhan_ai"]


def test_doc_ass_giu_chu_nhan_manh_va_tach_nhan_ai() -> None:
    phu_de, kieu, nhan = x.doc_ass(ASS)
    assert phu_de == [{"bat_dau": 0.0, "ket_thuc": 1.5, "chu": "Giá chỉ 1.709.000đ, rẻ lắm", "nhan_manh": "1.709.000đ"}]
    assert kieu["mau_nhan"] == "#FFE500" and kieu["le_duoi"] == 420 and kieu["co"] == 64
    assert nhan == "Nhân vật do AI tạo"


def test_db_chi_doc(plan_a: tuple[Path, Path], tmp_path: Path) -> None:
    run, db = plan_a
    truoc = db.read_bytes()
    x.xuat_plan_a(run, db, tmp_path / "ra")
    assert db.read_bytes() == truoc


def test_plan_b_anh_that_co_nen_mo_va_nhan_ai(tmp_path: Path) -> None:
    ff("-f", "lavfi", "-i", "testsrc2=s=600x600", "-frames:v", "1", str(tmp_path / "sp.jpg"))
    ff("-f", "lavfi", "-i", "testsrc2=s=768x1344", "-frames:v", "1", str(tmp_path / "vy.png"))
    canh = [
        {"n": 1, "text": "Khoan mua", "scene": "", "action": "sp.jpg", "mode": "that", "anh": tmp_path / "sp.jpg",
         "wav": tieng(tmp_path / "1.wav", 2.0), "dur": 2.0},
        {"n": 2, "text": "Xem nhé", "scene": "waist up", "action": "nods", "mode": "clip", "anh": tmp_path / "vy.png",
         "clip": hinh(tmp_path / "2.mp4", 1.5, "768x1344"), "wav": tieng(tmp_path / "2.wav", 1.7), "dur": 1.7},
    ]  # fmt: skip
    (tmp_path / "p.ass").write_text(ASS, encoding="utf-8")
    goi = x.xuat_plan_b(canh, 0.3, tmp_path / "p.ass", hinh(tmp_path / "thu_01_1223-010203.mp4", 4.3),
                        tmp_path / "ra", ten="thu_01", san_pham="1571am")  # fmt: skip
    d = mo(goi, tmp_path / "mo")
    assert goi.name == "thu_01_1223-010203.zip" and d["plan"] == "B"
    assert d["can_nhan_ai"] and d["chu_nhan_ai"] == "Nhân vật do AI tạo"
    assert d["canh"][0]["hinh"]["vua"] == "nen_mo" and d["canh"][0]["hinh"]["phong"] == [1.0, 1.0552]
    assert x.do_dai(tmp_path / "mo" / d["canh"][1]["hinh"]["file"]) == pytest.approx(2.0, abs=0.1)
    giong_dai_bang_canh(d, tmp_path / "mo")
    assert not list((tmp_path / "ra").glob("*.dang_chep"))


def o_notebook(ten: str, tmp: Path) -> list[str]:
    """Các ô code của notebook đã tạo, đổi thư mục của Colab sang thư mục tạm."""
    nb = json.loads((GOC / "notebooks" / ten).read_text(encoding="utf-8"))
    return ["".join(c["source"]).replace("/content", tmp.as_posix()) for c in nb["cells"] if c["cell_type"] == "code"]


def co_mot(o: list[str], chu: str) -> str:
    (dung,) = [c for c in o if chu in c]
    return dung


def nap(o: str) -> str:
    """Phần nạp module xuất gói nằm trong ô cài đặt."""
    return o[o.index("# Phần xuất gói tách lớp") : o.index("import xuat_tach_lop as xuong_dung")] + (
        "sys.modules.pop('xuat_tach_lop', None)\nimport xuat_tach_lop as xuong_dung\n"
    )


@pytest.fixture
def phien_a(plan_a: tuple[Path, Path], tmp_path: Path) -> Path:
    """Một phiên Colab vừa dựng hai kịch bản cùng một lượt, KB02 trùng KB01."""
    run, db = plan_a
    work = tmp_path / "svf_work" / "hop"
    runs, videos = work / "plan_a" / "runs", tmp_path / "drive/MyDrive/suongvideo/out/hop/plan_a/videos"
    videos.mkdir(parents=True)
    for kb in ("KB01", "KB02"):
        shutil.copytree(run, runs / f"PA_hop_{kb}_1223-010203")
    shutil.copy(db, work / "footage.db")
    ghi_so(tmp_path, KB01=None, KB02=None)
    (videos / "PA_hop_KB01_1223-010203_diem.json").write_text('{"ky_thuat": 6.5, "dat": false, "cau_yeu": [2]}')
    return tmp_path


def ghi_so(tmp: Path, **duyet: str | None) -> None:
    trung = {"KB02": ["PA_hop_KB01_1223-010203"]}
    chung = {"KB02": [{"video": "PA_hop_KB01_1223-010203", "chung": 6, "tong": 9}]}
    so = [
        {"video": f"PA_hop_{k}_1223-010203", "kich_ban": k, "duyet": v, "trung": trung.get(k, []),
         **({"chung_canh": chung[k]} if k in chung else {})}  # sổ của bản Plan A cũ không có mục này
        for k, v in duyet.items()
    ]
    (tmp / "drive/MyDrive/suongvideo/out/hop/plan_a/so_video.json").write_text(json.dumps(so), encoding="utf-8")


def goi_tren_drive(tmp: Path) -> dict[str, dict]:
    ra = {}
    for f in sorted((tmp / "drive/MyDrive/suongvideo/xuong_dung").glob("*.zip")):
        with zipfile.ZipFile(f) as zf:
            ra[f.stem] = json.loads(zf.read("du_an.json"))
    return ra


CA_HAI_PLAN_A = pytest.mark.parametrize("ban", ["plan_a_tach_lop.ipynb", "plan_a_theo_dac_ta.ipynb"])


@CA_HAI_PLAN_A
def test_notebook_a_xuat_goi_ca_khi_a7_bao_loi(ban: str, phien_a: Path, capsys: pytest.CaptureFixture[str]) -> None:
    o = o_notebook(ban, phien_a)

    def plan_a_gia(*_: str) -> None:
        raise RuntimeError("Phần A7 chưa xong")

    bien = {"SAN_PHAM": "hop", "TEN_SAN_PHAM": "Hộp sạc", "HASHTAG": "", "plan_a": plan_a_gia}
    exec(nap(co_mot(o, 'chay(["bash"')), bien)
    with pytest.raises(RuntimeError, match="A7 chưa xong"):  # lỗi của bước dựng vẫn hiện ra
        exec(co_mot(o, 'plan_a("dung"'), bien)
    d = goi_tren_drive(phien_a)
    assert [x["ten"] for x in d.values()] == ["Hộp sạc · KB01 · 1223-010203", "Hộp sạc · KB02 · 1223-010203"]
    kb1, kb2 = d.values()
    assert kb1["diem"]["cau_yeu"] == [2] and kb1["trung"] == [] and kb2["trung"] == ["PA_hop_KB01_1223-010203"]
    assert kb1["chung_canh"] == [] and kb2["chung_canh"][0]["chung"] == 6
    # chạy lại A7: gói đã có thì không xuất lần nữa
    capsys.readouterr()
    bien["plan_a"] = lambda *_: None
    exec(co_mot(o, 'plan_a("dung"'), bien)
    assert capsys.readouterr().out.count("đã có trên Drive") == 2


@CA_HAI_PLAN_A
def test_video_bo_o_a9_thi_cat_goi_di_duyet_lai_thi_tra_ve(ban: str, phien_a: Path) -> None:
    o = o_notebook(ban, phien_a)
    bien = {
        "SAN_PHAM": "hop",
        "TEN_SAN_PHAM": "Hộp sạc",
        "DUYET": "",
        "BO": "KB02",
        "GHI_CHU": "",
        "HASHTAG": "",
        "plan_a": lambda *_: None,
    }
    exec(nap(co_mot(o, 'chay(["bash"')), bien)
    exec(co_mot(o, 'plan_a("dung"'), bien)
    a9 = co_mot(o, '"--approve", DUYET,').split("Phần này không đăng gì lên TikTok")[1]
    ghi_so(phien_a, KB01="dat", KB02="bo")
    exec(a9, bien)
    kho = phien_a / "drive/MyDrive/suongvideo/xuong_dung"
    assert list(goi_tren_drive(phien_a)) == ["PA_hop_KB01_1223-010203"]
    assert [p.name for p in (kho / "da_bo").iterdir()] == ["PA_hop_KB02_1223-010203.zip"]
    exec(co_mot(o, 'plan_a("dung"'), bien)  # dựng tiếp cũng không xuất lại video đã bỏ
    assert len(goi_tren_drive(phien_a)) == 1
    ghi_so(phien_a, KB01="dat", KB02="dat")
    exec(a9, bien)
    assert len(goi_tren_drive(phien_a)) == 2


def test_mot_video_loi_thi_van_xuat_video_con_lai(phien_a: Path) -> None:
    (phien_a / "svf_work/hop/plan_a/runs/PA_hop_KB01_1223-010203/voice_master.wav").unlink()
    drive = phien_a / "drive/MyDrive/suongvideo"
    with pytest.raises(x.XuatLoi, match="KB01"):
        x.xuat_tat_ca_plan_a(phien_a / "svf_work", drive, "hop", ten="Hộp sạc")
    assert list(goi_tren_drive(phien_a)) == ["PA_hop_KB02_1223-010203"]


@CA_HAI_PLAN_A
def test_duyet_trong_xuong_ve_toi_so_video_cua_plan_a(ban: str, phien_a: Path, capsys: pytest.CaptureFixture[str]) -> None:
    o = o_notebook(ban, phien_a)
    drive = phien_a / "drive/MyDrive/suongvideo"
    so = drive / "out/hop/plan_a/so_video.json"
    lenh: list[tuple[str, ...]] = []

    def plan_a_gia(*a: str) -> None:  # lệnh `duyet` ghi sổ như plan_a_log.decide
        if a[0] == "duyet" and (a[3] or a[5]):
            lenh.append(a)
            d = json.loads(so.read_text(encoding="utf-8"))
            for r in d:
                r["duyet"] = "dat" if r["video"] in a[3] else "bo" if r["video"] in a[5] else r["duyet"]
            so.write_text(json.dumps(d), encoding="utf-8")

    bien = {"SAN_PHAM": "hop", "TEN_SAN_PHAM": "Hộp sạc", "HASHTAG": "", "plan_a": plan_a_gia}
    exec(nap(co_mot(o, 'chay(["bash"')), bien)
    a7, a9 = co_mot(o, 'plan_a("dung"'), co_mot(o, '"--approve", DUYET,')
    exec(a7, bien)
    kho = Kho(phien_a / "kho")
    kho.dat_thu_muc_nhan([str(drive / "xuong_dung")])
    kb1, kb2 = sorted(kho.quet())
    assert not (drive / "xuong_dung/duyet_tu_xuong.txt").exists()  # chưa duyệt gì thì không ghi
    assert kho.trang_thai(kb1)["mo_ta_dang"].endswith("\n#hopsac")

    kho.cap_nhat(kb1, buoc="san_sang")
    kho.bo_vao_thung_rac(kb2)
    kho.quet()
    assert kho.ket_qua_duyet() == f"dat: {kb1}; bo: {kb2}"
    exec(a9, bien)
    assert [(a[3], a[5]) for a in lenh] == [(kb1, kb2)]
    assert (drive / f"xuong_dung/da_bo/{kb2}.zip").is_file()
    exec(a7, bien)  # đã ghi rồi thì không ghi lại
    assert len(lenh) == 1 and "không có kết quả duyệt mới" in capsys.readouterr().out

    # máy không có Google Drive: dán dòng chép từ Xưởng; video lạ (không đạt QA, sản phẩm khác) thì bỏ qua
    (drive / "xuong_dung/duyet_tu_xuong.txt").unlink()
    exec(a9.replace('TU_XUONG = ""', f'TU_XUONG = "dat: {kb2}, PA_khac_KB09_1; bo: {kb1}"'), bien)
    assert (lenh[-1][3], lenh[-1][5]) == (kb2, kb1)


@pytest.mark.parametrize(
    ("loi", "the", "ten", "ra"),
    [
        (
            ["Ai hay quên sạc", "Giữa", "Bấm giỏ nhé!"],
            "",
            "tai nghe hổ vằn",
            "Ai hay quên sạc. Bấm giỏ nhé!\n#tainghehovan",
        ),
        (["Một câu", ""], "#tai nghe #1571AM #1571AM", "x", "Một câu.\n#tainghe #1571AM"),
        (["Một câu?"], "tainghe, hopsac", "x", "Một câu?\n#tainghe #hopsac"),
        ([], "", "", ""),
    ],
)
def test_soan_mo_ta(loi: list[str], the: str, ten: str, ra: str) -> None:
    assert x.soan_mo_ta(loi, the, ten) == ra


def test_clip_du_khong_vuot_gioi_han_va_khong_che_canh_qua_dai() -> None:
    assert x.so_khung(48, 0, 121) == 49 and x.so_khung(48, 0.5, 121) == 65  # luôn là 8k+1
    assert x.so_khung(115, 0.5, 121) == 121
    assert x.so_khung(125, 0.5, 121) == 129  # lời quá 5 giây: ô 3 vẫn báo lỗi như cũ


def test_can_do_to_giu_do_dai_va_chenh_lech_giua_cac_canh(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    a, b = tieng(tmp_path / "a.wav", 2.0), tieng(tmp_path / "b.wav", 1.3)
    ff("-i", str(b), "-af", "volume=-4dB", str(tmp_path / "b2.wav"))
    x.can_do_to([a, tmp_path / "b2.wav"])
    assert x._do_to([a, tmp_path / "b2.wav"]) == pytest.approx(-14, abs=0.5)
    assert x._do_to([a]) - x._do_to([tmp_path / "b2.wav"]) == pytest.approx(4, abs=0.5)
    assert x.do_dai(tmp_path / "b2.wav") == pytest.approx(1.3, abs=0.001)
    ff("-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", "1", str(tmp_path / "lang.wav"))
    truoc = (tmp_path / "lang.wav").read_bytes()
    x.can_do_to([tmp_path / "lang.wav"])  # không đo được thì giữ nguyên, không dừng notebook
    assert (tmp_path / "lang.wav").read_bytes() == truoc and "Chưa cân được" in capsys.readouterr().out


def test_khong_tai_duoc_phong_thi_giu_phong_cu(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(x, "THU_MUC_PHONG", tmp_path)
    monkeypatch.setattr(x, "_chay", lambda _: "")
    dong = ["Style: Default,DejaVu Sans,64,0"]
    monkeypatch.setattr(x.urllib.request, "urlopen", lambda *_, **__: io.BytesIO(b"trang loi"))
    x.cai_phong()
    assert not list(tmp_path.iterdir()) and x.doi_phong(dong) == dong
    phong = (GOC / "xuong/phong/BeVietnamPro-Bold.ttf").read_bytes()
    monkeypatch.setattr(x.urllib.request, "urlopen", lambda *_, **__: io.BytesIO(phong))
    x.cai_phong()
    assert x.doi_phong(["Format: Name,Fontname,Fontsize,Bold", *dong])[1] == "Style: Default,Be Vietnam Pro,84,1"


GIONG_GIA = """
import struct, wave
class Vieneu:
    def __init__(self, backend): pass
    def infer(self, text, voice): return len(text.split()) * 0.4
    def save(self, giay, ra):
        with wave.open(ra, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000)
            w.writeframes(b"".join(struct.pack("<h", 1500 if i // 40 % 2 else -1500) for i in range(int(giay * 24000))))
"""


def test_notebook_b_chay_o_3_o_8_roi_xuat_lai_khong_can_gpu(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Chạy nguyên văn ô 3 và ô 8, chỉ thay máy đọc giọng và bỏ bước vẽ ảnh, làm clip."""
    noi_dung = Path(tmp_path.as_posix().removeprefix(tmp_path.drive))  # filter `ass=` của ffmpeg không nhận "C:"
    o = o_notebook("plan_b_tach_lop.ipynb", noi_dung)
    drive = noi_dung / "drive/MyDrive/suongvideo"
    base = drive / "out/kich_ban_vy/thu_01"
    for d in ("giong", "clip"):
        (base / d).mkdir(parents=True)
    (tmp_path / "vieneu.py").write_text(GIONG_GIA, encoding="utf-8")
    monkeypatch.setenv("PYTHONPATH", str(tmp_path))
    ipython = types.ModuleType("IPython.display")
    ipython.HTML = ipython.display = lambda _: None  # type: ignore[attr-defined]
    colab = types.ModuleType("google.colab")
    colab.drive = types.SimpleNamespace(mount=lambda _: None)  # type: ignore[attr-defined]
    for ten, m in {"IPython": types.ModuleType("IPython"), "IPython.display": ipython,
                   "google": types.ModuleType("google"), "google.colab": colab}.items():  # fmt: skip
        monkeypatch.setitem(sys.modules, ten, m)

    bien: dict = {"DRIVE": drive, "BASE": base, "GIONG_DIR": base / "giong", "PY_TTS": sys.executable}
    o1 = co_mot(o, 'KICH_BAN = """')
    dau, _, duoi = o1.split('"""')
    kich_ban = "Khoan mua đã | | | that:sp.jpg\nBấm vào giỏ | waist up | nods\n"
    exec(f'{dau}"""{kich_ban}"""{duoi[: duoi.index("gpu = subprocess.run(")]}', bien)
    exec(o1[o1.index("def duration") : o1.index('print("OK, chạy ô 2.")')], bien)
    exec(nap(co_mot(o, "Cài xong, chạy ô 3.")), bien)
    monkeypatch.setattr(bien["xuong_dung"], "THU_MUC_PHONG", GOC / "xuong/phong")
    exec(co_mot(o, "MAX_KHUNG = 121"), bien)
    c1, c2 = bien["CANH"]
    assert c2["frames"] == 49  # 1,2 giây lời + 0,3 lặng + 0,5 dư = 48 khung, làm tròn 8k+1
    assert x._do_to([c1["wav"], c2["wav"]]) == pytest.approx(-14, abs=0.6)

    ff("-f", "lavfi", "-i", "testsrc2=s=600x600", "-frames:v", "1", str(base / "sp.jpg"))
    c1["anh"] = c2["anh"] = base / "sp.jpg"
    c2["clip"] = hinh(base / "clip/canh02.mp4", c2["frames"] / 24)
    o8 = co_mot(o, "xuong_dung.thu_xuat(xuat_goi)").replace("file '{s}'", "file '{s.name}'")  # Windows không có gốc "/"
    exec(o8, bien)
    assert "CHƯA XUẤT" not in capsys.readouterr().out
    ((stem, lan_dau),) = goi_tren_drive(tmp_path).items()
    assert lan_dau["mo_ta_dang"] == "Khoan mua đã. Bấm vào giỏ.\n#tainghe #1571am"
    assert lan_dau["kieu_phu_de"]["font"] == "Be Vietnam Pro" and lan_dau["kieu_phu_de"]["co"] == 84
    assert x._do_to([base / f"{stem}.mp4"]) == pytest.approx(-14, abs=1)
    d = mo(drive / f"xuong_dung/{stem}.zip", tmp_path / "mo")
    giong_dai_bang_canh(d, tmp_path / "mo")
    assert x.do_dai(tmp_path / "mo" / d["canh"][1]["hinh"]["file"]) >= d["canh"][1]["dai"] + 0.5  # phần dư để kéo dài

    # phiên mới: chỉ còn Drive, chỉ chạy ô cuối
    (tmp_path / "phu_de.ass").unlink()
    (drive / f"xuong_dung/{stem}.zip").unlink()
    sys.modules.pop("xuat_tach_lop", None)
    exec(o[-1], {})
    assert not goi_tren_drive(tmp_path)  # chưa tick thì không làm gì
    exec(o[-1].replace("XUAT_LAI = False", "XUAT_LAI = True"), {})
    assert lan_dau | {"tao_luc": 0} == goi_tren_drive(tmp_path)[stem] | {"tao_luc": 0}

    tieng(Path(c2["wav"]), 3.0)  # giọng bị đọc lại sau khi dựng
    with pytest.raises(x.XuatLoi, match="cảnh 2"):
        x.xuat_lai_plan_b(drive)


def test_tao_notebook_chi_doi_cho_can_noi() -> None:
    import tao_notebook as t

    for kh in t.KE_HOACH:
        noi = [kh["nap_vao"], *(cu for cu, _ in kh["sua"])]
        goc = {"cells": [t._o("code", "SAN_PHAM = 1"), *(t._o("code", f"a = 1\n{cu}\nb = 2") for cu in noi)]}
        ban_dau = json.dumps(goc)
        moi = t.tao(goc, kh)
        assert json.dumps(goc) == ban_dau and moi["cells"][0]["source"] == goc["cells"][0]["source"]
        assert len(moi["cells"]) == len(goc["cells"]) + 2
        for c in moi["cells"]:
            if c["cell_type"] == "code":
                compile("".join(c["source"]), "o", "exec")
        with pytest.raises(SystemExit, match="Notebook gốc đã đổi"):
            t.tao({"cells": goc["cells"][:-1]}, kh)


def test_notebook_trong_repo_duoc_tao_tu_ma_xuat_goi_hien_tai() -> None:
    import tao_notebook as t

    for kh in t.KE_HOACH:
        nb = json.loads((GOC / "notebooks" / kh["ra"]).read_text(encoding="utf-8"))
        ma = t.thu_vien_cua(kh)
        assert any(ma in "".join(c["source"]) for c in nb["cells"]), f"{kh['ra']} cũ, chạy lại tao_notebook.py"


def test_notebook_theo_dac_ta_bao_dung_ten_phan() -> None:
    o = o_notebook("plan_a_theo_dac_ta.ipynb", Path("x"))
    assert 'NHANH_CODE = "plan-a-blueprint"' in co_mot(o, "NHANH_CODE =")
    assert "DUYET_BLUEPRINT" in co_mot(o, '"--by"')
    thu_vien = co_mot(o, "# Phần xuất gói tách lớp")
    assert "Dừng ở phần A8" in thu_vien and "đã bỏ ở A10" in thu_vien and "phần A7" not in thu_vien
