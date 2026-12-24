# Smart Video Factory v3.6

**T17 · Dựng hàng loạt từ ZIP Xưởng Dựng**. Kéo một ZIP hoặc cả thư mục ZIP vào [T17.cmd](T17.cmd), chọn một mẫu rồi xác nhận nguồn cho từng gói chưa có hồ sơ. Mở `summary.json` để xem gói nào đã có bản dựng và gói nào cần sửa. [Hướng dẫn Windows, lệnh chạy tự động và kiểm tra đầu ra](docs/tasks/T17.md#zip).

**T17 · 32 template video dọc chạy offline**. Kéo MP4 vào [T17.cmd](T17.cmd), nhập `1` để dựng theo mẫu AERO hoặc `1,4,10` để so sánh AERO, Noel và ánh sáng bar. Công cụ lưu kết quả vào thư mục mới dưới `data/runs/t17`. Khi chọn nhiều mẫu, mở `index.html` trong thư mục kết quả.

[Hướng dẫn từng bước và danh mục 32 mẫu](docs/design/t17/templates.md) · [Cài FFmpeg và kiểm tra bản dựng](docs/tasks/T17.md#chay-thu) · [Tùy chỉnh mẫu](configs/effects_templates.yaml)

## Tải video TikTok từ CSV trên Windows

Bạn cần **PowerShell, uv và kết nối Internet**. Có thể tải video tham khảo mà không cần mở Codex, Claude Code, WSL, Ollama, FastMoss hoặc đăng nhập TikTok. Không cần chạy `CAI_DAT.bat` nếu chỉ tải video.

- **Đã có dự án trên máy** — mở thư mục `suongvideo` trong File Explorer, gõ `powershell` vào thanh địa chỉ và nhấn Enter. Bắt đầu ở [bước 2](#buoc-2).
- **Dùng máy mới** — làm từ bước 1.
- **Đã biết cách chạy** — [xem lệnh tải hằng ngày](#hang-ngay) hoặc [tra lỗi](#xu-ly-loi).

Khi tải thật, [videodl](https://github.com/CharlesPikachu/videodl) gửi URL công khai tới dịch vụ SnapWC và dùng phiên khách tạm thời. Chỉ dùng URL bạn được phép chia sẻ. Dự án lưu video để tham khảo. Hãy kiểm tra [giấy phép PolyForm Noncommercial của videodl](https://github.com/CharlesPikachu/videodl/blob/master/LICENSE) trước khi dùng cho mục đích thương mại.

### 1. Chuẩn bị trên máy mới

Mở **Start → PowerShell**. Sao chép từng khối lệnh, dán vào PowerShell rồi nhấn Enter. Kiểm tra hai công cụ trước.

```powershell
git --version
uv --version
```

Nếu lệnh nào báo `not recognized`, chỉ chạy dòng cài công cụ còn thiếu. Sau khi cài, đóng và mở lại PowerShell rồi kiểm tra phiên bản lần nữa.

```powershell
winget install --id Git.Git -e
winget install --id astral-sh.uv -e
```

Nếu máy thiếu `winget`, xem hướng dẫn cài [Git cho Windows](https://git-scm.com/download/win) và [uv](https://docs.astral.sh/uv/getting-started/installation/). Nếu đã có thư mục dự án, bỏ qua lệnh clone.

```powershell
New-Item -ItemType Directory -Force "$HOME\affiliate" | Out-Null
Set-Location "$HOME\affiliate"
git clone https://github.com/tend2246/suongvideo.git
Set-Location .\suongvideo
```

Nếu GitHub yêu cầu đăng nhập, dùng tài khoản có quyền đọc repo. Nếu đã tải ZIP, giải nén rồi mở PowerShell trong thư mục chứa `pyproject.toml`.

<a id="buoc-2"></a>
### 2. Kiểm tra thư mục và cài bộ tải

Trên máy đã cài theo bước 1, mỗi lần mở PowerShell mới có thể quay lại dự án bằng lệnh sau. Nếu đã mở PowerShell ngay trong thư mục dự án, bỏ qua dòng này.

```powershell
Set-Location "$HOME\affiliate\suongvideo"
```

Kiểm tra hai file. Cả hai dòng phải trả về `True`.

```powershell
Test-Path .\pyproject.toml
Test-Path .\data\input\pilot_videos_fastmoss.csv
```

Lần đầu, chạy lệnh sau để uv chuẩn bị Python, cài thư viện vào `.venv` và in trợ giúp. Chờ đến khi thấy `--input-csv` và `--live`. Bạn không cần tự kích hoạt môi trường Python hay clone thêm repo videodl.

```powershell
uv run --extra videodl python -X utf8 -m src.orchestrator reference fetch --help
```

### 3. Chọn danh sách video

**Cách A — dùng 100 URL có sẵn.** File [pilot_videos_fastmoss.csv](data/input/pilot_videos_fastmoss.csv) đã có cột `tiktok_url`. Lệnh này chỉ hiển thị 5 dòng đầu.

```powershell
Import-Csv .\data\input\pilot_videos_fastmoss.csv | Select-Object -First 5 video_id,tiktok_url
```

**Cách B — dùng URL của bạn.** Mở Notepad, dán mẫu bên dưới rồi thay các đường dẫn bằng link của bạn. Một URL mỗi dòng. Giữ nguyên dòng đầu, kể cả khi chỉ tải một video.

```csv
tiktok_url
https://www.tiktok.com/@tonychungne/video/7691614911352343815
https://www.tiktok.com/@anhminh_99/video/7709839204116925716
```

Chọn **File → Save As**, mở thư mục `data\input` của dự án, đặt tên `videos.csv`, chọn **All files** và **UTF-8**. Kiểm tra bằng lệnh sau.

```powershell
Import-Csv .\data\input\videos.csv | Select-Object -First 5 tiktok_url
```

- Link từ điện thoại dạng `vt.tiktok.com/...` hoặc `vm.tiktok.com/...` cần mở trong trình duyệt. Sau khi chuyển trang, sao chép URL đầy đủ dạng `https://www.tiktok.com/@ten/video/123...`. Phần sau dấu `?` được tự động bỏ.
- Nếu dùng Excel, chọn **CSV UTF-8 (Comma delimited)**. Chỉ cần cột `tiktok_url`. Nếu thêm `video_id` hoặc `product_id`, đặt định dạng **Text** trước khi dán để Excel giữ đủ 19 chữ số. Nếu có `video_id`, giá trị phải khớp số trong URL.
- File trong `data/input` có thể được Git theo dõi. Đừng đưa danh sách riêng tư lên GitHub.

<a id="hang-ngay"></a>
### 4. Xem trước rồi tải thật

**Chọn một trong hai nhóm lệnh dưới đây.** Chạy dòng xem trước trước, kiểm tra số lượng và URL. Khi đúng danh sách, chạy dòng có `--live`. Muốn thử một video, đổi `--top 20` thành `--top 1` ở cả hai dòng.

**A. Danh sách có sẵn** — để trống đường dẫn sau `--input-csv`.

```powershell
uv run --extra videodl python -X utf8 -m src.orchestrator reference fetch --input-csv --top 20
```

Sau khi kiểm tra danh sách, chạy lệnh tải thật.

```powershell
uv run --extra videodl python -X utf8 -m src.orchestrator reference fetch --input-csv --top 20 --live
```

**B. Danh sách của bạn** — ghi rõ đường dẫn sau `--input-csv`. Nếu tên file có khoảng trắng, giữ dấu ngoặc kép.

```powershell
uv run --extra videodl python -X utf8 -m src.orchestrator reference fetch --input-csv "data/input/videos.csv" --top 20
```

Sau khi kiểm tra danh sách, chạy lệnh tải thật.

```powershell
uv run --extra videodl python -X utf8 -m src.orchestrator reference fetch --input-csv "data/input/videos.csv" --top 20 --live
```

**Thời gian chờ.** Cấu hình mặc định giãn cách ít nhất 15 giây giữa hai lần bắt đầu tải. Lô đủ 20 URL cần tối thiểu 4 phút 45 giây, cộng thời gian hoàn tất video cuối. Giữ cửa sổ mở đến khi thấy báo cáo. Nhấn **Ctrl+C** nếu cần dừng sớm.

**Cách chọn URL.** Chương trình đọc theo thứ tự CSV, bỏ ID trùng, bỏ video đã tải hoặc bị chặn và cho phép thử lại video lỗi. `--top 20` chọn tối đa 20 URL đủ điều kiện, không đảm bảo 20 file thành công. Mặc định là 10 nếu bỏ `--top`. Cả hai nhóm lệnh dùng chung lịch sử trong `data/factory.db`.

**Muốn chỉ làm việc với 20 dòng đầu, kể cả khi chạy lại?** Tạo một CSV riêng bằng lệnh dưới đây. Lệnh tạo file mới và không ghi đè nếu file đã tồn tại. Sau đó dùng nhóm B với đường dẫn `data/input/mau20.csv`. Cách này tránh lấy thêm dòng 21 trở đi khi một số video đã có trong lịch sử.

```powershell
Import-Csv .\data\input\pilot_videos_fastmoss.csv -Encoding UTF8 | Select-Object -First 20 tiktok_url | Export-Csv .\data\input\mau20.csv -NoTypeInformation -Encoding UTF8 -NoClobber
```

### 5. Tìm video và đọc kết quả

Mỗi video tải thành công nằm trong một thư mục riêng, ví dụ `data\reference_cache\7691614911352343815\7691614911352343815.mp4`. Mở thư mục hoặc liệt kê các file mới nhất bằng PowerShell.

```powershell
Invoke-Item .\data\reference_cache
Get-ChildItem .\data\reference_cache -Recurse -Filter *.mp4 | Sort-Object LastWriteTime -Descending | Select-Object -First 20 LastWriteTime,Length,FullName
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

Theo [cấu hình hiện tại](configs/discovery_sources.yaml), bộ tải dừng sau 3 lỗi liên tiếp hoặc ngay khi bị chặn. Giới hạn là 200 video tải thành công mỗi ngày theo UTC trong cùng cơ sở dữ liệu.

> **Lưu ý về file tạm.** Bước phân tích thật có thể xóa video sau khi phân tích. Lệnh `reference purge` xóa file trong thư mục cache ngay cả khi không có `--live`. Xóa hoặc di chuyển MP4 bằng tay không đặt lại trạng thái trong cơ sở dữ liệu.

<a id="xu-ly-loi"></a>
### 6. Xử lý lỗi thường gặp

| Hiện tượng | Cách xử lý |
|---|---|
| `No module named src` hoặc `Test-Path` trả về `False` | Mở lại PowerShell trong thư mục chứa cả `src`, `data` và `pyproject.toml`. |
| `unrecognized arguments: --input-csv` | Kiểm tra đúng repo. Nếu đã clone bằng Git và không có thay đổi riêng, chạy `git pull --ff-only`, rồi chạy lại bước 2. |
| `No such file` hoặc thiếu cột `tiktok_url` | Chạy `Get-ChildItem .\data\input`. Kiểm tra đuôi `.csv.txt`, dòng tiêu đề, dấu phẩy và mã hóa UTF-8. |
| URL không hợp lệ hoặc ID không khớp | Dùng URL đầy đủ. Nếu không cần lọc sản phẩm, tạo lại CSV một cột như cách B để tránh lỗi làm tròn ID. |
| Chỉ in URL, không có MP4 | Kiểm tra dòng cuối. Nếu có “Chế độ thử”, chạy lại với `--live`. |
| `0 video sẽ tải` | Kiểm tra lịch sử, cột URL và bộ lọc sản phẩm. Đổi tên CSV không làm mới lịch sử. |
| Chữ tiếng Việt bị lỗi | Giữ `-X utf8` ngay sau `python` như lệnh mẫu. |
| Tải lỗi giữa chừng | Nếu không bị chặn, xem trước lại cùng CSV rồi kiểm tra danh sách trước khi chạy thật. Không xóa `factory.db` để thử lại. |

### 7. Tùy chọn khi cần

- **Lọc sản phẩm** — thêm `--product 1737346155651237176` vào lệnh dùng CSV có cột `product_id`. Lệnh vẫn giữ thứ tự CSV.
- **Chọn nơi lưu** — thêm `--cache-dir "D:\VideoThamKhao"`. Nếu phân tích sau đó, dùng lại cùng đường dẫn. Đổi nơi lưu không đổi lịch sử.
- **Dùng danh sách đã nhập vào cơ sở dữ liệu** — bỏ `--input-csv`, thêm `--video-id 7691614911352343815 --downloader videodl`. ID phải có trong `discovered_videos`. Không kết hợp `--video-id` với `--input-csv`.
- **Dùng yt-dlp ngay từ đầu** — thay `--extra videodl` bằng `--extra reference` và thêm `--downloader yt-dlp`. Đây là bộ tải mặc định khi chọn video từ cơ sở dữ liệu.

**Kết quả thử ngày 12/12/2026.** Trong 20 URL đầu của CSV mẫu, SnapWC tải được 19 MP4. FFprobe xác nhận cả 19 file có hình và tiếng. Dòng dữ liệu thứ 4 (ID `7703587829573635334`) báo lỗi tải. Kết quả phụ thuộc vào tình trạng video và dịch vụ.

---

## Tài liệu cho người phát triển toàn bộ hệ thống

Các phần bên dưới dành cho việc cài đặt và phát triển hệ thống sản xuất video. Nếu chỉ tải video tham khảo, bạn có thể dừng ở đây.

## Có gì trong thư mục

| Đường dẫn | Nội dung |
|---|---|
| `CLAUDE.md` | Quy tắc Claude Code đọc ở mọi phiên |
| `docs/spec/tiktok_smart_video_factory_v3_6.md` | Đặc tả chốt (bản v3.4, v3.5 ở `archive/`) |
| `docs/decisions.md` | Quyết định đã chốt D-001…D-020, câu hỏi mở Q-001…Q-010 |
| `docs/BUILD_PROMPT.md`, `docs/progress.md` | Prompt giao Claude Code build cả dự án; bảng tiến độ Claude tự cập nhật |
| `data/input/` | Đầu vào pilot sò lạnh: 1 sản phẩm gắn giỏ (K50/K51/K52), 100 video tham khảo (`PILOT_SOLANH.md`) |
| `docs/tasks/` | 15 task T0–T12 (thêm T1b, T2b), mỗi file là lời giao việc dán thẳng vào Claude Code |
| `docs/source/` | Bản ghi buổi thảo luận với chuyên gia, đặc tả hành trình v1 |
| `.claude/settings.json`, `.claude/hooks/` | 6 hook: chặn sửa đặc tả/fixtures/.env, chặn Claude tự tải TikTok ngoài lệnh `reference fetch`, chặn lệnh xóa nguy hiểm, quét khóa khi commit, ruff sau khi sửa, pytest trước khi kết thúc |
| `.claude/agents/` | Subagent `spec-checker`, `compliance-reviewer`, `test-writer` |
| `.claude/skills/` | 14 skill: `spec`, `model-gateway`, `fastmoss-adapter`, `reference-media`, `compliance-gates`, `evaluation-scoring`, `blueprint-1to1`, `vi-tts-subtitle`, `ffmpeg-render`, `pipeline-b-image`, `cost-guard`, `publishing-queue`, `gmvmax-import`, `pilot-run` |
| `configs/` | `models.yaml` (model local mặc định, ô API để trống), `discovery_sources.yaml`, `production_cost.yaml`, `budget.yaml`, `channels.yaml`, `team.yaml`, `category_profiles/_template.yaml` |
| `templates/storyboard_template.json` | Mẫu storyboard cho người vận hành |
| `tests/fixtures/`, `tests/golden/` | Chỗ đặt dữ liệu thật và bộ dữ liệu chuẩn; README ghi cần gì |
| `prompts/` | Quy ước prompt của Model Gateway |
| `scripts/` | Cài đặt Windows/WSL, tải model, kiểm môi trường, thử FastMoss 3 ngày |

## Cài đặt hệ thống đầy đủ

### 1. Cài môi trường: bấm đúp `CAI_DAT.bat`

File này tự kiểm tra và chỉ cài phần còn thiếu, chạy lại bao nhiêu lần cũng được:

1. Git, Node.js LTS, Python 3.12, Ollama (qua winget).
2. Kéo model `qwen3.5:4b` (hỏi thêm `qwen3.5:9b`).
3. FastMoss CLI.
4. WSL2 + Ubuntu (hỏi trước; cần bấm đồng ý quyền admin, có thể phải khởi động lại; lần đầu mở Ubuntu bạn tự tạo tên và mật khẩu).
5. Bật WSL mirrored networking.
6. Chép repo vào WSL thành `~/svf`, chạy `scripts/setup_wsl.sh` trong Ubuntu: FFmpeg, SQLite, uv, Claude Code, Vietnamese_Embedding, PhoWhisper (hỏi mật khẩu sudo).
7. `fastmoss login` (bạn tự nhập khóa).

Cuối cùng in bảng tổng kết. Không đặt biến `ANTHROPIC_API_KEY`; trong Claude Code gõ `/status` để chắc đang dùng gói. Kiểm lại bất cứ lúc nào: `python3 scripts/check_env.py` trong WSL.

### 2. Kiểm tra bản sao dự án trong WSL

Trong Ubuntu, chạy `cd ~/svf` rồi `git status`. Nếu thư mục đã là bản clone của repo, giữ nguyên cấu hình Git hiện có.

### 3. Thử FastMoss 3 ngày

Làm theo `scripts/fastmoss_trial/README.md`. Đợt 1 đã chạy ngày 10/12/2026 qua connector FastMoss trong claude.ai: báo cáo ở `scripts/fastmoss_trial/out/2026-12-10/report.md`, kết luận ở D-015…D-017, phản hồi thô ở `tests/fixtures/fastmoss/`. Cũng ngày đó đã lấy dữ liệu pilot sò lạnh (D-018, D-019): 1 sản phẩm gắn giỏ, 100 video tham khảo từ 7 sản phẩm, xem `data/input/PILOT_SOLANH.md`. Hai đợt còn lại dùng khi cần thêm sản phẩm hoặc làm mới số liệu.

### 4. Điền đầu vào

| Mã | File | Ai |
|---|---|---|
| B1, B4 | `data/input/pilot_products.csv` | Đã điền K50/K51/K52 (D-019); còn `has_footage`, `shop_owned` = `no` (Q-010) |
| B2 | `configs/channels.yaml` | Chuyên gia cấp kênh |
| B3 | `configs/category_profiles/<category_id>.yaml` (`ads.roi_target`) | Đã có `990728.yaml`; chuyên gia nhập `ads.roi_target` |
| B5 | `configs/team.yaml` | Bạn |
| B6 | `configs/budget.yaml` | Bạn |
| D2 | `tests/fixtures/storyboard/` (3–5 storyboard theo mẫu) | Người vận hành |
| D3, D4 | `tests/fixtures/gmvmax/`, `tests/fixtures/creative_hub/` | Xuất từ Ads Manager, Seller Center |
| D5 | `data/products/<product_id>/` (ảnh listing, thông số, claim có nguồn) | Bạn |
| D6–D9 | `assets/` (footage, nhân vật, giọng, font) | Bạn |
| D11 | `tests/fixtures/golden_videos/` | Chuyên gia |
| Golden | `tests/golden/<mã tác vụ>/` | Bạn, theo `tests/golden/README.md` |

Trả lời các câu hỏi mở Q-001…Q-010 trong `docs/decisions.md` trước task mà nó chặn.

### 5. Giao việc cho Claude Code

```bash
cd ~/svf && claude
```

Dán **Prompt 1** trong `docs/BUILD_PROMPT.md` ở phiên đầu, **Prompt 2** ở mỗi phiên sau. Claude tự làm lần lượt T0 → T12 (gồm T1b, T2b): plan mode, viết test trước rồi code, chạy `spec-checker` và `compliance-reviewer`, mở PR và merge khi CI xanh, ghi tiến độ vào `docs/progress.md`. Claude dừng và hỏi khi gặp câu hỏi mở, thiếu dữ liệu, cần gọi API thật hoặc cần sửa file được bảo vệ. Bạn đọc PR bất cứ lúc nào; muốn tự duyệt từng PR thì đổi bước 7 của Prompt 1 thành "chờ tôi merge".

### 6. Chạy pilot

Khi T12 xong: gọi `/pilot-run` trong Claude Code hoặc dán **Prompt 3** trong `docs/BUILD_PROMPT.md`. Chạy khô 1 sản phẩm, chạy thật 1 sản phẩm, xem tận mắt 10 video đầu, rồi mới chạy cả lô.

## Mở khóa file được bảo vệ

Hook chặn Claude sửa `docs/spec/`, `tests/fixtures/`, `tests/golden/`, `.env`. Khi bạn muốn Claude cập nhật các file này (ví dụ tạo `tests/fixtures/model_responses/` ở T1b): `SVF_ALLOW_PROTECTED=1 claude`.

## Chi phí pilot dự kiến (đặc tả mục 22.14)

- Pipeline A: 0đ nếu dữ liệu FastMoss lấy trong bản thử; ≈ 514.000đ nếu phải mua Basic trả tháng.
- Pipeline B (B-ảnh): thêm ≈ 359.000đ tiền ảnh AI.
- Model chạy local: 0đ. TTS Chirp 3: HD trong mức miễn phí: 0đ.
