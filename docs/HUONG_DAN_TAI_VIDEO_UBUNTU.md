# Tải video TikTok từ CSV trên Linux (Ubuntu)

> Dùng Windows PowerShell? Xem [hướng dẫn cho Windows](../README.md).

Bạn cần **Terminal (Bash), `uv` và kết nối Internet**. Có thể tải video tham khảo mà không cần mở Codex, Claude Code, Ollama, FastMoss hoặc đăng nhập TikTok. Không cần chạy `scripts/setup_wsl.sh` nếu chỉ tải video.

- **Đã có dự án trên máy** — mở Terminal trong thư mục `suongvideo` (hoặc `cd` vào thư mục dự án). Bắt đầu ở [bước 2](#buoc-2).
- **Dùng máy mới** — làm từ bước 1.
- **Đã biết cách chạy** — [xem lệnh tải hằng ngày](#hang-ngay) hoặc [tra lỗi](#xu-ly-loi).

Khi tải thật, [videodl](https://github.com/CharlesPikachu/videodl) gửi URL công khai tới dịch vụ SnapWC và dùng phiên khách tạm thời. Chỉ dùng URL bạn được phép chia sẻ. Dự án lưu video để tham khảo. Hãy kiểm tra [giấy phép PolyForm Noncommercial của videodl](https://github.com/CharlesPikachu/videodl/blob/master/LICENSE) trước khi dùng cho mục đích thương mại.

### 1. Chuẩn bị trên máy mới

Mở **Terminal** (`Ctrl+Alt+T` trên Ubuntu Desktop, hoặc terminal Ubuntu trong WSL / SSH). Sao chép từng khối lệnh, dán vào Terminal rồi nhấn Enter. Kiểm tra hai công cụ trước:

```bash
git --version
uv --version
```

Nếu lệnh nào báo `command not found`, chỉ chạy phần cài công cụ còn thiếu:

```bash
# Nếu thiếu git (hoặc curl):
sudo apt update && sudo apt install -y git curl

# Nếu thiếu uv (khuyên dùng bộ cài chính thức để tránh lỗi Python hệ thống trên Ubuntu):
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Sau khi cài `uv`, đóng và mở lại Terminal (hoặc nạp lại biến `PATH`) rồi kiểm tra phiên bản lần nữa:

```bash
source "$HOME/.local/bin/env" 2>/dev/null || export PATH="$HOME/.local/bin:$PATH"
git --version
uv --version
```

Xem thêm hướng dẫn chính thức của [uv](https://docs.astral.sh/uv/getting-started/installation/) nếu cần cài theo cách khác. Nếu đã có thư mục dự án, bỏ qua lệnh clone bên dưới.

```bash
cd "$HOME"
git clone https://github.com/tend2246/suongvideo.git
cd suongvideo
```

Nếu GitHub yêu cầu đăng nhập, dùng tài khoản (hoặc Personal Access Token / SSH key) có quyền đọc repo. Nếu đã tải file ZIP, giải nén (`unzip suongvideo-main.zip`) rồi mở Terminal trong thư mục chứa `pyproject.toml`.

<a id="buoc-2"></a>
### 2. Kiểm tra thư mục và cài bộ tải

Trên máy đã cài theo bước 1, mỗi lần mở Terminal mới có thể quay lại dự án bằng lệnh sau. Nếu đang ở sẵn trong thư mục dự án, bỏ qua dòng này.

```bash
cd "$HOME/suongvideo"
```

Kiểm tra hai file bắt buộc. Cả hai dòng phải in `OK`.

```bash
test -f pyproject.toml && echo "OK: pyproject.toml" || echo "THIẾU: pyproject.toml"
test -f data/input/pilot_videos_fastmoss.csv && echo "OK: pilot_videos_fastmoss.csv" || echo "THIẾU: pilot_videos_fastmoss.csv"
```

Lần đầu, chạy lệnh sau để `uv` tự chuẩn bị Python tương thích, cài thư viện vào `.venv` và in trợ giúp. Chờ đến khi thấy `--input-csv` và `--live`. Bạn không cần tự kích hoạt `.venv`, không cần cài `pip` toàn hệ thống hay clone thêm repo `videodl`.

```bash
uv run --extra videodl python -X utf8 -m src.orchestrator reference fetch --help
```

### 3. Chọn danh sách video

**Cách A — dùng 100 URL có sẵn.** File [pilot_videos_fastmoss.csv](../data/input/pilot_videos_fastmoss.csv) đã có cột `tiktok_url`. Lệnh `python3` bên dưới chỉ hiển thị 5 dòng đầu (tránh bị lệch cột do dấu phẩy hoặc xuống dòng trong phần mô tả video):

```bash
python3 -c "
import csv
with open('data/input/pilot_videos_fastmoss.csv', encoding='utf-8-sig', newline='') as f:
    for i, r in enumerate(csv.DictReader(f)):
        if i >= 5:
            break
        print(r['video_id'], r['tiktok_url'])
"
```

**Cách B — dùng URL của bạn.** Tạo file `data/input/videos.csv` trực tiếp trong Terminal (một URL mỗi dòng, giữ nguyên dòng đầu `tiktok_url`, kể cả khi chỉ tải một video):

```bash
cat <<'EOF' > data/input/videos.csv
tiktok_url
https://www.tiktok.com/@tonychungne/video/7691614911352343815
https://www.tiktok.com/@anhminh_99/video/7709839204116925716
EOF
```

Hoặc mở sửa bằng trình soạn thảo `nano data/input/videos.csv` (nhấn `Ctrl+O` rồi `Enter` để lưu, `Ctrl+X` để thoát). Kiểm tra lại 5 dòng đầu:

```bash
python3 -c "
import csv
with open('data/input/videos.csv', encoding='utf-8-sig', newline='') as f:
    for i, r in enumerate(csv.DictReader(f)):
        if i >= 5:
            break
        print(r['tiktok_url'])
"
```

- Link từ điện thoại dạng `vt.tiktok.com/...` hoặc `vm.tiktok.com/...` cần mở trong trình duyệt. Sau khi chuyển trang, sao chép URL đầy đủ dạng `https://www.tiktok.com/@ten/video/123...`. Phần sau dấu `?` được tự động bỏ.
- Nếu xuất từ LibreOffice Calc hoặc Excel, chọn định dạng **Text CSV (.csv)** / **CSV UTF-8 (Comma delimited)**, dấu phân cách là dấu phẩy (`,`). Chỉ cần cột `tiktok_url`. Nếu thêm `video_id` hoặc `product_id`, đặt định dạng cột là **Text** trước khi dán để giữ đủ 19 chữ số. Nếu có `video_id`, giá trị phải khớp số trong URL.
- File trong `data/input` có thể được Git theo dõi. Đừng đưa danh sách riêng tư lên GitHub.

<a id="hang-ngay"></a>
### 4. Xem trước rồi tải thật

**Chọn một trong hai nhóm lệnh dưới đây.** Chạy dòng xem trước trước, kiểm tra số lượng và URL. Khi đúng danh sách, chạy dòng có `--live`. Muốn thử một video, đổi `--top 20` thành `--top 1` ở cả hai dòng.

**A. Danh sách có sẵn** — để trống đường dẫn sau `--input-csv`.

```bash
uv run --extra videodl python -X utf8 -m src.orchestrator reference fetch --input-csv --top 20
```

Sau khi kiểm tra danh sách, chạy lệnh tải thật:

```bash
uv run --extra videodl python -X utf8 -m src.orchestrator reference fetch --input-csv --top 20 --live
```

**B. Danh sách của bạn** — ghi rõ đường dẫn sau `--input-csv`. Nếu tên file có khoảng trắng, giữ dấu ngoặc kép.

```bash
uv run --extra videodl python -X utf8 -m src.orchestrator reference fetch --input-csv "data/input/videos.csv" --top 20
```

Sau khi kiểm tra danh sách, chạy lệnh tải thật:

```bash
uv run --extra videodl python -X utf8 -m src.orchestrator reference fetch --input-csv "data/input/videos.csv" --top 20 --live
```

**C. Tải hằng ngày từ thư mục theo ngày (`make download n`).** Nếu mỗi ngày bạn xuất/import CSV từ FastMoss vào thư mục riêng `data/input/YYYY-MM-DD/` (ví dụ `data/input/2026-12-12/videos.csv`), có thể dùng [Makefile](../Makefile) để tự động chọn thư mục ngày mới nhất:

```bash
# 1. Tạo thư mục cho ngày hôm nay (data/input/YYYY-MM-DD/) rồi chép file CSV FastMoss vào đó:
make new-day

# 2. Kiểm tra thư mục ngày mới nhất và file CSV được chọn:
make latest

# 3. Xem trước n video (không tải):
make preview 20

# 4. Tải thật n video từ ngày mới nhất (mặc định 10 nếu bỏ n):
make download 20
```

> Lưu ý: cần gói `make` (`sudo apt install -y make` nếu chưa có). Nếu một ngày có nhiều file CSV chứa cột `tiktok_url`, lệnh tự gộp vào file tạm `data/.daily_merged.csv` (bỏ qua file sản phẩm không có cột `tiktok_url`). Có thể truyền thêm `DATE=2026-12-11` hoặc `PRODUCT=<product_id>` ở cuối lệnh.

**Thời gian chờ.** Cấu hình mặc định giãn cách ít nhất 15 giây giữa hai lần bắt đầu tải. Lô đủ 20 URL cần tối thiểu 4 phút 45 giây, cộng thời gian hoàn tất video cuối. Giữ cửa sổ Terminal mở đến khi thấy báo cáo (nếu chạy qua SSH, nên mở trong `tmux` hoặc `screen` để tránh đứt kết nối). Nhấn **Ctrl+C** nếu cần dừng sớm.

**Cách chọn URL.** Chương trình đọc theo thứ tự CSV, bỏ ID trùng, bỏ video đã tải hoặc bị chặn và cho phép thử lại video lỗi. `--top 20` chọn tối đa 20 URL đủ điều kiện, không đảm bảo 20 file thành công. Mặc định là 10 nếu bỏ `--top`. Cả hai nhóm lệnh dùng chung lịch sử trong `data/factory.db`.

**Muốn chỉ làm việc với 20 dòng đầu, kể cả khi chạy lại?** Tạo một CSV riêng bằng lệnh dưới đây. Lệnh tạo file mới và dừng lại không ghi đè nếu file đã tồn tại. Sau đó dùng nhóm B với đường dẫn `"data/input/mau20.csv"`. Cách này tránh lấy thêm dòng 21 trở đi khi một số video đã có trong lịch sử.

```bash
python3 -c "
import csv, pathlib
out = pathlib.Path('data/input/mau20.csv')
if out.exists():
    raise SystemExit('Đã tồn tại data/input/mau20.csv, không ghi đè.')
with open('data/input/pilot_videos_fastmoss.csv', encoding='utf-8-sig', newline='') as fi, \
     out.open('w', encoding='utf-8', newline='') as fo:
    w = csv.writer(fo)
    w.writerow(['tiktok_url'])
    for i, r in enumerate(csv.DictReader(fi)):
        if i >= 20:
            break
        w.writerow([r['tiktok_url']])
print('Đã tạo:', out)
"
```

### 5. Tìm video và đọc kết quả

Mỗi video tải thành công nằm trong một thư mục riêng, ví dụ `data/reference_cache/7691614911352343815/7691614911352343815.mp4`. Mở thư mục (trên Ubuntu Desktop) hoặc liệt kê các file mới nhất bằng Bash:

```bash
# Nếu dùng Ubuntu Desktop có giao diện:
xdg-open ./data/reference_cache

# Liệt kê tối đa 20 file MP4 mới nhất (chạy được trên Desktop, Server và WSL):
find ./data/reference_cache -type f -name '*.mp4' -printf '%TY-%Tm-%Td %TH:%TM:%TS %s %p\n' | sort -r | head -n 20
```

Thư mục có thể chứa kết quả nhiều lần chạy. Dùng bảng tổng kết cuối lệnh để biết kết quả **riêng lần vừa chạy**. Các số trong ngoặc vuông là ID video.

| Dòng kết quả | Ý nghĩa và việc cần làm |
|---|---|
| `fetched` | Tải thành công. Tìm thư mục có tên trùng ID. |
| `failed` | Tải lỗi. Mở URL gốc kiểm tra video còn xem được không. Có thể thử lại với CSV chỉ chứa các URL lỗi. |
| `blocked` | Dịch vụ yêu cầu xác minh hoặc trả HTTP 403/429. Lô đã dừng. Chuyển video này sang xử lý thủ công. |
| `not_attempted` | Các ID chưa được thử vì lô dừng sớm. |
| `skipped_daily_cap` | Đã đạt giới hạn ngày. Chờ sang ngày mới theo UTC. |
| `operator_queue` | Các ID cần kiểm tra thủ công. Có thể trùng với `failed` hoặc `blocked`, không cộng thêm vào tổng. |

Theo [cấu hình hiện tại](../configs/discovery_sources.yaml), bộ tải dừng sau 3 lỗi liên tiếp hoặc ngay khi bị chặn. Giới hạn là 200 video tải thành công mỗi ngày theo UTC trong cùng cơ sở dữ liệu.

> **Lưu ý về file tạm.** Bước phân tích thật có thể xóa video sau khi phân tích. Lệnh `reference purge` xóa file trong thư mục cache ngay cả khi không có `--live`. Xóa hoặc di chuyển MP4 bằng tay không đặt lại trạng thái trong cơ sở dữ liệu.

### 5a. Inspect nội dung từng video (`make inspect`)

Sau khi tải xong video vào `data/reference_cache/`, dùng lệnh sau để tự động phân tích nội dung từng video (**lời thoại S1 → mô tả cảnh V3 → cấu trúc & storyboard J8a/L2**, `PHASE=1` mặc định giữ file `.mp4` cho Phase 2; `PHASE=2` xóa file sau khi phân tích xong theo D-014) và xuất báo cáo dễ đọc:

```bash
# 1. Xem kế hoạch inspect (không chạy model, không xóa MP4):
make inspect-plan

# 2. Chạy inspect thật và in + lưu báo cáo vào data/inspect_reports/latest.md:
make inspect

# 3. Xem lại báo cáo từ data/factory.db mà không chạy lại model:
make inspect-report
```

**Điều kiện để chạy `make inspect` trên máy mới:**
- Đã cài `ffmpeg` và `ffprobe`: `sudo apt update && sudo apt install -y ffmpeg`
- Đã bật **Ollama** và kéo model `qwen3.5:4b` (`ollama pull qwen3.5:4b`)
- Đã tải model ASR/Embedding về `models/`: `uv run --with huggingface_hub python scripts/download_models.py`
- Kiểm tra nhanh bằng `uv run python -X utf8 -m src.orchestrator models check`. Nếu thiếu điều kiện nào, `make inspect` sẽ dừng trước khi chạy và **không xóa file MP4**.

**Kết quả inspect gồm những gì?** Toàn bộ dữ liệu được lưu trong `data/factory.db` và xuất ra `data/inspect_reports/latest.md` (kèm bản theo ngày `data/inspect_reports/YYYY-MM-DD.md`):
- Lời thoại từng đoạn có mốc giây (`S1` – PhoWhisper)
- Điểm `a5`, `a6`, `c2` và mô tả từng cảnh quay (`V3` – Qwen3.5)
- `hook_type`, `format`, `kieu_loi`, `cta_type`, kịch bản `hook / body / proof / cta`, `storyboard` chi tiết và `claims` (`J8a` / `L2`)

<a id="xu-ly-loi"></a>
### 6. Xử lý lỗi thường gặp

| Hiện tượng | Cách xử lý |
|---|---|
| `uv: command not found` | Đóng và mở lại Terminal, hoặc chạy `export PATH="$HOME/.local/bin:$PATH"`. |
| `Import-Csv: command not found` hoặc `Select-Object: command not found` | Bạn đang chạy lệnh PowerShell của Windows trong Bash. Dùng các lệnh `python3` / Bash trong tài liệu này. |
| `No module named src` hoặc `THIẾU: pyproject.toml` | `cd` vào đúng thư mục chứa cả `src`, `data` và `pyproject.toml`. |
| `unrecognized arguments: --input-csv` | Kiểm tra đúng repo. Nếu đã clone bằng Git và không có thay đổi riêng, chạy `git pull --ff-only`, rồi chạy lại bước 2. |
| `No such file` hoặc thiếu cột `tiktok_url` | Chạy `ls -la data/input`. Linux phân biệt hoa/thường (`Videos.csv` khác `videos.csv`) và dùng dấu `/` (không dùng `\`). Kiểm tra dòng tiêu đề, dấu phẩy và mã hóa UTF-8. |
| URL không hợp lệ hoặc ID không khớp | Dùng URL đầy đủ. Nếu không cần lọc sản phẩm, tạo lại CSV một cột như cách B để tránh lỗi làm tròn ID. |
| Chỉ in URL, không có MP4 | Kiểm tra dòng cuối. Nếu có `"Chế độ thử"`, chạy lại với `--live`. |
| `0 video sẽ tải` | Kiểm tra lịch sử, cột URL và bộ lọc sản phẩm. Đổi tên CSV không làm mới lịch sử. |
| Chữ tiếng Việt bị lỗi hoặc `UnicodeEncodeError` | Giữ `-X utf8` ngay sau `python`. Nếu terminal/SSH tối giản chưa bật UTF-8, chạy thêm `export LANG=C.UTF-8 LC_ALL=C.UTF-8`. |
| Tải lỗi giữa chừng | Nếu không bị chặn, xem trước lại cùng CSV rồi kiểm tra danh sách trước khi chạy thật. Không xóa `factory.db` để thử lại. Nếu lỗi mạng/proxy môi trường, thử `unset http_proxy https_proxy HTTP_PROXY HTTPS_PROXY`. |

### 7. Tùy chọn khi cần

- **Lọc sản phẩm** — thêm `--product 1737346155651237176` vào lệnh dùng CSV có cột `product_id`. Lệnh vẫn giữ thứ tự CSV.
- **Chọn nơi lưu** — thêm `--cache-dir "$HOME/VideoThamKhao"`. Nếu phân tích sau đó, dùng lại cùng đường dẫn. Đổi nơi lưu không đổi lịch sử.
- **Dùng danh sách đã nhập vào cơ sở dữ liệu** — bỏ `--input-csv`, thêm `--video-id 7691614911352343815 --downloader videodl`. ID phải có trong `discovered_videos`. Không kết hợp `--video-id` với `--input-csv`.
- **Dùng yt-dlp ngay từ đầu** — thay `--extra videodl` bằng `--extra reference` và thêm `--downloader yt-dlp`. Đây là bộ tải mặc định khi chọn video từ cơ sở dữ liệu.

**Tham khảo kết quả thử ngày 12/12/2026 (trên bộ 20 URL đầu của CSV mẫu).** SnapWC tải được 19 MP4; FFprobe xác nhận cả 19 file có hình và tiếng; dòng dữ liệu thứ 4 (ID `7703587829573635334`) báo lỗi tải. Kết quả thực tế phụ thuộc vào tình trạng video và dịch vụ tại thời điểm chạy.
