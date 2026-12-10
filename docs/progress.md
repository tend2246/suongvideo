# Tiến độ build

Claude Code cập nhật file này sau mỗi task (docs/BUILD_PROMPT.md, vòng làm việc bước 8).

## Tổng quan

| Task | Việc | Trạng thái | Test nghiệm thu đã pass | PR | Ghi chú |
|---|---|---|---|---|---|
| T0 | Khung repo, CI, kiểm hook | chưa làm | | | |
| T1 | SQLite schema, Pydantic, migration | chưa làm | | | |
| T1b | Model Gateway, provider local | chưa làm | | | |
| T2 | Adapter FastMoss, credit, cache, source probe | chưa làm | | | Fixture 10/12 đã có |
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

## Việc cần chạy thật sau khi build

- `reference fetch --live` 10 video, đo tỷ lệ lỗi (G29); đối chiếu 10 bản ghi S1 (G30).
- `models qualify` cho L2, L5, L7, L8, L10, V2, V3, S1 (G24, G25, Q-007).
- FastMoss: đo riêng credit của `video_data_trends`, `product_sales_trend` (G3).

## Nhật ký

| Ngày | Task | Việc đã làm |
|---|---|---|
