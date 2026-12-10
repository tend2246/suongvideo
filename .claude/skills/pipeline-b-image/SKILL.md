---
name: pipeline-b-image
description: Tạo ảnh nhân vật cầm/dùng sản phẩm cho Pipeline B bậc B-ảnh - thư viện ảnh theo sản phẩm, Character Bible, QA đúng sản phẩm, cổng G-7, Batch 1K, trần chi phí. Chỉ chạy khi người dùng gọi /pipeline-b-image vì tốn tiền API.
disable-model-invocation: true
---

# Pipeline B – bậc B-ảnh (đặc tả mục 9.4, 9.5, 13, 13.6, 22.13)

## Trước khi gọi API

1. Chạy `--dry-run`: tính `est_cost_vnd` của genome từ `configs/production_cost.yaml`. Vượt 5.000đ → hạ bậc theo thứ tự: giảm ảnh mới (dùng lại thư viện ảnh của sản phẩm) → bỏ video AI ở hook → chuyển Pipeline A nếu có footage; vẫn vượt → `HUY` lý do `cost_cap`.
2. Hỏi người dùng xác nhận số ảnh và tổng tiền ước tính trước lần gọi thật đầu tiên của mỗi lô.
3. Kiểm Character Bible có `approved_by`; ảnh tham chiếu, trang phục, bộ tư thế đã duyệt theo G-7 (mục 9.4). Thiếu → dừng.
4. Kiểm product reference pack (mục 9.5): ảnh sản phẩm thật nhiều góc, thông số đã xác minh, chi tiết không được đổi.

## Quy tắc tạo ảnh

- Gemini 3.1 Flash Image qua **Batch**, độ phân giải **1K** (≈ 0,034 USD/ảnh). Không gọi thường: ≈ 0,067 USD/ảnh làm B-ảnh vượt trần.
- Mỗi sản phẩm có thư viện ảnh dùng lại; mỗi video thêm tối đa 2–3 ảnh mới; chuyển động bằng pan/zoom/chuyển cảnh FFmpeg.
- Mỗi ảnh tạo lại tối đa 1 lần (hệ số làm lại 1,3 trong ước tính).
- Gene `B_WARDROBE`, `B_POSE`, `B_MOTION` chỉ chọn trong tập đã duyệt; Character Identity khóa.
- Không mô phỏng hiệu quả, tính năng, trải nghiệm không có bằng chứng.

## Sau khi tạo

1. Product fidelity QA: màu, kích thước, hình dáng, chất liệu, chi tiết khớp ảnh tham chiếu (tác vụ V2 qua Model Gateway).
2. Cổng G-7 (tác vụ V2): vi phạm → bỏ ảnh; nghi ngờ hoặc V2 chưa `qualified` → `g7_review`.
3. Nhãn AI (G-4): `aigc_label_required = true` trong gói đăng.
4. Ghi chi phí thật từng ảnh vào `cost_report`; lệch ước tính > 30% thì báo để cập nhật đơn giá.

## Kiểm tra

PIPE-B-01, PIPE-B-02, COST-01, EVAL-11.
