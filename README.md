# Smart Video Factory v3.6 – bộ khởi tạo cho Claude Code

Thư mục này là repo khởi đầu: đặc tả, cấu hình, quy tắc, skill, hook, subagent, task và script chuẩn bị. Claude Code xây phần code trong `src/` theo các task ở `docs/tasks/`.

## Tải video tham khảo từ data/input

Chạy ở thư mục gốc với [uv](https://docs.astral.sh/uv/). Lệnh đầu xem trước tối đa 20 URL trong
`data/input/pilot_videos_fastmoss.csv`. Lệnh sau tải thật cùng danh sách nếu trạng thái trong DB chưa đổi.

```powershell
uv run --extra videodl python -X utf8 -m src.orchestrator reference fetch --input-csv --top 20
uv run --extra videodl python -X utf8 -m src.orchestrator reference fetch --input-csv --top 20 --live
```

- Có thể chỉ định `--input-csv data/input/videos.csv`. Dùng CSV UTF-8 với cột `tiktok_url` chứa URL đầy đủ
  dạng `https://www.tiktok.com/@tacgia/video/123`. Cột `video_id` nếu có phải khớp URL.
  Thêm `--product 1737346155651237176` để lọc theo cột `product_id`.
- Mỗi ID chỉ tải một lần trong lô, theo thứ tự CSV. `--top` đếm các video chưa tải hoặc tải lỗi,
  bỏ qua các video đã tải và các video bị chặn. Trạng thái và SHA-256 lưu trong SQLite.
  File ở `data/reference_cache/<video_id>/<video_id>.mp4`, chỉ dùng tham khảo và xóa sau phân tích.
  Lô dừng khi gặp CAPTCHA, HTTP 403 hoặc 429. Xem danh sách `operator_queue` trong kết quả.
- Chế độ CSV dùng [videodl](https://github.com/CharlesPikachu/videodl) (gói `videofetch`),
  gửi URL công khai tới SnapWC và sử dụng phiên khách tạm thời của SnapWC. Không cần tài khoản TikTok.
  Kiểm tra [giấy phép PolyForm Noncommercial](https://github.com/CharlesPikachu/videodl/blob/master/LICENSE)
  trước khi dùng cho mục đích thương mại.
- Lệnh lấy video từ DB vẫn mặc định dùng yt-dlp. Thêm `--downloader videodl` để chọn SnapWC.
  Muốn dùng yt-dlp với CSV, thay `--extra videodl` bằng `--extra reference` và thêm `--downloader yt-dlp`.

**Kết quả thử ngày 12/12/2026.** Trong 20 URL đầu của CSV mẫu, SnapWC tải được 19 MP4.
FFprobe xác nhận cả 19 file có hình và tiếng. Dòng dữ liệu thứ 4 (ID `7703587829573635334`)
báo lỗi tải. Kết quả có thể thay đổi theo tình trạng video và dịch vụ SnapWC.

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

## Làm theo thứ tự

### 0. Đổi tên `claude_config` thành `.claude`

Công cụ từ xa không được phép ghi vào thư mục `.claude` trên máy bạn, nên hook, subagent, skill và `settings.json` đang nằm ở `claude_config/`. Hook là code Python sẽ chạy trên máy mỗi khi Claude Code dùng công cụ: đọc qua `claude_config/hooks/` trước, rồi đổi tên:

```powershell
cd $env:USERPROFILE\Desktop\video
Rename-Item claude_config .claude
```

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

### 2. GitHub

`CAI_DAT.bat` (bước 1) đã chép thư mục này vào WSL thành `~/svf`, vì thư mục trên Desktop chạy chậm khi truy cập từ WSL. Sau đó, trong Ubuntu:

```bash
cd ~/svf
git init && git add . && git commit -m "Khởi tạo bộ tài nguyên v3.6"
# tạo repo riêng tư trên GitHub rồi: git remote add origin <url> && git push -u origin main
```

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
