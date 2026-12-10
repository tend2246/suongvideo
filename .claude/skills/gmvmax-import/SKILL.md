---
name: gmvmax-import
description: Nhập báo cáo GMV Max (D4) và Shop Creative Hub (D3), tính m, S_min, ROI và gắn nhãn kết quả sau đăng. Dùng khi code results_import, metrics import-gmvmax, hoặc nhãn KHONG_CAN, KEM, TOT_CHUYEN_DOI.
---

# Nhập kết quả và nhãn sau đăng (đặc tả mục 4.6, 7.10, 17.8)

## Quy tắc nhập file

1. Ánh xạ cột theo file xuất thật trong `tests/fixtures/gmvmax/` và `tests/fixtures/creative_hub/`. Không đoán tên cột; thiếu fixture thì dừng và báo.
2. Ánh xạ cột đặt trong config (ví dụ `configs/import_mappings/gmvmax.yaml`), không trong code, vì TikTok có thể đổi tên cột.
3. Nối từng dòng với video qua `tiktok_video_id`; dòng không nối được ghi vào báo cáo lỗi nhập, không bỏ im lặng.
4. Số liệu thiếu để `null`. Tiền tệ, dấu phân cách hàng nghìn, phần trăm chuẩn hóa ở lớp nhập.

## Tham số (khối `ads` trong hồ sơ danh mục, theo shop × danh mục)

`roi_target` (chuyên gia nhập), `cpo_cut_multiplier: 1.5`, `cut_bottom_pct: 20`, `top_n_by_spend: 100`, `eval_windows_days: [1, 7]`, `khong_can_days: 7`.

## Cách tính (mục 7.10)

- **m** = tổng chi tiêu ÷ tổng đơn của chiến dịch chứa video trong cửa sổ 7 ngày. Không dùng trung vị.
- **`S_min` = 3 × m**.
- **ROI** = GMV ÷ chi tiêu, so với `roi_target`.

| Nhãn | Điều kiện |
|---|---|
| `CHUA_DU_DU_LIEU` | Chưa đủ `khong_can_days` ngày và chi tiêu < `S_min` |
| `KHONG_CAN` | Đủ `khong_can_days` ngày mà chi tiêu < `S_min` |
| `TOT_CHUYEN_DOI` | Chi tiêu ≥ `S_min` và chi phí/đơn ≤ m (thêm `winner_balanced` nếu tỷ lệ xem 2s hoặc 6s thuộc top 30% của mặt hàng) |
| `TOT_CHU_Y` | Chi phí/đơn > m nhưng tỷ lệ xem 2s hoặc 6s thuộc top 30% **[GĐ] G11** |
| `TRUNG_BINH` | m < chi phí/đơn ≤ 1,5m, không thuộc `TOT_CHU_Y`, không thuộc 20% tệ nhất |
| `KEM` | Trong top N theo chi tiêu và (chi phí/đơn > 1,5m hoặc thuộc 20% chi phí/đơn cao nhất) |

Video ngoài top N chi tiêu không nhận `KEM`. Đọc lại bảng gốc mục 7.10 trước khi code thứ tự xét nhãn.

## Kiểm tra

FEEDBACK-01, LABEL-01, LABEL-02, LABEL-03.
