"""J0, J2A biến thể pilot, run pilot và CLI `trend run` (đặc tả mục 5.4, 5.9 J0/J2A, 5.10; D-018, D-019,
D-021, D-022, D-023; Q-001, Q-008).

Dữ liệu thật: data/input/pilot_videos_fastmoss.csv (100 video). Đếm tay trên CSV:
- 40 video của sản phẩm gắn giỏ 1737346155651237176 (K50/K51/K52), 6 sản phẩm còn lại mỗi sản phẩm 10.
- 4 video có window_gmv_90d = 0; 87 video is_ad = 1, 13 video is_ad = 0; 8 video nghi_brand_official = 1.
- now = 2026-12-10T12:00Z (epoch 1796904000): tuổi lớn nhất 89,81 ngày, không video nào > 90 ngày.
Không gọi FastMoss: cli_runner, whoami_balance, subprocess bị thay bằng hàm báo lỗi.
"""

from __future__ import annotations

import csv
import importlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "input"
VIDEOS_CSV = DATA / "pilot_videos_fastmoss.csv"
TARGET_PID = "1737346155651237176"
NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
OBSERVED_AT = "2026-12-10T12:00:00Z"
SCORING_VERSION = yaml.safe_load((ROOT / "configs" / "trend_scoring.yaml").read_text(encoding="utf-8"))["version"]

COUNT_KEYS = {
    "candidates",
    "after_dedup",
    "after_filter",
    "repost",
    "top_trend",
    "watch",
    "deep_analyzed",
    "control_sample",
    "evaluated",
    "mau_hoc",
    "loai_cong",
}


def _mod(name: str) -> ModuleType:
    return importlib.import_module(name)


def _csv_rows() -> list[dict[str, str]]:
    with VIDEOS_CSV.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _pairs() -> list[tuple[dict[str, Any], dict[str, Any]]]:
    return _mod("src.discovery.collector").load_pilot_videos(VIDEOS_CSV, TARGET_PID, OBSERVED_AT)


def _by_id(pairs: list[tuple[dict[str, Any], dict[str, Any]]]) -> dict[str, tuple[dict[str, Any], dict[str, Any]]]:
    return {rec["video_id"]: (rec, snap) for rec, snap in pairs}


@pytest.fixture
def no_fastmoss(monkeypatch: pytest.MonkeyPatch) -> None:
    """Chặn mọi đường gọi FastMoss thật (CLAUDE.md: hỏi trước khi chạy lệnh FastMoss thật)."""

    def boom(*_a: Any, **_k: Any) -> Any:
        raise AssertionError("không được gọi FastMoss trong test")

    fm = _mod("src.discovery.providers.fastmoss")
    monkeypatch.setattr(fm, "cli_runner", boom)
    monkeypatch.setattr(fm, "whoami_balance", boom)
    monkeypatch.setattr(subprocess, "run", boom)
    monkeypatch.setattr(subprocess, "Popen", boom)


# ------------------------------------------------------------------ J2A biến thể pilot (mục 5.4, 5.9)


def test_J2A_load_pilot_videos_counts_and_equivalent() -> None:
    """Mục 5.4 biến thể pilot, 5.9 J2A; D-022: 100 video, 40 của K50 (is_equivalent False), 60 của 6 sản phẩm
    còn lại (is_equivalent True). Số đếm tay trên CSV thật."""
    pairs = _pairs()
    assert len(pairs) == 100
    assert len({rec["video_id"] for rec, _ in pairs}) == 100
    assert sum(1 for rec, _ in pairs if rec["is_equivalent"] is False) == 40
    assert sum(1 for rec, _ in pairs if rec["is_equivalent"] is True) == 60
    for rec, _ in pairs:
        assert rec["is_equivalent"] == (rec["product_ids"] != [TARGET_PID])


