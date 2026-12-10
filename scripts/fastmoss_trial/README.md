# Thử FastMoss 3 ngày trước khi mua

Mục tiêu: xác minh giả định về nguồn D1 (đặc tả v3.6 mục 27) và lấy luôn dữ liệu Discovery của 10 sản phẩm pilot trong thời gian dùng thử, để pilot không phải mua FastMoss.

## Bản thử của tài khoản

- 3 đợt × 100 credit. Mỗi đợt dùng trong 24 giờ; phần thừa không cộng sang đợt sau.
- Đợt 1: 10/12 15:26 → 11/12 15:26; đợt 2: 11/12 15:26 → 12/12 15:26; đợt 3: 12/12 15:26 → 13/12 15:26 (giờ VN).
- 40 lệnh/phút; 1 API key.

## Đợt 1 – đã chạy 10/12/2026

Chạy qua connector FastMoss trong claude.ai (`https://mcp.fastmoss.com/mcp`): 14 lệnh, 9 credit. Kết quả ở `out/2026-12-10/report.md`, phản hồi thô ở `out/2026-12-10/raw/` (đã chép sang `tests/fixtures/fastmoss/`). Kết luận ghi ở `docs/decisions.md` D-015…D-017.

| Giả định | Kết quả |
|---|---|
| G1 dữ liệu VN, G2 10 bản ghi/trang | Đạt |
| G3 credit | ≈ 1 credit mỗi lệnh có dữ liệu; còn đo riêng danh sách rỗng, `video_data_trends`, `product_sales_trend` |
| G4, G9 lời thoại, G10 khung hình | Không đạt → lấy từ file video tải về (D7, mục 5.3) |
| G18 sắp video theo GMV | Đạt; kỳ chỉ 7/14/28/90 ngày, lọc theo ngày đăng; pilot dùng 90 |
| G27 credit bản thử | Đạt |
| G28 xếp hạng video theo danh mục | Không có tool riêng; dùng `video_search` |

## Đợt 2 – lấy dữ liệu 10 sản phẩm pilot (≈ 40 credit)

Cần trước: 10 sản phẩm pilot trong `data/input/pilot_products.csv` (cột `product_id`), do chuyên gia chọn (Q-006).

Mỗi sản phẩm (≈ 3 credit):

1. `product_detail_info` (1 credit).
2. `product_video_list`, `time_range_days = 90`, sắp `gmv` giảm dần, 10 video/trang (1 credit). Dưới 10 video thì báo chuyên gia đổi sản phẩm (mục 5.4).
3. Không gọi `video_script_info`, `product_overview` (không cần cho pilot).

Cách chạy, chọn một:

- **Qua connector trong claude.ai:** nhắn Claude "lấy dữ liệu đợt 2 cho danh sách pilot"; Claude gọi từng lệnh, lưu phản hồi thô vào `out/<ngày>/raw/`.
- **Qua CLI trên máy:** đăng nhập `fastmoss login` (dùng khóa đang có trong Console, tài khoản thử chỉ được 1 khóa), rồi:

```powershell
cd scripts\fastmoss_trial
python fastmoss_probe.py init
python fastmoss_probe.py batch --csv ..\..\data\input\pilot_products.csv --videos 0
python fastmoss_probe.py report
```

`--videos 0` để không gọi lời thoại và chi tiết từng video. Script đã sửa để gọi `product_video_list` với kỳ 90 ngày, sắp theo GMV.

## Đợt 3 – đo nốt và so số liệu (≈ 10 credit)

1. Gọi lại danh sách video của 2 sản phẩm ở đợt 2; so `window_gmv` và số liệu xem đã cập nhật chưa (G5 sơ bộ).
2. Đo riêng giá: 1 lệnh danh sách rỗng, 1 lệnh `video_data_trends`, 1 lệnh `product_sales_trend` (G3); xem số dư trước và sau từng lệnh, chờ thêm 1 lệnh vì số dư cập nhật trễ.
3. Ghi kết luận vào `docs/decisions.md`.

Credit còn lại của đợt 3 không dùng được sau 13/12 15:26.

## Chép sang fixtures

Phản hồi thô chọn làm fixture chép sang `tests/fixtures/fastmoss/`, ghi rõ file nào đã cắt bớt bản ghi trong `tests/fixtures/fastmoss/README.md`.

## Quy tắc

- Mỗi lệnh có ước tính credit; script hỏi xác nhận, thêm `--yes` để bỏ hỏi.
- Lời thoại rỗng không trừ credit; danh sách rỗng có thể bị trừ.
- Không dán khóa FastMoss vào chat, không ghi vào file trong repo.
- Thư mục `out/` không commit.
