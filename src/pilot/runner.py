"""`pipeline run`: một lệnh từ sản phẩm đến hàng chờ đăng (đặc tả mục 21 nhóm 0, 23.1 P2–P7; PILOT-01, PILOT-02).

Mỗi bước ghi `StepRecord`. Gặp điểm dừng (skill pilot-run) thì dừng và ghi lý do; không tự quyết thay người:
- duyệt blueprint 100% (16.6): chỉ chạy thử mới tự duyệt bằng người duyệt mô phỏng (`simulate_approval`);
- hình sản phẩm hợp lệ cho Pipeline A/B (Q-010): thiếu thì dừng ở bước sinh video;
- video không tải được: người vận hành viết storyboard (PILOT-03), blueprint chờ.
Không có `--live` thì mọi lệnh gọi model đi qua provider fake và downloader giả do `PipelineEnv` đưa vào.
"""

from __future__ import annotations

import contextlib
import csv
import json
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from src.analysis.blueprint_builder import build_pilot_blueprints
from src.analysis.reference_analyzer import analyze_batch, pending_videos, purge
from src.discovery import reference_fetcher as rf
from src.discovery.product_store import load_pilot_products
from src.discovery.run_manager import run_pilot
from src.evaluation.eval_config import load_eval_config
from src.evaluation.feature_extractor import extract_features
from src.pilot.env import PipelineEnv
from src.pilot.grading import GradeOutcome, grade_videos, pilot_profile
from src.pilot.own_gates import make_own_verdicts
from src.production.approval import ApprovalError, approve_blueprint, approve_run
from src.production.config import REPO_ROOT, load_cost_config, load_persona, load_production_config
from src.production.make_video import make_video
from src.production.subtitle_gen import load_style
from src.publishing.config import load_publishing_config
from src.publishing.queue import enqueue


@dataclass
class StepRecord:
    name: str
    status: str  # done | stopped | skipped | partial
    detail: str = ""
    data: dict[str, Any] = field(default_factory=dict)


@dataclass
class VideoOutcome:
    blueprint_id: str
    source_video_id: str
    variant_code: str | None = None
    status: str = "pending"  # DANG | SUA | HUY | blocked | queued | waiting
    reason: str | None = None
    publish_id: str | None = None
    channel_id: str | None = None
    est_cost_vnd: float | None = None
    approval_required: bool | None = None


@dataclass
class PipelineResult:
    product_id: str
    steps: list[StepRecord] = field(default_factory=list)
    stop_points: list[str] = field(default_factory=list)
    videos: list[VideoOutcome] = field(default_factory=list)
    grades: list[GradeOutcome] = field(default_factory=list)
    reference: dict[str, Any] = field(default_factory=dict)
    pipeline: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None

    def step(self, name: str, status: str, detail: str = "", **data: Any) -> StepRecord:
        rec = StepRecord(name, status, detail, data)
        self.steps.append(rec)
        return rec

    def stop(self, point: str, detail: str) -> None:
        self.stop_points.append(f"{point}: {detail}")
        self.step(point, "stopped", detail)


