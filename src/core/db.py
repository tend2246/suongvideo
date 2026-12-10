"""Kết nối SQLite và migration có số phiên bản (đặc tả mục 18.1, 18.2).

- Mọi connection bật `PRAGMA foreign_keys = ON` (18.2).
- Migration nằm trong `src/core/sql/NNNN_<tên>.sql`, áp theo số tăng dần.
- Phiên bản schema lưu ở `PRAGMA user_version`.
"""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path

MIGRATIONS_DIR = Path(__file__).parent / "sql"
REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = REPO_ROOT / "data" / "factory.db"
_MIGRATION_RE = re.compile(r"^(\d{4})_.+\.sql$")


def connect(path: str | Path) -> sqlite3.Connection:
    """Mở connection SQLite, bật khóa ngoại. Tạo thư mục cha nếu cần (trừ ':memory:')."""
    path_str = str(path)
    if path_str != ":memory:":
        Path(path_str).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path_str)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def list_migrations(directory: Path = MIGRATIONS_DIR) -> list[tuple[int, Path]]:
    found: list[tuple[int, Path]] = []
    for p in directory.iterdir():
        m = _MIGRATION_RE.match(p.name)
        if m:
            found.append((int(m.group(1)), p))
    found.sort()
    versions = [v for v, _ in found]
    if len(set(versions)) != len(versions):
        raise RuntimeError(f"Trùng số migration trong {directory}")
    return found


def current_version(conn: sqlite3.Connection) -> int:
    row = conn.execute("PRAGMA user_version").fetchone()
    return int(row[0])


def migrate(conn: sqlite3.Connection, directory: Path = MIGRATIONS_DIR) -> int:
    """Áp các migration chưa chạy; trả về phiên bản schema hiện tại."""
    version = current_version(conn)
    for number, path in list_migrations(directory):
        if number <= version:
            continue
        sql = path.read_text(encoding="utf-8")
        try:
            conn.executescript("BEGIN;\n" + sql + f"\nPRAGMA user_version = {number};\nCOMMIT;")
        except sqlite3.Error:
            conn.rollback()
            raise
        version = number
    # Dòng `PRAGMA foreign_keys = ON` trong file SQL (giữ nguyên để khớp đặc tả) nằm trong transaction
    # nên SQLite bỏ qua; khóa ngoại đã bật ở connect(), bật lại ở đây cho chắc.
    conn.execute("PRAGMA foreign_keys = ON")
    return version


def open_db(path: str | Path = DEFAULT_DB_PATH) -> sqlite3.Connection:
    """Mở DB và áp migration. Mặc định `data/factory.db` tính theo gốc repo."""
    conn = connect(path)
    migrate(conn)
    return conn
