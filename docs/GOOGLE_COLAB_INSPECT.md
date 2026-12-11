# Tải video trên máy, tự đẩy Drive `suongvideo` và chạy `make inspect` trên Google Colab (T4 GPU)

Dùng quy trình này khi máy cục bộ / máy ảo không chạy được CUDA. Trên **Colab T4 Free (16 GB VRAM)**, hệ thống tự dùng [configs/models.colab.yaml](../configs/models.colab.yaml) (**`qwen3.5:9b`** + `PhoWhisper-small`).

---

## Phần 1: Thiết lập tự động đẩy lên Google Drive (1 lần duy nhất)

Chọn **1 trong 2 cách** dưới đây để `make colab-download` / `make colab-push` tự đẩy file `.zip` vào thư mục **`suongvideo`** trên Google Drive:

- **Cách A — Dùng `rclone` (khuyên dùng trên Ubuntu / WSL2):**
  ```bash
  sudo apt update && sudo apt install -y rclone
  rclone config
  ```
  Trong `rclone config`: chọn `n` (New remote) → đặt tên **`gdrive`** → chọn **`drive`** (Google Drive) → Enter qua các bước mặc định → đăng nhập tài khoản Google. Kiểm tra lại: `rclone lsd gdrive:`.

- **Cách B — Dùng Google Drive for Desktop trên Windows (nếu chạy WSL2):**
  Đăng nhập Google Drive for Desktop trên Windows (thường gắn thành ổ `G:\My Drive`, trong WSL là `/mnt/g/My Drive`). Tạo sẵn thư mục `suongvideo` trong `My Drive`. [push_to_drive.py](../scripts/push_to_drive.py) tự dò `/mnt/*/My Drive/suongvideo` (hoặc truyền `DRIVE_MOUNT="/mnt/g/My Drive"`).

---

## Phần 2: Trên máy của bạn (hằng ngày)

Chọn **1 trong 2 cách** đưa video ngày mới vào thư mục **`suongvideo`** trên Google Drive:

- **Cách 1 — Kéo thả / tải folder trực tiếp lên Google Drive:**
  Tạo thư mục theo ngày `suongvideo/2026-12-12/` trên Google Drive và upload toàn bộ các file `.mp4` vào đó (có thể giữ dạng `<video_id>/<video_id>.mp4` hoặc `<video_id>.mp4` phẳng, kèm `factory.db` nếu có hoặc **không cần `factory.db`**).
- **Cách 2 — Đóng gói & tự đẩy bằng `make` (Ubuntu / WSL):**
  1. Đặt file CSV FastMoss hôm nay vào `data/input/YYYY-MM-DD/` (tạo nhanh bằng `make new-day`).
  2. Chạy:
     ```bash
     make colab-download 20
     ```
     Lệnh này tải 20 video vào gói riêng `data/colab_bundles/<YYYY-MM-DD>/` (**không chạm `data/factory.db` chính**), nén thành `data/colab_bundles/colab_<YYYY-MM-DD>.zip`, và tự đẩy lên thư mục `suongvideo` trên Drive (nếu đã cấu hình Cách A hoặc B).
- **Cách 3 — Trên Windows (bấm đúp file `.bat`, mặc định 100 video/ngày):**
  1. Đặt file CSV FastMoss hôm nay vào `data\input\YYYY-MM-DD\`.
  2. Bấm đúp **[TAI_100_VIDEO_DRIVE.bat](../TAI_100_VIDEO_DRIVE.bat)** (hoặc chạy `.\TAI_100_VIDEO_DRIVE.bat 20` nếu muốn đổi số lượng). File sẽ tự kiểm tra `uv`, tự nhận/khởi động Google Drive for Desktop (hoặc hướng dẫn cài `rclone`), tải tối đa 100 video (dùng `data\factory.db` chung để tránh tải trùng ngày cũ), nén `colab_<ngày>.zip` và đẩy thẳng lên `suongvideo` trên Drive.

---

## Phần 3: Trên Google Colab (1 lần bấm Run all)

1. Mở [Google Colab](https://colab.research.google.com/) → **File → Open notebook → GitHub** → nhập `tend2246/suongvideo` → mở [notebooks/colab_inspect.ipynb](../notebooks/colab_inspect.ipynb).
   *(Hoặc mở trực tiếp qua URL: `https://colab.research.google.com/github/tend2246/suongvideo/blob/main/notebooks/colab_inspect.ipynb`)*
2. Chọn **Runtime → Change runtime type → T4 GPU**.
3. Bấm **Runtime → Run all**. Notebook sẽ tự động:
   - Cài môi trường GPU qua [setup_colab.sh](../scripts/setup_colab.sh) và kéo **`qwen3.5:9b`** (`SVF_MODELS_CONFIG=configs/models.colab.yaml`).
   - Mount Google Drive và **tự tìm thư mục ngày `YYYY-MM-DD/` hoặc file `colab_YYYY-MM-DD.zip` mới nhất** trong `MyDrive/suongvideo/` (copy sang `/content/colab_bundle/` để không bao giờ xóa file gốc trên Drive).
   - Chạy `make inspect` (`S1` PhoWhisper + `V3`/`L2` Qwen3.5 9B, giữ nguyên file `.mp4`).
   - Hiển thị báo cáo inspect ngay trong notebook và lưu ngược lại vào Google Drive:
     - `MyDrive/suongvideo/inspected/<YYYY-MM-DD>/factory.db`
     - `MyDrive/suongvideo/inspected/<YYYY-MM-DD>/inspect_report.md`
