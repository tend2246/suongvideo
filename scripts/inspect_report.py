"""Xuất báo cáo nội dung đã inspect của từng video từ `data/factory.db` (S1 + V3 + J8a/L2)."""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import date
from pathlib import Path
from typing import Any

DEFAULT_DB = Path("data/factory.db")
DEFAULT_OUT_DIR = Path("data/inspect_reports")
DEFAULT_STORYBOARD_DIR = Path("data/storyboards")


def _loads(raw: Any) -> Any:
    if raw in (None, ""):
        return None
    try:
        return json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        return None


def _fmt_sec(val: Any) -> str:
    if val is None:
        return "?"
    return f"{float(val):.1f}s"


def _fmt_bool(val: Any) -> str:
    if val is True:
        return "có"
    if val is False:
        return "không"
    return "chưa rõ"


def _has_table(conn: sqlite3.Connection, name: str) -> bool:
    row = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone()
    return row is not None


def _latest_analysis(conn: sqlite3.Connection, video_id: str) -> dict[str, Any] | None:
    if not _has_table(conn, "video_analyses"):
        return None
    row = conn.execute(
        "SELECT analysis_json, model_ref, confidence, created_at FROM video_analyses "
        "WHERE video_id = ? ORDER BY created_at DESC, rowid DESC LIMIT 1",
        (video_id,),
    ).fetchone()
    if row is None:
        return None
    data = _loads(row["analysis_json"])
    if not isinstance(data, dict):
        return None
    return {
        "data": data,
        "model_ref": row["model_ref"],
        "confidence": row["confidence"],
        "created_at": row["created_at"],
    }


def _latest_features(conn: sqlite3.Connection, video_id: str) -> dict[str, Any] | None:
    if not _has_table(conn, "video_features"):
        return None
    row = conn.execute(
        "SELECT schema_version, features_json, confidence, model_ref FROM video_features "
        "WHERE video_id = ? ORDER BY rowid DESC LIMIT 1",
        (video_id,),
    ).fetchone()
    if row is None:
        return None
    data = _loads(row["features_json"])
    if not isinstance(data, dict):
        return None
    return {
        "schema_version": row["schema_version"],
        "data": data,
        "confidence": row["confidence"],
        "model_ref": row["model_ref"],
    }


def collect_inspected_videos(
    conn: sqlite3.Connection,
    *,
    video_ids: list[str] | None = None,
    limit: int = 20,
) -> list[dict[str, Any]]:
    """Lấy các video đã phân tích (có S1, V3 hoặc J8a) hoặc đang chờ inspect trong DB."""
    if not _has_table(conn, "discovered_videos"):
        return []

    if video_ids:
        placeholders = ",".join("?" for _ in video_ids)
        rows = conn.execute(
            f"SELECT * FROM discovered_videos WHERE video_id IN ({placeholders})",
            video_ids,
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM discovered_videos "
            "WHERE transcript_text IS NOT NULL "
            "   OR download_status = 'fetched' "
            "   OR video_id IN (SELECT DISTINCT video_id FROM video_analyses) "
            "   OR video_id IN (SELECT DISTINCT video_id FROM video_features) "
            "ORDER BY COALESCE(media_fetched_at, first_seen_at) DESC, rowid DESC "
            "LIMIT ?",
            (limit,),
        ).fetchall()

    items: list[dict[str, Any]] = []
    for row in rows:
        vid = row["video_id"]
        transcript = _loads(row["transcript_text"])
        analysis = _latest_analysis(conn, vid)
        features = _latest_features(conn, vid)
        items.append(
            {
                "video_id": vid,
                "canonical_url": row["canonical_url"],
                "download_status": row["download_status"],
                "media_fetched_at": row["media_fetched_at"],
                "media_deleted_at": row["media_deleted_at"],
                "duration_sec": row["duration_sec"],
                "caption": row["caption"],
                "creator_name": row["creator_name"],
                "transcript": transcript if isinstance(transcript, list) else None,
                "analysis": analysis,
                "features": features,
            }
        )
    return items


