---
name: cost-guard
description: Kiểm soát chi phí cho mọi lệnh gọi trả phí (FastMoss credit, model API, TTS, ảnh/video AI) - ước tính trước, dry-run mặc định, ngân sách ngày, trần 5.000đ/video, thứ tự hạ bậc, báo cáo chi phí. Dùng khi viết bất kỳ code nào gọi dịch vụ có tính tiền.
---

# Cost guard (đặc tả mục 22.8–22.14)

## Quy tắc

1. Mọi lệnh có thể tốn tiền đi qua một hàm ước tính trước khi gọi; mặc định `--dry-run` chỉ in ước tính.
2. Đơn giá, tỷ giá, phí thẻ, trần, thứ tự hạ bậc đọc từ `configs/production_cost.yaml` và `configs/budget.yaml`. Không hardcode.
3. FastMoss: so ước tính với `max_credits_per_run` và ngân sách ngày `ngan_sach_ngay = (credit gói còn lại + credit nạp còn lại − dự phòng 10%) / số ngày còn lại`; vượt 110% → hạ cấp theo thứ tự mục 22.12.
4. Sản xuất: `est_cost_vnd` của genome tính trước TTS và model tạo ảnh/video. > 5.000đ → hạ bậc: giảm ảnh mới → bỏ video AI ở hook → chuyển Pipeline A nếu có footage; vẫn vượt → `HUY` lý do `cost_cap` (mục 22.13).
5. Model local tính 0đ nhưng ghi thời gian chạy (`local_seconds`) vào báo cáo; model API tính theo `price_usd_per_mtok` trong `configs/models.yaml`.
6. Quy đổi VND dùng hệ số trong config (tỷ giá × (1 + phí thẻ)). Mục 22.9–22.10 tính giá trả năm; pilot dùng bản thử hoặc giá trả tháng.
7. Mỗi run ghi `cost_report_<run_id>.json` theo mẫu mục 22.11; báo cáo tháng ghi chi phí thực tế/video theo pipeline, lệch ước tính > 30% thì cảnh báo cập nhật đơn giá.
8. Đối soát credit: số credit ghi nhận khớp số dư nguồn trước/sau run, lệch ≤ 2 (TREND-05).

## Kiểm tra

COST-01, TREND-04, TREND-05.
