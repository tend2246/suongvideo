"""T1: schema SQLite và migration (đặc tả mục 18.1, 18.2).

Mục 24 không có mã test riêng cho T1 nên tên hàm dùng tiền tố `test_T1_`.
Mọi test dùng DB `:memory:` hoặc file tạm trong tmp_path; không gọi mạng.
"""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest

from src.core import db

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "docs" / "spec" / "tiktok_smart_video_factory_v3_6.md"

# Đủ 30 bảng của mục 18.1 (không tính bảng sqlite_*).
EXPECTED_TABLES = {
    "products",
    "product_claims",
    "search_queries",
    "discovered_videos",
    "video_search_hits",
    "video_metric_snapshots",
    "video_analyses",
    "creative_blueprints",
    "media_assets",
    "clips",
    "characters",
    "creative_genomes",
    "evolution_events",
    "production_runs",
    "performance_metrics",
    "experiments",
    # Bảng bổ sung v3.3: Discovery & Evaluation
    "eval_profiles",
    "category_profiles",
    "discovery_runs",
    "trend_scores",
    "video_features",
    "video_evals",
    "cost_reports",
    "shops",
    "channels",
    "ad_accounts",
    "publish_items",
    "calibration_runs",
    "model_calls",
    "model_qualifications",
}

# Đủ 22 index của mục 18.1.
EXPECTED_INDEXES = {
    "idx_queries_product",
    "idx_videos_relevance",
    "idx_search_hits_query",
    "idx_search_hits_video",
    "idx_snapshots_video_time",
    "idx_clips_product_usage",
    "idx_genomes_product_generation",
    "idx_runs_genome",
    "idx_metrics_run_time",
    "idx_videos_category_trend",
    "idx_trend_scores_video",
    "idx_trend_scores_label",
    "idx_video_evals_video",
    "idx_video_evals_genome",
    "idx_video_evals_label",
    "idx_eval_profiles_category",
    "idx_channels_category",
    "idx_publish_channel_day",
    "idx_publish_tiktok_video",
    "idx_model_calls_task",
    "idx_model_calls_cache",
    "idx_model_qual_task",
}


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    c = db.connect(":memory:")
    db.migrate(c)
    yield c
    c.close()


def _names(conn: sqlite3.Connection, kind: str) -> set[str]:
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type = ? AND name NOT LIKE 'sqlite_%'", (kind,)
    ).fetchall()
    return {r[0] for r in rows}


def _user_version(conn: sqlite3.Connection) -> int:
    return int(conn.execute("PRAGMA user_version").fetchone()[0])


def _columns(conn: sqlite3.Connection, table: str) -> dict[str, tuple[object, ...]]:
    # PRAGMA table_info: (cid, name, type, notnull, dflt_value, pk)
    return {r[1]: tuple(r) for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}


# ---------- Bảng, index, migration ----------


def test_T1_migrate_creates_exactly_30_tables() -> None:
    """Mục 18.1: DB trống sau migrate có đúng 30 bảng."""
    c = db.connect(":memory:")
    assert _names(c, "table") == set()
    db.migrate(c)
    tables = _names(c, "table")
    assert len(EXPECTED_TABLES) == 30
    assert tables == EXPECTED_TABLES


def test_T1_migrate_creates_all_indexes(conn: sqlite3.Connection) -> None:
    """Mục 18.1: đủ các index khai trong SQL."""
    indexes = _names(conn, "index")
    missing = EXPECTED_INDEXES - indexes
    assert not missing, f"thiếu index: {sorted(missing)}"


def test_T1_migrate_returns_version_and_is_idempotent() -> None:
    """Mục 18.2: migration có số phiên bản; chạy lại không lỗi, không áp lại."""
    c = db.connect(":memory:")
    v1 = db.migrate(c)
    assert isinstance(v1, int)
    assert v1 >= 1
    assert _user_version(c) == v1

    # Chèn một dòng; nếu migrate áp lại theo kiểu DROP/CREATE thì dòng sẽ mất.
    c.execute(
        "INSERT INTO products (product_id, sku_code, product_name, product_profile_json) "
        "VALUES ('P1', 'SKU1', 'San pham', '{}')"
    )
    c.commit()

    v2 = db.migrate(c)
    assert v2 == v1
    assert _user_version(c) == v1
    assert _names(c, "table") == EXPECTED_TABLES
    assert c.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 1


