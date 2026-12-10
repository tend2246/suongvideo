"""T2b: phân tích video tham khảo – Pass 2 (S1), Pass 3 (V3, pHash), xóa file sau phân tích
(đặc tả mục 5.3 quy tắc 6–7, 8.1 Pass 2–3, 11.9; mục 24 REF-03; D-014).

- Model: ModelGateway với provider `fake` (phản hồi trong tmp_path, fixture `fake_cfg`), không gọi model thật.
- Media: MediaTools giả, không cần ffmpeg; ghi wav/ảnh giả vào thư mục cache.
- Video: video_id/URL thật từ data/input/pilot_videos_fastmoss.csv, nạp bằng import_urls.
"""

from __future__ import annotations

import copy
import csv
import hashlib
import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from src.analysis.reference_analyzer import V3Output, analyze_batch, purge
from src.core.db import open_db
from src.discovery.manual_import import import_urls
from src.discovery.reference_fetcher import fetch_batch
from src.models.config import load_models_config
from src.models.gateway import ModelGateway
from src.models.providers.fake import FakeProvider
from src.models.task_registry import TASK_SCHEMAS

ROOT = Path(__file__).resolve().parents[1]
PILOT_CSV = ROOT / "data" / "input" / "pilot_videos_fastmoss.csv"
PILOT_PRODUCT = "1737346155651237176"

# Phản hồi V3 hợp lệ (mục 8.1 Pass 3: chấm A-5, A-6, C-2 thang 0–2; mô tả cảnh là diễn giải)
V3_OK = {
    "a5": 2,
    "a6": 1,
    "c2": 2,
    "scenes": [
        {"index": 0, "mo_ta": "Tay cầm điện thoại gắn sò lạnh", "loai_canh": "can", "san_pham_xuat_hien": True},
        {"index": 1, "mo_ta": "Màn hình hiện nhiệt độ giảm", "loai_canh": None, "san_pham_xuat_hien": None},
    ],
    "confidence": 0.8,
}
# Prompt V3 dùng đúng ba biến analyzer truyền vào (mục 11.9: phần cố định đầu, phần thay đổi cuối).
V3_PROMPT = "Vai trò cố định: chấm A-5, A-6, C-2.\nvideo={{ video_id }} duration={{ duration_sec }}\n{{ scenes }}"


# ---------------------------------------------------------------- dữ liệu


def pilot_ids(n: int) -> list[dict[str, str]]:
    with PILOT_CSV.open(encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r["product_id"] == PILOT_PRODUCT]
    rows.sort(key=lambda r: int(r["rank_gmv_90d"]))
    return rows[:n]


def transcript_for(video_id: str) -> dict[str, Any]:
    """Lời thoại giả, mỗi video một câu riêng có mã video để dò rò rỉ."""
    segs = [
        {"start": 0.0, "end": 2.5, "text": f"loi goc rieng {video_id} cau mot"},
        {"start": 2.5, "end": 5.0, "text": f"loi goc rieng {video_id} cau hai"},
    ]
    return {"text": " ".join(s["text"] for s in segs), "segments": segs}


def row(conn: sqlite3.Connection, video_id: str) -> sqlite3.Row:
    r = conn.execute("SELECT * FROM discovered_videos WHERE video_id = ?", (video_id,)).fetchone()
    assert r is not None
    return r