def test_J2A_record_fields_first_row() -> None:
    """Mục 5.5, 5.9 J2A: record giống định dạng normalizer T2, `source_paths = ["product"]`, quyền reference_only.

    Dòng 1 CSV: video 7691614911352343815 của tonychungne (uid 7299760646660785160), published_at 1790845980,
    duration 61, caption "Quạt Tản Nhiệt Điện Thoại Sò Lạnh #Tonychung #learnontiktok #N", is_ad 1,
    nghi_brand_official 0. CSV không có cột vùng → region None (không đoán).
    """
    rec, _ = _by_id(_pairs())["7691614911352343815"]
    assert rec["canonical_url"] == "https://www.tiktok.com/@tonychungne/video/7691614911352343815"
    assert rec["provider_name"] == "fastmoss_mcp"
    assert rec["creator_id"] == "7299760646660785160"
    assert rec["creator_name"] == "tonychungne"
    assert rec["caption"] == "Quạt Tản Nhiệt Điện Thoại Sò Lạnh #Tonychung #learnontiktok #N"
    assert rec["hashtags"] == ["Tonychung", "learnontiktok", "N"]
    assert rec["product_ids"] == [TARGET_PID]
    assert rec["duration_sec"] == 61.0
    assert rec["posted_at"] == 1790845980
    assert isinstance(rec["posted_at"], int)
    assert rec["region"] is None
    assert rec["is_ad"] is True
    assert rec["is_brand_official"] is False
    assert rec["source_paths"] == ["product"]
    assert rec["is_equivalent"] is False
    assert rec["media_rights_status"] == "reference_only"
    assert rec["download_status"] == "none"


def test_J2A_snapshot_fields_first_row() -> None:
    """Mục 5.6 snapshot, D-023, Q-001: window_days 90, gmv/units từ cột *_90d, orders None, saves/followers None,
    ad_gmv = gmv khi is_ad = 1, call_type list, source_updated_at None.

    Dòng 1 CSV: window_gmv_90d 181819133, window_units_90d 1419, play 2600000, like 5892, comment 109, share 603.
    """
    _, snap = _by_id(_pairs())["7691614911352343815"]
    assert snap["video_id"] == "7691614911352343815"
    assert snap["observed_at"] == OBSERVED_AT
    assert snap["window_days"] == 90
    assert snap["gmv"] == 181819133
    assert snap["units_sold"] == 1419
    assert snap["orders"] is None
    assert snap["views"] == 2600000
    assert snap["likes"] == 5892
    assert snap["comments"] == 109
    assert snap["shares"] == 603
    assert snap["saves"] is None
    assert snap["followers"] is None
    assert snap["ad_flag"] is True
    assert snap["ad_gmv"] == 181819133
    assert snap["call_type"] == "list"
    assert snap["provider"] == "fastmoss_mcp"
    assert snap["source_updated_at"] is None


def test_J2A_organic_video_ad_gmv_zero() -> None:
    """D-023: is_ad = 0 → ad_gmv = 0. Video 7712849451362028852 (sản phẩm 1735193489607722441): is_ad 0,
    window_gmv_90d 305584."""
    rec, snap = _by_id(_pairs())["7712849451362028852"]
    assert rec["is_ad"] is False
    assert rec["is_equivalent"] is True
    assert snap["ad_flag"] is False
    assert snap["gmv"] == 305584
    assert snap["ad_gmv"] == 0


def test_J2A_zero_gmv_kept_as_zero() -> None:
    """Mục 5.6 quy tắc 5 (không nội suy): 4 video có window_gmv_90d = 0 giữ gmv = 0, không thành None.

    Đếm tay: 7684532861898083605, 7684318249965620501, 7684318166163524885, 7684318107594280212."""
    by = _by_id(_pairs())
    zero_ids = {"7684532861898083605", "7684318249965620501", "7684318166163524885", "7684318107594280212"}
    assert {vid for vid, (_, s) in by.items() if s["gmv"] == 0} == zero_ids
    for vid in zero_ids:
        snap = by[vid][1]
        assert snap["gmv"] == 0
        assert snap["units_sold"] == 0


def test_J2A_empty_caption_is_none() -> None:
    """Quy tắc số liệu thiếu để null: 5 video có caption_text rỗng → caption None, hashtags []."""
    pairs = _pairs()
    empty_ids = {r["video_id"] for r in _csv_rows() if not r["caption_text"]}
    assert len(empty_ids) == 5
    for rec, _ in pairs:
        if rec["video_id"] in empty_ids:
            assert rec["caption"] is None
            assert rec["hashtags"] == []


