"""Bộ xuất tách lớp: dữ liệu giả bằng ffmpeg lavfi, không cần GPU, không cần mạng."""

import json
import sqlite3
import subprocess
import sys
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


def test_notebook_moi_giu_nguyen_cac_o_cu() -> None:
    import tao_notebook as t

    goc = {"cells": [t._o("code", "plan_a('dung', 'A7')")], "metadata": {}}
    moi = t.tao(goc, "A9", t.O_A, ["A7"])
    assert moi["cells"][0]["source"] == goc["cells"][0]["source"] and len(goc["cells"]) == 1
    compile("".join(moi["cells"][-1]["source"]), "o_xuat", "exec")
    with pytest.raises(SystemExit):
        t.tao(goc, "A9", t.O_A, ["KHONG_CO"])
