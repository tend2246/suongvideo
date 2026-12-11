# Đầu vào pilot (B1, B4)

`pilot_products.csv` – sản phẩm pilot, một dòng một sản phẩm. Pilot hiện tại: 1 sản phẩm sò lạnh K50/K51/K52 (D-018, D-019); xem `PILOT_SOLANH.md`.

`pilot_products_fastmoss.csv` – số liệu FastMoss của 7 sản phẩm nguồn video tham khảo (giá theo đồng, hoa hồng, GMV 28/90 ngày, số video, danh mục).

`pilot_videos_fastmoss.csv` – 100 video tham khảo (URL, GMV và số món bán cộng dồn kỳ 90 ngày, `is_ad`, tương tác, caption) để D7 tải và phân tích.

| Cột | Bắt buộc | Giá trị |
|---|---|---|
| `product_url` | Có | Link sản phẩm TikTok Shop VN (link đầy đủ, không dùng link rút gọn) |
| `product_id` | Nên có | Mã sản phẩm; để trống thì hệ thống tách từ link hoặc tra ở J1 |
| `product_name` | Có | Tên ngắn |
| `shop_id` | Có | Mã shop trong `configs/channels.yaml` |
| `nhom_hang` | Có | Một trong 7 hồ sơ mẫu (mục 7.8): `thoi_trang`, `lam_dep`, `dien_tu`, `nha_cua`, `thuc_pham`, `tpbvsk`, `me_be` (mã đề xuất, chốt ở Q-005) |
| `T1` | Có | `thap` hoặc `cao` |
| `T2` | Có | `ly_tinh` hoặc `cam_tinh` |
| `T3` | Có | `nhin_la_biet` hoặc `phai_dung` |
| `T4` | Có | `thuong`, `co_dieu_kien` hoặc `dac_biet` |
| `has_footage` | Có | `yes` nếu có footage hoặc hàng mẫu đã quay (Pipeline A), `no` nếu không (Pipeline B) |
| `shop_owned` | Có | `yes` nếu là shop của mình hoặc shop đồng ý bằng văn bản cho dùng ảnh listing |
| `notes` | Không | Ghi chú |

Thư mục `data/products/<product_id>/` (D5): ảnh listing, thông số, claim có nguồn của từng sản phẩm.

## Thư mục import hằng ngày theo ngày (`YYYY-MM-DD/`)

Khi lấy danh sách video từ FastMoss mỗi ngày, đặt các file CSV có cột `tiktok_url` vào thư mục con theo ngày, ví dụ `data/input/2026-12-12/videos_fastmoss.csv` (có thể tạo nhanh bằng `make new-day`). Sau đó chạy:

- `make preview 20` — xem trước 20 video từ thư mục ngày mới nhất.
- `make download 20` — tải thật 20 video từ thư mục ngày mới nhất.

