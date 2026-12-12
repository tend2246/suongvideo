"""Nhóm lệnh `reference` (mục 21 nhóm 20; mục 5.3): fetch / analyze / purge video tham khảo (D7).

Không có `--live`: `fetch` chỉ in video_id + URL sẽ tải; `analyze` chỉ in kế hoạch. Không kết nối mạng,
không gọi model. `purge` chỉ xóa file cục bộ nên luôn chạy.
"""

from __future__ import annotations

import argparse
import csv
import json
import time
from importlib.util import find_spec
from pathlib import Path
from typing import Any

from src.core.db import DEFAULT_DB_PATH, open_db
from src.discovery import reference_fetcher as rf
from src.discovery.sources import REPO_ROOT


def add_parser(sub: Any) -> None:
    p = sub.add_parser("reference", help="Video tham khảo D7: tải, phân tích Pass 2–3, xóa file (mục 5.3)")
    ss = p.add_subparsers(dest="reference_cmd", required=True)

    def common(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("--db", default=str(DEFAULT_DB_PATH))
        sp.add_argument("--cache-dir", default=None, help="mặc định reference_fetcher.cache_dir")

    f = ss.add_parser("fetch", help="tải video đã có trong discovered_videos (không --live: chỉ in danh sách)")
    common(f)
    f.add_argument(
        "--input-csv",
        nargs="?",
        type=Path,
        const=REPO_ROOT / "data/input/pilot_videos_fastmoss.csv",
        help="Đọc cột tiktok_url theo thứ tự CSV, mặc định dùng videodl",
    )
    f.add_argument("--downloader", choices=["videodl", "yt-dlp"], help="Chọn công cụ tải video")
    f.add_argument("--product", default=None, help="product_id: video gắn sản phẩm, sắp theo GMV")
    f.add_argument("--video-id", action="append", default=None)
    f.add_argument("--top", type=int, default=10)
    f.add_argument("--live", action="store_true", help="tải thật (chỉ khi người dùng yêu cầu)")

    a = ss.add_parser("analyze", help="S1 → V3 (hoặc Phase 1 chỉ lời thoại + Cleaner) → L2, ghi DB")
    common(a)
    a.add_argument("--product", default=None, help="chỉ video gắn product_id này")
    a.add_argument("--video-id", action="append", default=None)
    a.add_argument("--live", action="store_true", help="chạy model local thật qua Model Gateway")
    a.add_argument("--allow-trial", action="store_true", help="cho phép model đang ở trạng thái trial (G30)")
    a.add_argument("--keep-files", action="store_true", help="giữ nguyên file video trong cache, không xóa sau phân tích")
    a.add_argument(
        "--phase",
        type=int,
        choices=[1, 2],
        default=2,
        help="1: tách nhạc + S1 câu ngắn + lọc chính tả + SRT + L2 (bỏ V3); 2: đầy đủ S1 + V3 + L2",
    )
    a.add_argument("--srt-dir", default=str(REPO_ROOT / "data" / "srt"), help="thư mục xuất file .srt")

    pg = ss.add_parser("purge", help="xóa mọi file còn sót trong data/reference_cache/")
    common(pg)


def _cache(args: argparse.Namespace, cfg: dict[str, Any]) -> Path:
    return Path(args.cache_dir) if args.cache_dir else rf.cache_dir_from(cfg)


def cmd_fetch(args: argparse.Namespace) -> int:
    cfg = rf.fetcher_cfg()
    conn = open_db(args.db)
    try:
        try:
            backend = args.downloader or ("videodl" if args.input_csv else cfg["tool"])
            if args.live and backend == "videodl" and find_spec("videodl") is None:
                raise ValueError("Cần cài videodl bằng uv sync --extra videodl")
            if args.input_csv:
                if args.video_id:
                    raise ValueError("Không dùng --video-id cùng --input-csv")
                videos = rf.select_csv(conn, args.input_csv, product=args.product, top=args.top, live=args.live)
            else:
                videos = rf.select_videos(conn, product_id=args.product, video_ids=args.video_id, top=args.top)
        except (ValueError, OSError, csv.Error) as exc:
            print(f"Dừng: {exc}")
            return 2
        if backend == "videodl":
            print("videodl: khi tải thật, gửi URL tới SnapWC và dùng phiên khách tạm thời của dịch vụ này.")
        print(
            f"{len(videos)} video sẽ tải (giãn cách {cfg['min_interval_sec']} giây, tối đa "
            f"{cfg['max_videos_per_day']}/ngày, không đăng nhập, không dùng cookie TikTok, không proxy):"
        )
        for v in videos:
            print(f"  {v['video_id']}  {v['url']}")
        if not args.live:
            print("Chế độ thử: không tải. Thêm --live để tải thật.")
            return 0
        report = rf.fetch_batch(
            conn,
            videos,
            rf.VideoDLDownloader() if backend == "videodl" else rf.default_downloader(),
            cfg=cfg,
            cache_dir=_cache(args, cfg),
            sleep=time.sleep,
            clock=time.monotonic,
        )
        for key in ("fetched", "blocked", "failed", "skipped_daily_cap", "not_attempted", "operator_queue"):
            print(f"{key}: {len(report[key])} {report[key]}")
        if report["blocked"]:
            print("Bị chặn: đã dừng lô; video chuyển sang storyboard của người vận hành (mục 7.3).")
        return 1 if report["blocked"] or report["failed"] else 0
    finally:
        conn.close()


def cmd_analyze(args: argparse.Namespace) -> int:
    from src.analysis.media_tools import FfmpegMediaTools
    from src.analysis.reference_analyzer import analyze_batch, pending_videos, purge
    from src.models.cli import block_paid_calls, cmd_check
    from src.models.config import load_models_config
    from src.models.gateway import ModelGateway

    cfg = rf.fetcher_cfg()
    cache = _cache(args, cfg)
    conn = open_db(args.db)
    try:
        keep_files = bool(getattr(args, "keep_files", False))
        phase = int(getattr(args, "phase", 2))
        srt_dir = Path(getattr(args, "srt_dir", None) or (REPO_ROOT / "data" / "srt"))
        ids = args.video_id or pending_videos(conn, cache)
        if keep_files and not args.video_id:
            feat_rows = conn.execute("SELECT video_id, features_json FROM video_features").fetchall()
            done_ids: set[str] = set()
            for fr in feat_rows:
                try:
                    src = json.loads(fr["features_json"] or "{}").get("storyboard_source")
                except json.JSONDecodeError:
                    src = None
                if phase == 1 or src != "transcript":
                    done_ids.add(fr["video_id"])
            ids = [v for v in ids if v not in done_ids]
        if args.product:
            ids = [
                v
                for v in ids
                if str(args.product)
                in json.loads(
                    (
                        conn.execute(
                            "SELECT product_ids_json FROM discovered_videos WHERE video_id = ?", (v,)
                        ).fetchone()
                        or {"product_ids_json": "[]"}
                    )["product_ids_json"]
                    or "[]"
                )
            ]
        tail = " (giữ nguyên file MP4)." if keep_files else " → xóa file."
        if phase == 1:
            print(
                f"{len(ids)} video chờ phân tích (Phase 1 – lời thoại & storytelling): "
                f"S1 (tách nhạc + câu ngắn) → Cleaner (lọc chính tả + SRT) → L2 (text-only){tail}"
            )
        else:
            print(f"{len(ids)} video chờ phân tích: S1 cả lô → V3 cả lô → L2 (J8a) cả lô{tail}")
        for vid in ids:
            print(f"  {vid}")
        if not args.live:
            print("Chế độ thử: không gọi model, không xóa file. Thêm --live để chạy model local.")
            return 0
        config = load_models_config()
        # mục 11.9: trước mỗi lô kiểm Ollama, model đã kéo, thư mục model local; thiếu thì dừng lô
        if cmd_check(argparse.Namespace(), config, conn) != 0:
            print("Dừng: `models check` không đạt; không phân tích, không xóa file.")
            return 2
        gw = ModelGateway(config, conn, live=True, allow_trial=args.allow_trial, cost_guard=block_paid_calls)
        from src.evaluation.eval_config import load_eval_config
        from src.evaluation.feature_extractor import extract_features

        ecfg = load_eval_config()
        sdir = REPO_ROOT / ecfg["j8a"]["storyboard_dir"]

        def j8a(vid: str) -> dict[str, Any]:
            return extract_features(
                conn,
                gw,
                vid,
                sample_role="product_lookup",
                product_context=None,
                cfg=ecfg,
                storyboard_dir=sdir,
                allow_transcript_only=(phase == 1),
            )

        res: dict[str, Any] = {"analyzed": [], "deleted": [], "errors": {}, "j8a": {}}
        try:
            res = analyze_batch(
                conn,
                gw,
                FfmpegMediaTools(cfg["analysis"]),
                ids,
                cache_dir=cache,
                cfg=cfg,
                after_analysis=j8a,
                keep_files=keep_files,
                phase=phase,
                srt_dir=srt_dir,
            )
        finally:
            if not keep_files:
                # video đã tải nhưng phân tích lỗi → failed: đi đường storyboard người vận hành (mục 7.3), tải lại được
                for vid in res["errors"]:
                    conn.execute(
                        "UPDATE discovered_videos SET download_status = 'failed' "
                        "WHERE video_id = ? AND download_status = 'fetched'",
                        (vid,),
                    )
                conn.commit()
                left = purge(conn, cache)  # cuối mỗi lô (mục 5.3 quy tắc 6), kể cả khi lỗi giữa chừng
                print(f"Purge cuối lô: xóa {len(left)} thư mục còn sót.")
        print(f"Đã phân tích {len(res['analyzed'])}, đã xóa {len(res['deleted'])}.")
        for vid, out in res["j8a"].items():
            print(f"  J8a {vid}: {out['status']}" + (f", {len(out['flags'])} trường cần duyệt" if out["flags"] else ""))
        # Video blocked/failed: việc cho người vận hành + L2 chỉ trên metadata (mục 7.3, PILOT-03)
        blocked = [
            r["video_id"]
            for r in conn.execute(
                "SELECT video_id, product_ids_json FROM discovered_videos "
                "WHERE download_status IN ('blocked', 'failed')"
            ).fetchall()
            if not args.product or str(args.product) in json.loads(r["product_ids_json"] or "[]")
        ]
        for vid in blocked:
            out = j8a(vid)
            print(f"  J8a {vid} (không tải được): {out['status']}")
        for vid, err in res["errors"].items():
            print(f"  lỗi {vid}: {err}")
        return 0 if not res["errors"] else 1
    finally:
        conn.close()


def cmd_purge(args: argparse.Namespace) -> int:
    from src.analysis.reference_analyzer import purge

    cfg = rf.fetcher_cfg()
    conn = open_db(args.db)
    try:
        removed = purge(conn, _cache(args, cfg))
        print(f"Đã xóa file của {len(removed)} video: {removed}")
        return 0
    finally:
        conn.close()


def run(args: argparse.Namespace) -> int:
    handler = {"fetch": cmd_fetch, "analyze": cmd_analyze, "purge": cmd_purge}[args.reference_cmd]
    return handler(args)
