# Phản hồi FastMoss – đợt 1, 10/12/2026

Lấy qua connector FastMoss trong claude.ai (`https://mcp.fastmoss.com/mcp`), tài khoản dùng thử. Chép lại ở dạng JSON tương đương: ký tự `\u0026` ghi thành `&`, giá trị không đổi. Báo cáo: `scripts/fastmoss_trial/out/2026-12-10/report.md`.

| File | Tool, tham số | Ghi chú |
|---|---|---|
| `01_product_rank_top_selling_VN_day_2026-12-09.json` | `product_rank_top_selling`, VN, ngày 2026-12-09, sắp `period_gmv` | Đủ 10 bản ghi. 8/10 có dấu hiệu hàng quà tặng hoặc giá ảo (DISC-06). Giá số theo nghìn đồng |
| `02_product_detail_info_1737844036294706622.json` | `product_detail_info` | Giá số theo đồng |
| `03_product_video_list_1737844036294706622_28d_gmv_top3.json` | `product_video_list`, 28 ngày, sắp `gmv` | Đã cắt: giữ 3/10 video đầu, đúng thứ tự; `total` 19 |
| `04_product_video_list_1737844036294706622_cumulative.json` | `product_video_list`, `time_range_days = -1` | Rỗng |
| `05_product_video_list_1738815808165479478_28d_gmv.json` | `product_video_list`, 28 ngày | Rỗng: sản phẩm bán nhiều nhưng không có video |
| `06_video_script_info_*.json` | `video_script_info` | Rỗng với cả 5 video VN và 1 video US (G4) |
| `07_video_detail_analysis_7697260337912909077.json` | `video_detail_analysis` | Có `updated_at_ts` cũ 16 ngày (G5). Giá số theo nghìn đồng |
| `08_video_search_VN_cat24_28d_units_top2.json` | `video_search`, VN, danh mục 24, 28 ngày, sắp `units_sold` | Đã cắt: giữ 2/10 video đầu; `has_more`, `next_search_after` là của trang đầy đủ |
| `video_lists_summary.csv` | Tóm tắt 10 video của `product_video_list` kỳ 28 và kỳ 90 | Do Claude lập từ phản hồi; dùng cho DISC-07 và Q-003 |
