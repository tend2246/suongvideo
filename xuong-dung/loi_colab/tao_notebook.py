"""Tạo notebook mới = notebook cũ của repo suongvideo + một ô xuất gói tách lớp ở cuối. Không sửa notebook cũ.

    python loi_colab/tao_notebook.py --nguon C:/suongvideo/suongvideo

Khi notebook gốc thay đổi thì chạy lại lệnh này để lấy bản mới nhất.
"""

from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path

GOC = Path(__file__).resolve().parent
RA = GOC.parent / "notebooks"

O_A = """
print("Đang xuất gói tách lớp…")
xuat_tat_ca_plan_a(Path("/content/svf_work"), Path("/content/drive/MyDrive/suongvideo"), SAN_PHAM, ten=TEN_SAN_PHAM)
print("Xong. Gói nằm ở Drive: suongvideo/xuong_dung/ — mở phần mềm Xưởng Dựng trên máy để nhận và sửa.")
"""
O_B = """
print("Đang xuất gói tách lớp…")
xuat_plan_b(CANH, KHOANG_LANG, Path("/content/phu_de.ass"), final, DRIVE / "xuong_dung", ten=TEN_VIDEO, san_pham=SAN_PHAM)
print("Xong. Gói nằm ở Drive: suongvideo/xuong_dung/ — mở phần mềm Xưởng Dựng trên máy để nhận và sửa.")
"""
KE_HOACH = {
    "colab_plan_a.ipynb": ("plan_a_tach_lop.ipynb", "Xuất gói tách lớp cho Xưởng Dựng", O_A, ["A7", "plan_a("]),
    "colab_kich_ban_vy.ipynb": ("plan_b_tach_lop.ipynb", "Xuất gói tách lớp cho Xưởng Dựng", O_B,
                                ["CANH", "KHOANG_LANG", "/content/phu_de.ass", "final = BASE"]),
}  # fmt: skip


def _o(loai: str, text: str) -> dict:
    cell: dict = {"cell_type": loai, "metadata": {}, "source": text.splitlines(keepends=True)}
    if loai == "code":
        cell |= {"execution_count": None, "outputs": []}
        cell["metadata"] = {"cellView": "form"}
    return cell


def tao(goc: dict, tieu_de: str, o_cuoi: str, can_co: list[str]) -> dict:
    nb = copy.deepcopy(goc)
    ma = "\n".join("".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code")
    thieu = [x for x in can_co if x not in ma]
    if thieu:
        raise SystemExit(f"Notebook gốc đã đổi, không còn thấy: {', '.join(thieu)}. Cần sửa lại ô xuất.")
    for c in nb["cells"]:
        if c["cell_type"] == "code":
            c["outputs"], c["execution_count"] = [], None
    thu_vien = (GOC / "xuat_tach_lop.py").read_text(encoding="utf-8")
    nb["cells"].append(
        _o("markdown", f"## {tieu_de}\nTách từng cảnh, giọng, phụ đề, nhạc thành lớp riêng để sửa ngoài Colab.")
    )
    nb["cells"].append(_o("code", f'#@title {tieu_de} {{ display-mode: "form" }}\n{thu_vien}\n{o_cuoi}'))
    return nb


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--nguon", type=Path, required=True, help="thư mục repo suongvideo (chỉ đọc)")
    a = p.parse_args()
    RA.mkdir(exist_ok=True)
    for ten, (moi, tieu_de, o_cuoi, can_co) in KE_HOACH.items():
        goc = json.loads((a.nguon / "notebooks" / ten).read_text(encoding="utf-8"))
        text = json.dumps(tao(goc, tieu_de, o_cuoi, can_co), ensure_ascii=False, indent=1)
        (RA / moi).write_text(text + "\n", encoding="utf-8")
        print("đã tạo", RA / moi)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # console Windows mặc định không in được tiếng Việt
    main()
