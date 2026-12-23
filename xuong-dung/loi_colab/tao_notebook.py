"""Tạo notebook mới = notebook cũ của repo suongvideo + xuất gói tách lớp ngay khi dựng xong. Không sửa notebook cũ.

    python loi_colab/tao_notebook.py --nguon C:/suongvideo/suongvideo --nguon-blueprint C:/suongvideo/plan-a-blueprint

`--nguon` là bản đang ở nhánh `fix/plan-a`; `--nguon-blueprint` là bản ở nhánh `plan-a-blueprint` (Plan A viết kịch bản
theo đặc tả). Bỏ một trong hai thì notebook tương ứng để nguyên.

Khi notebook gốc thay đổi thì chạy lại lệnh này để lấy bản mới nhất. Chỗ cần nối không còn như cũ thì lệnh dừng và báo.
"""

from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path

GOC = Path(__file__).resolve().parent
RA = GOC.parent / "notebooks"

_A = 'Path("/content/svf_work"), Path("/content/drive/MyDrive/suongvideo"), SAN_PHAM, ten=TEN_SAN_PHAM, the=HASHTAG'
_DRIVE = 'Path("/content/drive/MyDrive/suongvideo")'
_KB_MOI = 'KICH_BAN_MOI = False  #@param {type:"boolean"}'
_LANG = "KHOANG_LANG = 0.3   # giây lặng giữa các cảnh"
_KHUNG = 'c["frames"] = ((need - 1 + 7) // 8) * 8 + 1'
_TOI_DA = "MAX_KHUNG = 121  # 5 giây ở 24 fps, giới hạn một clip"
_GHI_ASS = 'Path("/content/phu_de.ass").write_text("\\n".join(ass), encoding="utf-8")'
_XEM_B = "\nimport base64\nfrom IPython.display import HTML, display\n"

O_CUOI_A = f"""
XUAT_LAI = False  #@param {{type:"boolean"}}
#@markdown ↑ @DUNG@ đã tự xuất gói. Chỉ tick khi @DUNG@ báo **CHƯA XUẤT ĐƯỢC GÓI**, trong cùng phiên Colab
if XUAT_LAI:
    xuong_dung.xuat_tat_ca_plan_a({_A})
"""
O_CUOI_B = """
XUAT_LAI = False  #@param {type:"boolean"}
#@markdown ↑ Ô 8 đã tự xuất gói. Ô này xuất lại từ Drive, chạy một mình được, **không cần GPU** và không cần chạy các ô trên
VIDEO = ""  #@param {type:"string"}
#@markdown ↑ Tên file MP4 trong `suongvideo/out/kich_ban_vy/`. Để trống: video mới nhất
if XUAT_LAI:
    from google.colab import drive

    drive.mount("/content/drive")
    xuong_dung.xuat_lai_plan_b(Path("/content/drive/MyDrive/suongvideo"), VIDEO)
"""

def _plan_a(ra: str, nhanh: str, dung: str, duyet: str) -> dict:
    """`dung`, `duyet`: tên phần dựng video và phần duyệt trong notebook gốc."""
    lenh_duyet = f'plan_a("duyet", "{duyet}", "--approve", DUYET, "--reject", BO, "--note", GHI_CHU)'
    return {
        "goc": "colab_plan_a.ipynb",
        "nhanh": nhanh,
        "ra": ra,
        "doi_ten_phan": {"phần A7": f"phần {dung}", "ở A9": f"ở {duyet}"},
        "nap_vao": 'chay(["bash", "scripts/setup_colab.sh"], "A2")',
        "sua": [
            (_KB_MOI,
             ('HASHTAG = ""  #@param {type:"string"}\n'
             "#@markdown ↑ Hashtag cho mô tả đăng, ví dụ `#tainghe #hopsac`. Để trống thì lấy tên sản phẩm\n" + _KB_MOI)),
            (f'plan_a("dung", "{dung}")',
             (f'xuong_dung.nhan_duyet({_DRIVE}, SAN_PHAM, plan_a, "{dung}")  # video đã bỏ thì không tính là trùng\n'
             f'try:\n    plan_a("dung", "{dung}")\n'
             "finally:  # video không đạt QA cũng xuất, để còn sửa tay trong Xưởng Dựng\n"
             f"    xuong_dung.thu_xuat(xuong_dung.xuat_tat_ca_plan_a, {_A}, xuat_lai=False)")),
            (lenh_duyet,
             ('TU_XUONG = ""  #@param {type:"string"}\n'
             "#@markdown ↑ **Nên duyệt trong Xưởng Dựng**, sau khi đã sửa: ở đó bấm **Chép kết quả duyệt** rồi dán vào đây. "
             "Máy có Google Drive cho máy tính thì để trống, ô này tự đọc. Video duyệt ở cả hai nơi thì theo Xưởng\n"
             f"try:\n    {lenh_duyet}\n"
             f'    xuong_dung.nhan_duyet({_DRIVE}, SAN_PHAM, plan_a, "{duyet}", TU_XUONG)\n'
             "finally:  # gói của video đã bỏ thì cất đi, Xưởng Dựng không nhận\n"
             f"    xuong_dung.dong_bo_duyet({_DRIVE}, SAN_PHAM)")),
        ],
        "o_cuoi": O_CUOI_A.replace("@DUNG@", dung),
        "nap_o_cuoi": False,
    }  # fmt: skip


