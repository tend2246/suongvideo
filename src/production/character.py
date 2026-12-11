"""Character Bible của Pipeline B (đặc tả mục 9.4, 13.1, 13.3; D-004, D-047, D-048).

Nhân vật do người vận hành cung cấp (ảnh tham chiếu và file YAML); hệ thống không tạo ảnh nhân vật ở T8.
Character Identity là gene nền bị khóa: đổi `visual_identity` hoặc `reference_assets` phải tăng `identity_version`.
Thêm phần tử vào tập trang phục, tư thế, chuyển động, bối cảnh, góc máy thì xóa `approved_by` (phải duyệt lại).
"""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator

ALLOWED_RIGHTS = ("owned", "licensed")
APPROVED_SETS = ("wardrobes", "poses", "motions", "scenes", "cameras")
GENE_SETS = {
    "scene_id": "scenes",
    "pose_id": "poses",
    "wardrobe_id": "wardrobes",
    "motion_id": "motions",
    "camera_id": "cameras",
}


class CharacterNotApproved(RuntimeError):
    pass


class IdentityLocked(ValueError):
    pass


class CharacterBible(BaseModel):
    model_config = ConfigDict(extra="forbid")

    character_id: str
    character_name: str
    identity_version: int = 1
    rights_status: str
    muc_hap_dan: Literal["vua_phai"]
    apparent_age_adult: bool
    visual_identity: dict[str, str]
    voice_identity: dict[str, str] = Field(default_factory=dict)
    personality: dict[str, str] = Field(default_factory=dict)
    behavior: dict[str, str] = Field(default_factory=dict)
    wardrobe: dict[str, str] = Field(default_factory=dict)
    environment: dict[str, str] = Field(default_factory=dict)
    reference_assets: list[str] = Field(min_length=1)
    wardrobes: list[str] = Field(min_length=1)
    poses: list[str] = Field(min_length=1)
    motions: list[str] = Field(min_length=1)
    scenes: list[str] = Field(min_length=1)
    cameras: list[str] = Field(min_length=1)
    approved_by: str | None = None
    approved_at: str | None = None

    @field_validator("apparent_age_adult")
    @classmethod
    def _adult(cls, v: bool) -> bool:
        if not v:
            raise ValueError("nhân vật phải trông rõ là người trưởng thành (G-7, mục 9.4)")
        return v


def load_bible(path: Path) -> CharacterBible:
    return CharacterBible.model_validate(yaml.safe_load(Path(path).read_text(encoding="utf-8")))


def reference_paths(bible: CharacterBible, base_dir: Path | None = None) -> list[Path]:
    base = Path(base_dir) if base_dir is not None else Path.cwd()
    out: list[Path] = []
    for ref in bible.reference_assets:
        p = Path(ref)
        out.append(p if p.is_absolute() else base / p)
    return out


def stored_reference_paths(conn: sqlite3.Connection, character_id: str) -> list[Path]:
    """Đường dẫn tuyệt đối của ảnh tham chiếu, ghi lúc đăng ký (cột reference_assets_json)."""
    row = conn.execute(
        "SELECT reference_assets_json FROM characters WHERE character_id = ?", (character_id,)
    ).fetchone()
    return [Path(p) for p in json.loads(row["reference_assets_json"])] if row else []


def _row_to_bible(row: sqlite3.Row) -> CharacterBible:
    return CharacterBible.model_validate(json.loads(row["character_bible_json"]))


def load_character(conn: sqlite3.Connection, character_id: str) -> CharacterBible:
    row = conn.execute("SELECT * FROM characters WHERE character_id = ?", (character_id,)).fetchone()
    if row is None:
        raise KeyError(f"không có nhân vật {character_id}")
    return _row_to_bible(row)


def _save(conn: sqlite3.Connection, bible: CharacterBible, abs_refs: list[str] | None = None) -> None:
    refs = json.dumps(abs_refs if abs_refs is not None else bible.reference_assets, ensure_ascii=False)
    voice = json.dumps(bible.voice_identity, ensure_ascii=False)
    body = bible.model_dump_json()
    exists = conn.execute("SELECT 1 FROM characters WHERE character_id = ?", (bible.character_id,)).fetchone()
    if exists:
        conn.execute(
            "UPDATE characters SET character_name=?, character_bible_json=?, reference_assets_json=?, "
            "voice_profile_json=?, identity_version=?, rights_status=? WHERE character_id=?",
            (bible.character_name, body, refs, voice, bible.identity_version, bible.rights_status, bible.character_id),
        )
    else:
        conn.execute(
            "INSERT INTO characters (character_id, character_name, character_bible_json, reference_assets_json, "
            "voice_profile_json, identity_version, rights_status) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (bible.character_id, bible.character_name, body, refs, voice, bible.identity_version, bible.rights_status),
        )
    conn.commit()


def register_character(conn: sqlite3.Connection, bible: CharacterBible, *, base_dir: Path | None = None) -> str:
    if bible.rights_status not in ALLOWED_RIGHTS:
        raise ValueError(f"rights_status '{bible.rights_status}' không hợp lệ cho nhân vật; chỉ nhận {ALLOWED_RIGHTS}")
    for p in reference_paths(bible, base_dir):
        if not p.is_file():
            raise ValueError(f"không thấy ảnh tham chiếu nhân vật: {p}")
    new = bible.model_copy(update={"approved_by": None, "approved_at": None})
    row = conn.execute("SELECT * FROM characters WHERE character_id = ?", (bible.character_id,)).fetchone()
    if row is not None:
        old = _row_to_bible(row)
        identity_changed = old.visual_identity != new.visual_identity or old.reference_assets != new.reference_assets
        if identity_changed and new.identity_version <= old.identity_version:
            raise IdentityLocked(
                f"identity của {bible.character_id} bị khóa: đổi visual_identity hoặc reference_assets "
                "phải tăng identity_version"
            )
        grew = any(set(getattr(new, f)) - set(getattr(old, f)) for f in APPROVED_SETS)
        if not (identity_changed or grew):
            new = new.model_copy(update={"approved_by": old.approved_by, "approved_at": old.approved_at})
    _save(conn, new, [str(p.resolve()) for p in reference_paths(bible, base_dir)])
    return bible.character_id


def approve_character(conn: sqlite3.Connection, character_id: str, by: str) -> None:
    bible = load_character(conn, character_id)
    stamp = datetime.now(UTC).isoformat(timespec="seconds")
    _save(
        conn,
        bible.model_copy(update={"approved_by": by, "approved_at": stamp}),
        [str(p) for p in stored_reference_paths(conn, character_id)],
    )


def require_approved(bible: CharacterBible) -> None:
    if not bible.approved_by:
        raise CharacterNotApproved(
            f"nhân vật {bible.character_id} chưa có approved_by: "
            "ảnh tham chiếu, trang phục, tư thế phải được duyệt (mục 9.4)"
        )


def check_genes(bible: CharacterBible, genes: dict[str, str]) -> list[str]:
    violations: list[str] = []
    for key, set_name in GENE_SETS.items():
        value = genes.get(key)
        if value is None or value not in getattr(bible, set_name):
            violations.append(f"{key}={value} ngoài tập {set_name} đã duyệt")
    return violations