def render_markdown(items: list[dict[str, Any]], *, storyboard_dir: Path = DEFAULT_STORYBOARD_DIR) -> str:
    lines: list[str] = [
        f"# Báo cáo inspect nội dung video ({date.today().isoformat()})",
        "",
        f"Tổng số video trong báo cáo: **{len(items)}**",
        "",
    ]
    if not items:
        lines.append("_Chưa có video nào được tải hoặc phân tích trong `data/factory.db`._")
        return "\n".join(lines)

    for item in items:
        vid = item["video_id"]
        analysis = item["analysis"]
        features_wrap = item["features"]
        feat = features_wrap["data"] if features_wrap else {}
        a_data = analysis["data"] if analysis else {}

        dur = feat.get("do_dai_giay") or a_data.get("do_dai_giay") or item["duration_sec"]
        n_scenes = feat.get("so_canh") or a_data.get("so_canh")
        asl = feat.get("asl_giay") or a_data.get("asl_giay")

        lines.extend(
            [
                "---",
                f"## Video `{vid}`",
                "",
                f"- **URL**: {item['canonical_url']}",
                f"- **Trạng thái**: `{item['download_status']}` | **Thời lượng**: {_fmt_sec(dur)} | "
                f"**Số cảnh**: {n_scenes if n_scenes is not None else '?'} | **ASL**: {_fmt_sec(asl)}",
            ]
        )
        if item["creator_name"]:
            lines.append(f"- **Creator**: `{item['creator_name']}`")
        if item["caption"]:
            lines.append(f"- **Caption gốc**: {item['caption']}")

        # 1. Lời thoại S1
        lines.append("")
        lines.append("### 1. Lời thoại (S1 - ASR)")
        if isinstance(a_data, dict) and a_data.get("cleaning_status"):
            n_chg = len(a_data.get("cleaning_changes") or [])
            sep_txt = "Có (Demucs)" if a_data.get("vocals_separated") else "Không"
            lines.append(
                f"- **Tách nhạc nền**: {sep_txt} | **Lọc chính tả**: `{a_data.get('cleaning_status')}` "
                f"(sửa {n_chg} câu)"
            )
            for chg in (a_data.get("cleaning_changes") or [])[:5]:
                if isinstance(chg, dict):
                    lines.append(
                        f"  - Câu #{chg.get('id')}: `{chg.get('before')}` → `{chg.get('after')}`"
                    )
        transcript = item["transcript"]
        if transcript is None:
            lines.append("- _Chưa có dữ liệu S1._")
        elif len(transcript) == 0:
            lines.append("- _Video không có lời thoại._")
        else:
            for seg in transcript:
                start = _fmt_sec(seg.get("start"))
                end = _fmt_sec(seg.get("end"))
                text = str(seg.get("text") or "").strip()
                lines.append(f"- `[{start} – {end}]` {text}")

        # 2. Phân tích hình ảnh V3
        lines.append("")
        lines.append("### 2. Hình ảnh & cảnh quay (V3)")
        v3 = a_data.get("v3") if isinstance(a_data, dict) else None
        if isinstance(a_data, dict) and a_data.get("phase") == 1 and not isinstance(v3, dict):
            lines.append("- _Phase 1: bỏ qua V3 để tập trung vào lời thoại & storytelling (dùng `PHASE=2` ở Phase 2)._")
        elif not isinstance(v3, dict):
            lines.append("- _Chưa có dữ liệu V3._")
        else:
            lines.append(
                f"- **Điểm V3**: a5 (người thật) = `{v3.get('a5')}` | "
                f"a6 (hình thức quay) = `{v3.get('a6')}` | "
                f"c2 (chứng minh bằng hình) = `{v3.get('c2')}` | "
                f"confidence = `{v3.get('confidence')}`"
            )
            scene_times = {s.get("index"): s.get("t") for s in (a_data.get("scenes") or []) if isinstance(s, dict)}
            for sc in v3.get("scenes") or []:
                idx = sc.get("index")
                t_val = _fmt_sec(scene_times.get(idx))
                loai = sc.get("loai_canh") or "?"
                sp = _fmt_bool(sc.get("san_pham_xuat_hien"))
                mo_ta = sc.get("mo_ta") or ""
                vhook = f" | Visual hook: {sc.get('visual_hook')}" if sc.get("visual_hook") else ""
                lines.append(f"- **Cảnh {idx}** (`{t_val}`, `{loai}`, SP: {sp}): {mo_ta}{vhook}")

        # 3. Đặc trưng & Storyboard J8a (L2)
        lines.append("")
        lines.append("### 3. Cấu trúc & Storyboard (J8a / L2)")
        if not feat:
            task_file = storyboard_dir / f"{vid}.task.json"
            if task_file.is_file():
                lines.append(f"- _Đang chờ storyboard thủ công của người vận hành_: `{task_file}`")
            else:
                lines.append("- _Chưa có dữ liệu J8a (L2)._")
        else:
            lines.extend(
                [
                    f"- **Hook**: `{feat.get('hook_type')}` — {feat.get('hook_dien_giai') or '_trống_'}",
                    f"- **Format**: `{feat.get('format')}` | **Kiểu lời**: `{feat.get('kieu_loi')}` | "
                    f"**CTA**: `{feat.get('cta_type')}` ({_fmt_sec(feat.get('cta_giay'))})",
                    f"- **Lộ sản phẩm**: {_fmt_sec(feat.get('lo_san_pham_giay'))} | "
                    f"**Nhắc giá**: {_fmt_bool(feat.get('nhac_gia'))} | "
                    f"**Khuyến mãi**: {_fmt_bool(feat.get('nhac_khuyen_mai'))} | "
                    f"**Chữ trên màn hình**: {_fmt_bool(feat.get('chu_tren_man_hinh'))}",
                    f"- **Nhạc mood**: {feat.get('nhac_mood') or '_trống_'} | "
                    f"**Nguồn storyboard**: `{feat.get('storyboard_source')}` | **Confidence**: `{feat.get('confidence')}`",
                ]
            )
            script_parts = feat.get("kich_ban_dien_giai") or []
            if script_parts:
                lines.append("- **Kịch bản theo phần**:")
                for part in script_parts:
                    lines.append(
                        f"  - `{str(part.get('phan', '')).upper()}` "
                        f"(`{_fmt_sec(part.get('tu_giay'))}–{_fmt_sec(part.get('den_giay'))}`): "
                        f"{part.get('y_chinh') or ''}"
                    )
            storyboard = feat.get("storyboard") or []
            if storyboard:
                lines.append("- **Storyboard chi tiết**:")
                for i, sb in enumerate(storyboard, start=1):
                    lines.append(
                        f"  - Cảnh {i} (`{_fmt_sec(sb.get('tu_giay'))}–{_fmt_sec(sb.get('den_giay'))}`, "
                        f"`{sb.get('loai_canh') or '?'}`): {sb.get('hanh_dong') or ''} "
                        f"[SP: {_fmt_bool(sb.get('san_pham_hien'))}, chữ: {sb.get('chu_tren_man_hinh') or 'không'}, "
                        f"chuyển: {sb.get('chuyen_canh') or '?'}, nhạc: {sb.get('nhip_nhac') or '?'}]"
                    )
            claims = feat.get("claims") or []
            if claims:
                lines.append("- **Claims**:")
                for c in claims:
                    lines.append(f"  - `[{_fmt_sec(c.get('giay'))} | {c.get('claim_type')}]` {c.get('tom_luoc')}")
            flags = feat.get("review_flags") or []
            if flags:
                lines.append(f"- **Review flags**: `{json.dumps(flags, ensure_ascii=False)}`")
        lines.append("")

    return "\n".join(lines)


