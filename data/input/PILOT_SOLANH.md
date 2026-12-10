# Pilot: sò lạnh – quạt tản nhiệt điện thoại

Dũng chọn nhóm hàng ngày 10/12/2026 (D-018). Gắn giỏ 1 sản phẩm: **K50/K51/K52 của IMENSO&XOOXI** (D-019); 100 video tham khảo giữ nguyên, lấy từ 7 sản phẩm cùng danh mục. Dữ liệu lấy qua connector FastMoss trong claude.ai, bản dùng thử, cùng ngày; tốn khoảng 25 credit.

## Cách chọn

1. `product_search`, từ khóa "sò lạnh tản nhiệt điện thoại", VN, đang bán, sắp GMV 28 ngày, 2 trang (20 sản phẩm).
2. Kiểm luật pilot (mục 5.4): ≥ 10 video trong danh sách 90 ngày. Đã kiểm 14 sản phẩm, 7 đạt.
3. Lấy 10 video bán tốt nhất (kỳ 90 ngày, sắp GMV) của mỗi sản phẩm đạt; sản phẩm có nhiều video nhất lấy 40 để đủ 100 video.

## 7 sản phẩm nguồn video tham khảo (`pilot_products_fastmoss.csv`)

`pilot_products.csv` chỉ còn sản phẩm 1 (K50/K51/K52), là sản phẩm gắn giỏ. 6 sản phẩm còn lại chỉ là nguồn video tham khảo.

| # | Sản phẩm | Shop bán | Giá (đ) | Hoa hồng | GMV 28 ngày (đ) | Video 90 ngày | Video lấy |
|---|---|---|---|---|---|---|---|
| 1 | K50/K51/K52 (1737346155651237176) | IMENSO&XOOXI | 99.000–169.000 | 4% | 387.017.559 | 288 | 40 |
| 2 | K5 (1735193489607722441) | PT Store | 145.040 | **0%** | 63.613.286 | 17 | 10 |
| 3 | X122 Pro… (1729623360549324877) | Phụ Kiện Pico | 109.000–759.000 | 8% | 63.579.812 | 81 | 10 |
| 4 | TH28 Pro AI V3 (1734500291154052249) | Hải DV Store | 454.691–536.031 | 10% | 51.426.605 | 44 | 10 |
| 5 | MEMO CX15 (1731500096110167105) | Memo VN | 399.187–770.349 | 8,01% | 33.323.856 | 10 | 10 |
| 6 | TH20 (1736650947901490329) | Hải DV Store | 227.050–359.000 | 10% | 19.724.416 | 16 | 10 |
| 7 | K52 15W (1729723097939741621) | TH shops | 190.834–294.004 | 7% | 16.802.611 | 10 | 10 |

100 video ở `pilot_videos_fastmoss.csv`: URL, creator, ngày đăng, thời lượng, GMV và số món bán cộng dồn, `is_ad`, lượt xem, lượt thích, bình luận, chia sẻ, caption. Đây là danh sách để D7 tải và phân tích.

## Không đạt luật ≥ 10 video/90 ngày

MEMO CX10 Pro AI (5 video), MEMO CX15 Pro AI của TechNesti (2), K3 AI (3), TH16 Pro AI V2 (2), Piva X30 (3), FS18 Pro của Pico (0), MEMO CX15 Pro của SOONID (0).

## Ghi nhận từ dữ liệu

- 97,2% GMV của 100 video đến từ video có `is_ad = true`.
- Thời lượng trung vị 42 giây; video của TH28 dài 113–138 giây.
- Sản phẩm 3 (X122): top 10 video có lượt xem 27–2.646 nhưng GMV 1,8–6,2 triệu đồng mỗi video; số liệu cần kiểm trước khi coi là mẫu học.
- Sản phẩm 5: 7/10 video từ tài khoản `memo_vn`, nghi là tài khoản của thương hiệu (Q-008); cột `nghi_brand_official` đánh dấu.
- Sản phẩm 6: cả 10 video cùng một creator.
- 4 video có GMV 0 (sản phẩm 5 và 7); J4 xử lý theo luật lọc cứng.
- Sản phẩm 2 hoa hồng 0%: gắn giỏ affiliate không có hoa hồng.

## Còn thiếu trước khi sinh video thật

| Việc | Vì sao | Mã |
|---|---|---|
| Ảnh và footage của K52: mua hàng mẫu tự chụp, quay, hoặc shop bán đồng ý bằng văn bản | Pipeline A và B đều cần hình sản phẩm hợp lệ | Q-010 |
| Kênh đăng, ROI mục tiêu | `configs/channels.yaml`, hồ sơ danh mục; giai đoạn này chưa đăng (D-020) | Q-006 |
| Mã hồ sơ ngành | Đang dùng `dien_tu` | Q-005 |
| Thông số có căn cứ của K52 (công suất, nhiệt độ, tương thích, bảo hành) | Cổng claim nhóm điện tử; đặt ở `data/products/1737346155651237176/` | D5 |