def test_T1_migrate_on_file_db_persists_version(tmp_path: Path) -> None:
    """Mục 18.2: phiên bản lưu trong file DB; mở lại và migrate lần nữa không đổi."""
    path = tmp_path / "factory.db"
    c1 = db.connect(path)
    v1 = db.migrate(c1)
    c1.close()

    c2 = db.connect(path)
    assert _user_version(c2) == v1
    assert db.migrate(c2) == v1
    assert _names(c2, "table") == EXPECTED_TABLES
    c2.close()


def test_T1_migrations_dir_has_initial_sql() -> None:
    """Mục 18.2: migration đặt tên NNNN_*.sql; 0001_initial.sql là SQL mục 18.1."""
    assert Path(db.MIGRATIONS_DIR).is_dir()
    initial = Path(db.MIGRATIONS_DIR) / "0001_initial.sql"
    assert initial.is_file()
    for f in Path(db.MIGRATIONS_DIR).glob("*.sql"):
        assert re.match(r"^\d{4}_.+\.sql$", f.name), f.name


def _spec_sql_block() -> str:
    text = SPEC.read_text(encoding="utf-8")
    start = text.index("## 18.1. Các bảng chính")
    end = text.index("## 18.2. Schema notes")
    section = text[start:end]
    m = re.search(r"```sql\n(.*?)```", section, re.S)
    assert m, "không tìm thấy khối SQL trong mục 18.1"
    return m.group(1)


def _normalize(sql: str) -> list[str]:
    # Bỏ comment "--", gộp khoảng trắng; tách theo câu lệnh kết thúc bằng ';'.
    no_comments = re.sub(r"--[^\n]*", "", sql)
    flat = re.sub(r"\s+", " ", no_comments)
    return [s.strip() for s in flat.split(";") if s.strip()]


def test_T1_initial_sql_copies_spec_18_1_verbatim() -> None:
    """Mục 18.1: mọi câu CREATE trong đặc tả có nguyên văn trong 0001_initial.sql."""
    spec_stmts = [s for s in _normalize(_spec_sql_block()) if s.upper().startswith("CREATE")]
    assert len(spec_stmts) == 30 + 22
    file_stmts = set(_normalize((Path(db.MIGRATIONS_DIR) / "0001_initial.sql").read_text(encoding="utf-8")))
    missing = [s[:80] for s in spec_stmts if s not in file_stmts]
    assert not missing, f"câu lệnh khác đặc tả: {missing}"


# ---------- Khóa ngoại ----------


def test_T1_foreign_keys_on_every_new_connection(tmp_path: Path) -> None:
    """Mục 18.2: foreign key enforcement bật trên mọi connection."""
    c_mem = db.connect(":memory:")
    assert c_mem.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    path = tmp_path / "f.db"
    for _ in range(2):
        c = db.connect(path)
        assert c.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        c.close()


def _insert_product(conn: sqlite3.Connection, product_id: str = "P1") -> None:
    conn.execute(
        "INSERT INTO products (product_id, sku_code, product_name, product_profile_json) "
        "VALUES (?, 'SKU', 'San pham', '{}')",
        (product_id,),
    )


def _insert_video(conn: sqlite3.Connection, video_id: str = "V1") -> None:
    conn.execute(
        "INSERT INTO discovered_videos (video_id, canonical_url) VALUES (?, ?)",
        (video_id, f"https://www.tiktok.com/@x/video/{video_id}"),
    )


def _insert_eval_profile(conn: sqlite3.Connection, profile_id: str = "dien_tu", version: str = "v1") -> None:
    conn.execute(
        "INSERT INTO eval_profiles (profile_id, version, preset, status, axes_json, alpha, "
        "cqi_threshold, gates_json, criteria_json, deductions_json) "
        "VALUES (?, ?, 'dien_tu', 'preset', '{}', 0.5, 0.6, '[]', '[]', '{}')",
        (profile_id, version),
    )


