"""T8: Character Bible (đặc tả mục 9.4, 13.1, 13.3; cổng G-7 mục 7.5).

Bible dựng trong tmp_path (ảnh tham chiếu PIL); DB :memory:.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import yaml
from pydantic import ValidationError

from src.production.character import (
    CharacterBible,
    CharacterNotApproved,
    IdentityLocked,
    approve_character,
    check_genes,
    load_bible,
    load_character,
    register_character,
    require_approved,
)
from tests.t7_helpers import db_with_product
from tests.t8_helpers import CHARACTER_ID, bible_dict, genes


def make(tmp_path: Path, **over: Any) -> tuple[CharacterBible, Path]:
    d = {**bible_dict(tmp_path), **over}
    return CharacterBible.model_validate(d), tmp_path


# ---------------------------------------------------------------- hợp lệ hóa


def test_CHAR_01_valid_bible_loads_from_yaml(tmp_path: Path) -> None:
    p = tmp_path / "bible.yaml"
    p.write_text(yaml.safe_dump(bible_dict(tmp_path), allow_unicode=True), encoding="utf-8")
    bible = load_bible(p)
    assert bible.character_id == CHARACTER_ID and bible.identity_version == 1
    assert bible.muc_hap_dan == "vua_phai" and bible.apparent_age_adult is True
    assert bible.approved_by is None


def test_CHAR_01_apparent_age_not_adult_is_invalid(tmp_path: Path) -> None:
    """G-7 "trông chưa đủ 18 tuổi" → không hợp lệ."""
    with pytest.raises(ValidationError):
        CharacterBible.model_validate({**bible_dict(tmp_path), "apparent_age_adult": False})


def test_CHAR_01_muc_hap_dan_only_vua_phai(tmp_path: Path) -> None:
    with pytest.raises(ValidationError):
        CharacterBible.model_validate({**bible_dict(tmp_path), "muc_hap_dan": "quyen_ru"})


def test_CHAR_01_extra_fields_forbidden(tmp_path: Path) -> None:
    with pytest.raises(ValidationError):
        CharacterBible.model_validate({**bible_dict(tmp_path), "truong_la": 1})


@pytest.mark.parametrize("field", ["reference_assets", "wardrobes", "poses", "motions", "scenes", "cameras"])
def test_CHAR_01_each_approved_set_needs_at_least_one(tmp_path: Path, field: str) -> None:
    with pytest.raises(ValidationError):
        CharacterBible.model_validate({**bible_dict(tmp_path), field: []})


# ---------------------------------------------------------------- đăng ký


def test_CHAR_02_register_writes_characters_table(tmp_path: Path) -> None:
    conn = db_with_product()
    bible, base = make(tmp_path)
    assert register_character(conn, bible, base_dir=base) == CHARACTER_ID
    row = conn.execute("SELECT * FROM characters WHERE character_id = ?", (CHARACTER_ID,)).fetchone()
    assert row["character_name"] == bible.character_name
    assert row["identity_version"] == 1 and row["rights_status"] == "owned"
    assert len(json.loads(row["reference_assets_json"])) == 2
    loaded = load_character(conn, CHARACTER_ID)
    assert loaded.model_dump() == bible.model_dump()


def test_CHAR_02_missing_reference_file_raises(tmp_path: Path) -> None:
    conn = db_with_product()
    bible, base = make(tmp_path)
    (base / bible.reference_assets[0]).unlink()
    with pytest.raises(ValueError, match="ref_0"):
        register_character(conn, bible, base_dir=base)


def test_CHAR_02_absolute_reference_path_accepted(tmp_path: Path) -> None:
    conn = db_with_product()
    d = bible_dict(tmp_path)
    d["reference_assets"] = [str(tmp_path / r) for r in d["reference_assets"]]
    register_character(conn, CharacterBible.model_validate(d), base_dir=tmp_path / "elsewhere")
    assert conn.execute("SELECT COUNT(*) FROM characters").fetchone()[0] == 1


@pytest.mark.parametrize("rights", ["reference_only", "permission_pending", "shop_owned", ""])
def test_CHAR_02_rights_status_must_be_owned_or_licensed(tmp_path: Path, rights: str) -> None:
    conn = db_with_product()
    bible, base = make(tmp_path, rights_status=rights)
    with pytest.raises(ValueError, match="rights_status"):
        register_character(conn, bible, base_dir=base)
    assert conn.execute("SELECT COUNT(*) FROM characters").fetchone()[0] == 0


def test_CHAR_02_licensed_is_accepted(tmp_path: Path) -> None:
    conn = db_with_product()
    bible, base = make(tmp_path, rights_status="licensed")
    register_character(conn, bible, base_dir=base)
    assert load_character(conn, CHARACTER_ID).rights_status == "licensed"


# ---------------------------------------------------------------- khóa identity (mục 9.4)


def test_CHAR_03_identity_locked_when_visual_identity_changes_without_version(tmp_path: Path) -> None:
    conn = db_with_product()
    bible, base = make(tmp_path)
    register_character(conn, bible, base_dir=base)
    changed, _ = make(tmp_path, visual_identity={"khuon_mat": "tròn", "toc": "ngắn"})
    with pytest.raises(IdentityLocked):
        register_character(conn, changed, base_dir=base)
    assert load_character(conn, CHARACTER_ID).visual_identity == bible.visual_identity  # DB không đổi


def test_CHAR_03_identity_locked_when_reference_assets_change(tmp_path: Path) -> None:
    conn = db_with_product()
    bible, base = make(tmp_path)
    register_character(conn, bible, base_dir=base)
    changed, _ = make(tmp_path, reference_assets=[bible.reference_assets[0]])
    with pytest.raises(IdentityLocked):
        register_character(conn, changed, base_dir=base)


def test_CHAR_03_identity_change_allowed_with_version_bump(tmp_path: Path) -> None:
    conn = db_with_product()
    bible, base = make(tmp_path)
    register_character(conn, bible, base_dir=base)
    changed, _ = make(tmp_path, visual_identity={"khuon_mat": "tròn"}, identity_version=2)
    register_character(conn, changed, base_dir=base)
    got = load_character(conn, CHARACTER_ID)
    assert got.identity_version == 2 and got.visual_identity == {"khuon_mat": "tròn"}


def test_CHAR_03_reregister_same_identity_is_idempotent(tmp_path: Path) -> None:
    conn = db_with_product()
    bible, base = make(tmp_path)
    register_character(conn, bible, base_dir=base)
    register_character(conn, bible, base_dir=base)
    assert conn.execute("SELECT COUNT(*) FROM characters").fetchone()[0] == 1


# ---------------------------------------------------------------- duyệt (mục 9.4)


def test_CHAR_04_require_approved_before_and_after_approval(tmp_path: Path) -> None:
    conn = db_with_product()
    bible, base = make(tmp_path)
    register_character(conn, bible, base_dir=base)
    with pytest.raises(CharacterNotApproved):
        require_approved(load_character(conn, CHARACTER_ID))
    approve_character(conn, CHARACTER_ID, "Dũng")
    got = load_character(conn, CHARACTER_ID)
    assert got.approved_by == "Dũng" and got.approved_at
    require_approved(got)  # không ném lỗi


def test_CHAR_04_adding_wardrobe_requires_reapproval(tmp_path: Path) -> None:
    """Mục 9.4: thêm phần tử mới vào tập trang phục/pose/chuyển động thì phải duyệt lại."""
    conn = db_with_product()
    bible, base = make(tmp_path)
    register_character(conn, bible, base_dir=base)
    approve_character(conn, CHARACTER_ID, "Dũng")
    more, _ = make(tmp_path, wardrobes=["w1", "w2", "w3"])
    register_character(conn, more, base_dir=base)
    got = load_character(conn, CHARACTER_ID)
    assert got.approved_by is None and got.approved_at is None
    with pytest.raises(CharacterNotApproved):
        require_approved(got)


@pytest.mark.parametrize("field,extra", [("poses", "p3"), ("motions", "tilt"), ("scenes", "s3"), ("cameras", "c2")])
def test_CHAR_04_adding_any_approved_set_member_clears_approval(tmp_path: Path, field: str, extra: str) -> None:
    conn = db_with_product()
    bible, base = make(tmp_path)
    register_character(conn, bible, base_dir=base)
    approve_character(conn, CHARACTER_ID, "Dũng")
    more, _ = make(tmp_path, **{field: [*getattr(bible, field), extra]})
    register_character(conn, more, base_dir=base)
    assert load_character(conn, CHARACTER_ID).approved_by is None


def test_CHAR_04_removing_member_keeps_approval(tmp_path: Path) -> None:
    conn = db_with_product()
    bible, base = make(tmp_path)
    register_character(conn, bible, base_dir=base)
    approve_character(conn, CHARACTER_ID, "Dũng")
    fewer, _ = make(tmp_path, wardrobes=["w1"])
    register_character(conn, fewer, base_dir=base)
    got = load_character(conn, CHARACTER_ID)
    assert got.approved_by == "Dũng" and got.wardrobes == ["w1"]


# ---------------------------------------------------------------- gene trong tập đã duyệt (mục 9.4, 13.3)


def test_CHAR_05_check_genes_valid_returns_empty(tmp_path: Path) -> None:
    bible, _ = make(tmp_path)
    assert check_genes(bible, genes()) == []


@pytest.mark.parametrize(
    "key,bad",
    [
        ("scene_id", "s_la"),
        ("pose_id", "p_la"),
        ("wardrobe_id", "w_la"),
        ("motion_id", "m_la"),
        ("camera_id", "c_la"),
    ],
)
def test_CHAR_05_check_genes_reports_each_violation(tmp_path: Path, key: str, bad: str) -> None:
    bible, _ = make(tmp_path)
    violations = check_genes(bible, genes(**{key: bad}))
    assert len(violations) == 1 and bad in violations[0]


def test_CHAR_05_check_genes_reports_all_violations(tmp_path: Path) -> None:
    bible, _ = make(tmp_path)
    out = check_genes(bible, genes(pose_id="x1", wardrobe_id="x2"))
    assert len(out) == 2


def test_CHAR_05_check_genes_typed_as_list(tmp_path: Path) -> None:
    bible, _ = make(tmp_path)
    assert isinstance(check_genes(bible, genes()), list)
