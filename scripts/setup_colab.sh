#!/usr/bin/env bash
# Cài môi trường chạy `make inspect` trên Google Colab (tự nhận T4 16GB hoặc L4 24GB / A100).
# Chạy trong thư mục repo trên Colab:  bash scripts/setup_colab.sh
set -euo pipefail

export PATH="$HOME/.local/bin:$PATH"

echo "== 1. Kiểm tra GPU & chọn cấu hình model phù hợp VRAM"
VRAM_MB="$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits 2>/dev/null | head -n1 | tr -dc '0-9' || true)"
VRAM_MB="${VRAM_MB:-0}"
nvidia-smi --query-gpu=name,memory.total --format=csv,noheader || echo "Chưa thấy GPU (sẽ chạy CPU)."

if [ -z "${SVF_MODELS_CONFIG:-}" ] || [ "${SVF_MODELS_CONFIG:-}" = "auto" ]; then
  if [ "$VRAM_MB" -ge 20000 ]; then
    export SVF_MODELS_CONFIG="configs/models.colab-l4.yaml"
  else
    export SVF_MODELS_CONFIG="configs/models.colab.yaml"
  fi
fi

if [ -z "${COLAB_OLLAMA_MODEL:-}" ]; then
  if [ "$SVF_MODELS_CONFIG" = "configs/models.colab-l4.yaml" ]; then
    OLLAMA_MODEL="qwen3.5:27b"
  else
    OLLAMA_MODEL="qwen3.5:9b"
  fi
else
  OLLAMA_MODEL="$COLAB_OLLAMA_MODEL"
fi

echo "Cấu hình: SVF_MODELS_CONFIG=$SVF_MODELS_CONFIG | Ollama=$OLLAMA_MODEL | VRAM=${VRAM_MB} MiB"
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
DL_ARGS=()
if [ "$SVF_MODELS_CONFIG" = "configs/models.colab-l4.yaml" ] || [ "${COLAB_WHISPER_LARGE:-0}" = "1" ]; then
  DL_ARGS+=(--large)
fi
uv run --with huggingface_hub python scripts/download_models.py "${DL_ARGS[@]}"

echo "== 5. Đồng bộ thư viện Python cho inspect"
uv sync
if ! ldconfig -p 2>/dev/null | grep -q "libcublas.so.12"; then
  uv pip install --python .venv/bin/python faster-whisper demucs nvidia-cublas-cu12 nvidia-cudnn-cu12
else
  uv pip install --python .venv/bin/python faster-whisper demucs
fi

echo "== 6. Kiểm tra models check ($SVF_MODELS_CONFIG)"
uv run python -X utf8 -m src.orchestrator models check
