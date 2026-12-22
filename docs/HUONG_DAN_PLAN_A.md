# Hướng dẫn dùng notebook Plan A

Plan A dựng video TikTok từ **clip bạn tự quay** và **giọng đọc AI** miễn phí (VieNeu). Bạn chép clip lên Google Drive rồi chạy một notebook trên Google Colab.

**[Mở notebook trên Colab](https://colab.research.google.com/github/tend2246/suongvideo/blob/fix/plan-a/notebooks/colab_plan_a.ipynb)**

> Trạng thái ngày 23/12/2026: bản trước đã chạy trọn trên Colab và ra video đạt QA. Bản này (nối bảng gen, sửa từng câu, duyệt video) đã chạy trọn trên máy với clip thật, model 9b và giọng thật, **chưa chạy trên Colab**. Lần đầu nên dựng 1 video.

## 1. Chuẩn bị

### Clip
1. Trên Drive, tạo thư mục `suongvideo/source/<mã>/`, ví dụ `suongvideo/source/hopsac/`.
2. Chép clip gốc (MP4, MOV) vào đó. Clip iPhone HDR được tự đổi màu; file gốc không bị sửa.
3. Có thể chia thư mục con làm ghi chú: `mo_hop`, `can_canh`, `cach_dung`.

Cách quay: mỗi động tác một clip, 5–8 giây, quay dọc, sản phẩm luôn trong khung, không lộ mặt. Muốn nói thông số nào thì cần một cảnh cận hoặc cảnh đang dùng.

### Nối với giai đoạn trước (tìm gen trội)
Notebook tìm gen trội ghi kết quả vào `suongvideo/out/gen/bang_gen_troi.md`. Phần A4 tự đọc file đó, bạn không phải chép gì. Thứ tự ưu tiên:

1. Thế hệ mới nhất trong `suongvideo/out/evolution/<mã>/the_he_<N>/`, nếu có.
2. Bảng gen trội `suongvideo/out/gen/bang_gen_troi.json` hoặc `.md`.
3. Không có cả hai thì dùng công thức khởi điểm của dự án.

Máy chỉ lấy **công thức**: kiểu mở đầu, ý chính, kiểu hình, cấu trúc, độ dài. Không lấy hình, tiếng hay lời của video học; câu nào trùng từ 6 từ liền với lời video học thì bị trả lại.

Gen nào chưa làm được thì A4 ghi rõ lý do. Ví dụ `Chưa dùng được gen “nói giá ngay câu đầu”: chưa có thông tin này trong ô THONG_TIN` nghĩa là bạn cần khai giá.

Bảng gen hiện có rút từ 57 video, phần lớn là video quảng cáo, nên chỉ là gợi ý ban đầu, chưa phải công thức chắc chắn bán được.

## 2. Chạy notebook

1. Mở link ở đầu trang.
2. **File → Save a copy in Drive** để giữ lại những gì bạn điền. Bản sao không tự cập nhật khi notebook gốc thay đổi.
3. **Runtime → Change runtime type → L4** hoặc **A100**. T4 cũng chạy, nhưng dùng model nhỏ hơn nên nhãn và lời kém hơn.
4. Điền phần **A1** (xem mục 3).
5. **Runtime → Run all**, bấm đồng ý khi Colab xin quyền vào Drive.

| Phần | Nhiệm vụ | Bạn cần làm |
|---|---|---|
| **A1** | Cài đặt | Điền các ô |
| **A2** | Nối Drive và cài máy | Đồng ý cho vào Drive |
| **A3** | Tách clip thành đoạn, dán nhãn, bỏ khúc trống và cảnh có mặt người | Nên duyệt nhãn (xem dưới) |
| **A4** | Lấy công thức gen, xếp cảnh, viết lời, sửa câu hỏng, chấm điểm | Không. Lần đầu lâu, lần sau dùng lại |
| **A5** | Đọc và chọn kịch bản | Đọc, muốn đổi thì điền mã kịch bản |
| **A6** | Đọc giọng, ghép mỗi câu với một cảnh | **Đọc lại từng câu**, nhất là con số |
| **A7** | Dựng video, kiểm lỗi (QA), chấm điểm | Xem các dòng `Cảnh báo:`, `QA:` và `Nên xem lại câu` |
| **A8** | Xem video | Xem hết video, bật tiếng |
| **A9** | Duyệt video, xem video nào trùng nhau | Điền mã vào `DUYET` hoặc `BO`, rồi chạy riêng ô này |

**Run all chạy thẳng tới A9, không dừng cho bạn chọn.** Muốn tự chọn kịch bản thì đợi chạy xong, điền mã ở A5 rồi chạy lại từ A5.

**Duyệt nhãn sau A3:** tải `suongvideo/out/<mã>/nhan/duyet.html` về máy, mở bằng trình duyệt, sửa đoạn sai, bấm **Tải duyet.json**, đưa file đó lên lại thư mục `nhan`. Sau đó tick `KICH_BAN_MOI` và chạy lại A1, A3, A4 trở đi.

## 3. Các ô ở phần A1

| Ô | Điền gì |
|---|---|
| `TEN_SAN_PHAM` | Tên để viết vào lời thoại |
| `THONG_TIN` | Những gì đúng với hàng thật, cách nhau bằng `;`. Ví dụ `giá 1.709.000đ; pin 6 giờ` |
| `SAN_PHAM` | Mã viết liền, trùng tên thư mục trong `source`. `hopsac` ứng với `source/hopsac/` |
| `GIONG` | Giọng đọc |
| `SO_VIDEO` | Số video muốn dựng. Lần đầu để `1` |
| `KICH_BAN_MOI` | Tick khi có thêm clip, sửa nhãn hoặc đổi thông tin, và muốn viết lại kịch bản. Xong thì bỏ tick |
| `DUNG_CA_CANH_REVIEW` | Tick khi thiếu cảnh. Dùng cả cảnh hơi mờ nên phải xem kỹ |
| `KENH`, `QUYEN` | Bỏ trống. Chỉ dùng với ZIP video của kênh (mục 7) |
| `NHANH_CODE` | Để `fix/plan-a`. Đổi thành `main` khi nhánh này đã gộp |

**Về `THONG_TIN`:**
- Câu nào có con số không khai ở đây thì kịch bản đó không được dựng. Đơn vị cũng phải đúng: khai `pin 6 giờ` thì câu "6 ngày" bị trả lại. Số nằm trong `TEN_SAN_PHAM` thì không cần khai.
- Viết số giống cách kịch bản viết: khai `1.709.000đ` thì câu ghi `1709000đ` vẫn bị chặn.
- Tính năng, lời khen không thấy được trên hình ("bass sâu", "đeo êm") cũng phải khai thì máy mới được nói.
- Đổi `THONG_TIN` thì chạy lại A1 rồi A4 trở đi, để kịch bản có sẵn được kiểm lại theo thông tin mới.
- Mỗi lần chạy đều phải điền lại, vì lần sau để trống thì thông tin cũ hết hiệu lực.

## 4. Chọn kịch bản ở phần A5

- **DANG**: không có lỗi lời và điểm kỹ thuật từ 7/10. Bản tốt nhất đứng đầu; ô `KICH_BAN` để trống thì notebook lấy bản đó.
- **SUA**: có lỗi lời, hoặc điểm thấp. Không có bản DANG nào thì notebook lấy bản chỉ bị điểm thấp; bản có lỗi lời không bao giờ tự dựng. Bạn đọc thấy ổn thì điền mã, ví dụ `KB03`.
- Lời quá ngắn cho video 15 giây cũng bị trả lại.
- Trước khi trả kịch bản, máy chỉ viết lại **câu bị lỗi**, câu đã đạt giữ nguyên. Câu giữa sửa mãi không được thì bỏ, nên kịch bản có thể ngắn hơn dự định.
- **HUY**: không dựng được (chỉ có ở kịch bản viết từ video của kênh).

Mỗi kịch bản có lỗi thì lý do ghi ngay bên dưới. Máy kiểm hai lớp: quy tắc cứng (số, đơn vị, từ cấm, độ dài) rồi một model đọc từng câu xem có ý nào không thấy trên hình và chưa khai. Model có thể sót hoặc bắt nhầm, nên bạn vẫn phải đọc.

**Điểm máy chấm chỉ để tham khảo**: chưa được đối chiếu với điểm người chấm. Kịch bản được chấm từ lời và mô tả cảnh; video được chấm lại từ khung hình ở A7.

Sửa tay `scripts/latest.json` thì chạy lại A4 để kiểm lại câu đã sửa.

Chọn nhiều kịch bản: `KB03,KB07`. Sau đó chạy lại **A5, A6, A7, A8**.

## 5. Lấy kết quả

Trên Drive, trong `suongvideo/out/<mã>/plan_a/`:

| Thư mục, file | Nội dung |
|---|---|
| `videos/*.mp4` | Video đạt QA, hoặc có cảnh báo cần xem kỹ. Khổ dọc 1080×1920 |
| `videos/*_qa.json` | Báo cáo kiểm lỗi |
| `videos/*_ke_hoach.json` | Câu nào đi với cảnh nào |
| `videos/*_diem.json` | Điểm máy chấm video, chỉ để tham khảo |
| `so_video.json` | Sổ video: công thức, cảnh đã dùng, video trùng, bạn đã duyệt hay bỏ |
| `qa_khong_dat/` | Video không đạt QA, không nên đăng |

**Trước khi đăng, tự kiểm:** giá và thông số đúng chưa, giọng đọc có sai chữ không, hình có hợp với lời không, phụ đề có che sản phẩm không. Điểm máy chấm không thay được bước này. Notebook không tự đăng.

**Duyệt ở A9:** điền mã kịch bản (`KB01`, tính video dựng gần nhất) hoặc tên video. Dòng `TRÙNG` ở A7 nghĩa là cả lời lẫn cảnh gần giống một video trước, không nên đăng cả hai trên cùng một kênh.

## 6. Khi bị dừng

Nhìn dòng `Dừng:` hoặc dòng `KHÔNG lập được kế hoạch` phía trên lỗi đỏ. Sửa xong thì chạy lại từ phần được ghi trong bảng.

| Phần | Thông báo | Cách sửa | Chạy lại từ |
|---|---|---|---|
| A2 | `git clone` lỗi | Kiểm tra mạng và ô `NHANH_CODE` ở A1 | A2 |
| A2 | `Chưa bật GPU` | Chọn GPU ở Change runtime type | Run all |
| A3 | `chưa có clip nào trong …` | Kiểm tra thư mục trên Drive và ô `SAN_PHAM` | A1 rồi A3 |
| A4 | `mới có … cảnh dùng được` | Quay thêm, hoặc duyệt thêm cảnh | A3 |
| A6 | `không có kịch bản nhãn DANG` | Điền một mã SUA ở A5, hoặc tick `KICH_BAN_MOI` | A5, hoặc A1 rồi A4 |
| A6 | `có số … chưa khai ở ô THONG_TIN` | Số đúng thì khai thêm. Số sai thì chọn kịch bản khác | A1 rồi A4 |
| A6 | `kho cảnh chưa có cảnh nào dùng được` | Tick `DUNG_CA_CANH_REVIEW`, hoặc tải thêm video | A1 rồi A6 |
| A6 | `không có cảnh nào đủ dài và hợp nội dung` | Như trên, hoặc chọn kịch bản khác | A1 rồi A6 |
| A6 | `thiếu cảnh khác nhau` | Như trên. Mỗi câu cần một cảnh riêng | A1 rồi A6 |
| A7 | `CHẶN: thời lượng …` | Video phải dài 15–60 giây. Chọn kịch bản khác | A5 |
| A7 | `không tải được font phụ đề` | Lỗi mạng, thử lại | A7 |
| A7 | `KHÔNG đạt QA` | Đọc các dòng `QA:`, xem video trong `qa_khong_dat/` | A5, chọn kịch bản khác |

- **Đổi ô nào ở A1 thì phải chạy lại ô A1 trước**, rồi mới chạy phần cần làm.
- **Quay thêm** thì chép clip vào cùng thư mục, tick `KICH_BAN_MOI`, chạy lại A1 rồi từ A3. Clip cũ không phải dán nhãn lại.
- **Colab ngắt kết nối** thì chọn Run all lại. Kịch bản và cảnh đã xử lý được lưu trên Drive nên không phải làm lại từ đầu, nhưng cài máy ở A2 thì phải chạy lại.
- **Lỗi khác:** gửi tên phần (ví dụ A6) và khoảng 20 dòng cuối cùng cho người hỗ trợ.

## 7. Dùng video của kênh đã đồng ý

Khi không có thư mục `source/<mã>/`, notebook dùng `suongvideo/footage/footage_<mã>.zip`:

1. Bấm đúp `tai_video.cmd` trong thư mục dự án, dán link video của kênh, ghi chủ kênh đồng ý ở đâu, ngày nào.
2. Đợi tải xong rồi kiểm tra file ZIP đã có trên Drive.
3. Ở A1, điền `KENH` (ví dụ `@tainghehovan`) và `QUYEN` (ví dụ `đồng ý qua Zalo ngày 16/12`).

Chỉ dùng video của kênh đã cho phép. Video tham khảo của người khác không được đưa vào đây.
