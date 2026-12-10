"""Tải model embedding và ASR về thư mục models/ (không commit). Chạy trong WSL2:

    uv run --with huggingface_hub python scripts/download_models.py
    # hoặc: pip install huggingface_hub && python3 scripts/download_models.py

Model:
- AITeamVN/Vietnamese_Embedding (tác vụ E1, đặc tả mục 11.9) – tinh chỉnh từ BGE-M3 (vài GB).
- qbsmlabs/PhoWhisper-small (tác vụ S1) – PhoWhisper bản CTranslate2 cho faster-whisper.
  Thêm --large để tải kiendt/PhoWhisper-large-ct2 (≈ 3 GB) khi WER của bản small không đạt.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODELS = [
    ("AITeamVN/Vietnamese_Embedding", ROOT / "models/embedding/Vietnamese_Embedding"),
    ("qbsmlabs/PhoWhisper-small", ROOT / "models/asr/PhoWhisper-small"),
]
LARGE = ("kiendt/PhoWhisper-large-ct2", ROOT / "models/asr/PhoWhisper-large")


def main() -> None:
    try:
        from huggingface_hub import snapshot_download
    except ImportError:
        sys.exit("Thiếu huggingface_hub. Chạy: uv run --with huggingface_hub python scripts/download_models.py")
    targets = MODELS + ([LARGE] if "--large" in sys.argv else [])
    for repo, dest in targets:
        dest.mkdir(parents=True, exist_ok=True)
        print(f"Tải {repo} → {dest.relative_to(ROOT)}")
        snapshot_download(repo_id=repo, local_dir=str(dest))
    print("Xong. Ghi tên và revision model vào configs/models.yaml (trường digest) nếu cần khóa phiên bản.")


if __name__ == "__main__":
    main()