def test_J2A_brand_official_label_only() -> None:
    """Mục 5.4, Q-008 chưa trả lời: 8 video nghi_brand_official = 1 gắn is_brand_official True, không bị loại."""
    pairs = _pairs()
    brand = {rec["video_id"] for rec, _ in pairs if rec["is_brand_official"] is True}
    expected = {r["video_id"] for r in _csv_rows() if r["nghi_brand_official"] == "1"}
    assert len(expected) == 8
    assert brand == expected
    assert len(pairs) == 100


def test_J2A_check_pilot_product_ok() -> None:
    """Mục 5.4: sản phẩm pilot cần ≥ 10 video trong danh sách 90 ngày; K50 có 40 → ok."""
    col = _mod("src.discovery.collector")
    snaps = [s for rec, s in _pairs() if rec["product_ids"] == [TARGET_PID]]
    res = col.check_pilot_product(snaps)
    assert res == {"ok": True, "n_videos": 40}


def test_J2A_check_pilot_product_insufficient() -> None:
    """Mục 5.4: < 10 video → ok False (báo người dùng, không tự mở rộng)."""
    col = _mod("src.discovery.collector")
    snaps = [s for rec, s in _pairs() if rec["product_ids"] == [TARGET_PID]][:9]
    res = col.check_pilot_product(snaps)
    assert res["ok"] is False
    assert res["n_videos"] == 9


# ------------------------------------------------------------------ J0 (mục 5.9, 5.10)


def _start_run(out_root: Path) -> dict[str, Any]:
    rm = _mod("src.discovery.run_manager")
    cfg = _mod("src.discovery.scoring_config").load_trend_scoring()
    prof = _mod("src.discovery.category_profiler").load_category_profile("990728")
    return rm.start_run(
        "A",
        {"product_ids": [TARGET_PID], "category_ids": []},
        out_root=out_root,
        now=NOW,
        ledger_estimate=3,
        daily_budget=None,
        cfg_trend=cfg,
        profiles={"990728": prof},
    )


def test_J0_start_run_writes_running_manifest(tmp_path: Path) -> None:
    """Mục 5.9 J0 bước 3, 5.10: run_manifest.json trạng thái running, scoring_version, eval_profile_versions,
    counts đủ khóa và bằng 0, degraded False."""
    manifest = _start_run(tmp_path)
    run_id = manifest["run_id"]
    assert run_id
    path = tmp_path / run_id / "run_manifest.json"
    assert path.exists()
    on_disk = json.loads(path.read_text(encoding="utf-8"))
    for m in (manifest, on_disk):
        assert m["status"] == "running"
        assert m["mode"] == "A"
        assert m["targets"]["product_ids"] == [TARGET_PID]
        assert m["scoring_version"] == SCORING_VERSION
        assert "dien_tu" in m["eval_profile_versions"]
        assert set(m["counts"]) >= COUNT_KEYS
        assert all(v == 0 for v in m["counts"].values())
        assert m["degraded"] is False
        assert isinstance(m["warnings"], list)
        assert m["started_at"]


def test_J0_finish_run_updates_status_and_counts(tmp_path: Path) -> None:
    """Mục 5.10: finish_run ghi trạng thái cuối, counts và ended_at vào run_manifest.json."""
    rm = _mod("src.discovery.run_manager")
    manifest = _start_run(tmp_path)
    rm.finish_run(manifest, "succeeded", {"candidates": 100, "after_dedup": 100}, tmp_path)
    on_disk = json.loads((tmp_path / manifest["run_id"] / "run_manifest.json").read_text(encoding="utf-8"))
    assert on_disk["status"] == "succeeded"
    assert on_disk["ended_at"]
    assert on_disk["counts"]["candidates"] == 100
    assert on_disk["counts"]["after_dedup"] == 100


# ------------------------------------------------------------------ run pilot (mục 5.4, 5.9, 5.10)

RUN_FILES = [
    "run_manifest.json",
    "candidates_A.jsonl",
    "videos_dedup.jsonl",
    "clusters.json",
    "filter_log.json",
    "snapshots.jsonl",
    "metrics.jsonl",
    f"shortlist_product_{TARGET_PID}.json",
    "videos_filtered.jsonl",
    "category_profile.json",
    "product_context.json",
]


