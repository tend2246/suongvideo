"""Tạo notebook mới = notebook cũ của repo suongvideo + xuất gói tách lớp ngay khi dựng xong. Không sửa notebook cũ.

    python loi_colab/tao_notebook.py --nguon C:/suongvideo/suongvideo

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

_A = 'Path("/content/svf_work"), Path("/content/drive/MyDrive/suongvideo"), SAN_PHAM, ten=TEN_SAN_PHAM'
_DUYET = 'plan_a("duyet", "A9", "--approve", DUYET, "--reject", BO, "--note", GHI_CHU)'
_XEM_B = "\nimport base64\nfrom IPython.display import HTML, display\n"

O_CUOI_A = f"""
XUAT_LAI = False  #@param {{type:"boolean"}}
#@markdown ↑ A7 đã tự xuất gói. Chỉ tick khi A7 báo **CHƯA XUẤT ĐƯỢC GÓI**, trong cùng phiên Colab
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
KE_HOACH = {
    "colab_plan_a.ipynb": {
        "ra": "plan_a_tach_lop.ipynb",
        "nap_vao": 'chay(["bash", "scripts/setup_colab.sh"], "A2")',
        "sua": [
            ('plan_a("dung", "A7")',
             ('try:\n    plan_a("dung", "A7")\n'
             "finally:  # video không đạt QA cũng xuất, để còn sửa tay trong Xưởng Dựng\n"
             f"    xuong_dung.thu_xuat(xuong_dung.xuat_tat_ca_plan_a, {_A}, xuat_lai=False)")),
            (_DUYET,
             (f"try:\n    {_DUYET}\nfinally:  # gói của video đã bỏ thì cất đi, Xưởng Dựng không nhận\n"
             '    xuong_dung.dong_bo_duyet(Path("/content/drive/MyDrive/suongvideo"), SAN_PHAM)')),
        ],
        "o_cuoi": O_CUOI_A,
        "nap_o_cuoi": False,
    },
    "colab_kich_ban_vy.ipynb": {
        "ra": "plan_b_tach_lop.ipynb",
        "nap_vao": 'print("Cài xong, chạy ô 3.")',
        "sua": [
            (_XEM_B,
             "\n\ndef xuat_goi():\n"
             '    phu_de = Path("/content/phu_de.ass")\n'
             "    xuong_dung.luu_canh_plan_b(CANH, KHOANG_LANG, phu_de, final, DRIVE, ten=TEN_VIDEO, san_pham=SAN_PHAM)\n"
             '    xuong_dung.xuat_plan_b(CANH, KHOANG_LANG, phu_de, final, DRIVE / "xuong_dung", ten=TEN_VIDEO, san_pham=SAN_PHAM)\n'
             "\n\nxuong_dung.thu_xuat(xuat_goi)\n" + _XEM_B),
        ],
        "o_cuoi": O_CUOI_B,
        "nap_o_cuoi": True,
    },
}  # fmt: skip


def _o(loai: str, text: str) -> dict:
    cell: dict = {"cell_type": loai, "metadata": {}, "source": text.splitlines(keepends=True)}
    if loai == "code":
        cell |= {"execution_count": None, "outputs": []}
        cell["metadata"] = {"cellView": "form"}
    return cell


def nap() -> str:
    """Đoạn ghi phần xuất gói thành module trên máy Colab, để không lẫn tên với code của notebook."""
    thu_vien = (GOC / "xuat_tach_lop.py").read_text(encoding="utf-8")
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
    for cu, moi in [(kh["nap_vao"], f"{nap()}\n{kh['nap_vao']}"), *kh["sua"]]:
        co = [c for c in o_code if cu in "".join(c["source"])]
        if len(co) != 1 or "".join(co[0]["source"]).count(cu) != 1:
            raise SystemExit(f"Notebook gốc đã đổi, không còn đúng một chỗ có: {cu.strip()!r}. Cần sửa lại chỗ nối.")
        co[0]["source"] = "".join(co[0]["source"]).replace(cu, moi).splitlines(keepends=True)
    nb["cells"].append(_o("markdown", "## Xuất lại gói cho Xưởng Dựng\nBình thường không cần chạy ô này."))
    o_cuoi = (nap() if kh["nap_o_cuoi"] else "") + kh["o_cuoi"]
    nb["cells"].append(_o("code", f'#@title Xuất lại gói cho Xưởng Dựng {{ display-mode: "form" }}\n{o_cuoi.lstrip()}'))
    return nb


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--nguon", type=Path, required=True, help="thư mục repo suongvideo (chỉ đọc)")
    a = p.parse_args()
    RA.mkdir(exist_ok=True)
    for ten, kh in KE_HOACH.items():
        goc = json.loads((a.nguon / "notebooks" / ten).read_text(encoding="utf-8"))
        text = json.dumps(tao(goc, kh), ensure_ascii=False, indent=1)
        (RA / kh["ra"]).write_text(text + "\n", encoding="utf-8", newline="\n")
        print("đã tạo", RA / kh["ra"])


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # console Windows mặc định không in được tiếng Việt
    main()
