# Smart Video Factory v3.6

Hệ thống lấy video đang bán tốt trên TikTok Shop, đánh giá, dựng blueprint, sản xuất và đưa video gắn giỏ lên kênh. Giai đoạn hiện tại: pilot 100 video (đặc tả mục 23.1).

## Nguồn sự thật
- Đặc tả: docs/spec/tiktok_smart_video_factory_v3_6.md. Đọc đúng mục trước khi code một module; mục lục kèm số dòng ở skill `spec`.
- Quyết định đã chốt và câu hỏi mở: @docs/decisions.md
- Việc đang giao: docs/tasks/<mã task>.md
- Tên trường, nhãn, enum, công thức giữ đúng như đặc tả, kể cả tên tiếng Việt không dấu.
- Đặc tả mơ hồ hoặc mâu thuẫn: dừng, hỏi, ghi câu trả lời vào docs/decisions.md. Không tự quyết.

## Lệnh
- Cài: uv sync (hoặc pip install -e .[dev])
- Test: pytest -q
- Lint/format: ruff check . && ruff format .
- Kiểu: mypy src
- Kiểm môi trường: python scripts/check_env.py
- Model: python -m src.orchestrator models check
- Pilot: python -m src.orchestrator pipeline run --product-url ... --dry-run

## Quy tắc bất biến
- Không viết bot tìm kiếm hay duyệt TikTok, không đăng nhập, không xoay IP, không vượt CAPTCHA, không giả lập thao tác app/web.
- Video tham khảo chỉ tải qua src/discovery/reference_fetcher.py theo mục 5.3: URL đã có trong discovered_videos, giãn cách 15 giây, tối đa 200 video/ngày, bị chặn thì dừng; xóa file ngay sau khi phân tích. Không chạy yt-dlp, curl hay script tải trực tiếp. Tải thật chỉ khi người dùng yêu cầu: `reference fetch --live`; test dùng downloader giả.
- Asset nguồn reference_only không bao giờ vào production pool; file trong data/reference_cache/ không bao giờ vào edit plan.
- transcript_text và frame_phashes_json của video gốc chỉ dùng cho J3 và chống chép (mục 17.6); không đưa vào prompt của L5, L6, L7, L9.
- Test không gọi API trả phí và không gọi model thật: dùng tests/fixtures và provider `fake`. API thật chỉ chạy khi có cờ --live.
- Mọi lệnh gọi API trả phí đi qua cost guard; mặc định --dry-run.
- Mọi lệnh gọi LLM, VLM, embedding, ASR đi qua src/models/gateway.py (mục 11.9). Không import SDK model (ollama, anthropic, google-genai, openai) ở module khác.
- Khóa API của pipeline có tiền tố SVF_ trong .env. Không tạo và không đọc biến ANTHROPIC_API_KEY.
- FastMoss gọi qua adapter của nguồn D1; mỗi lệnh tốn credit; lưu phản hồi thô; không gọi lại dữ liệu đã có trong cache. Hỏi người dùng trước khi chạy lệnh FastMoss thật.
- Ngưỡng, trọng số, đơn giá đọc từ configs/, không hardcode.
- Số liệu thiếu để null, không nội suy.
- Không sửa docs/spec/, tests/fixtures/, tests/golden/ trừ khi được yêu cầu.

## Môi trường
- Code chạy trong WSL2 (Ubuntu). Ollama chạy trên Windows, gọi qua http://localhost:11434 khi WSL bật networkingMode=mirrored.
- Máy: RTX 4050 Laptop 6 GB VRAM, RAM 16 GB. Mỗi lúc một model trên GPU, max_concurrency = 1 (mục 22.4).
- File lớn (video, ảnh, model, factory.db, data/reference_cache/) không commit.

## Cách làm một task
1. Plan mode: nêu mục đặc tả và mã test (mục 24) liên quan; chờ duyệt kế hoạch.
2. Viết test trước, chạy thấy fail.
3. Code tới khi test pass; chạy toàn bộ pytest, ruff, mypy.
4. Chạy subagent spec-checker và compliance-reviewer.
5. Báo cáo: file đã đổi, mục đặc tả và mã test đã đáp ứng, phần còn thiếu.
6. Commit nhỏ trên nhánh riêng; không commit .env, data/, assets/, models/.

## Ngôn ngữ
- Code và tên biến tiếng Anh, trừ tên trường đã có trong đặc tả; comment, docs, báo cáo tiếng Việt.
