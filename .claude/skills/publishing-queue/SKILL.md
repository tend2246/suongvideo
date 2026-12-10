---
name: publishing-queue
description: Module Publishing - khớp kênh với sản phẩm, hàng chờ, hạn mức, giãn cách, kiểm trùng lặp trước khi đăng, gói đăng P1, ghi nhận sau đăng. Dùng khi code src/publishing/ hoặc lệnh publish.
---

# Publishing & Channel Manager (đặc tả mục 16.6, 17)

## Quy tắc

1. Không tự đăng và không giả lập thao tác app/web TikTok. Đường mặc định P1: hệ thống xuất gói đăng, người đăng thao tác trong app, gắn giỏ, bật nhãn AI khi cần, nhập `tiktok_video_id` (mục 17.4).
2. Khớp kênh (mục 17.3): ngành chính của kênh trùng ngành sản phẩm (cấp 1, hoặc cấp 2 nếu kênh khai cấp 2); chỉ kênh `cart_enabled = true`; sản phẩm T4 = Đặc biệt chỉ lên kênh được đánh dấu cho ngành đó; kênh có cảnh cáo chưa xử lý dừng nhận video.
3. Hạn mức (mục 17.5): `daily_post_cap` mặc định 10, trần cứng 15 (`CHECK` trong DB, `Field(le=15)` trong Pydantic); khoảng cách tối thiểu mặc định 30 phút; không đăng 2 video cùng video gốc liên tiếp; ưu tiên video đầu tiên của mỗi blueprint.
4. Kiểm trùng lặp trước khi đăng (mục 17.6):
   - Có asset nguồn `reference_only` → chặn cứng.
   - Lời thoại giống video gốc ≥ 0,85 (embedding E1, so với `transcript_text` của video gốc) → chặn.
   - Có ≥ 1 khung hình trùng mã băm với `frame_phashes_json` của video gốc (Hamming ≤ 4, cấu hình) → chặn (D-014, REF-05; skill `reference-media`).
   - So với video đã đăng của mình cùng sản phẩm: hash ảnh trung bình khung hình và độ giống lời cùng vượt ngưỡng → chặn.
   - Trên một kênh > 2 video từ cùng video gốc trong 7 ngày → chặn.
   - Video bị chặn nhận `blocked_duplicate` và quay lại Evolution (mutation L2 trở lên); không đổi kênh để lách, không làm mờ, lật, đổi màu.
5. Chỉ video có `approved_by` khi bắt buộc duyệt mới vào hàng chờ (mục 16.6).
6. Gói đăng theo JSON mục 17.7; caption không có claim ngoài `claim_ref`; `music_source` là Thư viện Âm nhạc Thương mại, nhạc gốc hoặc không nhạc.
7. Sau đăng (mục 17.8): `posted` phải có `tiktok_video_id` và `posted_by`; nối `tiktok_video_id` ↔ `production_run_id` ↔ `genome_id` ↔ `seed_blueprint_ids` ↔ `source_video_ids`.

## Kiểm tra

PUB-01, PUB-02, PUB-03, PUB-04, APPR-01.
