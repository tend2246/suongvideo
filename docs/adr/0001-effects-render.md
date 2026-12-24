---
status: proposed
---

# T17 lập kế hoạch hiệu ứng, renderer hiện có giữ quyền xuất video

T16 quản lý nhịp dựng, âm thanh, phụ đề và chuyển cảnh cơ bản. T17 nhận mốc thời gian đã chốt, trả về kế hoạch và phần đồ thị FFmpeg cho hình ảnh, để Pipeline A, B và lệnh xử lý MP4 dùng chung một cách áp hiệu ứng. Ghép trong cùng lượt mã hóa hình cuối tránh mất chất lượng và lệch mốc do xuất rồi đọc lại MP4 ở giữa hai bước.

## Hệ quả

- Mỗi điểm nối chỉ có một chủ sở hữu. Khi T16 đã đặt chuyển cảnh, T17 không đặt thêm.
- Renderer cấp chỉ số cho mọi đầu vào. Module hiệu ứng chỉ dùng nhãn đã cấp và không đổi đường âm thanh.
- Bản MP4 độc lập cần giải mã và mã hóa lại hình một lần. Phụ đề đã đốt vào hình cần được bảo vệ từ đầu.
- Khi tắt T17, giữ nguyên đường dựng hiện hành. Tách module vẫn cho phép phát triển bộ xử lý MP4 trước khi T16 hoàn tất.

Xem [đặc tả T17](../tasks/T17.md).
