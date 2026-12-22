# Hướng dẫn dùng notebook Plan A

Plan A dựng video TikTok từ **cảnh quay thật** của kênh đã đồng ý và **giọng đọc AI** miễn phí (VieNeu). Bạn tải video ở máy nhà, đưa lên Google Drive, rồi chạy một notebook trên Google Colab.

**[Mở notebook trên Colab](https://colab.research.google.com/github/tend2246/suongvideo/blob/fix/plan-a/notebooks/colab_plan_a.ipynb)**

> Trạng thái ngày 22/12/2026: đã thử bằng giọng giả và cảnh giả trên máy, **chưa chạy thật trên Colab**. Lần đầu nên dựng 1 video.

## 1. Chuẩn bị (làm ở máy nhà)

1. Bấm đúp file `tai_video.cmd` trong thư mục dự án.
2. Notepad mở ra: dán link video của kênh `@tainghehovan`, mỗi dòng một link, bấm **Ctrl+S**. Link cũ để nguyên.
3. Quay lại cửa sổ đen, bấm phím bất kỳ, rồi ghi chủ kênh đồng ý ở đâu, ngày nào (ví dụ `Zalo 16/12`).
4. Đợi tải xong. Mỗi video cách nhau 15 giây; video đã tải thì tự bỏ qua.
5. Kiểm tra trên Google Drive đã có file `suongvideo/footage/footage_tainghe.zip`. Chưa có thì kéo file đó từ thư mục `data\colab_bundles` lên.

Chỉ dùng video của kênh đã cho phép. Video tham khảo của người khác không được đưa vào đây.

## 2. Chạy notebook

1. Mở link ở đầu trang, đăng nhập đúng tài khoản Google có file ZIP.
2. **File → Save a copy in Drive** để giữ lại những gì bạn điền. Bản sao không tự cập nhật khi notebook gốc thay đổi.
3. **Runtime → Change runtime type → L4** hoặc **A100**.
4. Điền phần **A1** (xem mục 3).
5. **Runtime → Run all**, bấm đồng ý khi Colab xin quyền vào Drive.

| Phần | Nhiệm vụ | Bạn cần làm |
|---|---|---|
| **A1** | Cài đặt | Điền các ô |
| **A2** | Nối Drive và cài máy | Đồng ý cho vào Drive |
| **A3** | Nạp cảnh quay, bỏ cảnh có mặt người | Không |
| **A4** | Viết kịch bản | Không. Lần đầu lâu, lần sau dùng lại |
| **A5** | Đọc và chọn kịch bản | Đọc, muốn đổi thì điền mã kịch bản |
| **A6** | Đọc giọng, ghép mỗi câu với một cảnh | **Đọc lại từng câu**, nhất là con số |
| **A7** | Dựng video và kiểm lỗi (QA) | Xem các dòng `Cảnh báo:` và `QA:` |
| **A8** | Xem video | Xem hết video, bật tiếng |

**Run all chạy thẳng tới A8, không dừng cho bạn chọn.** Muốn tự chọn kịch bản thì đợi chạy xong, điền mã ở A5 rồi chạy lại từ A5.

## 3. Các ô ở phần A1

| Ô | Điền gì |
|---|---|
| `QUYEN` | **Bắt buộc.** Chủ kênh đồng ý ở đâu, ngày nào. Ví dụ `đồng ý qua Zalo ngày 16/12` |
| `TEN_SAN_PHAM` | Tên để viết vào lời thoại |
| `THONG_TIN` | Những gì đúng với hàng thật, cách nhau bằng `;`. Ví dụ `giá 1.709.000đ; pin 6 giờ` |
| `SAN_PHAM` | Mã viết liền, trùng tên file ZIP. `tainghe` ứng với `footage_tainghe.zip` |
| `KENH` | Kênh của cảnh quay, ví dụ `@tainghehovan` |
| `GIONG` | Giọng đọc |
| `SO_VIDEO` | Số video muốn dựng. Lần đầu để `1` |
| `KICH_BAN_MOI` | Tick khi có thêm video hoặc đổi thông tin, và muốn viết lại kịch bản. Xong thì bỏ tick |
| `DUNG_CA_CANH_REVIEW` | Tick khi thiếu cảnh. Dùng cả cảnh hơi mờ nên phải xem kỹ |
| `NHANH_CODE` | Để `fix/plan-a`. Đổi thành `main` khi nhánh này đã gộp |

**Về `THONG_TIN`:**
- Câu nào có con số không khai ở đây thì kịch bản đó không được dựng. Tên sản phẩm có số (ví dụ `1571AM`) cũng cần khai.
- Viết số giống cách kịch bản viết: khai `1.709.000đ` thì câu ghi `1709000đ` vẫn bị chặn.
- Số viết bằng chữ ("sáu giờ") và lời khen không có số không bị kiểm. Bạn phải tự đọc.
- Mỗi lần chạy đều phải điền lại, vì lần sau để trống thì thông tin cũ hết hiệu lực.

## 4. Chọn kịch bản ở phần A5

- **DANG**: dùng được. Ô `KICH_BAN` để trống thì notebook lấy các kịch bản DANG đầu tiên.
- **SUA**: cần xem lại. Bạn đọc thấy ổn thì điền mã, ví dụ `KB03`.
- **HUY**: không dựng được (chép lời video nguồn hoặc có từ cấm).

Chọn nhiều kịch bản: `KB03,KB07`. Sau đó chạy lại **A5, A6, A7, A8**.

## 5. Lấy kết quả

Trên Drive, trong `suongvideo/out/tainghe/plan_a/`:

| Thư mục, file | Nội dung |
|---|---|
| `videos/*.mp4` | Video đạt QA, hoặc có cảnh báo cần xem kỹ. Khổ dọc 1080×1920 |
| `videos/*_qa.json` | Báo cáo kiểm lỗi |
| `videos/*_ke_hoach.json` | Câu nào đi với cảnh nào |
| `qa_khong_dat/` | Video không đạt QA, không nên đăng |

**Trước khi đăng, tự kiểm:** giá và thông số đúng chưa, giọng đọc có sai chữ không, hình có hợp với lời không, phụ đề có che sản phẩm không. Notebook không chấm điểm nội dung và không tự đăng.

## 6. Khi bị dừng

Nhìn dòng `Dừng:` hoặc dòng `KHÔNG lập được kế hoạch` phía trên lỗi đỏ. Sửa xong thì chạy lại từ phần được ghi trong bảng.

| Phần | Thông báo | Cách sửa | Chạy lại từ |
|---|---|---|---|
| A1 | `Điền ô QUYEN trước` | Điền ô `QUYEN` | A1 |
| A3 | `chưa có …footage_….zip` | Đưa ZIP lên đúng thư mục Drive, kiểm tra ô `SAN_PHAM` | A3 |
| A6 | `không có kịch bản nhãn DANG` | Điền một mã SUA ở A5, hoặc tick `KICH_BAN_MOI` | A5, hoặc A1 rồi A4 |
| A6 | `có số … chưa khai ở ô THONG_TIN` | Số đúng thì khai thêm. Số sai thì chọn kịch bản khác | A1 rồi A6 |
| A6 | `kho cảnh chưa có cảnh nào dùng được` | Tick `DUNG_CA_CANH_REVIEW`, hoặc tải thêm video | A1 rồi A6 |
| A6 | `không có cảnh nào đủ dài và hợp nội dung` | Như trên, hoặc chọn kịch bản khác | A1 rồi A6 |
| A6 | `thiếu cảnh khác nhau` | Như trên. Mỗi câu cần một cảnh riêng | A1 rồi A6 |
| A7 | `CHẶN: thời lượng …` | Video phải dài 15–60 giây. Chọn kịch bản khác | A5 |
| A7 | `không tải được font phụ đề` | Lỗi mạng, thử lại | A7 |
| A7 | `KHÔNG đạt QA` | Đọc các dòng `QA:`, xem video trong `qa_khong_dat/` | A5, chọn kịch bản khác |

- **Đổi ô nào ở A1 thì phải chạy lại ô A1 trước**, rồi mới chạy phần cần làm.
- **Tải thêm video** thì đưa ZIP mới lên Drive rồi chạy từ A3.
- **Colab ngắt kết nối** thì chọn Run all lại. Kịch bản và cảnh đã xử lý được lưu trên Drive nên không phải làm lại từ đầu, nhưng cài máy ở A2 thì phải chạy lại.
- **Lỗi khác:** gửi tên phần (ví dụ A6) và khoảng 20 dòng cuối cùng cho người hỗ trợ.