def count_pending(
    conn: sqlite3.Connection,
    cache_dir: Path,
    *,
    video_ids: list[str] | None = None,
    phase: int = 1,
) -> int:
    """Đếm video `fetched` còn thư mục trong cache và chưa hoàn tất J8a (nếu không chỉ định `video_ids`)."""
    if not _has_table(conn, "discovered_videos"):
        return 0
    if video_ids:
        placeholders = ",".join("?" for _ in video_ids)
        rows = conn.execute(
            f"SELECT video_id FROM discovered_videos WHERE download_status = 'fetched' AND video_id IN ({placeholders})",
            video_ids,
        ).fetchall()
    elif _has_table(conn, "video_features"):
        done_rows = conn.execute("SELECT video_id, features_json FROM video_features").fetchall()
        done_ids: set[str] = set()
        for fr in done_rows:
            try:
                src = json.loads(fr["features_json"] or "{}").get("storyboard_source")
            except json.JSONDecodeError:
                src = None
            if phase == 1 or src != "transcript":
                done_ids.add(fr["video_id"])
        all_rows = conn.execute("SELECT video_id FROM discovered_videos WHERE download_status = 'fetched'").fetchall()
        rows = [r for r in all_rows if r["video_id"] not in done_ids]
    else:
        rows = conn.execute("SELECT video_id FROM discovered_videos WHERE download_status = 'fetched'").fetchall()
    return sum(1 for r in rows if (cache_dir / r["video_id"]).is_dir())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Xuất báo cáo inspect nội dung từng video từ factory.db.")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--cache-dir", type=Path, default=Path("data/reference_cache"))
    parser.add_argument("--video-id", action="append", default=None)
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--storyboard-dir", type=Path, default=DEFAULT_STORYBOARD_DIR)
    parser.add_argument("--phase", type=int, choices=[1, 2], default=1)
    parser.add_argument("--no-write", action="store_true", help="Chỉ in ra màn hình, không ghi file")
    parser.add_argument("--count-pending", action="store_true", help="Chỉ in số video đang chờ inspect trong cache")
    args = parser.parse_args(argv)

    if not args.db.is_file():
        if args.count_pending:
            print(0)
            return 0
        print(f"Chưa có database {args.db}. Hãy chạy `make download` trước.", file=sys.stderr)
        return 2

    conn = sqlite3.connect(str(args.db))
    conn.row_factory = sqlite3.Row
    try:
        if args.count_pending:
            print(count_pending(conn, args.cache_dir, video_ids=args.video_id, phase=args.phase))
            return 0
        items = collect_inspected_videos(conn, video_ids=args.video_id, limit=args.limit)
    finally:
        conn.close()

    report = render_markdown(items, storyboard_dir=args.storyboard_dir)
    print(report)

    if not args.no_write and items:
        args.out_dir.mkdir(parents=True, exist_ok=True)
        daily_file = args.out_dir / f"{date.today().isoformat()}.md"
        latest_file = args.out_dir / "latest.md"
        daily_file.write_text(report, encoding="utf-8")
        latest_file.write_text(report, encoding="utf-8")
        print(f"\n[inspect-report] Đã lưu: {daily_file} và {latest_file}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
