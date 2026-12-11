"""Kiểm tra cấu hình Colab (`qwen3.5:9b`), `push_to_drive.py`, `colab_inspect.ipynb`, và `Makefile`."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from push_to_drive import find_latest_bundle, main as push_main, push_bundle  # noqa: E402
from src.models.config import load_models_config  # noqa: E402


def test_colab_models_yaml_valid_and_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    colab_cfg = load_models_config(ROOT / "configs" / "models.colab.yaml")
    assert colab_cfg.tasks["L2"].model == "local_text_9b"
    assert colab_cfg.tasks["V3"].model == "local_text_9b"
    assert colab_cfg.models["local_text_9b"].model == "qwen3.5:9b"

    monkeypatch.setenv("SVF_MODELS_CONFIG", "configs/models.colab.yaml")
    loaded = load_models_config()
    assert loaded.tasks["L2"].model == "local_text_9b"


def test_push_to_drive_picks_latest_and_copies_to_wsl_mount(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bundles = tmp_path / "bundles"
    bundles.mkdir()
    (bundles / "colab_2026-12-10.zip").write_bytes(b"old")
    newest = bundles / "colab_2026-12-12.zip"
    newest.write_bytes(b"new")

    assert find_latest_bundle(bundles) == newest

    monkeypatch.setattr("push_to_drive.has_rclone_remote", lambda remote: False)
    mount = tmp_path / "gdrive_mount"
    mount.mkdir()
    method, dest = push_bundle(newest, drive_dir="suongvideo", mount=mount)
    assert method == "wsl_drive"
    assert Path(dest).read_bytes() == b"new"
    assert Path(dest).parent.name == "suongvideo"


def test_push_to_drive_optional_when_unconfigured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    bundles = tmp_path / "bundles"
    bundles.mkdir()
    z = bundles / "colab_2026-12-12.zip"
    z.write_bytes(b"data")

    monkeypatch.setattr("push_to_drive.has_rclone_remote", lambda remote: False)
    monkeypatch.setattr("push_to_drive.find_wsl_drive_folder", lambda *a, **kw: None)

    assert push_main(["--zip", str(z)]) == 2
    assert push_main(["--zip", str(z), "--optional"]) == 0


def test_colab_notebook_is_valid_nbformat() -> None:
    nb_path = ROOT / "notebooks" / "colab_inspect.ipynb"
    data = json.loads(nb_path.read_text(encoding="utf-8"))
    assert data["nbformat"] == 4
    joined = "\n".join("".join(c["source"]) for c in data["cells"])
    assert "configs/models.colab.yaml" in joined
    assert "/content/drive/MyDrive/suongvideo" in joined
    assert "prepare_colab_bundle.py" in joined
    assert "make" in joined and "inspect" in joined


def test_prepare_bundle_handles_uploaded_folder_without_db(tmp_path: Path) -> None:
    from prepare_colab_bundle import prepare_bundle
    from src.core.db import open_db

    drive = tmp_path / "drive" / "suongvideo"
    old_day = drive / "2026-12-10"
    new_day = drive / "2026-12-12"
    (old_day / "7691607546951421191").mkdir(parents=True)
    (old_day / "7691607546951421191" / "7691607546951421191.mp4").write_bytes(b"old")
    (drive / "inspected" / "2026-12-13").mkdir(parents=True)  # bỏ qua thư mục kết quả
    new_day.mkdir(parents=True)
    (new_day / "7691614911352343815.mp4").write_bytes(b"mp4data")

    work = tmp_path / "work"
    info = prepare_bundle(drive, work)
    assert info["date"] == "2026-12-12"
    assert info["source_kind"] == "folder"
    assert info["video_count"] == 1
    assert (Path(str(info["cache_dir"])) / "7691614911352343815" / "7691614911352343815.mp4").is_file()

    conn = open_db(str(info["db_path"]))
    try:
        row = conn.execute(
            "SELECT download_status FROM discovered_videos WHERE video_id = ?",
            ("7691614911352343815",),
        ).fetchone()
        assert row is not None and row["download_status"] == "fetched"
    finally:
        conn.close()


def test_prepare_bundle_prefers_batches_and_skips_empty_zip(tmp_path: Path) -> None:
    import zipfile
    from prepare_colab_bundle import prepare_bundle

    drive = tmp_path / "drive" / "suongvideo"
    drive.mkdir(parents=True)
    # Zip cũ rỗng ở thư mục gốc -> bỏ qua
    with zipfile.ZipFile(drive / "colab_2026-12-12.zip", "w") as zf:
        zf.writestr("cache/", "")

    batches = drive / "batches"
    batches.mkdir()
    with zipfile.ZipFile(batches / "colab_2026-12-12.zip", "w") as zf:
        zf.writestr("cache/", "")  # zip rỗng trong batches cũng bỏ qua

    with zipfile.ZipFile(batches / "colab_2026-12-11.zip", "w") as zf:
        zf.writestr("7710975887725825300.mp4", b"video-bytes")

    info = prepare_bundle(drive, tmp_path / "work")
    assert info["date"] == "2026-12-11"
    assert info["source_kind"] == "zip"
    assert info["video_count"] == 1
    assert (Path(str(info["cache_dir"])) / "7710975887725825300" / "7710975887725825300.mp4").is_file()


def test_windows_ps1_has_utf8_bom() -> None:
    raw = (ROOT / "scripts" / "colab_windows.ps1").read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf"), "PowerShell 5.1 cần UTF-8 BOM cho tiếng Việt"


def test_makefile_colab_push_and_models_config_parse() -> None:
    for cmd in (
        ["make", "-n", "colab-push"],
        ["make", "-n", "colab-download", "20", "MODELS_CONFIG=configs/models.colab.yaml"],
    ):
        res = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=False)
        assert res.returncode == 0, f"{cmd} failed: {res.stderr}"
