"""T12: `pipeline run` và báo cáo pilot (đặc tả mục 21 nhóm 0, 23.1; mục 24 PILOT-01, PILOT-02, PILOT-03, APPR-01).

MỌI DỮ LIỆU Ở ĐÂY LÀ DỮ LIỆU GIẢ của chạy thử (D-034): phản hồi model từ tests/dry_run/model_responses/, video "tải"
do ffmpeg lavfi dựng, footage/claim/kênh giả chỉ trong DB riêng của lần chạy. Không mạng, không ghi data/factory.db.

Mỗi lần chạy render bằng ffmpeg thật nên chậm: các kịch bản chạy một lần ở fixture scope="module" rồi dùng chung
cho nhiều assert chỉ đọc. Kịch bản cần môi trường riêng chạy riêng với n nhỏ.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from src.pilot import runner
from src.pilot.dry_run import FakeDownloader, build_dry_run_env
from src.pilot.env import PipelineEnv
from src.pilot.report import build_report, write_reports
from src.pilot.runner import PipelineResult, run_pipeline

PRODUCT = "1737346155651237176"  # K50/K51/K52 (data/input/pilot_products.csv, D-019)
OWN_GATES = ["G-3", "G-5", "G-6", "G-7"]  # chỉ test: thu gọn cổng của video tự làm (D-054)
FAKE_S1_PHRASE = "nóng máy thì kẹp thiết bị làm mát lên lưng"  # lời thoại S1 giả (tests/dry_run/model_responses/S1)
REPO_ROOT = Path(__file__).resolve().parents[1]
REAL_DB = REPO_ROOT / "data" / "factory.db"


@dataclass
class Run:
    env: PipelineEnv
    res: PipelineResult
    tmp: Path
    db_before: tuple[float, int] | None
    db_after: tuple[float, int] | None

    @property
    def conn(self) -> sqlite3.Connection:
        return self.env.conn

    def rows(self, sql: str, *args: Any) -> list[sqlite3.Row]:
        return self.conn.execute(sql, args).fetchall()

    def report(self, mode: str = "dry_run") -> dict[str, Any]:
        return build_report(self.res, self.conn, mode=mode, cache_dirs=[self.env.cache_dir])


def _stat() -> tuple[float, int] | None:
    if not REAL_DB.exists():
        return None
    st = REAL_DB.stat()
    return (st.st_mtime, st.st_size)


def _do_run(
    root: Path,
    *,
    n: int,
    own_gates: list[str] | None = None,
    setup: Callable[[PipelineEnv], None] | None = None,
    isolate_storyboards: bool = False,
    **over: Any,
) -> Run:
    env = build_dry_run_env(root, product_id=PRODUCT, own_gates=own_gates, **over)
    if setup is not None:
        setup(env)
    mp = pytest.MonkeyPatch()
    try:
        if isolate_storyboards:
            # luồng người vận hành ghi `<video_id>.task.json` vào storyboard_dir: đưa vào thư mục tạm, không vào repo
            mp.setattr(runner, "REPO_ROOT", root / "repo")
        before = _stat()
        res = run_pipeline(env, product_id=PRODUCT, n=n, channel_id="CH_DRY")
        after = _stat()
    finally:
        mp.undo()
    return Run(env, res, root, before, after)


@pytest.fixture(scope="module")
def happy(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Run]:
    """Chạy trọn P2–P7 với n = 3, cổng tự làm thu gọn để video đạt DANG; dùng chung cho các test chỉ đọc."""
    run = _do_run(tmp_path_factory.mktemp("happy"), n=3, own_gates=OWN_GATES)
    yield run
    run.env.conn.close()


# ---------------------------------------------------------------- PILOT-01


def test_PILOT_01_run_queues_videos_with_provenance(happy: Run) -> None:
    """Mục 23.1, 24 PILOT-01: một lệnh cho ra ≤ 3 (= n) video ở hàng chờ, mỗi video truy được về video gốc,
    blueprint one_to_one, genome và kênh."""
    queued = happy.rows("SELECT * FROM publish_items WHERE status = 'queued'")
    assert 0 < len(queued) <= 3
    for item in queued:
        assert item["source_video_id"]
        run = happy.rows("SELECT * FROM production_runs WHERE run_id = ?", item["production_run_id"])[0]
        assert run["pre_publish_label"] == "DANG"
        # genome
        genome = happy.rows("SELECT * FROM creative_genomes WHERE genome_id = ?", run["genome_id"])
        assert len(genome) == 1
        # kênh
        assert happy.rows("SELECT 1 FROM channels WHERE channel_id = ?", item["channel_id"])
        # blueprint: tìm theo video gốc; one_to_one, chỉ để phân tích
        bps = [
            r
            for r in happy.rows("SELECT * FROM creative_blueprints WHERE product_id = ?", PRODUCT)
            if item["source_video_id"] in json.loads(r["source_video_ids_json"])
        ]
        assert len(bps) == 1
        assert bps[0]["blueprint_mode"] == "one_to_one"
        assert json.loads(bps[0]["blueprint_json"])["reference_usage"] == "analysis_only"


def test_PILOT_01_result_videos_steps_and_no_stop_points(happy: Run) -> None:
    """PILOT-01: kết quả có đủ bước, video 'queued', không điểm dừng."""
    res = happy.res
    names = {s.name for s in res.steps}
    assert {"reference_fetch", "reference_analyze", "blueprint_build", "enqueue"} <= names
    assert res.stop_points == []
    assert res.videos and all(v.status == "queued" for v in res.videos)
    assert len(res.videos) <= 3
    for v in res.videos:
        assert v.blueprint_id and v.source_video_id and v.variant_code and v.publish_id and v.channel_id == "CH_DRY"


def test_PILOT_01_every_blueprint_is_one_to_one_from_a_top_video(happy: Run) -> None:
    """Mục 8.5, D-003: mỗi video tham khảo đã tải cho một blueprint one_to_one; số blueprint = số video đã tải."""
    fetched = happy.res.reference["fetched"]
    bps = happy.rows("SELECT * FROM creative_blueprints WHERE product_id = ?", PRODUCT)
    assert len(bps) == len(fetched) == 3
    assert {r["blueprint_mode"] for r in bps} == {"one_to_one"}


def test_PILOT_01_report_written_and_marked_fake(happy: Run) -> None:
    """Mục 2.6, 22.14: báo cáo pilot (json/md) và báo cáo chi phí; số liệu sau đăng ghi 'chờ dữ liệu'."""
    report = happy.report()
    out = happy.tmp / "reports"
    rj, rm = write_reports(report, out)
    assert rj.is_file() and rm.is_file() and (out / "cost_report.json").is_file()
    data = json.loads(rj.read_text(encoding="utf-8"))
    assert data["data_is_fake"] is True
    assert data["mode"] == "dry_run"
    assert "DỮ LIỆU GIẢ" in rm.read_text(encoding="utf-8")
    assert "kpi_2_6" in data
    assert all(str(v).startswith("chờ dữ liệu") for k, v in data["kpi_2_6"].items() if k.startswith("ty_le_duoc"))
    assert data["kpi_2_6"]["roi_nhom_pilot"].startswith("chờ dữ liệu")
    assert data["cost"]["actual_vs_estimate"] == "chờ chạy thật"
    assert data["reference"]["cache_empty"] is True
    assert data["reference"]["fetched_without_media_deleted_at"] == []
    assert data["checks"]["reference_only_assets_in_pool_used"] == 0
    assert data["checks"]["queued_with_failed_gate"] == 0
    assert data["checks"]["every_queued_has_blueprint_genome_channel"] is True
    assert data["queued"] == len([v for v in happy.res.videos if v.status == "queued"])
    assert json.loads((out / "cost_report.json").read_text(encoding="utf-8")) == data["cost"]


# ---------------------------------------------------------------- D7 / REF


def test_REF_D7_cache_empty_and_media_deleted_after_run(happy: Run) -> None:
    """Mục 5.3 quy tắc 6, 24 REF: sau lô, thư mục tải rỗng; video đã tải có media_deleted_at, trạng thái deleted."""
    cache = happy.env.cache_dir
    assert not cache.exists() or not any(cache.iterdir())
    fetched = happy.res.reference["fetched"]
    assert len(fetched) == 3
    for vid in fetched:
        row = happy.rows("SELECT download_status, media_deleted_at FROM discovered_videos WHERE video_id = ?", vid)[0]
        assert row["download_status"] == "deleted"
        assert row["media_deleted_at"]


def test_REF_06_S1_transcript_not_in_L5_L6_L7_L9_prompts(happy: Run) -> None:
    """Mục 5.8, 11.9, REF-06: lời thoại video gốc (S1) chỉ L2/J3 đọc; prompt L5, L6, L7, L9 không chứa nó."""
    calls = happy.env.gateway.provider("fake").calls
    by_task: dict[str, list[str]] = {}
    for c in calls:
        by_task.setdefault(c.task_id, []).append(c.prompt)
    # đối chứng: L2 được phép đọc lời thoại → phép thử có nghĩa
    assert any(FAKE_S1_PHRASE in p for p in by_task.get("L2", [])), "L2 phải nhận lời thoại S1 giả"
    for task in ("L5", "L6", "L7", "L9"):
        if task != "L9":  # L9 (sửa lỗi) chỉ chạy khi có vòng sửa; luồng đạt ngay thì không gọi
            assert by_task.get(task), f"không có lệnh gọi {task}: luồng chưa chạm tác vụ này"
        for prompt in by_task.get(task, []):
            assert FAKE_S1_PHRASE not in prompt, task


def test_PILOT_01_dry_run_never_touches_real_db(happy: Run) -> None:
    """Chạy thử không ghi data/factory.db; DB của lần chạy nằm trong thư mục work."""
    assert happy.db_before == happy.db_after
    dbs = [r["file"] for r in happy.rows("PRAGMA database_list") if r["file"]]
    assert dbs and all(Path(f).resolve().is_relative_to(happy.tmp.resolve()) for f in dbs)
    assert not any(Path(f).resolve() == REAL_DB.resolve() for f in dbs)


# ---------------------------------------------------------------- D-054: mặc định chưa có phán quyết cổng


def test_D054_default_gates_everything_is_HUY_and_nothing_queued(tmp_path_factory: pytest.TempPathFactory) -> None:
    """D-044, D-054: không thu gọn cổng → cổng chưa kiểm chứng coi là trượt → HUY; 0 video vào hàng chờ,
    không lỗi, báo cáo ghi rõ."""
    run = _do_run(tmp_path_factory.mktemp("d054"), n=2)  # own_gates = None (mặc định)
    try:
        assert run.res.videos
        assert all(v.status == "HUY" and v.reason == "gate_failed" for v in run.res.videos)
        assert run.rows("SELECT * FROM publish_items") == []
        labels = {r["pre_publish_label"] for r in run.rows("SELECT pre_publish_label FROM production_runs")}
        assert labels == {"HUY"}
        report = run.report()
        assert report["queued"] == 0
        assert {r["status"] for r in report["videos"]} == {"HUY"}
        assert {r["reason"] for r in report["videos"]} == {"gate_failed"}
        assert report["checks"]["queued_with_failed_gate"] == 0
    finally:
        run.env.conn.close()


# ---------------------------------------------------------------- PILOT-02


def test_PILOT_02_reference_only_asset_blocks_video(tmp_path_factory: pytest.TempPathFactory) -> None:
    """Mục 9.3, 24 PILOT-02: asset 'fake_a_demo' bị đánh dấu reference_only → video bị chặn (không render,
    không final.mp4, không vào hàng chờ); không có reference_only nào trong edit plan.

    Ghi chú: trong chạy thử, chặn xảy ra ở Director (lọc pool, L6 chọn clip đã bị loại) chứ chưa tới preflight;
    preflight chặn reference_only đã có test riêng (test_preflight, test_rights_guard)."""

    def mark(env: PipelineEnv) -> None:
        env.conn.execute("UPDATE media_assets SET rights_status = 'reference_only' WHERE asset_id = 'fake_a_demo'")
        env.conn.commit()

    run = _do_run(tmp_path_factory.mktemp("p02"), n=2, own_gates=OWN_GATES, setup=mark)
    try:
        assert run.res.videos
        assert all(v.status == "blocked" for v in run.res.videos)
        assert run.rows("SELECT * FROM publish_items") == []
        assert not list(run.tmp.rglob("final.mp4"))
        assert run.report()["checks"]["reference_only_assets_in_pool_used"] == 0
        assert run.report()["queued"] == 0
    finally:
        run.env.conn.close()


# ---------------------------------------------------------------- PILOT-03


@pytest.fixture(scope="module")
def blocked_run(happy: Run, tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[Run, list[str]]]:
    """Video hạng 2 theo GMV bị chặn khi tải (403 giả) → lô dừng."""
    order = list(happy.res.reference["fetched"])  # thứ tự tải = thứ tự GMV giảm dần
    assert len(order) == 3
    run = _do_run(
        tmp_path_factory.mktemp("p03"),
        n=3,
        own_gates=OWN_GATES,
        isolate_storyboards=True,
        downloader=FakeDownloader(blocked_ids={order[1]}),
    )
    yield run, order
    run.env.conn.close()


def test_PILOT_03_blocked_download_stops_batch_and_routes_to_operator(blocked_run: tuple[Run, list[str]]) -> None:
    """Mục 5.3 quy tắc 4, 7.3, PILOT-03: bị chặn → dừng lô; video không tải được chuyển người vận hành,
    video sau điểm chặn không tải (not attempted)."""
    run, order = blocked_run
    ref = run.res.reference
    assert ref["fetched"] == [order[0]]
    assert ref["blocked"] == [order[1]]
    assert ref["operator_queue"] == [order[1]]
    rep = run.report()["reference"]
    assert rep["blocked"] == 1 and rep["operator_routed"] == [order[1]]
    status = {
        r["video_id"]: r["download_status"] for r in run.rows("SELECT video_id, download_status FROM discovered_videos")
    }
    assert status[order[1]] == "blocked"
    assert status[order[2]] == "none"  # không tải
    assert run.env.downloader.urls and all(order[2] not in u for u in run.env.downloader.urls)


def test_PILOT_03_blocked_video_waits_for_storyboard_no_blueprint(blocked_run: tuple[Run, list[str]]) -> None:
    """PILOT-03: video bị chặn chưa có storyboard → không nhãn, không blueprint; video đã tải trước điểm chặn
    vẫn có blueprint."""
    run, order = blocked_run
    grades = {g.video_id: g for g in run.res.grades}
    assert grades[order[0]].status == "graded" and grades[order[0]].label == "MAU_HOC"
    assert grades[order[1]].status == "no_features" and grades[order[1]].label is None
    assert grades[order[2]].status == "no_features"
    sources = {
        vid
        for r in run.rows("SELECT source_video_ids_json FROM creative_blueprints")
        for vid in json.loads(r["source_video_ids_json"])
    }
    assert sources == {order[0]}
    assert {v.source_video_id for v in run.res.videos} == {order[0]}
    # lô vẫn đi tiếp cho video hợp lệ; file tạm của video tải được đã xóa
    assert not run.env.cache_dir.exists() or not any(run.env.cache_dir.iterdir())


# ---------------------------------------------------------------- APPR-01


def test_APPR_01_without_simulated_approval_stops_at_blueprint_approval(
    tmp_path_factory: pytest.TempPathFactory,
) -> None:
    """Mục 16.6, 24 APPR-01: không có người duyệt mô phỏng → dừng ở 'blueprint_approval'; không sản xuất,
    không hàng chờ."""
    run = _do_run(tmp_path_factory.mktemp("appr"), n=2, own_gates=OWN_GATES, simulate_approval=False)
    try:
        assert any(sp.startswith("blueprint_approval") for sp in run.res.stop_points)
        assert run.res.videos and all(v.status == "waiting" for v in run.res.videos)
        assert run.rows("SELECT * FROM production_runs") == []
        assert run.rows("SELECT * FROM publish_items") == []
        assert run.rows("SELECT 1 FROM creative_blueprints WHERE blueprint_mode = 'one_to_one'")
    finally:
        run.env.conn.close()
