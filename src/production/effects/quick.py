"""Interactive first-use declarations. Existing evidence and markers are never replaced."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

from src.core.schemas import PRODUCTION_RIGHTS

from .inputs import Markers, checked, evidence_path, inspect_video, rights, sha
from .planner import TEMPLATES, Row, rect_ok


def prepare(source: Path, ask: Callable[[str], str]) -> None:
    source = checked(source)
    layered = source.suffix.lower() == ".zip"
    count = 0 if layered else inspect_video(source)
    evidence = evidence_path(source)
    markers = source.with_suffix(".markers.json")
    new: dict[Path, Row] = {}
    if evidence.exists():
        rights(source)
    else:
        status = ask("Quyền sử dụng (owned / shop_owned / licensed), Enter để dừng > ").strip()
        if status not in PRODUCTION_RIGHTS:
            raise ValueError("Chưa có xác nhận quyền sử dụng.")
        ref = ask("Ghi rõ nguồn hoặc mã hồ sơ cấp phép > ").strip()
        if not ref:
            raise ValueError("Thiếu nguồn hoặc hồ sơ quyền.")
        new[evidence] = dict(rights_status=status, evidence_ref=ref, sha256=sha(source))
    if layered:
        pass  # du_an.json provides frame boundaries and subtitles.
    elif markers.exists():
        Markers.model_validate_json(checked(markers).read_bytes())
    else:
        print(f"Thời lượng {count / 30:.3f} giây. Mốc tính theo giây, phần lẻ dùng dấu chấm.")
        captions = ask("Nhập none nếu chưa có chữ hoặc burned nếu chữ đã dính vào hình > ").strip()
        if captions not in ("none", "burned"):
            raise ValueError("Cần xác định phụ đề.")
        area = ask("Vùng được vẽ (trái,trên,phải,dưới) từ 0 tới 1. Ví dụ 0.08,0.1,0.92,0.64 > ")
        rect = [float(x) for x in area.split(",")]
        if not rect_ok(rect):
            raise ValueError("Vùng vẽ không hợp lệ.")
        locked = []
        for section in ask("Khoảng cần giữ nguyên, ví dụ 2-4,6-7.5 hoặc Enter nếu không có > ").split(","):
            if section.strip():
                start, end = map(float, section.split("-"))
                if not 0 <= start < end <= count / 30:
                    raise ValueError("Kiểm tra lại mốc bảo vệ.")
                locked.append(dict(start_sec=start, end_sec=end, kind="proof", rect=[0, 0, 1, 1]))
        # Clear regions round inward. Round the final timestamp up to the next millisecond.
        info: Row = dict(
            captions=captions,
            protected=locked,
            clear=[dict(start_sec=0, end_sec=((count * 1000 + 29) // 30) / 1000, rect=rect)],
        )
        if captions == "none":
            info["hook"] = ask("Câu mở đầu (tối đa 24 ký tự, Enter dùng mẫu) > ").strip() or None
            info["outro"] = ask("Câu kết (tối đa 24 ký tự, Enter dùng mẫu) > ").strip() or None
        Markers.model_validate(info)
        new[markers] = info
    for path, data in new.items():
        with path.open("x", encoding="utf8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)


def choose(ask: Callable[[str], str]) -> list[str]:
    names = list(TEMPLATES)
    for i, (name, (_, _, decor, *_)) in enumerate(TEMPLATES.items(), 1):
        print(f"{i:2}. {name:18} {decor}")
    answer = ask("Chọn một hoặc nhiều số, ví dụ 1,4,10 (Enter chọn 1) > ").strip() or "1"
    nums = [int(i) for i in answer.split(",")]
    if not all(1 <= i <= len(names) for i in nums):
        raise ValueError("Số mẫu không hợp lệ.")
    return [names[i - 1] for i in dict.fromkeys(nums)]
