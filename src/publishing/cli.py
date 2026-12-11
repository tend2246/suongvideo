"""Nhóm lệnh `publish` (đặc tả mục 17): kênh, hàng chờ, lịch, gói đăng P1, ghi nhận sau đăng.

Mã thoát: 0 xong; 2 dừng vì thiếu điều kiện, từ chối hoặc bị chặn; 1 lỗi khác.
Không tự đăng: người đăng thao tác trong app (D-006).
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from src.core.db import DEFAULT_DB_PATH, open_db
from src.publishing.config import CONFIGS, load_channels_file, load_publishing_config, load_team_config


def _db(sub: Any) -> None:
    sub.add_argument("--db", default=str(DEFAULT_DB_PATH))


def add_parser(sub: Any) -> None:
    p = sub.add_parser("publish", help="Publishing: kênh, hàng chờ, lịch, gói đăng P1 (mục 17)")
    ss = p.add_subparsers(dest="publish_cmd", required=True)

    ch = ss.add_parser("channels", help="Kênh đăng (B2)")
    cs = ch.add_subparsers(dest="channels_cmd", required=True)
    imp = cs.add_parser("import", help="Nạp configs/channels.yaml vào DB")
    imp.add_argument("--file", default=str(CONFIGS / "channels.yaml"))
    _db(imp)
    lst = cs.add_parser("list", help="Liệt kê kênh")
    _db(lst)

    enq = ss.add_parser("enqueue", help="Đưa video DANG đã duyệt vào hàng chờ sau khi kiểm chống chép (16.5, 17.6)")
    enq.add_argument("--variant-code", required=True)
    enq.add_argument("--channel-id", required=True)
    enq.add_argument("--fake-responses", default=None, help="provider fake cho embedding E1 (thử, không model thật)")
    enq.add_argument("--live", action="store_true", help="embedding E1 cục bộ qua gateway")
    _db(enq)

    q = ss.add_parser("queue", help="Xem hàng chờ")
    q.add_argument("--channel-id", default=None)
    _db(q)

    sch = ss.add_parser("schedule", help="Xếp lịch cho mục queued của kênh")
    sch.add_argument("--channel-id", required=True)
    sch.add_argument("--start", required=True, help="YYYY-MM-DD hoặc YYYY-MM-DD HH:MM")
    _db(sch)

    pk = ss.add_parser("package", help="Xuất gói đăng P1 (JSON và final.mp4)")
    pk.add_argument("--publish-id", required=True)
    pk.add_argument("--out-dir", required=True)
    _db(pk)

    mp = ss.add_parser("mark-posted", help="Ghi nhận đã đăng (cần tiktok_video_id và posted_by)")
    mp.add_argument("--publish-id", required=True)
    mp.add_argument("--tiktok-video-id", required=True)
    mp.add_argument("--posted-by", required=True)
    mp.add_argument("--aigc-label-applied", action="store_true", help="đã bật nhãn AI khi đăng (bắt buộc với video AI)")
    _db(mp)

    for name, help_text in (("fail", "Ghi lần đăng thất bại"), ("withdraw", "Gỡ video")):
        c = ss.add_parser(name, help=help_text)
        c.add_argument("--publish-id", required=True)
        c.add_argument("--note", default="")
        _db(c)

    tr = ss.add_parser("trace", help="Truy vết tiktok_video_id → run → genome → blueprint → video gốc")
    tr.add_argument("--tiktok-video-id", required=True)
    _db(tr)


def _embedder(conn: Any, args: argparse.Namespace) -> Any:
    from src.models.config import ModelsConfig, load_models_config
    from src.models.cost_guard import BudgetGuard
    from src.models.gateway import ModelGateway

    config = load_models_config()
    if args.live:
        budget = yaml.safe_load((CONFIGS / "budget.yaml").read_text(encoding="utf-8"))
        gw = ModelGateway(config, conn, live=True, cost_guard=BudgetGuard(conn, budget))
    else:
        data = config.model_dump()
        data["tasks"]["E1"]["model"] = "fake_text"
        data["tasks"]["E1"]["fallback"] = []
        if args.fake_responses:
            data["providers"]["fake"]["fixtures_dir"] = str(Path(args.fake_responses))
        gw = ModelGateway(ModelsConfig.model_validate(data), conn)
    return gw.embed


def _parse_start(text: str) -> datetime:
    return datetime.fromisoformat(text) if len(text) > 10 else datetime.fromisoformat(text + " 00:00")


def run(args: argparse.Namespace) -> int:
    from src.publishing import channels as ch_mod
    from src.publishing import package as pkg_mod
    from src.publishing import posting, queue

    conn = open_db(args.db)
    cfg = load_publishing_config()
    cmd = args.publish_cmd
    try:
        if cmd == "channels":
            if args.channels_cmd == "import":
                data = yaml.safe_load(Path(args.file).read_text(encoding="utf-8")) or load_channels_file()
                imported = ch_mod.import_channels(conn, data)
                print(f"Đã nạp {len(imported.imported)} kênh: {', '.join(imported.imported) or '-'}")
                for cid, why in imported.skipped:
                    print(f"Bỏ qua kênh {cid or '(không mã)'}: {why}")
                return 0
            for r in conn.execute("SELECT channel_id FROM channels ORDER BY channel_id").fetchall():
                c = ch_mod.get_channel(conn, r["channel_id"])
                if c:
                    print(f"{c['channel_id']} {c['handle']} [{c['status']}] cap={c['daily_post_cap']}/ngày "
                          f"gap={c['min_gap_minutes']}p danh_muc={c['category_names']}")  # fmt: skip
            return 0
        if cmd == "enqueue":
            if not args.live and not args.fake_responses:
                print("Dừng: cần --live hoặc --fake-responses để tính embedding E1 cho kiểm chống chép (17.6).")
                return 2
            from src.analysis.media_tools import FfmpegMediaTools
            from src.assets.pool_indexer import load_analysis_cfg

            res = queue.enqueue(
                conn,
                variant_code=args.variant_code,
                channel_id=args.channel_id,
                embedder=_embedder(conn, args),
                media=FfmpegMediaTools(load_analysis_cfg()),
                team_cfg=load_team_config(),
                cfg=cfg,
            )
            print(
                f"{res.status}"
                + (f": {res.reason}" if res.reason else "")
                + (f" ({res.publish_id})" if res.publish_id else "")
            )
            if res.report is not None and res.report.blocked:
                print(f"Trả về Evolution: {res.report.evolution_hint or 'bổ sung dữ liệu để kiểm chứng'}")
            return 0 if res.status == "queued" else 2
        if cmd == "queue":
            cols = "publish_id, channel_id, status, scheduled_at, aigc_label_required, block_reason"
            where = " WHERE channel_id = ?" if args.channel_id else ""
            params = (args.channel_id,) if args.channel_id else ()
            for r in conn.execute(f"SELECT {cols} FROM publish_items{where} ORDER BY created_at, publish_id", params):
                print(" ".join(str(v if v is not None else "-") for v in tuple(r)))
            return 0
        if cmd == "schedule":
            placed = queue.schedule(conn, channel_id=args.channel_id, start=_parse_start(args.start), cfg=cfg)
            for pid, when in placed:
                print(f"{pid} {when:%Y-%m-%d %H:%M}")
            print(f"Đã xếp {len(placed)} video")
            return 0
        if cmd == "package":
            package = pkg_mod.build_package(conn, args.publish_id, Path(args.out_dir), cfg)
            print(json.dumps(package, ensure_ascii=False, indent=2))
            return 0
        if cmd == "mark-posted":
            posting.mark_posted(
                conn,
                args.publish_id,
                tiktok_video_id=args.tiktok_video_id,
                posted_by=args.posted_by,
                team_cfg=load_team_config(),
                aigc_label_applied=args.aigc_label_applied,
            )
            print(f"Đã ghi posted: {args.publish_id}")
            return 0
        if cmd in ("fail", "withdraw"):
            (posting.mark_failed if cmd == "fail" else posting.withdraw)(conn, args.publish_id, args.note)
            print(f"Đã ghi {cmd}: {args.publish_id}")
            return 0
        if cmd == "trace":
            info = posting.trace(conn, args.tiktok_video_id)
            if info is None:
                print(f"Không thấy tiktok_video_id {args.tiktok_video_id}")
                return 2
            print(json.dumps(info, ensure_ascii=False, indent=2))
            return 0
    except (pkg_mod.PublishError, posting.PostingError) as e:
        print(f"Dừng: {e}")
        return 2
    finally:
        conn.close()
    return 1
