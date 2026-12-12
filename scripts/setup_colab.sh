#!/usr/bin/env bash
# Cài môi trường chạy `make inspect` trên Google Colab (Ubuntu + GPU NVIDIA).
# Chạy trong thư mục repo trên Colab:  bash scripts/setup_colab.sh
set -euo pipefail

export PATH="$HOME/.local/bin:$PATH"
export SVF_MODELS_CONFIG="${SVF_MODELS_CONFIG:-configs/models.colab.yaml}"
OLLAMA_MODEL="${COLAB_OLLAMA_MODEL:-qwen3.5:9b}"

echo "== 1. Kiểm tra GPU & cài gói hệ thống (ffmpeg, zstd, pciutils)"
nvidia-smi --query-gpu=name,memory.total --format=csv,noheader || echo "Chưa thấy GPU (sẽ chạy CPU)."
apt-get update -qq
apt-get install -y -qq ffmpeg zstd pciutils >/dev/null

echo "== 2. Cài uv"
if ! command -v uv >/dev/null 2>&1; then
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi
uv --version

echo "== 3. Cài và khởi động Ollama"
if ! command -v ollama >/dev/null 2>&1; then
  curl -fsSL https://ollama.com/install.sh | sh
fi
if ! curl -sf http://localhost:11434/api/tags >/dev/null 2>&1; then
  nohup ollama serve >/tmp/ollama.log 2>&1 &
  for _ in $(seq 1 30); do
    if curl -sf http://localhost:11434/api/tags >/dev/null 2>&1; then
      break
    fi
    sleep 1
  done
fi
ollama pull "$OLLAMA_MODEL"

echo "== 4. Tải model PhoWhisper (S1) và Vietnamese_Embedding (E1)"
uv run --with huggingface_hub python scripts/download_models.py

echo "== 5. Đồng bộ thư viện Python cho inspect"
uv sync
if ! ldconfig -p 2>/dev/null | grep -q "libcublas.so.12"; then
  uv pip install --python .venv/bin/python faster-whisper demucs nvidia-cublas-cu12 nvidia-cudnn-cu12
else
  uv pip install --python .venv/bin/python faster-whisper demucs
fi

echo "== 6. Kiểm tra models check ($SVF_MODELS_CONFIG)"
uv run python -X utf8 -m src.orchestrator models check