def _insert_genome(conn: sqlite3.Connection, genome_id: str = "G1", product_id: str = "P1") -> None:
    conn.execute(
        "INSERT INTO creative_genomes (genome_id, product_id, pipeline_type, generation, genes_json, "
        "operation, status) VALUES (?, ?, 'real_footage', 0, '{}', 'seed', 'active')",
        (genome_id, product_id),
    )


def _insert_eval(
    conn: sqlite3.Connection,
    *,
    eval_id: str = "E1",
    subject_type: str = "scraped",
    video_id: str | None = "V1",
    genome_id: str | None = None,
    profile_id: str = "dien_tu",
    profile_version: str = "v1",
) -> None:
    conn.execute(
        "INSERT INTO video_evals (eval_id, subject_type, video_id, genome_id, profile_id, profile_version, "
        "profile_status, gates_json, scores_json, eval_label) "
        "VALUES (?, ?, ?, ?, ?, ?, 'preset', '{}', '{}', 'MAU_HOC')",
        (eval_id, subject_type, video_id, genome_id, profile_id, profile_version),
    )


def test_T1_fk_product_claims_requires_existing_product(conn: sqlite3.Connection) -> None:
    """Mục 18.1: product_claims.product_id REFERENCES products."""
    sql = (
        "INSERT INTO product_claims (claim_id, product_id, claim_type, claim_value, verification_status) "
        "VALUES (?, ?, 'cong_suat', '10W', 'verified')"
    )
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(sql, ("C1", "KHONG_CO"))
    _insert_product(conn, "P1")
    conn.execute(sql, ("C2", "P1"))  # có sản phẩm thì chèn được


def test_T1_fk_video_evals_requires_existing_eval_profile(conn: sqlite3.Connection) -> None:
    """Mục 18.1: video_evals FK (profile_id, profile_version) -> eval_profiles(profile_id, version)."""
    _insert_video(conn, "V1")
    with pytest.raises(sqlite3.IntegrityError):
        _insert_eval(conn, eval_id="E1", profile_id="dien_tu", profile_version="v1")
    _insert_eval_profile(conn, "dien_tu", "v1")
    # Cùng profile_id nhưng phiên bản chưa có -> vẫn lỗi
    with pytest.raises(sqlite3.IntegrityError):
        _insert_eval(conn, eval_id="E2", profile_id="dien_tu", profile_version="v2")
    _insert_eval(conn, eval_id="E3", profile_id="dien_tu", profile_version="v1")


def test_T1_fk_video_evals_requires_existing_video(conn: sqlite3.Connection) -> None:
    """Mục 18.1: video_evals.video_id REFERENCES discovered_videos."""
    _insert_eval_profile(conn)
    with pytest.raises(sqlite3.IntegrityError):
        _insert_eval(conn, eval_id="E1", video_id="KHONG_CO")


# ---------- CHECK ----------


def test_T1_check_download_status(conn: sqlite3.Connection) -> None:
    """Mục 18.1: discovered_videos.download_status chỉ nhận 5 giá trị."""
    sql = "INSERT INTO discovered_videos (video_id, canonical_url, download_status) VALUES (?, 'u', ?)"
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(sql, ("bad", "xyz"))
    for i, status in enumerate(["none", "fetched", "blocked", "failed", "deleted"]):
        conn.execute(sql, (f"ok{i}", status))
    assert conn.execute("SELECT COUNT(*) FROM discovered_videos").fetchone()[0] == 5


@pytest.mark.parametrize("cap", [16, 0])
def test_T1_check_channels_daily_post_cap_out_of_range(conn: sqlite3.Connection, cap: int) -> None:
    """Mục 18.1: channels.daily_post_cap BETWEEN 1 AND 15."""
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO channels (channel_id, handle, main_category_id, daily_post_cap) "
            "VALUES ('CH01', '@kenh', '990728', ?)",
            (cap,),
        )