def _files_under(p: Path) -> set[Path]:
    return {x for x in p.rglob("*") if x.is_file()} if p.exists() else set()


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def test_J0_J5_run_pilot_end_to_end(tmp_path: Path, no_fastmoss: None) -> None:
    """Mục 5.4 biến thể pilot, 5.9 (J0 → J1 → J2A → J3 → J4 → J5), 5.10 artifact, RANK-01, TREND-02.

    Mong đợi từ CSV thật: candidates 100, after_dedup 100 (video_id không trùng), repost 0 (dữ liệu thật
    chưa có pHash/lời thoại nên không cụm nào thỏa ≥ 2 điều kiện), after_filter 100 (tuổi ≤ 89,81 < 90 ngày,
    D-021). D-024: chưa có TrendScore → watch 0, top_trend 0 (TREND-01: một lần đo không vào Top Trend);
    87 PAID_DRIVEN (is_ad 1), 13 NONE; danh sách sơ bộ theo sản phẩm K = 10, xac_nhan = false.
    """
    out_root = tmp_path / "runs"
    data_before = _files_under(ROOT / "data")
    conn = _mod("src.core.db").open_db(":memory:")
    rm = _mod("src.discovery.run_manager")
    manifest = rm.run_pilot(conn, target_product_id=TARGET_PID, data_dir=DATA, out_root=out_root, now=NOW)

    run_dir = out_root / manifest["run_id"]
    for name in RUN_FILES:
        assert (run_dir / name).exists(), name

    on_disk = json.loads((run_dir / "run_manifest.json").read_text(encoding="utf-8"))
    assert on_disk["status"] == "succeeded"
    assert on_disk["scoring_version"] == SCORING_VERSION
    counts = on_disk["counts"]
    assert counts["candidates"] == 100
    assert counts["after_dedup"] == 100
    assert counts["repost"] == 0
    assert counts["after_filter"] == 100
    assert counts["watch"] == 0
    assert counts["top_trend"] == 0
    assert on_disk["label_counts"] == {"NONE": 13, "PAID_DRIVEN": 87}
    for name in (f"cost_report_{manifest['run_id']}.json", f"cost_report_{manifest['run_id']}.md"):
        assert (run_dir / name).exists(), name
    assert len(_read_jsonl(run_dir / "videos_filtered.jsonl")) == 100

    cands = _read_jsonl(run_dir / "candidates_A.jsonl")
    assert len(cands) == 100
    assert sum(1 for c in cands if c["is_equivalent"] is False) == 40
    assert all("product" in c["source_paths"] for c in cands)
    assert len(_read_jsonl(run_dir / "videos_dedup.jsonl")) == 100
    assert len(_read_jsonl(run_dir / "snapshots.jsonl")) == 100

    metrics = _read_jsonl(run_dir / "metrics.jsonl")
    assert len(metrics) == 100
    assert all(m["conf_flag"] == "single_snapshot" for m in metrics)

    flog = json.loads((run_dir / "filter_log.json").read_text(encoding="utf-8"))
    entries = flog if isinstance(flog, list) else flog["videos"]
    assert len(entries) == 100
    assert all(e["kept"] is True for e in entries)

    ctx = json.loads((run_dir / "product_context.json").read_text(encoding="utf-8"))
    assert ctx["product_id"] == TARGET_PID
    assert ctx["price_band"] is None  # 7 peer < 10

    # Mục 5.10: mọi video trong danh sách đầu ra có video_id, observed_at, source; không có REPOST
    shortlist = json.loads((run_dir / f"shortlist_product_{TARGET_PID}.json").read_text(encoding="utf-8"))
    items = shortlist if isinstance(shortlist, list) else shortlist["videos"]
    assert items
    for v in items:
        assert v["video_id"]
        assert v["observed_at"]
        assert v["source"]
        assert v.get("trend_label") != "REPOST"
        assert v["xac_nhan"] is False
    # direct_match xếp trước; K50 có 40 video nên cả 10 vị trí đều direct; top 1 là video GMV lớn nhất của K50
    assert len(items) == 10
    assert items[0]["video_id"] == "7691614911352343815"  # window_gmv_90d 181819133, rank_gmv_90d 1
    assert all(v["relevance_class"] == "direct_match" for v in items)

    # DB: 100 video, 100 lần đo, 8 video brand official (Q-008: chỉ gắn nhãn)
    assert conn.execute("SELECT COUNT(*) FROM discovered_videos").fetchone()[0] == 100
    assert conn.execute("SELECT COUNT(*) FROM video_metric_snapshots").fetchone()[0] == 100
    assert conn.execute("SELECT COUNT(*) FROM discovered_videos WHERE is_brand_official = 1").fetchone()[0] == 8
    assert (
        conn.execute("SELECT COUNT(*) FROM discovered_videos WHERE media_rights_status = 'reference_only'").fetchone()[
            0
        ]
        == 100
    )

    # Không file nào ngoài out_root
    assert {p.name for p in tmp_path.iterdir()} == {"runs"}
    assert _files_under(ROOT / "data") == data_before


