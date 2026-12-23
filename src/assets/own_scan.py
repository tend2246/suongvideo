"""Clip tự quay → các đoạn đã tách và dán nhãn → kho cảnh của Pipeline A (D-079).

`nhan.json` giữ mọi đoạn và nhãn (chạy lại chỉ xử lý video mới, nhận ra theo nội dung file). `duyet.html` là trang duyệt
mở bằng trình duyệt; các file `duyet*.json` người duyệt tải về và để cạnh đó được áp theo thứ tự thời gian.
"""

from __future__ import annotations

import base64
import html
import json
import sqlite3
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np

from src.assets import own_label, own_segment
from src.assets.own_normalize import SourceClip
from src.assets.pool_indexer import RightsInfo, register_asset
from src.models.gateway import ModelGateway

Label = Callable[[Path, dict[str, Any], str], dict[str, Any]]
EmptyFor = Callable[[Path], Callable[[float], bool]]
STATUS_VI = {"usable": "Dùng được", "review": "Cần bạn xem", "reject": "Loại"}
CLIP_PREFIX = "N-"
FACE = "có mặt người"
PAGE = Path(__file__).with_name("own_review.html")


def judge(seg: dict[str, Any], tag: dict[str, Any] | None, cfg: dict[str, Any]) -> tuple[str, list[str]]:
    """(usable | review | reject, lý do). Chỉ loại hẳn khi có căn cứ đo được hoặc thấy mặt người."""
    m, quality, own = seg["metrics"], cfg["quality"]["default"], cfg["own_source"]
    bad = []
    if m["sharp"] < quality["blur_reject_below"]:
        bad.append("quá mờ")
    if not quality["brightness_min"] <= m["bright"] <= quality["brightness_max"]:
        bad.append("quá tối hoặc quá sáng")
    if seg["end"] - seg["start"] < cfg["clips"]["min_keep_sec"]:
        bad.append("quá ngắn")
    if tag and tag["has_human_face"] and not own["allow_faces"]:
        bad.append(FACE)
    if bad:
        return "reject", bad
    ask = []
    if tag is None:
        ask.append("chưa dán nhãn được")
    else:
        if tag["confidence"] < own["agree_min"]:
            ask.append("hai lần nhìn ra nhãn khác nhau")
        if not tag["product_visible"]:
            ask.append("không chắc có sản phẩm")
        if tag["has_text_overlay"]:
            ask.append("có chữ chèn trên hình")
    if m["sharp"] < quality["blur_review_below"]:
        ask.append("hơi mờ")
    if m["shake"] > own["shake_review_above"]:
        ask.append("rung")
    return ("review", ask) if ask else ("usable", [])


def _scan_one(clip: SourceClip, cfg: dict[str, Any], label: Label, empty_for: EmptyFor | None) -> dict[str, Any]:
    seg_cfg = own_segment.Config.load(cfg)
    sig = own_segment.read_signals(clip.path)
    empty = np.zeros(len(sig.action), dtype=bool)
    if empty_for:
        try:
            empty = own_segment.empty_mask(sig, empty_for(clip.path), seg_cfg)
        except own_label.LabelError as exc:
            print(f"    chưa tìm được khúc trống ({exc})")
    if empty.any():
        print(f"    bỏ {empty.sum() / sig.hz:.1f} giây chỉ có nền")
    hint = " / ".join(clip.rel.parts[:-1]).replace("_", " ")  # tên thư mục con là ghi chú của người gửi
    segments = []
    for i, s in enumerate(own_segment.segment_shown(sig, empty, seg_cfg), start=1):
        seg = s.to_dict() | {"id": f"{clip.video_id}-{i:02d}"}
        tag = None
        if judge(seg, None, cfg)[0] != "reject":
            try:
                tag = label(clip.path, seg, hint)
            except own_label.LabelError as exc:
                print(f"    {seg['id']}: chưa dán nhãn được ({exc})")
        status, why = judge(seg, tag, cfg)
        segments.append(seg | {"tag": tag, "status": status, "why": why})
    return {
        "file": clip.rel.as_posix(), "duration": round(sig.duration, 3), "width": sig.width, "height": sig.height,
        "segments": segments,
    }  # fmt: skip


def read_labels(out: Path) -> dict[str, Any]:
    store = out / "nhan.json"
    data: dict[str, Any] = {"videos": {}}
    if store.is_file():
        data = json.loads(store.read_text(encoding="utf-8"))
    return data


def _switch_faces(video: dict[str, Any], cfg: dict[str, Any]) -> None:
    """Xếp loại lại đoạn có mặt người theo ô bật tắt lần này, không hỏi lại model. Đoạn khác giữ nguyên, vì nhãn có thể
    đã được sửa tay."""
    allowed = bool(cfg["own_source"]["allow_faces"])
    for s in video["segments"]:
        if not (s["tag"] and s["tag"]["has_human_face"]):
            continue
        if not allowed or FACE in s["why"]:
            s["status"], s["why"] = judge(s, s["tag"], cfg)
        s["face_ok"] = allowed