def test_T1_check_channels_daily_post_cap_15_ok(conn: sqlite3.Connection) -> None:
    """Mục 18.1: daily_post_cap = 15 hợp lệ; mặc định 10."""
    conn.execute(
        "INSERT INTO channels (channel_id, handle, main_category_id, daily_post_cap) "
        "VALUES ('CH01', '@kenh', '990728', 15)"
    )
    conn.execute(
        "INSERT INTO channels (channel_id, handle, main_category_id) VALUES ('CH02', '@k2', '990728')"
    )
    row = conn.execute("SELECT daily_post_cap FROM channels WHERE channel_id = 'CH02'").fetchone()
    assert row[0] == 10


def test_T1_check_model_calls_status(conn: sqlite3.Connection) -> None:
    """Mục 18.1: model_calls.status IN ('ok','repaired','failed','context_overflow','timeout')."""
    sql = (
        "INSERT INTO model_calls (call_id, task_id, model_ref, input_hash, status) "
        "VALUES (?, 'L1', 'ollama/qwen3.5:4b@abc', 'h', ?)"
    )
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(sql, ("bad", "success"))
    for i, status in enumerate(["ok", "repaired", "failed", "context_overflow", "timeout"]):
        conn.execute(sql, (f"c{i}", status))


def test_T1_check_video_evals_scraped_needs_video_id(conn: sqlite3.Connection) -> None:
    """Mục 18.1: CHECK subject_type='scraped' cần video_id."""
    _insert_eval_profile(conn)
    with pytest.raises(sqlite3.IntegrityError):
        _insert_eval(conn, eval_id="E1", subject_type="scraped", video_id=None, genome_id=None)


def test_T1_check_video_evals_own_needs_genome_id(conn: sqlite3.Connection) -> None:
    """Mục 18.1: CHECK subject_type='own' cần genome_id."""
    _insert_eval_profile(conn)
    with pytest.raises(sqlite3.IntegrityError):
        _insert_eval(conn, eval_id="E1", subject_type="own", video_id=None, genome_id=None)
    _insert_product(conn, "P1")
    _insert_genome(conn, "G1", "P1")
    _insert_eval(conn, eval_id="E2", subject_type="own", video_id=None, genome_id="G1")


# ---------- Tên cột và mặc định ----------


def test_T1_discovered_videos_key_columns(conn: sqlite3.Connection) -> None:
    """Mục 18.1, 5.3, 17.6: các cột D7 và chống chép giữ đúng tên."""
    cols = _columns(conn, "discovered_videos")
    for name in [
        "transcript_text",
        "frame_phashes_json",
        "media_deleted_at",
        "media_fetched_at",
        "media_sha256",
        "download_status",
        "media_rights_status",
        "is_brand_official",
        "trend_score",
        "eval_label",
        "cqi",
        "profile_version",
    ]:
        assert name in cols, name


def test_T1_discovered_videos_defaults(conn: sqlite3.Connection) -> None:
    """Mục 18.1: media_rights_status mặc định 'reference_only', download_status mặc định 'none'."""
    _insert_video(conn, "V1")
    row = conn.execute(
        "SELECT media_rights_status, download_status, is_original, bao_hoa, is_brand_official "
        "FROM discovered_videos WHERE video_id = 'V1'"
    ).fetchone()
    assert tuple(row) == ("reference_only", "none", 1, 0, 0)


def test_T1_publish_items_unique_production_run(conn: sqlite3.Connection) -> None:
    """Mục 18.1: publish_items UNIQUE (production_run_id)."""
    _insert_product(conn, "P1")
    _insert_genome(conn, "G1", "P1")
    conn.execute(
        "INSERT INTO production_runs (run_id, genome_id, variant_code, product_id) "
        "VALUES ('R1', 'G1', 'V-1', 'P1')"
    )
    conn.execute(
        "INSERT INTO channels (channel_id, handle, main_category_id) VALUES ('CH01', '@k', '990728')"
    )
    sql = (
        "INSERT INTO publish_items (publish_id, production_run_id, channel_id, product_id, status) "
        "VALUES (?, 'R1', 'CH01', 'P1', 'queued')"
    )
    conn.execute(sql, ("PB1",))
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(sql, ("PB2",))
