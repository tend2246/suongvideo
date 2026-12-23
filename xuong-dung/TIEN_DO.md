# Tiến độ (cho phiên làm tiếp)

Phần ngoài Colab. Nằm ở hai nơi, nội dung giống nhau: repo riêng `xuong-dung` (nhánh `main`) và thư mục `xuong-dung/` trên nhánh `xuong-dung` của repo `suongvideo`. Sửa một nơi thì chép sang nơi kia.

KHÔNG sửa file Plan A, Plan B của `suongvideo`: chỉ đọc rồi tạo bản mới ở đây.

## Đã xong, đã chạy thử trên máy
- Gói tách lớp từ Plan A và Plan B (dữ liệu mẫu), nhận vào kho, mở trong trình sửa
- Dời, xóa, xóa khép khoảng trống, hoàn tác: hình, giọng, phụ đề, nhãn đi cùng nhau
- Thêm nhạc, cắt nhạc theo hình, xuất 1080×1920, bản xuất tự về Xưởng
- `CAI_DAT.bat` từ thư mục trống (303 giây) và `CHAY.bat`
- Plan A xuất gói ngay trong A7 (cả video không đạt QA), Plan B ngay trong ô 8 và xuất lại không cần GPU: chạy thử các ô notebook với thư mục giả
- Mô tả và hashtag tự soạn, duyệt trong Xưởng rồi trả kết quả về sổ video của Plan A (thử với lệnh `duyet` thật của Plan A, sổ giả)
- Plan B: giọng cân về -14 LUFS, phụ đề Be Vietnam Pro giống Xưởng, clip dư 0,5 giây: chạy nguyên ô 3 và ô 8 với giọng giả
- Gửi nháp TikTok với máy chủ giả lập; đăng thẳng mới có test tự động

## Chưa kiểm chứng
- `plan_a_tach_lop.ipynb` đã dựng và xuất gói trên Colab thật trưa 23/12/2026; gói đó chưa mở thử trong Xưởng
- `plan_a_theo_dac_ta.ipynb` và `plan_b_tach_lop.ipynb` chưa chạy trên Colab
- TikTok thật (cần khóa ứng dụng và tài khoản của chủ kênh)
- Google Drive cho máy tính tự nhận gói (máy này chưa cài)

## Khi quy trình cũ thay đổi
Chạy lại `loi_colab/tao_notebook.py --nguon <repo suongvideo>`. `plan_a_tach_lop` và `plan_b_tach_lop` tạo từ commit `ef88282` của nhánh `fix/plan-a`. `plan_a_theo_dac_ta` tạo từ nhánh `plan-a-blueprint` (thêm `--nguon-blueprint`).
