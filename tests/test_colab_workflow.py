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
    assert "make" in joined and "inspect" in joined


def test_makefile_colab_push_and_models_config_parse() -> None:
    for cmd in (
        ["make", "-n", "colab-push"],
        ["make", "-n", "colab-download", "20", "MODELS_CONFIG=configs/models.colab.yaml"],
    ):
        res = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=False)
        assert res.returncode == 0, f"{cmd} failed: {res.stderr}"
