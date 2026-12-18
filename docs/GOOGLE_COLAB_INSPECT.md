# Tải video trên máy, tự đẩy Drive `suongvideo` và chạy `make inspect` trên Google Colab (L4 Pro / T4 Free)

Dùng quy trình này khi máy cục bộ / máy ảo không chạy được CUDA:
- **Colab Pro L4 (24 GB VRAM)** hoặc **A100**: tự dùng [configs/models.colab-l4.yaml](../configs/models.colab-l4.yaml) (**`qwen3.5:27b`** + `PhoWhisper-large`).
- **Colab Free T4 (16 GB VRAM)**: tự dùng [configs/models.colab.yaml](../configs/models.colab.yaml) (**`qwen3.5:9b`** + `PhoWhisper-small`).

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
  Đăng nhập Google Drive for Desktop trên Windows (thường gắn thành ổ `G:\My Drive`, trong WSL là `/mnt/g/My Drive`). [push_to_drive.py](../scripts/push_to_drive.py) tự dò `/mnt/*/My Drive/suongvideo/batches` (hoặc trên Windows tự dò `D:\`–`Z:\`).

---

## Phần 2: Trên máy của bạn (hằng ngày)

Chọn **1 trong 3 cách** đưa video ngày mới vào thư mục **`suongvideo/batches`** trên Google Drive:

- **Cách 1 — Kéo thả / tải folder trực tiếp lên Google Drive:**
  Đặt thư mục theo ngày `suongvideo/batches/2026-12-12/` trên Google Drive và upload các file `.mp4` vào đó (dạng `<video_id>/<video_id>.mp4` hoặc `<video_id>.mp4` phẳng, không cần `factory.db` cũng được).
- **Cách 2 — Đóng gói & tự đẩy bằng `make` (Ubuntu / WSL):**
  1. Đặt file CSV FastMoss hôm nay vào `data/input/YYYY-MM-DD/` (tạo nhanh bằng `make new-day`).
  2. Chạy:
     ```bash
     make colab-download 20
     ```
     Lệnh này tải 20 video vào gói riêng `data/colab_bundles/<YYYY-MM-DD>/` (**dùng chung `data/factory.db`** để giữ trần 200 video/ngày; bản sao DB được đóng kèm trong gói), nén thành `data/colab_bundles/colab_<YYYY-MM-DD>.zip`, và tự đẩy lên `suongvideo/batches` trên Drive (nếu đã cấu hình Cách A hoặc B).
- **Cách 3 — Trên Windows (bấm đúp file `.bat`, mặc định 100 video/ngày):**
  1. Đặt file CSV FastMoss hôm nay vào `data\input\YYYY-MM-DD\`.
  2. Bấm đúp **[TAI_100_VIDEO_DRIVE.bat](../TAI_100_VIDEO_DRIVE.bat)** (hoặc chạy `.\TAI_100_VIDEO_DRIVE.bat 20` nếu muốn đổi số lượng). File sẽ tự kiểm tra `uv`, tự nhận/khởi động Google Drive for Desktop (hoặc hướng dẫn cài `rclone`), tải tối đa 100 video (dùng `data\factory.db` chung để tránh tải trùng ngày cũ), nén `colab_<ngày>.zip` và đẩy thẳng lên `suongvideo/batches` trên Drive.

---

## Phần 3: Trên Google Colab (1 lần bấm Run all)

1. Mở [Google Colab](https://colab.research.google.com/) → **File → Open notebook → GitHub** → nhập `tend2246/suongvideo` → mở [notebooks/colab_inspect.ipynb](../notebooks/colab_inspect.ipynb).
   *(Hoặc mở trực tiếp qua URL: `https://colab.research.google.com/github/tend2246/suongvideo/blob/main/notebooks/colab_inspect.ipynb`)*
2. Chọn **Runtime → Change runtime type → L4 GPU** (Colab Pro) hoặc **T4 GPU**.
3. Bấm **Runtime → Run all**. Notebook sẽ tự động:
   - Cài môi trường GPU qua [setup_colab.sh](../scripts/setup_colab.sh) (tự chọn `qwen3.5:27b` + `PhoWhisper-large` cho L4, hoặc `qwen3.5:9b` + `PhoWhisper-small` cho T4, kèm `demucs` tách nhạc nền).
   - Mount Google Drive và **tự tìm gói ngày mới nhất có video** trong `MyDrive/suongvideo/batches/` (hoặc fallback `MyDrive/suongvideo/`), copy sang `/content/colab_bundle/` (không bao giờ xóa file gốc trên Drive).
   - Chạy `make inspect` (mặc định **`PHASE=1`**: tách lời khỏi nhạc nền bằng Demucs -> `S1` tách câu ngắn -> Agent lọc chính tả & xuất `.srt` -> `L2` phân tích storytelling text-only, **bỏ qua V3**, **giữ nguyên file `.mp4`**; dùng `PHASE=2` khi cần bóc tách khung hình; Phase 2 xóa `.mp4` sau khi phân tích xong).
   - Chạy `make trend-analyze` để lọc trùng kịch bản và tổng hợp báo cáo xu hướng toàn lô.
   - Chạy `make trend-scripts` để sinh **10 kịch bản khác nhau** kèm file `.srt` sẵn cho TTS (kiểm tra anti-copy).
   - Hiển thị báo cáo xu hướng, 10 kịch bản mới & báo cáo inspect ngay trong notebook và lưu ngược lại vào Google Drive:
     - `MyDrive/suongvideo/inspected/<YYYY-MM-DD>/factory.db`
     - `MyDrive/suongvideo/inspected/<YYYY-MM-DD>/inspect_report.md`
     - `MyDrive/suongvideo/inspected/<YYYY-MM-DD>/trend_report.md` & `trend_report.json`
     - `MyDrive/suongvideo/inspected/<YYYY-MM-DD>/scripts_10.md`, `scripts_10.json` & `scripts_srt/KB01.srt`…`KB10.srt`
     - `MyDrive/suongvideo/inspected/<YYYY-MM-DD>/srt/<video_id>.srt` (phụ đề gốc đã lọc chính tả)