# ------------------------------------------------------------------ CLI (mục 21, quy tắc dry-run mặc định)


def test_J0_cli_trend_run_pilot(tmp_path: Path, no_fastmoss: None, capsys: pytest.CaptureFixture[str]) -> None:
    """Mục 5.4, 5.9: `trend run --mode A --product ... --pilot` chạy pilot từ CSV, không mạng, mã thoát 0,
    in run_id; artifact nằm dưới --out."""
    orchestrator = _mod("src.orchestrator")
    out = tmp_path / "out"
    db = tmp_path / "f.db"
    code = orchestrator.main(
        ["trend", "run", "--mode", "A", "--product", TARGET_PID, "--pilot", "--out", str(out), "--db", str(db)]
    )
    assert code == 0
    printed = capsys.readouterr().out
    run_dirs = [p for p in out.iterdir() if p.is_dir()]
    assert len(run_dirs) == 1
    assert run_dirs[0].name in printed
    assert (run_dirs[0] / "run_manifest.json").exists()


def test_J0_cli_trend_run_without_live_only_plans(
    tmp_path: Path, no_fastmoss: None, capsys: pytest.CaptureFixture[str]
) -> None:
    """Mục 5.9 J0, quy tắc dry-run mặc định: không --pilot, không --live → chỉ in kế hoạch và ước tính credit,
    không gọi FastMoss (cli_runner bị thay bằng hàm báo lỗi), không ghi artifact."""
    orchestrator = _mod("src.orchestrator")
    out = tmp_path / "out"
    code = orchestrator.main(
        ["trend", "run", "--mode", "A", "--product", TARGET_PID, "--out", str(out), "--db", str(tmp_path / "f.db")]
    )
    assert code == 0
    printed = capsys.readouterr().out
    assert "ước tính" in printed.lower()
    assert not _files_under(out)


def test_J3_run_pilot_does_not_leak_transcript_or_phash(tmp_path: Path, no_fastmoss: None) -> None:
    """CLAUDE.md, D-014, mục 17.6: transcript_text và frame_phashes_json chỉ dùng cho J3 và chống chép;
    run_pilot không chép hai trường này ra artifact của run. DB dựng sẵn lời thoại/pHash cho 1 video (dữ liệu dựng)."""
    conn = _mod("src.core.db").open_db(":memory:")
    rm = _mod("src.discovery.run_manager")
    rm.run_pilot(conn, target_product_id=TARGET_PID, data_dir=DATA, out_root=tmp_path / "r1", now=NOW)
    conn.execute(
        "UPDATE discovered_videos SET transcript_text = ?, frame_phashes_json = ? WHERE video_id = ?",
        ("LOI_THOAI_BI_MAT", '["ffffffffffffffff"]', "7691614911352343815"),
    )
    conn.commit()
    manifest = rm.run_pilot(conn, target_product_id=TARGET_PID, data_dir=DATA, out_root=tmp_path / "r2", now=NOW)
    run_dir = tmp_path / "r2" / manifest["run_id"]
    for f in run_dir.iterdir():
        text = f.read_text(encoding="utf-8")
        assert "LOI_THOAI_BI_MAT" not in text, f.name
        assert "ffffffffffffffff" not in text, f.name
