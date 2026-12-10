---
name: fastmoss-adapter
description: Cách viết và sửa adapter nguồn D1 (FastMoss qua CLI/MCP), lệnh source probe, đếm credit, cache, chuẩn hóa giá và lọc hàng quà tặng. Dùng khi code J1, J2A, J2B, J2C, J5, J2E, hoặc bất cứ chỗ nào gọi FastMoss.
---

# Adapter FastMoss – nguồn D1 (đặc tả mục 5.1–5.6, 5.8, 5.9, 22.7–22.9, 22.12)

Kết quả thử thật ngày 10/12/2026: `scripts/fastmoss_trial/out/2026-12-10/report.md`; phản hồi thô: `tests/fixtures/fastmoss/`. Đọc cả hai trước khi code.

## Quy tắc

1. Gọi qua FastMoss CLI: `fastmoss call --tool <tên> --args-file <json> --output data`. Khóa do người dùng lưu bằng `fastmoss login`; code không đọc, không lưu khóa FastMoss.
2. Tên tool, credit, kỳ cho phép, đơn vị giá, rate limit đọc từ `configs/discovery_sources.yaml` (khối `fastmoss_mcp`). Không viết tên tool trong code nghiệp vụ.
3. Mọi lệnh đi qua bộ đếm credit: ước tính trước, so `max_credits_per_run` và ngân sách ngày (mục 22.12); vượt thì hạ cấp hoặc dừng. Số dư của nguồn cập nhật trễ khoảng 1 lệnh: đối soát theo lô, không theo từng lệnh.
4. Lời thoại rỗng không trừ credit; danh sách rỗng có thể bị trừ (G3). Vẫn ghi log mọi lệnh.
5. Lưu phản hồi thô mọi lệnh (`save_raw: true`) vào `source_payload_path` (mục 5.5); đọc lại từ đây khi chấm lại, không gọi lại.
6. Cache: không gọi lại cùng tool + tham số trong `update_interval_hours`; lấy lần đo từ trang danh sách vừa gọi trước khi gọi chi tiết (mục 5.6). Hai lần đo cùng `source_updated_at` (`updated_at_ts` của nguồn) tính là một lần đo.
7. Chuẩn hóa về `video_record` và `snapshot` (mục 5.5, 5.6). Trường không có để `null`, không nội suy.
8. Kỳ (`time_range_days`) chỉ nhận 7, 14, 28, 90; `-1` trả rỗng. Kỳ lọc theo **ngày đăng video**; `window_gmv` là GMV cộng dồn của video. J2A pilot dùng 90 (D-017).
9. Không có số đơn: chỉ `units_sold`, `period_units_sold`, `window_units_sold`, `video_attributed_units_sold`. `orders = null` (Q-001).
10. `traffic_flags.is_ad` có trong từng video của `product_video_list`; `ad_share` tính từ đó (D-016).
11. **Giá:** lấy `price_display` làm chuẩn, đổi ra đồng. Trường số khác đơn vị theo tool (`price_unit` trong config): `product_detail_info` tính theo đồng; `product_rank_top_selling`, `video_search`, `video_detail_analysis` tính theo nghìn đồng. `ceiling_price` có thể bằng 0 hoặc nhỏ hơn `floor_price` (DISC-05).
12. **Hàng quà tặng, giá ảo** (mục 5.9, J2B bước 3): đánh dấu `nghi_qua_tang = true` khi tên có "quà tặng", "không bán", "thư cảm ơn", "tri ân" (không phân biệt hoa thường, có dấu); danh mục cấp 3 là Gifts & Wrapping; hoặc hoa hồng 0% kèm giá (đồng) có 4 chữ số cuối 8888 hoặc 9999. Fixture bảng xếp hạng 10/12 phải ra đúng 8 sản phẩm (DISC-06).
13. **`is_brand_official`:** creator là tài khoản của shop hoặc thương hiệu. Quy tắc nhận diện ghi trong config; chính sách dùng làm blueprint chờ Q-008.
14. **J2B xếp hạng video:** dùng `video_search` (lọc `product_category_id`, `region`, `create_time_range`, `is_ecommerce`; sắp `units_sold`); phân trang bằng `next_search_after`; chỉ giữ video có sản phẩm thuộc danh mục trong `linked_products` (G28).
15. Khác biệt tên trường, xử lý ở lớp chuẩn hóa:
    - `units_sold`/`gmv` có nơi đặt tên `sold_count`/`sale_amount` → gom về một tên.
    - Số có thể trả dạng chuỗi (`"0"`, `"700.0000"`) → ép kiểu.
    - Thời gian có nơi mili giây, có nơi giây (`published_at`, `published_at_ts`, `launch_time`) → đổi về giây UTC (giá trị > 10^12 là mili giây).
    - `video_id`, `product_id`, `creator_uid` dài 19 chữ số → luôn lưu chuỗi.
16. FastMoss không cấp file video, lời thoại hay khung hình (G4, G9, G10). Không gọi `video_script_info`, `product_overview` cho pilot. File video lấy qua skill `reference-media` (nguồn D7).
17. Test dùng fixtures thật trong `tests/fixtures/fastmoss/` và giả lập subprocess; không gọi CLI thật trong test.

## Ánh xạ bước → tool

| Bước | Khóa trong config | Tool | Credit đo 10/12 |
|---|---|---|---|
| J1 thông tin sản phẩm | `product_detail` | `product_detail_info` | ≈ 1 |
| J1 danh mục | `category_match` | `search_category_by_words` | 0 |
| Chọn sản phẩm pilot | `product_search` | `product_search` | ≈ 1 (chưa đo) |
| J2A video của sản phẩm | `product_video_list` | `product_video_list` | ≈ 1 |
| J2B xếp hạng sản phẩm | `product_rank` | `product_rank_top_selling` | ≈ 1 |
| J2B xếp hạng video, J2C | `video_search` | `video_search` | ≈ 1 |
| J5, J2E chi tiết video | `video_detail` | `video_detail_analysis` | ≈ 1 |
| J5 chuỗi chỉ số (giai đoạn 2) | `video_trend`, `product_trend` | `video_data_trends`, `product_sales_trend` | chưa đo |

## Lệnh `source probe` (mục 21, nhóm 19)

`source probe --provider fastmoss_mcp --product-id <id> --videos 3 --out tests/fixtures/fastmoss/` gọi lần lượt: thông tin sản phẩm → danh sách video (kỳ 90) → chi tiết của N video đầu; ghi credit trước/sau theo lô; lưu phản hồi thô; in báo cáo G1, G2, G3, G18, G28. Script tham khảo: `scripts/fastmoss_trial/fastmoss_probe.py`.

## Kiểm tra

DISC-02, DISC-03, DISC-04, DISC-05, DISC-06, DISC-07, TREND-05, TREND-06, SRC-01.