def _done(video: dict[str, Any] | None) -> bool:
    return video is not None and all(s["tag"] for s in video["segments"] if s["status"] != "reject")


def scan(
    clips: list[SourceClip], out: Path, cfg: dict[str, Any], *, label: Label, empty_for: EmptyFor | None = None
) -> dict[str, Any]:
    """Tách và dán nhãn các video chưa có trong `nhan.json`; video không còn trong thư mục thì bỏ khỏi kết quả."""
    out.mkdir(parents=True, exist_ok=True)
    known = read_labels(out)["videos"]
    data: dict[str, Any] = {"videos": {c.video_id: known[c.video_id] for c in clips if c.video_id in known}}
    for video in data["videos"].values():
        _switch_faces(video, cfg)
    for n, clip in enumerate(clips, start=1):
        head = f"[{n}/{len(clips)}] {clip.rel.as_posix()}"
        old = data["videos"].get(clip.video_id)
        if old is not None and _done(old):
            old["file"] = clip.rel.as_posix()
            print(f"{head}: đã xử lý, dùng lại nhãn cũ")
            continue
        try:
            video = _scan_one(clip, cfg, label, empty_for)
        except ValueError as exc:
            print(f"{head}: không đọc được ({exc})")
            continue
        data["videos"][clip.video_id] = video
        _switch_faces(video, cfg)
        _write(out / "nhan.json", data)  # lưu sau mỗi video: Colab ngắt giữa chừng vẫn giữ phần đã làm
        count = {t: sum(s["status"] == k for s in video["segments"]) for k, t in STATUS_VI.items()}
        print(f"{head}: {len(video['segments'])} đoạn {count}", flush=True)
    _write(out / "nhan.json", data)
    paths = {c.video_id: c.path for c in clips}
    (out / "duyet.html").write_text(review_page(data, paths, read_edits(out)), encoding="utf-8")
    return data


def _write(path: Path, data: dict[str, Any]) -> None:
    part = path.with_suffix(".part")
    part.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    part.replace(path)


def scan_with_gateway(
    clips: list[SourceClip], out: Path, cfg: dict[str, Any], gateway: ModelGateway, *, product: str
) -> dict[str, Any]:
    data = scan(
        clips, out, cfg,
        label=lambda path, seg, hint: own_label.label(path, seg, gateway, product=product, hint=hint),
        empty_for=lambda path: own_label.empty_checker(path, gateway),
    )  # fmt: skip
    return add_views(clips, out, data, gateway, product=product)


def add_views(
    clips: list[SourceClip], out: Path, data: dict[str, Any], gateway: ModelGateway, *, product: str
) -> dict[str, Any]:
    """Hỏi chi tiết từng đoạn đã có nhãn mà chưa hỏi, kể cả nhãn của lần chạy cũ. Lỗi thì bỏ qua, lần sau hỏi lại."""
    paths = {c.video_id: c.path for c in clips}
    for vid, video in data["videos"].items():
        todo = [s for s in video["segments"] if s["tag"] and not s.get("view") and s["status"] != "reject"]
        if vid not in paths or not todo:
            continue
        for s in todo:
            try:
                s["view"] = own_label.look(paths[vid], s, gateway, product=product)
            except own_label.LabelError as exc:
                print(f"    {s['id']}: chưa nhìn được chi tiết ({exc})")
        _write(out / "nhan.json", data)
    return data


def read_edits(out: Path) -> dict[str, Any]:
    edits: dict[str, Any] = {}
    for f in sorted(out.glob("duyet*.json"), key=lambda p: p.stat().st_mtime):
        edits |= json.loads(f.read_text(encoding="utf-8"))
    return edits


def merge_review(data: dict[str, Any], edits: dict[str, Any]) -> list[tuple[str, dict[str, Any], dict[str, Any]]]:
    """(mã video, video, đoạn) sau khi áp phần người duyệt sửa. Người chọn "Dùng được" thì thành `approved`."""
    out = []
    for vid, v in data["videos"].items():
        for raw in v["segments"]:
            s = dict(raw)
            if s.get("face_ok"):  # người quay đã xác nhận được dùng (D-085)
                s["tag"] = s["tag"] | {"has_human_face": False}
            e = edits.get(s["id"])
            if e:
                tag = s["tag"] or {"shot_type": None, "objects": [], "has_human_face": False, "has_text_overlay": False}
                roles = [r for r in e["role_tags"] if r in own_label.ROLES]
                s["tag"] = tag | {"action_vi": e["action_vi"], "role_tags": roles, "confidence": 1.0}
                s["status"] = "approved" if e["status"] == "usable" else e["status"]
                if s["status"] == "approved":
                    s["tag"]["has_human_face"] = False  # người duyệt đã xem và cho dùng
            if s["status"] in ("usable", "approved") and not (s["tag"] or {}).get("role_tags"):
                s["status"] = "review"  # không có vai trò thì không slot nào tìm ra
            out.append((vid, v, s))
    return out


