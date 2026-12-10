---
name: pilot-run
description: Chạy pilot 100 video theo các bước P0–P11 có điểm dừng chờ duyệt và lập báo cáo pilot. Chỉ chạy khi người dùng gọi /pilot-run vì gọi FastMoss, tải video tham khảo, gọi model API và tạo video thật.
disable-model-invocation: true
---

# Chạy pilot (đặc tả mục 2.6, 21, 23.1)

## Trước khi chạy

1. `python scripts/check_env.py` và `python -m src.orchestrator models check` đều đạt.
2. Đã có: `data/input/pilot_products.csv` (B1, B4), `configs/channels.yaml` (B2), ROI mục tiêu trong hồ sơ danh mục (B3), `configs/team.yaml` (B5), ngân sách (B6).
3. Các tác vụ model dùng trong pilot đã `qualified`, hoặc người dùng đồng ý chạy `--allow-trial` (ghi vào `docs/decisions.md`).
4. Chạy khô một sản phẩm: `pipeline run --product-url <url> --n 10 --dry-run`; đọc chi phí ước tính và đưa người dùng xem.

## Các bước và điểm dừng

| Bước | Việc | Dừng chờ |
|---|---|---|
| P0 | Môi trường, model local, kiểm định (gồm V3, S1), dữ liệu FastMoss từ 3 ngày thử; `reference fetch --live` 10 video, đo tỷ lệ lỗi; S1 trên 10 video | Người dùng xác nhận G17, G24, G25, G29, G30 (G1–G4, G9, G10, G18, G27, G28 đã có kết quả ở D-015) |
| P1 | Nhập shop, kênh, tài khoản quảng cáo, ROI | — |
| P2 | J0, J1, J2A biến thể pilot (kỳ 90 ngày), J3, J4, `reference fetch --live` → `reference analyze` (S1 → V3 → L2, xóa file), J8b hồ sơ `preset`; `reference purge` cuối lô | Video bị chặn tải: người vận hành mô tả, duyệt `storyboard draft` |
| P3 | Gắn nhãn `MAU_HOC` | — |
| P4 | Blueprint `one_to_one`; duyệt blueprint | Người duyệt 100% blueprint |
| P5 | `--pipeline auto`, ước tính chi phí, sinh 1 video/blueprint; thiếu thì mutation L1–L2 cho đủ 10 | Xác nhận chi phí lô |
| P6 | QA, cổng, điểm kỹ thuật, duyệt mẫu; chuyên gia xem mẫu | Duyệt video đầu của mỗi blueprint + 10% ngẫu nhiên |
| P7 | Kiểm trùng lặp và chống chép với video gốc (≥ 0,85 hoặc trùng mã băm khung hình); hàng chờ ≤ 10 video/kênh/ngày | — |
| P8 | Xuất gói đăng P1; nhập `tiktok_video_id` | Người đăng |
| P9 | Nhập D3/D4 hằng ngày; gắn nhãn kết quả | — |
| P10 | Đủ `khong_can_days`: báo cáo pilot, J10 lần đầu | — |
| P11 | So với điều kiện mục 2.6 | Quyết định của chuyên gia |

Chạy thật một sản phẩm trước, đối chiếu credit và chi phí với ước tính (lệch ≤ 30%), xem tận mắt 10 video đầu, rồi mới chạy 10 sản phẩm.

## Báo cáo pilot

Đủ KPI mục 2.6; mỗi video truy được về video gốc, blueprint, genome, kênh; 0 asset `reference_only`; `data/reference_cache/` rỗng; 0 video vượt ngưỡng chống chép; 0 video trượt cổng được đăng; chi phí thực tế so với mục 22.14.

## Kiểm tra

PILOT-01, PILOT-02, PILOT-03, APPR-01, REF-03, REF-05.
