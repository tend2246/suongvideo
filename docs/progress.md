# Tiến độ build

Claude Code cập nhật file này sau mỗi task (docs/BUILD_PROMPT.md, vòng làm việc bước 8).

## Tổng quan

| Task | Việc | Trạng thái | Test nghiệm thu đã pass | PR | Ghi chú |
|---|---|---|---|---|---|
| T0 | Khung repo, CI, kiểm hook | xong | Hook chặn sửa docs/spec (thử Edit thật), 6 hook chặn/cho qua, CI ruff+mypy+pytest xanh | [#1](https://github.com/tend2246/suongvideo/pull/1) | ruff loại trừ scripts/ có sẵn |
| T1 | SQLite schema, Pydantic, migration | xong | 30 bảng + 22 index mục 18.1, CHECK/FK; validator VideoEval, Channel, PublishItem, ModelsConfig (96 test) | [#2](https://github.com/tend2246/suongvideo/pull/2) | |
| T1b | Model Gateway, provider local | xong | MODEL-01…07, LLM-01 (+ kiểm định, CLI: 74 test) | [#3](https://github.com/tend2246/suongvideo/pull/3) | `models benchmark --task L2` chờ prompt L2 (T4); mode batch chưa dựng (báo lỗi nếu khai); gateway chưa tự thu nhỏ ảnh 1024 px (bên gọi phải thu nhỏ, làm ở T2b contact sheet); max_concurrency=1 thỏa vì gateway chạy tuần tự; lệnh models --live chặn mọi API trả phí đến khi có cost guard (T2) |
| T2 | Adapter FastMoss, credit, cache, source probe | xong | DISC-02…07, TREND-05, TREND-06, SRC-01 (67 test) | [#4](https://github.com/tend2246/suongvideo/pull/4) | `orders` = null (Q-001); `ad_gmv` theo `is_ad` chờ xác nhận (S-004); J2B phân trang tới N_RANK, hạ cấp theo ngân sách ngày, chuyển nguồn/`degraded`, quy tắc ×2 `update_interval_hours` làm ở T3; `source probe --live` cần điền `terms_reviewed_at`, `balance_path` |
| T2b | Bộ tải video tham khảo D7, Pass 2–3 | xong | REF-01, REF-02, REF-03, REF-04 (57 test) | [#5](https://github.com/tend2246/suongvideo/pull/5) | Xóa file ngay sau Pass 2–3 (L2 ở T4, S-008); chọn video theo J8a, tách Hook/Body/CTA và voice style (Pass 2) làm ở T3/T4; rights guard chưa nối vào pre-render QA (T9), chưa kiểm `speaker_id` theo `characters` (T8); kiểm chống chép `mo_ta` V3 ở T10; thiếu golden S1/V3 cho `models qualify` |
| T3 | J0–J5, J2A pilot, lọc, chuẩn hóa | xong | RANK-01, RANK-02, TREND-02 (+ J0–J5, 62 test) | [#6](https://github.com/tend2246/suongvideo/pull/6) | J6 TrendScore theo nhóm so sánh, VIRAL_NO_SALE/RISING/WINNER/COOLING, quota đa dạng 6.7, chế độ B/J2B–J2D ngoài phạm vi; `trend run --live` chưa nối (cần `ledger.check()` trước lệnh đầu); `share_cat` null (cần GMV danh mục); `price_band` null (7 < 10 sản phẩm); vùng/ngôn ngữ/định dạng thiếu → chỉ cảnh báo (S-014); E1 cho điều kiện lời thoại J3 chưa nối; ngưỡng `irrelevant` (S-010) |
| T4 | J8a: storyboard từ file và đường dự phòng của người vận hành | xong | PILOT-03, EVAL-09, REF-06 (+ J8a, 64 test) | [#7](https://github.com/tend2246/suongvideo/pull/7) | So với storyboard D2 và `models qualify --task L2` chờ chạy thật (D-025); vế "điểm có mốc giây + mô tả" của EVAL-09 thuộc J8b (T5); chưa truyền ảnh bìa, product_context, trend_carriers vào L2 (S-017); ngưỡng chép: D-036 (8 âm tiết + cụm được phép, PR riêng); bảng `products` chưa có module ghi (D5) nên cụm được phép từ DB hiện rỗng, chỉ còn `anti_copy.allow_phrases`; mỗi cụm được phép đếm 1 âm tiết nên câu chép chứa nhiều cụm được phép có thể lọt dưới ngưỡng (rủi ro còn lại của D-036); kết quả chỉ-metadata không ghi video_features (S-016) |
| T5 | Cổng G-1…G-7, cổng ngành, J8b, nhãn 7.10 | xong (phần không cần chạy thật) | EVAL-01, 02, 03, 04, 05, 06, 07, 10, 11 và EVAL-08 vế TPBVSK (+ J8b, 210 test) | PR T5 | Còn thiếu: lớp ngữ nghĩa G-7/L10/V2 (cần `models qualify`, chạy thật); khối `eval` chưa gắn vào prompt L2 (J8b nhận `L2EvalBlock` từ nơi gọi); EVAL-08 vế J4 (danh mục cấm quảng cáo của mẹ & bé, `ProductCategoryGuard`) chưa làm; `c1_only_registered`, `human_required` trong `_core.yaml` chưa có code dùng; EVAL-06 chưa có test đếm lệnh gọi D1 bằng adapter giả; mẫu đồng thuận và kappa (7.11) chưa nối; D11 (golden_videos) còn trống nên chưa có ca ranh giới G-7 của chuyên gia; video tự làm: cổng `unverified` tính là trượt (chặt hơn đặc tả, S-020) nên làm đẹp/TPBVSK/mẹ & bé sẽ HUY đến khi có phán quyết ngữ nghĩa |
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


## Việc cần chạy thật sau khi build

- Trước `source probe --live`: điền `fastmoss_mcp.terms_reviewed_at`, `balance_path` (D-035).
- Golden `tests/golden/S1/`, `tests/golden/V3/` cho `models qualify --task S1/V3` (D-035, G30).

- D2 (D-025): Dũng ghi mô tả 5 video vào docs/d2_notes/<video_id>.txt → chuyển thành storyboard JSON → Dũng duyệt → mở với SVF_ALLOW_PROTECTED=1 để chép vào tests/fixtures/storyboard/ và tests/golden/L2/; sau đó so storyboard L2 với D2 và chạy `models qualify --task L2`.

- `uv sync --extra reference` rồi `reference fetch --product 1737346155651237176 --top 10 --live`, đo tỷ lệ lỗi (G29); `reference analyze --product 1737346155651237176 --live --allow-trial`; nghe video và đối chiếu 10 bản ghi S1 (G30).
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
| 10/12/2026 | T2b | Đang làm, chưa commit, trên nhánh task/T2b: thêm pillow và extra `reference` (thư viện tải video, chưa cài); CI cài ffmpeg; config `reference_fetcher.analysis`. Đã viết `src/analysis/media_tools.py` (ffmpeg, contact sheet, pHash) và `src/discovery/reference_fetcher.py` (REF-01, REF-02). Còn: `reference_analyzer.py` (S1 → V3 → xóa file, purge), schema V3 và `prompts/V3/v1.md`, `src/qa/rights_guard.py` (REF-04), CLI `reference`, chạy test, hai reviewer, PR. Test do test-writer viết: tests/test_reference_*.py, test_media_tools.py, test_rights_guard.py (kiểm lại khi tiếp tục) |
| 11/12/2026 | T2b | reference_fetcher (chỉ URL trong discovered_videos, không login/cookie/proxy, giãn cách, trần ngày, chặn → dừng lô, lỗi liên tiếp → dừng), media_tools (ffmpeg tách audio/cảnh, contact sheet ≤ 6 ảnh ≤ 1024 px, pHash), reference_analyzer (S1 cả lô → V3 cả lô → xóa, purge), schema + prompt V3 (`loai_canh` enum 7.3, điểm null khi thiếu căn cứ), rights_guard (REF-04), lệnh `reference fetch/analyze/purge`. Thêm pillow, extra `reference`; CI cài ffmpeg. Ghi S-008, S-009 |
| 11/12/2026 | T3 | J0 run_manager (manifest, configs_hash, cost_report, kiểm trước succeeded), J1 category_profiler (hồ sơ, price_band null khi mẫu < 10), J2A collector đọc pilot_videos_fastmoss.csv (D-019, D-022), J3 cluster_reup (pHash, lời thoại qua hàm truyền vào, nhạc + độ dài; bão hòa; lời thoại/pHash không ra artifact), J4 hard_filter (W = 90 pilot, D-021; thiếu dữ liệu → cảnh báo), J5 compute_metrics (single_snapshot), nhãn theo 6.6 (D-024), danh sách sơ bộ `shortlist_product_<id>.json` K = 10 `xac_nhan = false`; lệnh `trend run --pilot`. configs/trend_scoring.yaml mới. Chạy thử pilot: 100 ứng viên, 0 REPOST, 87 PAID_DRIVEN, 13 NONE. Quyết định D-021…D-024; S-010…S-014 |
| 11/12/2026 | T4 | src/evaluation/: schemas (J8a, L2Output), anti_copy (chép ≥ 6 từ lời thoại/caption → null + cờ, không lưu đoạn trùng), feature_extractor (media / operator đã duyệt / chờ người vận hành + metadata-only ≤ 0,5; video không lời vẫn media), storyboard_draft + lệnh `storyboard draft/approve`; prompts/L2/v1.md; Model Gateway chặn lời gốc/mã băm trong prompt L5–L9 (REF-06, fail-closed khi thiếu cấu hình), log lỗi schema không chứa đầu ra model; `reference analyze` chạy S1 → V3 → L2 → xóa file và L2 metadata-only cho video blocked/failed. configs/evaluation.yaml. Quyết định D-025…D-035; S-015…S-017 |
| 11/12/2026 | S-015 | D-036: anti_copy và source_guard dùng ngưỡng 8 âm tiết; tên sản phẩm, tên danh mục trong DB và `anti_copy.allow_phrases` thay bằng ký hiệu trước khi so. Test mới tests/test_anti_copy_allow.py; test cũ chỉnh từ 6 sang 8 |
| 11/12/2026 | T5 | configs/eval_presets/ (lõi 16 tiêu chí + 7 hồ sơ mẫu theo D-030), src/evaluation/{profile,scoring,gates,labels,j8b}.py: áp 5 trục (nhân lần lượt, kẹp [0,5; 5], α nhỏ nhất), CQI với null, cổng đứng trước điểm, nhãn 7.10 ba tình huống, J8b lưu `video_evals`, chấm lại theo phiên bản không gọi D1, evidence phải có mốc giây + mô tả và không chép lời thoại (kể cả điểm null), R-3 chỉ khi T2 lý tính, nghi ngờ G-7 bắt buộc người duyệt. Ngưỡng 0,7 / sàn SUA 0,10 / 2 vòng / ad_share / p(reach) đọc từ configs/evaluation.yaml. Quyết định D-037, D-038; S-018…S-020. 199 test do test-writer viết trước; test J8b viết sau code |
