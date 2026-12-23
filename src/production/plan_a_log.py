"""Sổ video Plan A trên Drive: kiểm trùng giữa các video đã dựng và lưu việc người dùng duyệt (mục 16.6, 17.6; D-083).

`so_video.json` nằm cạnh thư mục `videos/`. Trùng khi cả lời lẫn cảnh đều gần giống một video trước. Cảnh so bằng
`clip_id`: mọi video đều dựng từ cùng kho cảnh nên mã cảnh cho biết đúng hình nào dùng lại, không cần băm khung hình.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from src.analysis.trend_report import script_similarity

STATES = {"dat": "đã duyệt", "bo": "đã bỏ", None: "chờ bạn duyệt"}


def read(root: Path) -> list[dict[str, Any]]:
    path = root / "so_video.json"
    data: list[dict[str, Any]] = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else []
    return data


def _write(root: Path, rows: list[dict[str, Any]]) -> None:
    root.mkdir(parents=True, exist_ok=True)
    part = root / "so_video.part"
    part.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    part.replace(root / "so_video.json")


def twins(row: dict[str, Any], others: list[dict[str, Any]], cfg: dict[str, Any]) -> list[str]:
    """Video trước giống cả lời lẫn cảnh; video người dùng đã bỏ thì không tính."""
    limits = cfg["own_source"]["duplicate"]
    mine = set(row["clip_ids"])
    out = []
    for o in others:
        if o["video"] == row["video"] or o.get("duyet") == "bo":
            continue
        shared = len(mine & set(o["clip_ids"])) / max(len(mine | set(o["clip_ids"])), 1)
        same_words = script_similarity(" ".join(row["loi"]), " ".join(o["loi"])) >= limits["text"]
        if same_words and shared >= limits["scenes"]:
            out.append(str(o["video"]))
    return out


def shared(mine: list[str], others: list[tuple[str, list[str]]], cfg: dict[str, Any]) -> list[dict[str, Any]]:
    """Video hoặc kịch bản dùng chung nhiều cảnh, dù lời khác nhau. TikTok Shop coi loạt video gần giống nhau là nội
    dung rác, kể cả khi chỉ đổi lời (D-085). Tính trên bản ít cảnh hơn."""
    out = []
    for name, clips in others:
        total = min(len(set(mine)), len(set(clips)))
        common = len(set(mine) & set(clips))
        if total and common / total >= float(cfg["own_source"]["shared_scenes"]):
            out.append({"video": name, "chung": common, "tong": total})
    return out


def describe_shared(rows: list[dict[str, Any]]) -> str:
    return ", ".join(f"chung {r['chung']}/{r['tong']} cảnh với {r['video']}" for r in rows)


def record(root: Path, name: str, plan: dict[str, Any], *, qa: str, cfg: dict[str, Any]) -> list[str]:
    """Ghi video vừa dựng vào sổ, trả về các video bị trùng."""
    rows = [r for r in read(root) if r["video"] != name]
    row: dict[str, Any] = {
        "video": name, "kich_ban": plan.get("script_id"), "gen": plan.get("genes") or {}, "qa": qa,
        "blueprint": plan.get("blueprint_id"),
        "loi": [s["voiceover_vi"] for s in plan["slots"]], "clip_ids": [s["clip_id"] for s in plan["slots"]],
        "dung_luc": f"{datetime.now():%Y-%m-%d %H:%M}", "duyet": None,
    }  # fmt: skip
    row["trung"] = twins(row, rows, cfg)
    kept = [(str(r["video"]), r["clip_ids"]) for r in rows if r.get("duyet") != "bo" and r["video"] not in row["trung"]]
    row["chung_canh"] = shared(row["clip_ids"], kept, cfg)
    _write(root, [*rows, row])
    return list(row["trung"])


def decide(root: Path, approve: str, reject: str, note: str) -> list[str]:
    """Ghi duyệt hoặc bỏ. Mã là tên video hoặc mã kịch bản (lấy video dựng gần nhất). Trả về các mã không tìm thấy."""
    rows, unknown = read(root), list[str]()
    for text, state in ((approve, "dat"), (reject, "bo")):
        for code in filter(None, (c.strip().removesuffix(".mp4") for c in text.split(","))):
            found = [r for r in rows if code in (r["video"], r["kich_ban"])]
            if not found:
                unknown.append(code)
                continue
            found[-1].update(duyet=state, duyet_luc=f"{datetime.now():%Y-%m-%d %H:%M}", ghi_chu=note.strip())
    _write(root, rows)
    return unknown


def summary(root: Path) -> str:
    lines = []
    for r in read(root):
        extra = f" · trùng {', '.join(r['trung'])}" if r.get("trung") else ""
        extra += f" · {describe_shared(r['chung_canh'])}" if r.get("chung_canh") else ""
        lines.append(f"  {r['video']}: {STATES[r['duyet']]} · QA {r['qa']}{extra}")
    return "\n".join(lines) or "  (chưa có video nào)"


__all__ = ["decide", "describe_shared", "read", "record", "shared", "summary", "twins"]
