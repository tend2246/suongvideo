# Bộ dữ liệu chuẩn cho cổng kiểm định model (đặc tả mục 11.10)

`models qualify --task <mã> --model <khóa>` đọc `tests/golden/<mã>/`. Thiếu thư mục thì lệnh dừng và báo cần gì.

| Thư mục | Cần cho pilot | Nội dung | Ngưỡng **[GĐ] G26** |
|---|---|---|---|
| `L2/` | Có | 3–5 bộ: lời thoại S1 + mô tả cảnh V3 + storyboard tay D2 của cùng video; 5 bộ: mô tả của người vận hành + storyboard đúng (đường dự phòng, mục 7.3) | ≥ 80% trường storyboard khớp; 0 câu chép; 0 trường không có căn cứ trong đầu vào; JSON hợp lệ ≥ 98% |
| `L5/` | Có | 5 storyboard D2 + blueprint mong đợi do người viết | Đủ trường mục 8.2; 0 câu chép |
| `L7/` | Có | 20 slot từ blueprint mẫu + điểm độ tự nhiên 1–5 của người | ≥ 80% qua Validator; trung bình ≥ 4 |
| `L8/` | Có | 20 video tự làm + điểm kỹ thuật của người | Lệch trung bình ≤ 1 điểm |
| `L10/` | Có | 30 câu có nhãn vi phạm / không vi phạm | Recall ≥ 0,95 |
| `V2/` | Khi dùng Pipeline B | 40 ảnh có nhãn G-7, gồm ca sát ranh giới | Recall ≥ 0,95; chặn nhầm ≤ 0,2 |
| `V1/` | Khi dùng Pipeline A | 20 clip có tag tay | Khớp ≥ 0,8 |
| `E1/` | Có | 50 cặp lời thoại có nhãn trùng/không | AUC ≥ 0,9 |
| `S1/` | Có | 10 clip tự quay hoặc tự ghi âm có nhạc nền + transcript tay. Không lưu audio của video tham khảo: file đó phải xóa sau phân tích (D-014) | WER ≤ 15% **[GĐ] G30** |
| `V3/` | Có | 20 contact sheet từ video tự quay của shop hoặc video có giấy phép + nhãn A-5, A-6, C-2 của người. Không lưu khung hình của video tham khảo | Khớp ≥ 0,8 |
| `L1/`, `L3/`, `L4/`, `L6/`, `L9/` | Không | 10 mẫu mỗi tác vụ | Người duyệt ≥ 8/10 |

Định dạng: mỗi mẫu một thư mục con `<id>/` chứa `input.json` (và ảnh/âm thanh nếu có) và `expected.json`.
