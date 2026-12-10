#!/usr/bin/env bash
# Cài phần chạy trong WSL2 (Ubuntu): công cụ hệ thống, uv, model embedding/ASR, kiểm môi trường.
# Chạy từ thư mục repo trong WSL:  bash scripts/setup_wsl.sh
set -euo pipefail

echo "== 1. Gói hệ thống (cần mật khẩu sudo)"
sudo apt-get update
sudo apt-get install -y ffmpeg sqlite3 git python3 python3-pip python3-venv curl

echo "== 2. uv (quản lý Python và thư viện)"
if ! command -v uv >/dev/null 2>&1; then
  python3 -m pip install --user --break-system-packages uv || python3 -m pip install --user uv
  export PATH="$HOME/.local/bin:$PATH"
fi
uv --version

echo "== 3. Claude Code"
if ! command -v claude >/dev/null 2>&1; then
  read -r -p "Cài Claude Code bằng trình cài chính thức (curl -fsSL https://claude.ai/install.sh | bash)? (y/N) " ans
  if [ "${ans:-n}" = "y" ]; then
    curl -fsSL https://claude.ai/install.sh | bash
    export PATH="$HOME/.local/bin:$PATH"
  fi
fi
command -v claude >/dev/null 2>&1 && claude --version || echo "Chưa có Claude Code."

echo "== 3a. yt-dlp (tải video tham khảo, nguồn D7 – đặc tả 5.3; chỉ chạy qua lệnh reference fetch của dự án)"
if ! command -v yt-dlp >/dev/null 2>&1; then uv tool install yt-dlp || true; fi
command -v yt-dlp >/dev/null 2>&1 && yt-dlp --version || echo "Chưa có yt-dlp."

echo "== 3b. File .env"
if [ ! -f .env ]; then cp .env.example .env; echo "Đã tạo .env từ .env.example (chưa có khóa nào)."; fi

echo "== 4. Model embedding và ASR (≈ 3 GB)"
read -r -p "Tải ngay Vietnamese_Embedding và PhoWhisper-small? (y/N) " ans
if [ "${ans:-n}" = "y" ]; then
  uv run --with huggingface_hub python scripts/download_models.py
fi

echo "== 5. Kiểm môi trường"
python3 scripts/check_env.py || true

cat <<'MSG'

Tiếp theo:
- Mở Claude Code trong ~/svf bằng lệnh: claude  (đăng nhập bằng gói Claude của bạn lần đầu).
- Không đặt biến ANTHROPIC_API_KEY trong shell: Claude Code sẽ tính phí API thay vì gói.
- Trong Claude Code, chạy /status để chắc đang dùng gói đăng ký.
MSG