def load_pool(
    conn: sqlite3.Connection, clips: list[SourceClip], data: dict[str, Any], edits: dict[str, Any], *,
    product_id: str, product_name: str, permission: str,
) -> dict[str, int]:  # fmt: skip
    """Ghi các đoạn vào `clips`, quyền `owned`. Đoạn của lần trước không còn trong nguồn thì chuyển `reject`."""
    conn.execute(
        "INSERT OR IGNORE INTO products (product_id, sku_code, product_name, product_profile_json) "
        "VALUES (?, ?, ?, '{}')",
        (product_id, product_id, product_name or product_id),
    )
    conn.execute(
        "UPDATE clips SET review_status = 'reject' WHERE product_id = ? AND clip_id LIKE ?",
        (product_id, f"{CLIP_PREFIX}%"),
    )
    rights = RightsInfo(
        source_type="user_upload", owner="người dùng", license_type="owned", permission_reference=permission,
        captured_at=date.today().isoformat(), allowed_usage=["organic_video"], rights_status="owned",
    )  # fmt: skip
    paths = {c.video_id: c.path for c in clips}
    count: dict[str, int] = {}
    for vid, v, s in merge_review(data, edits):
        path = paths[vid]
        tag = s["tag"] or {}
        row = {
            "clip_id": f"{CLIP_PREFIX}{s['id']}", "asset_id": register_asset(conn, path, product_id, rights),
            "product_id": product_id, "file_path": str(path.resolve()),
            "start_ms": round(s["start"] * 1000), "end_ms": round(s["end"] * 1000),
            "duration_sec": round(s["end"] - s["start"], 3), "width": v["width"], "height": v["height"],
            "action_vi": tag.get("action_vi"), "shot_type": tag.get("shot_type"),
            "role_tags_json": json.dumps(tag.get("role_tags", [])),
            "objects_json": json.dumps(tag.get("objects", []), ensure_ascii=False), "blur_score": s["metrics"]["sharp"],
            "has_text_on_screen": int(tag.get("has_text_overlay", False)),
            "has_human_face": int(tag.get("has_human_face", False)), "audio_policy": "mute_original",
            "tag_confidence": tag.get("confidence"), "review_status": s["status"],
        }  # fmt: skip
        update = ", ".join(f"{k} = excluded.{k}" for k in row if k != "clip_id")  # giữ usage_count
        conn.execute(
            f"INSERT INTO clips ({', '.join(row)}) VALUES ({', '.join('?' * len(row))}) "
            f"ON CONFLICT(clip_id) DO UPDATE SET {update}",
            tuple(row.values()),
        )
        count[s["status"]] = count.get(s["status"], 0) + 1
    conn.commit()
    return count


def review_page(data: dict[str, Any], paths: dict[str, Path], edits: dict[str, Any]) -> str:
    """Một file HTML tự chứa ảnh, tải về từ Drive là mở được."""
    order = {"review": 0, "usable": 1, "approved": 1, "reject": 2}
    cards = []
    for vid, v, s in sorted(merge_review(data, edits), key=lambda r: (order[r[2]["status"]], r[2]["id"])):
        tag = s["tag"] or {"action_vi": "", "role_tags": []}
        status = "usable" if s["status"] == "approved" else s["status"]
        try:
            sheet = own_label.contact_sheet(paths[vid], s["start"], s["end"], own_label.FRAMES[0], cell=220)
        except own_label.LabelError:
            sheet = b""
        roles = "".join(
            f'<label title="{html.escape(d)}"><input type="checkbox" value="{r}"'
            f"{' checked' if r in tag['role_tags'] else ''}>{r}</label>"
            for r, d in own_label.ROLES.items()
        )
        pick = "".join(
            f'<option value="{k}"{" selected" if k == status else ""}>{t}</option>' for k, t in STATUS_VI.items()
        )
        why = f'<p class="why">{html.escape(", ".join(s["why"]))}</p>' if s["why"] else ""
        cards.append(
            f'<article data-id="{s["id"]}" class="{status}">'
            f'<img alt="" src="data:image/jpeg;base64,{base64.b64encode(sheet).decode()}">'
            f"<p><b>{html.escape(v['file'])}</b> {s['start']:.1f}–{s['end']:.1f} giây, "
            f"máy {html.escape(s['camera'])}</p>{why}<select>{pick}</select>"
            f'<textarea rows="2">{html.escape(tag["action_vi"])}</textarea><div>{roles}</div></article>'
        )
    return PAGE.read_text(encoding="utf-8").replace("@@CARDS@@", "\n".join(cards))


__all__ = [
    "judge",
    "load_pool",
    "merge_review",
    "read_edits",
    "read_labels",
    "review_page",
    "scan",
    "scan_with_gateway",
]
