"""Bộ xuất tách lớp: dữ liệu giả bằng ffmpeg lavfi, không cần GPU, không cần mạng."""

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
    so = [
        {"video": f"PA_hop_{k}_1223-010203", "kich_ban": k, "duyet": v, "trung": trung.get(k, [])}
        for k, v in duyet.items()
    ]
    (tmp / "drive/MyDrive/suongvideo/out/hop/plan_a/so_video.json").write_text(json.dumps(so), encoding="utf-8")


def goi_tren_drive(tmp: Path) -> dict[str, dict]:
    ra = {}
    for f in sorted((tmp / "drive/MyDrive/suongvideo/xuong_dung").glob("*.zip")):
        with zipfile.ZipFile(f) as zf:
            ra[f.stem] = json.loads(zf.read("du_an.json"))
    return ra


def test_notebook_a_xuat_goi_ca_khi_a7_bao_loi(phien_a: Path, capsys: pytest.CaptureFixture[str]) -> None:
    o = o_notebook("plan_a_tach_lop.ipynb", phien_a)

    def plan_a_gia(*_: str) -> None:
        raise RuntimeError("Phần A7 chưa xong")

    bien = {"SAN_PHAM": "hop", "TEN_SAN_PHAM": "Hộp sạc", "plan_a": plan_a_gia}
    exec(nap(co_mot(o, 'chay(["bash"')), bien)
    with pytest.raises(RuntimeError, match="A7 chưa xong"):  # lỗi của bước dựng vẫn hiện ra
        exec(co_mot(o, 'plan_a("dung"'), bien)
    d = goi_tren_drive(phien_a)
    assert [x["ten"] for x in d.values()] == ["Hộp sạc · KB01 · 1223-010203", "Hộp sạc · KB02 · 1223-010203"]
    kb1, kb2 = d.values()
    assert kb1["diem"]["cau_yeu"] == [2] and kb1["trung"] == [] and kb2["trung"] == ["PA_hop_KB01_1223-010203"]
    # chạy lại A7: gói đã có thì không xuất lần nữa
    capsys.readouterr()
    bien["plan_a"] = lambda *_: None
    exec(co_mot(o, 'plan_a("dung"'), bien)
    assert capsys.readouterr().out.count("đã có trên Drive") == 2


def test_video_bo_o_a9_thi_cat_goi_di_duyet_lai_thi_tra_ve(phien_a: Path) -> None:
    o = o_notebook("plan_a_tach_lop.ipynb", phien_a)
    bien = {
        "SAN_PHAM": "hop",
        "TEN_SAN_PHAM": "Hộp sạc",
        "DUYET": "",
        "BO": "KB02",
        "GHI_CHU": "",
        "plan_a": lambda *_: None,
    }
    exec(nap(co_mot(o, 'chay(["bash"')), bien)
    exec(co_mot(o, 'plan_a("dung"'), bien)
    a9 = co_mot(o, 'plan_a("duyet"').split("Phần này không đăng gì lên TikTok")[1]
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


def test_notebook_b_xuat_ngay_o_8_va_xuat_lai_khong_can_gpu(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    o = o_notebook("plan_b_tach_lop.ipynb", tmp_path)
    drive = tmp_path / "drive/MyDrive/suongvideo"
    base = drive / "out/kich_ban_vy/thu_01"
    base.mkdir(parents=True)
    ff("-f", "lavfi", "-i", "testsrc2=s=600x600", "-frames:v", "1", str(base / "sp.jpg"))
    (tmp_path / "phu_de.ass").write_text(ASS, encoding="utf-8")
    canh = [
        {"n": 1, "text": "Khoan mua", "scene": "", "action": "sp.jpg", "mode": "that", "anh": base / "sp.jpg",
         "wav": tieng(base / "1.wav", 2.0), "dur": 2.0},
        {"n": 2, "text": "Xem nhé", "scene": "waist up", "action": "nods", "mode": "clip", "anh": base / "sp.jpg",
         "clip": hinh(base / "2.mp4", 2.0), "wav": tieng(base / "2.wav", 1.7), "dur": 1.7, "frames": 49},
    ]  # fmt: skip
    bien = {"CANH": canh, "KHOANG_LANG": 0.3, "DRIVE": drive, "TEN_VIDEO": "thu_01", "SAN_PHAM": "1571am",
            "final": hinh(base / "thu_01_1223-010203.mp4", 4.3), "Path": Path}  # fmt: skip
    exec(nap(co_mot(o, "Cài xong, chạy ô 3.")), bien)
    o8 = co_mot(o, "xuong_dung.thu_xuat(xuat_goi)")
    exec(o8[o8.index("def xuat_goi") : o8.index("import base64")], bien)
    lan_dau = goi_tren_drive(tmp_path)["thu_01_1223-010203"]
    assert "CHƯA XUẤT" not in capsys.readouterr().out

    # phiên mới: chỉ còn Drive, chỉ chạy ô cuối
    (tmp_path / "phu_de.ass").unlink()
    (drive / "xuong_dung/thu_01_1223-010203.zip").unlink()
    colab = types.ModuleType("google.colab")
    colab.drive = types.SimpleNamespace(mount=lambda _: None)  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "google", types.ModuleType("google"))
    monkeypatch.setitem(sys.modules, "google.colab", colab)
    sys.modules.pop("xuat_tach_lop", None)
    exec(o[-1], {})
    assert not goi_tren_drive(tmp_path)  # chưa tick thì không làm gì
    exec(o[-1].replace("XUAT_LAI = False", "XUAT_LAI = True"), {})
    lan_sau = goi_tren_drive(tmp_path)["thu_01_1223-010203"]
    assert lan_dau | {"tao_luc": 0} == lan_sau | {"tao_luc": 0}

    tieng(base / "2.wav", 3.0)  # giọng bị đọc lại sau khi dựng
    with pytest.raises(x.XuatLoi, match="cảnh 2"):
        x.xuat_lai_plan_b(drive)


def test_tao_notebook_chi_doi_cho_can_noi() -> None:
    import tao_notebook as t

    for kh in t.KE_HOACH.values():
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
    ma = (GOC / "loi_colab" / "xuat_tach_lop.py").read_text(encoding="utf-8")
    for f in ("plan_a_tach_lop.ipynb", "plan_b_tach_lop.ipynb"):
        nb = json.loads((GOC / "notebooks" / f).read_text(encoding="utf-8"))
        assert any(ma in "".join(c["source"]) for c in nb["cells"]), f"{f} cũ, chạy lại loi_colab/tao_notebook.py"
