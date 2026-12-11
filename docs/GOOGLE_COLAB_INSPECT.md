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

1. Đặt file CSV FastMoss hôm nay vào `data/input/YYYY-MM-DD/` (tạo nhanh bằng `make new-day`).
2. Chạy:
   ```bash
   make colab-download 20
   ```
   Lệnh này tự động:
   - Tải 20 video vào gói riêng `data/colab_bundles/<YYYY-MM-DD>/` (**không chạm `data/factory.db` chính**).
   - Nén thành `data/colab_bundles/colab_<YYYY-MM-DD>.zip`.
   - Tự đẩy file `.zip` lên thư mục **`suongvideo`** trên Google Drive (nếu đã cấu hình Cách A hoặc B; nếu chưa thì dùng `make colab-push` sau khi cài, hoặc upload thủ công).

---

## Phần 3: Trên Google Colab (1 lần bấm Run all)

1. Mở [Google Colab](https://colab.research.google.com/) → **File → Open notebook → GitHub** → nhập `tend2246/suongvideo` → mở [notebooks/colab_inspect.ipynb](../notebooks/colab_inspect.ipynb).
   *(Hoặc mở trực tiếp qua URL: `https://colab.research.google.com/github/tend2246/suongvideo/blob/main/notebooks/colab_inspect.ipynb`)*
2. Chọn **Runtime → Change runtime type → T4 GPU**.
3. Bấm **Runtime → Run all**. Notebook sẽ tự động:
   - Cài môi trường GPU qua [setup_colab.sh](../scripts/setup_colab.sh) và kéo **`qwen3.5:9b`** (`SVF_MODELS_CONFIG=configs/models.colab.yaml`).
   - Mount Google Drive và **tự tìm `colab_YYYY-MM-DD.zip` ngày mới nhất** trong `MyDrive/suongvideo/`.
   - Giải nén và chạy `make inspect` (`S1` PhoWhisper + `V3`/`L2` Qwen3.5 9B + dọn MP4 tạm).
   - Hiển thị báo cáo inspect ngay trong notebook và lưu ngược lại vào Google Drive:
     - `MyDrive/suongvideo/inspected/<YYYY-MM-DD>/factory.db`
     - `MyDrive/suongvideo/inspected/<YYYY-MM-DD>/inspect_report.md`
