# Tiến độ build

Claude Code cập nhật file này sau mỗi task (docs/BUILD_PROMPT.md, vòng làm việc bước 8).

## Tổng quan

| Task | Việc | Trạng thái | Test nghiệm thu đã pass | PR | Ghi chú |
|---|---|---|---|---|---|
| T0 | Khung repo, CI, kiểm hook | xong | Hook chặn sửa docs/spec (thử Edit thật), 6 hook chặn/cho qua, CI ruff+mypy+pytest xanh | [#1](https://github.com/tend2246/suongvideo/pull/1) | ruff loại trừ scripts/ có sẵn |
| T1 | SQLite schema, Pydantic, migration | xong | 30 bảng + 22 index mục 18.1, CHECK/FK; validator VideoEval, Channel, PublishItem, ModelsConfig (96 test) | [#2](https://github.com/tend2246/suongvideo/pull/2) | |
| T1b | Model Gateway, provider local | xong | MODEL-01…07, LLM-01 (+ kiểm định, CLI: 74 test) | [#3](https://github.com/tend2246/suongvideo/pull/3) | `models benchmark --task L2` chờ prompt L2 (T4); mode batch chưa dựng (báo lỗi nếu khai); gateway chưa tự thu nhỏ ảnh 1024 px (bên gọi phải thu nhỏ, làm ở T2b contact sheet); max_concurrency=1 thỏa vì gateway chạy tuần tự; lệnh models --live chặn mọi API trả phí đến khi có cost guard (T2) |
| T2 | Adapter FastMoss, credit, cache, source probe | xong | DISC-02…07, TREND-05, TREND-06, SRC-01 (67 test) | PR_T2 | `orders` = null (Q-001); `ad_gmv` theo `is_ad` chờ xác nhận (S-004); J2B phân trang tới N_RANK, hạ cấp theo ngân sách ngày, chuyển nguồn/`degraded`, quy tắc ×2 `update_interval_hours` làm ở T3; `source probe --live` cần điền `terms_reviewed_at`, `balance_path` |
| T2b | Bộ tải video tham khảo D7, Pass 2–3 | chưa làm | | | |
| T3 | J0–J5, J2A pilot, lọc, chuẩn hóa | chưa làm | | | Q-001, Q-008; đầu vào theo D-019 |
| T4 | J8a storyboard từ file + dự phòng | chưa làm | | | Cần storyboard D2, golden L2 |
| T5 | J8b chấm, hồ sơ đánh giá | chưa làm | | | Q-005 |
| T6 | Blueprint 1:1 | chưa làm | | | Q-008 |
| T7 | Lời, TTS, phụ đề | chưa làm | | | Q-004 |
| T8 | Pipeline B ảnh, render | chưa làm | | | Chạy thật cần Q-010 |
| T9 | QA trước/sau render, duyệt | chưa làm | | | |
| T10 | Publishing, chống chép | chưa làm | | | Q-006 (kênh); chưa đăng (D-020) |
| T11 | Nhập GMV Max, Creative Hub | chưa làm | | | Cần file D3, D4 |
| T12 | Pilot-run, báo cáo pilot | chưa làm | | | |

Trạng thái: `chưa làm` | `đang làm` | `chờ trả lời` | `xong`.

## Đang chờ

| Ngày | Task | Câu hỏi hoặc việc cần người dùng | Mã |
|---|---|---|---|
| 10/12/2026 | T2 | `ad_gmv` của video tự nhiên: ghi 0 (suy từ `is_ad`, D-016) hay để null? Hiện ghi 0. Xem docs/spec_issues.md S-004 | S-004 |
| 10/12/2026 | T2 | Trước khi chạy `source probe --live`: điền `fastmoss_mcp.terms_reviewed_at` và `balance_path` (đường dẫn khóa số dư trong `fastmoss whoami`) ở configs/discovery_sources.yaml | 5.1, G27 |
| 10/12/2026 | T1b, T12 | `tests/fixtures/model_responses/` là thư mục được bảo vệ. Test hiện đặt phản hồi fake trong tmp_path nên không bị chặn; nhưng chạy thử pilot không mạng (T12) cần phản hồi fake cho L2, L5, L7… Cần bạn chạy Claude Code với `SVF_ALLOW_PROTECTED=1` lúc làm T12, hoặc đồng ý cho phản hồi fake của pilot nằm ở thư mục khác (đề xuất `data/dry_run/model_responses/`) | — |

## Việc cần chạy thật sau khi build

- `reference fetch --live` 10 video, đo tỷ lệ lỗi (G29); đối chiếu 10 bản ghi S1 (G30).
- `models qualify` cho L2, L5, L7, L8, L10, V2, V3, S1 (G24, G25, Q-007).
- `models benchmark --task L2 --n 3 --live` sau khi có prompt L2 (T4); ghi thời gian vào docs/decisions.md (G24).
- FastMoss: đo riêng credit của `video_data_trends`, `product_sales_trend` (G3).
- `source probe --provider fastmoss_mcp --product-id 1737346155651237176 --videos 3 --live`: kiểm tên tham số dạng lồng (schema MCP), danh sách rỗng có bị trừ credit không (G3), `search_after` của `video_search` (G28), số dư `whoami` (G27). Tối đa 5 credit.

## Nhật ký

| Ngày | Task | Việc đã làm |
|---|---|---|
| 10/12/2026 | T0 | pyproject (Python 3.11, uv, ruff, mypy strict), cây src/ mục 20, stub orchestrator, CI GitHub Actions, tests/test_repo_layout.py thử 6 hook; sửa .gitignore neo /assets/, /models/. Ghi nhận: tests/fixtures/storyboard, gmvmax, creative_hub, golden_videos còn trống (chặn T4, T5, T11) |
| 10/12/2026 | T1 | src/core/sql/0001_initial.sql (chép nguyên 18.1), db.py (FK mọi connection, migration theo user_version), schemas.py (19.1–19.5), models/config.py (19.6, load_models_config). Code viết song song với test (không có pha fail trước); test-writer kiểm đột biến 4 chỗ → 9 test fail đúng chỗ |
| 10/12/2026 | T1b | Model Gateway (src/models/): chuỗi 9 bước 11.9, provider ollama/openai_compatible/anthropic/gemini (HTTP stdlib), local_embedding/local_asr (nạp lười), fake; secrets chỉ SVF_*; qualify/approve; lệnh models list/check/test/benchmark/qualify/approve. Chạy thật `models check`: Ollama ĐẠT, qwen3.5:4b đã kéo (ghi digest d8b0f5e9760c vào models.yaml), thư mục embedding/ASR có. Thêm runtime.chars_per_token=3, image_tokens=800 [GĐ] vào models.yaml. Sửa 1 test tự mâu thuẫn (MODEL-04 num_ctx None) |
| 10/12/2026 | T2 | src/discovery/: normalizer (giá theo `price_display` vì giá số ≥ 1 triệu bị nguồn làm hỏng, ms→s, ID chuỗi, `nghi_qua_tang`, `is_brand_official`, completeness), credits (cost guard credit, đối soát, ngân sách ngày), providers/fastmoss (cache phản hồi thô theo `update_interval_hours`, thử lại có backoff, giãn cách `rate_limit_per_min`, tham số lồng theo schema MCP), deduplicator, manual_import (J2E), metrics (snapshot, `distinct_measurements`, `velocity`), probe + lệnh `source probe` (dry-run mặc định, `--live` cần `terms_reviewed_at` và xác nhận). Migration 0002 thêm `source_updated_at`, `units_sold` vào snapshot (S-001). Ghi S-001…S-007 vào docs/spec_issues.md |
