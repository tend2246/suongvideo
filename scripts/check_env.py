"""Kiểm môi trường cho Smart Video Factory v3.6. Chạy trong WSL2: python3 scripts/check_env.py

Kiểm: Python, FFmpeg, SQLite, Git, uv, Node, Claude Code, FastMoss CLI, GPU, Ollama và model, thư mục model
embedding/ASR, biến SVF_* trong .env (chỉ báo có/không, không in giá trị), biến ANTHROPIC_API_KEY.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OK, WARN, FAIL = "ĐẠT", "CHÚ Ý", "THIẾU"
rows: list[tuple[str, str, str]] = []


def add(item: str, status: str, note: str = "") -> None:
    rows.append((item, status, note))


def version(cmd: list[str]) -> str | None:
    if not shutil.which(cmd[0]):
        return None
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
        return (out.stdout or out.stderr).strip().splitlines()[0][:80]
    except Exception:
        return None


def main() -> None:
    py = sys.version_info
    add("Python ≥ 3.11", OK if py >= (3, 11) else FAIL, sys.version.split()[0])
    for name, cmd, required in [
        ("FFmpeg", ["ffmpeg", "-version"], True),
        ("ffprobe", ["ffprobe", "-version"], True),
        ("SQLite", ["sqlite3", "--version"], True),
        ("Git", ["git", "--version"], True),
        ("uv", ["uv", "--version"], True),
        ("Node.js", ["node", "--version"], False),
        ("Claude Code", ["claude", "--version"], True),
        ("FastMoss CLI", ["fastmoss", "--version"], False),
        ("yt-dlp (D7)", ["yt-dlp", "--version"], False),
        ("GPU (nvidia-smi)", ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"], False),
    ]:
        v = version(cmd)
        add(name, OK if v else (FAIL if required else WARN), v or "không thấy")

    base = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434")
    try:
        with urllib.request.urlopen(base + "/api/tags", timeout=5) as r:
            tags = [m.get("name", "") for m in json.load(r).get("models", [])]
        add("Ollama", OK, base)
        for model in ["qwen3.5:4b", "qwen3.5:9b"]:
            present = any(t == model or t.startswith(model + "-") for t in tags)
            add(f"Model {model}", OK if present else (FAIL if model.endswith("4b") else WARN),
                "đã kéo" if present else f"chạy: ollama pull {model}")
    except Exception as e:
        add("Ollama", FAIL, f"không gọi được {base} ({e.__class__.__name__}); kiểm Ollama đang chạy và WSL networkingMode=mirrored")

    for label, path in [("Embedding Vietnamese_Embedding", ROOT / "models/embedding/Vietnamese_Embedding"),
                        ("ASR PhoWhisper-small", ROOT / "models/asr/PhoWhisper-small")]:
        add(label, OK if path.exists() and any(path.iterdir()) else WARN,
            str(path.relative_to(ROOT)) if path.exists() else "chạy: python3 scripts/download_models.py")

    env_file = ROOT / ".env"
    if env_file.exists():
        keys = {}
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                keys[k.strip()] = bool(v.split("#")[0].strip())
        filled = [k for k, v in keys.items() if k.startswith("SVF_") and v]
        add(".env", OK, f"biến SVF_ đã điền: {filled or 'chưa có (chỉ cần khi gán API)'}")
        if "ANTHROPIC_API_KEY" in keys:
            add("ANTHROPIC_API_KEY trong .env", FAIL, "đổi tên thành SVF_ANTHROPIC_API_KEY")
    else:
        add(".env", WARN, "chưa có; sao .env.example thành .env")
    if os.environ.get("ANTHROPIC_API_KEY"):
        add("Biến môi trường ANTHROPIC_API_KEY", FAIL, "đang đặt: Claude Code sẽ tính phí API thay vì gói; xóa biến này")
    else:
        add("Biến môi trường ANTHROPIC_API_KEY", OK, "không đặt")

    width = max(len(r[0]) for r in rows)
    for item, status, note in rows:
        print(f"{item:<{width}}  {status:<6}  {note}")
    if any(s == FAIL for _, s, _ in rows):
        sys.exit(1)


if __name__ == "__main__":
    main()