def resolve_product(data_dir: Path, *, url: str | None, product_id: str | None) -> dict[str, str]:
    """Hàng của sản phẩm trong data/input/pilot_products.csv (B1, B4). Không có thì ValueError: không đoán."""
    with (Path(data_dir) / "pilot_products.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    for row in rows:
        if (product_id and row["product_id"] == product_id) or (url and row["product_url"] == url):
            return row
    raise ValueError("sản phẩm không có trong pilot_products.csv; chưa có đường lấy dữ liệu D1 thật cho link này")


def _top_video_ids(conn: Any, product_id: str, n: int) -> list[str]:
    rows = [
        v["video_id"]
        for v in rf.select_videos(conn, product_id=product_id, top=10_000) + _already_downloaded(conn, product_id)
    ]
    ordered = sorted(
        dict.fromkeys(rows),
        key=lambda v: -(rf._latest_gmv(conn, v) or 0),  # cùng thứ tự GMV với bộ tải
    )
    return ordered[:n]


def _already_downloaded(conn: Any, product_id: str) -> list[dict[str, Any]]:
    out = []
    for r in conn.execute("SELECT video_id, product_ids_json, download_status FROM discovered_videos").fetchall():
        if str(product_id) in json.loads(r["product_ids_json"] or "[]") and (r["download_status"] or "none") not in (
            "none",
            "failed",
        ):
            out.append({"video_id": r["video_id"]})
    return out


def _next_ids(conn: Any, blueprint_id: str) -> tuple[str, str]:
    n = conn.execute("SELECT COUNT(*) FROM production_runs").fetchone()[0] + 1
    while conn.execute("SELECT 1 FROM creative_genomes WHERE genome_id = ?", (f"g_{blueprint_id}_{n:03d}",)).fetchone():
        n += 1
    return f"g_{blueprint_id}_{n:03d}", f"V_{blueprint_id}_{n:03d}"


def _has_footage(conn: Any, product_id: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM clips c JOIN media_assets a ON a.asset_id = c.asset_id WHERE c.product_id = ? "
        "AND c.is_active = 1 AND a.rights_status IN ('owned', 'shop_owned') LIMIT 1",
        (product_id,),
    ).fetchone()
    return row is not None


def _run_pipeline(
    env: PipelineEnv,
    *,
    product_id: str,
    n: int = 10,
    channel_id: str | None = None,
    pipeline: str = "auto",
    product_url: str | None = None,
) -> PipelineResult:
    res = PipelineResult(product_id=product_id)
    res.started_at = env.now()
    conn = env.conn
    cfg_ref = rf.fetcher_cfg()
    now = env.now()

    # ---- P2: J1 (sản phẩm) + J0–J5 (một lần đo, kỳ 90 ngày)
    try:
        row = resolve_product(env.data_dir, url=product_url, product_id=product_id)
    except ValueError as exc:
        res.stop("product_input", str(exc))
        return res
    load_pilot_products(conn, env.data_dir / "pilot_products_fastmoss.csv", only={product_id})
    manifest = run_pilot(
        conn, target_product_id=product_id, data_dir=env.data_dir, out_root=env.work_dir / "trend", now=now
    )
    res.step("trend_run_pilot", "done", f"run {manifest['run_id']} ({manifest['status']})", counts=manifest["counts"])

    # ---- D7: tải → phân tích (S1, V3, L2) → xóa file
    top_ids = _top_video_ids(conn, product_id, n)
    videos = rf.select_videos(conn, video_ids=top_ids) if top_ids else []
    videos = [v for v in videos]
    sleep = (lambda _s: None) if env.no_sleep else time.sleep
    report = rf.fetch_batch(
        conn, videos, env.downloader, cfg=cfg_ref, cache_dir=env.cache_dir, sleep=sleep, clock=time.monotonic
    )
    res.reference = {k: report[k] for k in ("fetched", "blocked", "failed", "skipped_daily_cap", "operator_queue")}
    res.step("reference_fetch", "done", f"tải {len(report['fetched'])}/{len(videos)}", **res.reference)

    ecfg = load_eval_config()
    sdir = env.storyboard_dir or REPO_ROOT / ecfg["j8a"]["storyboard_dir"]
    eval_blocks: dict[str, dict[str, Any] | None] = {}

    def j8a(vid: str) -> dict[str, Any]:
        out = extract_features(
            conn, env.gateway, vid, sample_role="product_lookup", product_context=None, cfg=ecfg, storyboard_dir=sdir
        )
        eval_blocks[vid] = out.get("eval")
        return out

    pend = pending_videos(conn, env.cache_dir)
    analysis: dict[str, Any] = {"analyzed": [], "deleted": [], "errors": {}}
    try:
        analysis = analyze_batch(
            conn, env.gateway, env.media, pend, cache_dir=env.cache_dir, cfg=cfg_ref, after_analysis=j8a
        )
    finally:
        for vid in analysis["errors"]:
            conn.execute(
                "UPDATE discovered_videos SET download_status = 'failed' "
                "WHERE video_id = ? AND download_status = 'fetched'",
                (vid,),
            )
        conn.commit()
        left = purge(conn, env.cache_dir)  # cuối lô, kể cả khi phân tích lỗi (mục 5.3 quy tắc 6)
    for vid in report["operator_queue"]:
        j8a(vid)  # chỉ metadata: người vận hành điền storyboard (PILOT-03)
    res.step(
        "reference_analyze",
        "done" if not analysis["errors"] else "partial",
        f"phân tích {len(analysis['analyzed'])}, xóa {len(analysis['deleted'])}, lỗi {len(analysis['errors'])}",
        errors=analysis["errors"],
        purged_leftovers=left,
    )

    # ---- P2 J8b + P3: chấm và gắn nhãn
    profile = pilot_profile(row["nhom_hang"], t4=None)
    res.grades = grade_videos(conn, video_ids=top_ids, eval_blocks=eval_blocks, profile=profile)
    labels = {g.video_id: g.label for g in res.grades}
    res.step("eval_label", "done", f"MAU_HOC: {sum(1 for v in labels.values() if v == 'MAU_HOC')}/{len(top_ids)}")

    # ---- P4: blueprint one_to_one
    embed = env.embedder
    results = build_pilot_blueprints(conn, env.gateway, product_id, embedder=embed)
    built = [r for r in results if r.blueprint is not None]
    res.step(
        "blueprint_build",
        "done" if built else "partial",
        f"{len(built)} blueprint; " + ", ".join(f"{r.video_id}: {r.status}" for r in results if r.blueprint is None),
    )
    res.videos = [VideoOutcome(r.blueprint.blueprint_id, r.video_id) for r in built if r.blueprint is not None]
    if not res.videos:
        res.stop("blueprint_build", "chưa có blueprint nào (xem nhãn và storyboard)")
        return res
    if env.simulate_approval and env.approver:
        for v in res.videos:
            try:
                approve_blueprint(conn, v.blueprint_id, env.approver, env.team_cfg)
            except ApprovalError as exc:
                v.status, v.reason = "waiting", str(exc)
        res.step("blueprint_approval", "done", f"duyệt mô phỏng bởi {env.approver} (chỉ chạy thử)")
    else:
        pending_bp = [v.blueprint_id for v in res.videos if not _bp_approved(conn, v.blueprint_id)]
        if pending_bp:
            res.stop("blueprint_approval", f"người duyệt phải duyệt 100% blueprint: {pending_bp}")
            for v in res.videos:
                if v.blueprint_id in pending_bp:
                    v.status = "waiting"
            if len(pending_bp) == len(res.videos):
                return res

    # ---- P5: chọn pipeline, sinh video
    footage = _has_footage(conn, product_id)
    chosen = pipeline if pipeline != "auto" else ("A" if footage else "B")
    res.pipeline = chosen
    if chosen != "A" or not footage:
        res.stop(
            "production",
            "chưa có footage/hàng mẫu hợp lệ (owned/shop_owned) cho Pipeline A; Pipeline B-ảnh cần ảnh sản phẩm và "
            "nhân vật đã duyệt (Q-010, D-033): sinh video thật chờ",
        )
        return res
    persona = load_persona()
    prod_cfg = load_production_config()
    cost_cfg = load_cost_config()
    styles = load_style()
    for v in res.videos:
        if v.status == "waiting":
            continue
        genome_id, variant = _next_ids(conn, v.blueprint_id)
        from src.evaluation.j8b import load_profile
        from src.production.director import load_blueprint

        bp = load_blueprint(conn, v.blueprint_id)
        ev = bp.source_eval[0]
        prof = load_profile(conn, ev.profile_id, ev.profile_version)
        if prof is None:
            v.status, v.reason = "blocked", "thiếu hồ sơ đánh giá của blueprint"
            continue
        if env.own_gates is not None:
            prof = prof.model_copy(update={"gates": env.own_gates})
        made = make_video(
            conn, blueprint_id=v.blueprint_id, pipeline="A", gateway=env.gateway, tts=env.tts,
            voice_id=env.voice_id, out_root=env.work_dir / "runs", cfg=prod_cfg, cfg_b=None, styles=styles,
            cost_cfg=cost_cfg, eval_cfg=load_eval_config(), team_cfg=env.team_cfg, profile=prof, persona=persona,
            genome_id=genome_id, variant_code=variant, now=env.now(), media=env.media,
            extra_verdicts=None if channel_id is None else make_own_verdicts(
                conn, variant_code=variant, channel_id=channel_id, embedder=embed or (lambda t: env.gateway.embed(t)),
                media=env.media, pub_cfg=load_publishing_config(),
            ),
        )  # fmt: skip
        v.variant_code = variant
        v.status = made.status
        v.reason = made.reason
        v.est_cost_vnd = made.cost.est_cost_vnd if made.cost is not None else None
        v.approval_required = made.approval_required
        res.step("make_video", "done", f"{variant}: {made.status}" + (f" ({made.reason})" if made.reason else ""))

    # ---- P6–P7: duyệt mẫu (mô phỏng khi chạy thử), kiểm trùng lặp, hàng chờ
    if channel_id is None:
        res.stop("publish", "chưa chọn kênh (--channel); video dừng ở bước sản xuất")
        return res
    pub_cfg = load_publishing_config()
    embedder = embed or (lambda texts: env.gateway.embed(texts))
    for v in res.videos:
        if v.variant_code is None or v.status != "DANG":
            continue
        if env.simulate_approval and env.approver:
            with contextlib.suppress(ApprovalError):  # không duyệt được thì `enqueue` từ chối not_approved
                approve_run(conn, v.variant_code, env.approver, env.team_cfg)
        r = enqueue(
            conn, variant_code=v.variant_code, channel_id=channel_id, embedder=embedder, media=env.media,
            team_cfg=env.team_cfg, cfg=pub_cfg, now=now,
        )  # fmt: skip
        v.channel_id = channel_id
        if r.status == "queued":
            v.status, v.publish_id = "queued", r.publish_id
        else:
            v.status, v.reason = "blocked", r.reason
    res.step("enqueue", "done", f"{sum(1 for v in res.videos if v.status == 'queued')} video vào hàng chờ")
    return res


def run_pipeline(env: PipelineEnv, **kwargs: Any) -> PipelineResult:
    """Chạy `_run_pipeline` và ghi mốc đầu, cuối (KPI "thời gian", mục 2.6)."""
    res = _run_pipeline(env, **kwargs)
    res.finished_at = env.now()
    return res


def _bp_approved(conn: Any, blueprint_id: str) -> bool:
    from src.production.director import load_blueprint

    return bool(load_blueprint(conn, blueprint_id).review_status == "approved")


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str), encoding="utf-8")


def stamp(now: datetime) -> str:
    return now.strftime("%Y%m%d_%H%M%S")