def write_responses(cfg: dict[str, Any], task_id: str, name: str, responses: list[Any]) -> None:
    d = Path(cfg["providers"]["fake"]["fixtures_dir"]) / task_id
    d.mkdir(parents=True, exist_ok=True)
    payload = {"responses": responses, "tokens_in": 10, "tokens_out": 5}
    (d / f"{name}.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


class FakeMediaTools:
    """MediaTools giả: không ffmpeg; ghi file nhỏ vào thư mục được giao; ghi lại các lệnh."""

    def __init__(self, png: bytes, *, n_frames: int = 4, duration: float | None = 20.0) -> None:
        self.png = png
        self.n_frames = n_frames
        self._duration = duration
        self.calls: list[tuple[str, str]] = []
        self.phashes: dict[str, str] = {}

    def duration(self, video: Path) -> float | None:
        self.calls.append(("duration", Path(video).name))
        return self._duration

    def extract_audio(self, video: Path, out_wav: Path) -> Path:
        self.calls.append(("extract_audio", Path(video).name))
        Path(out_wav).parent.mkdir(parents=True, exist_ok=True)
        Path(out_wav).write_bytes(b"RIFF-fake-" + Path(video).read_bytes())
        return Path(out_wav)

    def extract_frames(self, video: Path, out_dir: Path, max_frames: int) -> list[dict[str, Any]]:
        self.calls.append(("extract_frames", Path(video).name))
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        frames = []
        for i in range(min(self.n_frames, max_frames)):
            p = out_dir / f"frame_{i:03d}.png"
            p.write_bytes(self.png)
            frames.append({"path": p, "t": float(i * 5), "scene_index": i // 2})
        return frames

    def contact_sheets(self, frames: list[Path], max_images: int, max_side: int) -> list[bytes]:
        self.calls.append(("contact_sheets", str(len(frames))))
        n = max(1, -(-len(frames) // max_images))
        return [self.png] * n

    def phash(self, image: Path) -> str:
        p = Path(image)
        h = hashlib.sha256(str(p).encode()).hexdigest()[:16]
        self.phashes[str(p)] = h
        return h


def make_gateway(cfg: dict[str, Any], conn: sqlite3.Connection) -> tuple[ModelGateway, FakeProvider]:
    fake = FakeProvider(Path(cfg["providers"]["fake"]["fixtures_dir"]))
    return ModelGateway(load_models_config(cfg), conn, providers={"fake": fake}), fake


@pytest.fixture
def conn() -> sqlite3.Connection:
    return open_db(":memory:")


@pytest.fixture
def v3_cfg(fake_cfg: dict[str, Any], tmp_path: Path) -> dict[str, Any]:
    """fake_cfg + prompt V3 dùng biến video_id, duration_sec, scenes; model fake_text có vision (conftest)."""
    p = tmp_path / "prompts" / "V3" / "v1.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(V3_PROMPT, encoding="utf-8")
    fake_cfg["tasks"]["V3"]["prompt"] = str(p)
    assert fake_cfg["models"]["fake_text"]["capabilities"]["vision"] is True
    write_responses(fake_cfg, "V3", "default", [V3_OK])
    return fake_cfg


def setup_fetched(conn: sqlite3.Connection, cfg: dict[str, Any], cache: Path, n: int, *, s1: bool = True) -> list[str]:
    """Nạp n video thật, đánh dấu fetched, tạo cache/<id>/<id>.mp4 và phản hồi S1/<id>.json."""
    rows = pilot_ids(n)
    import_urls(conn, [r["tiktok_url"] for r in rows])
    ids = [r["video_id"] for r in rows]
    for v in ids:
        d = cache / v
        d.mkdir(parents=True)
        data = b"FAKEMP4-" + v.encode()
        (d / f"{v}.mp4").write_bytes(data)
        conn.execute(
            "UPDATE discovered_videos SET download_status = 'fetched', media_sha256 = ?, media_fetched_at = ? "
            "WHERE video_id = ?",
            (hashlib.sha256(data).hexdigest(), "2026-12-10T05:00:00+00:00", v),
        )
        if s1:
            write_responses(cfg, "S1", v, [transcript_for(v)])
    conn.commit()
    return ids


# ---------------------------------------------------------------- schema V3


def test_REF_03_v3_output_schema_and_registry() -> None:
    """Mục 8.1 Pass 3: V3 chấm A-5, A-6, C-2 (0–2), mô tả cảnh, confidence 0–1; đăng ký vào task_registry."""
    out = V3Output.model_validate(V3_OK)
    assert (out.a5, out.a6, out.c2) == (2, 1, 2)
    assert out.scenes[0].mo_ta.startswith("Tay")
    for bad in ({"a5": 3}, {"c2": -1}, {"confidence": 1.5}):
        with pytest.raises(ValidationError):
            V3Output.model_validate({**V3_OK, **bad})
    assert TASK_SCHEMAS.get("V3") is V3Output


# ---------------------------------------------------------------- analyze


def test_REF_03_analyze_deletes_cache_keeps_transcript_and_phashes(
    conn: sqlite3.Connection, v3_cfg: dict[str, Any], tmp_path: Path, png_bytes: bytes
) -> None:
    """Mục 24 REF-03, mục 5.3 quy tắc 6–7: sau analyze thư mục cache của video không còn; có media_deleted_at,
    download_status deleted; transcript_text (có mốc giây) và frame_phashes_json được giữ trong DB."""
    cache = tmp_path / "reference_cache"
    ids = setup_fetched(conn, v3_cfg, cache, 2)
    gw, _ = make_gateway(v3_cfg, conn)
    tools = FakeMediaTools(png_bytes, n_frames=4)

    res = analyze_batch(conn, gw, tools, ids, cache_dir=cache)

    assert sorted(res["analyzed"]) == sorted(ids)
    assert res["errors"] == {}
    assert sorted(res["deleted"]) == sorted(ids)
    for v in ids:
        assert not (cache / v).exists()
        r = row(conn, v)
        assert r["download_status"] == "deleted"
        assert datetime.fromisoformat(r["media_deleted_at"])
        assert r["media_sha256"]  # mục 5.3 quy tắc 7: giữ media_sha256
        segs = json.loads(r["transcript_text"])
        assert segs == transcript_for(v)["segments"]
        ph = json.loads(r["frame_phashes_json"])
        assert len(ph) == 4
        assert [p["t"] for p in ph] == [0.0, 5.0, 10.0, 15.0]
        assert all(p["phash"] in tools.phashes.values() for p in ph)


def test_REF_03_analyze_writes_video_analyses(
    conn: sqlite3.Connection, v3_cfg: dict[str, Any], tmp_path: Path, png_bytes: bytes
) -> None:
    """Mục 8.1 Pass 3, 18.1: một dòng video_analyses mỗi video, analysis_json có scenes, asl_giay, so_canh, V3."""
    cache = tmp_path / "reference_cache"
    (v,) = setup_fetched(conn, v3_cfg, cache, 1)
    gw, _ = make_gateway(v3_cfg, conn)
    analyze_batch(conn, gw, FakeMediaTools(png_bytes), [v], cache_dir=cache)

    rows = conn.execute("SELECT * FROM video_analyses WHERE video_id = ?", (v,)).fetchall()
    assert len(rows) == 1
    a = json.loads(rows[0]["analysis_json"])
    assert "scenes" in a
    assert "asl_giay" in a and "so_canh" in a
    assert a["v3"]["a5"] == V3_OK["a5"]
    assert a["v3"]["c2"] == V3_OK["c2"]
    assert rows[0]["model_ref"]


def test_REF_03_analyze_order_s1_batch_before_v3_batch(
    conn: sqlite3.Connection, v3_cfg: dict[str, Any], tmp_path: Path, png_bytes: bytes
) -> None:
    """Mục 11.9 (6 GB VRAM, mỗi lúc một model): S1 cho cả lô rồi mới V3 cho cả lô."""
    cache = tmp_path / "reference_cache"
    ids = setup_fetched(conn, v3_cfg, cache, 3)
    gw, fake = make_gateway(v3_cfg, conn)
    analyze_batch(conn, gw, FakeMediaTools(png_bytes), ids, cache_dir=cache)

    tasks = [e["task_id"] for e in gw.calls_log if e["status"] == "ok"]
    s1 = [i for i, t in enumerate(tasks) if t == "S1"]
    v3 = [i for i, t in enumerate(tasks) if t == "V3"]
    assert len(s1) == 3 and len(v3) == 3
    assert max(s1) < min(v3)
    assert {e["subject_ref"] for e in gw.calls_log if e["task_id"] == "S1"} == set(ids)
    # V3 nhận contact sheet (≤ 6 ảnh mỗi lệnh, mục 11.9)
    v3_reqs = [c for c in fake.calls if c.task_id == "V3"]
    assert len(v3_reqs) == 3
    assert all(1 <= len(c.images) <= 6 for c in v3_reqs)
    assert {c.subject_ref for c in v3_reqs} == set(ids)


def test_REF_03_transcript_not_in_v3_prompt(
    conn: sqlite3.Connection, v3_cfg: dict[str, Any], tmp_path: Path, png_bytes: bytes
) -> None:
    """Mục 5.3 quy tắc 7, D-014: lời thoại nguyên văn chỉ cho J3 và chống chép; không đưa vào prompt V3.

    V3 không có file prompt → gateway gửi JSON toàn bộ biến analyzer truyền vào; lời thoại không được có trong đó.
    """
    cfg = copy.deepcopy(v3_cfg)
    cfg["tasks"]["V3"]["prompt"] = None
    cache = tmp_path / "reference_cache"
    ids = setup_fetched(conn, cfg, cache, 2)
    gw, fake = make_gateway(cfg, conn)
    analyze_batch(conn, gw, FakeMediaTools(png_bytes), ids, cache_dir=cache)

    v3_prompts = [c.prompt for c in fake.calls if c.task_id == "V3"]
    assert len(v3_prompts) == 2
    for p in v3_prompts:
        assert "loi goc rieng" not in p
        for v in ids:
            for seg in transcript_for(v)["segments"]:
                assert seg["text"] not in p


def test_REF_03_analyze_skips_not_fetched(
    conn: sqlite3.Connection, v3_cfg: dict[str, Any], tmp_path: Path, png_bytes: bytes
) -> None:
    """Mục 5.3 quy tắc 5–6: chỉ phân tích video fetched có thư mục cache; khác → errors, không gọi model."""
    cache = tmp_path / "reference_cache"
    ok, no_dir, blocked = setup_fetched(conn, v3_cfg, cache, 3)
    # no_dir: status fetched nhưng mất thư mục cache; blocked: chưa từng tải được
    for p in (cache / no_dir).iterdir():
        p.unlink()
    (cache / no_dir).rmdir()
    conn.execute("UPDATE discovered_videos SET download_status = 'blocked' WHERE video_id = ?", (blocked,))
    conn.commit()
    gw, _ = make_gateway(v3_cfg, conn)
    res = analyze_batch(conn, gw, FakeMediaTools(png_bytes), [ok, no_dir, blocked], cache_dir=cache)

    assert res["analyzed"] == [ok]
    assert set(res["errors"]) == {no_dir, blocked}
    assert {e["subject_ref"] for e in gw.calls_log} == {ok}
    assert row(conn, blocked)["download_status"] == "blocked"


def test_REF_03_analyze_failure_keeps_cache_for_purge(
    conn: sqlite3.Connection, v3_cfg: dict[str, Any], tmp_path: Path, png_bytes: bytes
) -> None:
    """Mục 5.3 quy tắc 6: chỉ xóa khi phân tích xong; S1 lỗi (thiếu phản hồi) → errors, file còn chờ purge."""
    cache = tmp_path / "reference_cache"
    good, bad = setup_fetched(conn, v3_cfg, cache, 2)
    (Path(v3_cfg["providers"]["fake"]["fixtures_dir"]) / "S1" / f"{bad}.json").unlink()  # không có default.json
    gw, _ = make_gateway(v3_cfg, conn)
    res = analyze_batch(conn, gw, FakeMediaTools(png_bytes), [good, bad], cache_dir=cache)

    assert res["analyzed"] == [good]
    assert bad in res["errors"]
    assert res["deleted"] == [good]
    assert not (cache / good).exists()
    assert (cache / bad).exists()
    r = row(conn, bad)
    assert r["download_status"] == "fetched"
    assert r["media_deleted_at"] is None


# ---------------------------------------------------------------- purge


def test_REF_03_purge_removes_leftovers(conn: sqlite3.Connection, fake_cfg: dict[str, Any], tmp_path: Path) -> None:
    """Mục 5.3 quy tắc 6: `reference purge` xóa mọi thư mục còn sót; video fetched → deleted + media_deleted_at."""
    cache = tmp_path / "reference_cache"
    fetched, blocked = setup_fetched(conn, fake_cfg, cache, 2, s1=False)
    conn.execute("UPDATE discovered_videos SET download_status = 'blocked' WHERE video_id = ?", (blocked,))
    conn.commit()
    stray = cache / "khong_co_trong_db"
    stray.mkdir()
    (stray / "x.part").write_bytes(b"x")

    deleted = purge(conn, cache)

    assert fetched in deleted
    assert list(cache.iterdir()) == []
    r = row(conn, fetched)
    assert r["download_status"] == "deleted"
    assert datetime.fromisoformat(r["media_deleted_at"])
    assert row(conn, blocked)["download_status"] == "blocked"  # chỉ đổi fetched → deleted


# ---------------------------------------------------------------- nối fetch → analyze


class _Downloader:
    def download(self, url: str, dest_dir: Path) -> Path:
        dest_dir = Path(dest_dir)
        dest_dir.mkdir(parents=True, exist_ok=True)
        vid = url.rstrip("/").rsplit("/", 1)[-1]
        out = dest_dir / f"{vid}.mp4"
        out.write_bytes(b"FAKEMP4-" + vid.encode())
        return out


def test_REF_03_fetch_then_analyze_end_to_end(
    conn: sqlite3.Connection, v3_cfg: dict[str, Any], tmp_path: Path, png_bytes: bytes
) -> None:
    """Mục 5.3: fetch (downloader giả) → analyze → cache rỗng; DB giữ media_sha256, transcript_text, phash."""
    rows = pilot_ids(2)
    import_urls(conn, [r["tiktok_url"] for r in rows])
    ids = [r["video_id"] for r in rows]
    for v in ids:
        write_responses(v3_cfg, "S1", v, [transcript_for(v)])
    cache = tmp_path / "reference_cache"
    videos = [
        {"video_id": v, "url": row(conn, v)["canonical_url"]} for v in ids
    ]  # URL lấy từ discovered_videos (mục 5.3 quy tắc 1)
    res = fetch_batch(
        conn,
        videos,
        _Downloader(),
        cache_dir=cache,
        sleep=lambda _s: None,
        clock=lambda: 0.0,
        now=lambda: datetime(2026, 12, 10, 5, 0, tzinfo=UTC),
    )
    assert res["fetched"] == ids
    gw, _ = make_gateway(v3_cfg, conn)
    out = analyze_batch(conn, gw, FakeMediaTools(png_bytes), ids, cache_dir=cache)
    assert sorted(out["deleted"]) == sorted(ids)
    assert not any(cache.iterdir())
    for v in ids:
        r = row(conn, v)
        assert r["download_status"] == "deleted"
        assert r["media_sha256"] == hashlib.sha256(b"FAKEMP4-" + v.encode()).hexdigest()
        assert r["transcript_text"] and r["frame_phashes_json"]


# ---------------------------------------------------------------- CLI


def run_cli(argv: list[str]) -> int:
    from src.orchestrator import main

    try:
        return main(argv)
    except SystemExit as exc:
        code = exc.code
        return code if isinstance(code, int) else (0 if code is None else 1)


def test_REF_03_cli_analyze_without_live_prints_plan(
    fake_cfg: dict[str, Any], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Mục 21 nhóm 20: `reference analyze` không --live chỉ in kế hoạch; không gọi model, không xóa file."""
    db_path = tmp_path / "factory.db"
    c = open_db(db_path)
    cache = tmp_path / "reference_cache"
    (v,) = setup_fetched(c, fake_cfg, cache, 1, s1=False)
    c.close()

    rc = run_cli(["reference", "analyze", "--db", str(db_path), "--cache-dir", str(cache)])
    assert rc == 0
    assert v in capsys.readouterr().out
    assert (cache / v).exists()
    c = open_db(db_path)
    assert c.execute("SELECT COUNT(*) FROM model_calls").fetchone()[0] == 0
    assert row(c, v)["download_status"] == "fetched"


def test_REF_03_cli_purge(fake_cfg: dict[str, Any], tmp_path: Path) -> None:
    """Mục 5.3 quy tắc 6, mục 21 nhóm 20: `reference purge --cache-dir DIR` xóa thư mục sót."""
    db_path = tmp_path / "factory.db"
    c = open_db(db_path)
    cache = tmp_path / "reference_cache"
    (v,) = setup_fetched(c, fake_cfg, cache, 1, s1=False)
    c.close()

    rc = run_cli(["reference", "purge", "--db", str(db_path), "--cache-dir", str(cache)])
    assert rc == 0
    assert not (cache / v).exists()
    c = open_db(db_path)
    assert row(c, v)["download_status"] == "deleted"
    assert row(c, v)["media_deleted_at"]