KE_HOACH = [
    _plan_a("plan_a_tach_lop.ipynb", "fix/plan-a", "A7", "A9"),
    _plan_a("plan_a_theo_dac_ta.ipynb", "plan-a-blueprint", "A8", "A10"),
    {
        "goc": "colab_kich_ban_vy.ipynb",
        "nhanh": "fix/plan-a",
        "ra": "plan_b_tach_lop.ipynb",
        "nap_vao": 'print("Cài xong, chạy ô 3.")',
        "sua": [
            (_LANG,
             (f"{_LANG}\n"
             "DU_CLIP = 0.5       # giây dư cuối mỗi clip Vy để kéo dài cảnh trong Xưởng Dựng; ô 7 lâu hơn một chút, 0 = không dư\n"
             'HASHTAG = "#tainghe #1571am"   # hashtag cho mô tả đăng; để trống thì lấy SAN_PHAM')),
            (_TOI_DA,
             ("# Giọng to bằng Plan A (-14 LUFS), để video của hai Plan nghe như nhau\n"
             "xuong_dung.can_do_to([GIONG_DIR / f\"canh{c['n']:02d}.wav\" for c in CANH])\n\n" + _TOI_DA)),
            (_KHUNG, 'c["frames"] = xuong_dung.so_khung(need, DU_CLIP, MAX_KHUNG)'),
            (_GHI_ASS, f"ass = xuong_dung.doi_phong(ass)   # cùng phông, cỡ và chỗ đặt nhãn với Xưởng Dựng\n{_GHI_ASS}"),
            (_XEM_B,
             "\n\ndef xuat_goi():\n"
             '    phu_de = Path("/content/phu_de.ass")\n'
             "    chung = {'ten': TEN_VIDEO, 'san_pham': SAN_PHAM, 'the': HASHTAG}\n"
             "    xuong_dung.luu_canh_plan_b(CANH, KHOANG_LANG, phu_de, final, DRIVE, **chung)\n"
             '    xuong_dung.xuat_plan_b(CANH, KHOANG_LANG, phu_de, final, DRIVE / "xuong_dung", **chung)\n'
             "\n\nxuong_dung.thu_xuat(xuat_goi)\n" + _XEM_B),
        ],
        "sau_nap": "xuong_dung.cai_phong()\n",
        "o_cuoi": O_CUOI_B,
        "nap_o_cuoi": True,
    },
]  # fmt: skip


def _o(loai: str, text: str) -> dict:
    cell: dict = {"cell_type": loai, "metadata": {}, "source": text.splitlines(keepends=True)}
    if loai == "code":
        cell |= {"execution_count": None, "outputs": []}
        cell["metadata"] = {"cellView": "form"}
    return cell


def thu_vien_cua(kh: dict) -> str:
    """Phần xuất gói, với tên phần trong câu báo đúng theo notebook."""
    text = (GOC / "xuat_tach_lop.py").read_text(encoding="utf-8")
    for cu, moi in kh.get("doi_ten_phan", {}).items():
        text = text.replace(cu, moi)
    return text


def nap(kh: dict) -> str:
    """Đoạn ghi phần xuất gói thành module trên máy Colab, để không lẫn tên với code của notebook."""
    thu_vien = thu_vien_cua(kh)
    if "'''" in thu_vien:
        raise SystemExit("xuat_tach_lop.py không được có ba dấu nháy đơn liền nhau.")
    return (
        "# Phần xuất gói tách lớp cho Xưởng Dựng\nimport sys\nfrom pathlib import Path\n\n"
        f"Path(\"/content/xuat_tach_lop.py\").write_text(r'''{thu_vien}''', encoding=\"utf-8\")\n"
        'sys.path.insert(0, "/content")\nimport xuat_tach_lop as xuong_dung\n'
    )


def tao(goc: dict, kh: dict) -> dict:
    nb = copy.deepcopy(goc)
    o_code = [c for c in nb["cells"] if c["cell_type"] == "code"]
    for c in o_code:
        c["outputs"], c["execution_count"] = [], None
    for cu, moi in [(kh["nap_vao"], f"{nap(kh)}{kh.get('sau_nap', '')}\n{kh['nap_vao']}"), *kh["sua"]]:
        co = [c for c in o_code if cu in "".join(c["source"])]
        if len(co) != 1 or "".join(co[0]["source"]).count(cu) != 1:
            raise SystemExit(f"Notebook gốc đã đổi, không còn đúng một chỗ có: {cu.strip()!r}. Cần sửa lại chỗ nối.")
        co[0]["source"] = "".join(co[0]["source"]).replace(cu, moi).splitlines(keepends=True)
    nb["cells"].append(_o("markdown", "## Xuất lại gói cho Xưởng Dựng\nBình thường không cần chạy ô này."))
    o_cuoi = (nap(kh) if kh["nap_o_cuoi"] else "") + kh["o_cuoi"]
    nb["cells"].append(_o("code", f'#@title Xuất lại gói cho Xưởng Dựng {{ display-mode: "form" }}\n{o_cuoi.lstrip()}'))
    return nb


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--nguon", type=Path, help="thư mục repo suongvideo ở nhánh fix/plan-a (chỉ đọc)")
    p.add_argument("--nguon-blueprint", type=Path, help="thư mục repo ở nhánh plan-a-blueprint (chỉ đọc)")
    a = p.parse_args()
    RA.mkdir(exist_ok=True)
    nguon = {"fix/plan-a": a.nguon, "plan-a-blueprint": a.nguon_blueprint}
    for kh in KE_HOACH:
        if nguon[kh["nhanh"]] is None:
            continue
        goc = json.loads((nguon[kh["nhanh"]] / "notebooks" / kh["goc"]).read_text(encoding="utf-8"))
        text = json.dumps(tao(goc, kh), ensure_ascii=False, indent=1)
        (RA / kh["ra"]).write_text(text + "\n", encoding="utf-8", newline="\n")
        print("đã tạo", RA / kh["ra"])


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # console Windows mặc định không in được tiếng Việt
    main()
