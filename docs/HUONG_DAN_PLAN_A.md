# Hướng dẫn dùng notebook Plan A

Plan A dựng video TikTok từ **clip bạn tự quay** và **giọng đọc AI** miễn phí (VieNeu). Bạn chép clip lên Google Drive rồi chạy một notebook trên Google Colab.

**[Mở notebook trên Colab](https://colab.research.google.com/github/tend2246/suongvideo/blob/plan-a-blueprint/notebooks/colab_plan_a.ipynb)**

> Trạng thái ngày 23/12/2026: bản trước đã chạy trọn trên Colab và ra video đạt QA. Bản này viết kịch bản theo **blueprint** (dàn ý rút từ video bán tốt, đặc tả mục 8.2 và 11.4) và **chưa chạy trên Colab**. Lần đầu nên dựng 1 video. Bản cũ viết theo bảng gen vẫn nằm ở nhánh `fix/plan-a`.

## 1. Chuẩn bị

### Clip
1. Trên Drive, tạo thư mục `suongvideo/source/<mã>/`, ví dụ `suongvideo/source/hopsac/`.
2. Chép clip gốc (MP4, MOV) vào đó. Clip iPhone HDR được tự đổi màu; file gốc không bị sửa.
3. Có thể chia thư mục con làm ghi chú: `mo_hop`, `can_canh`, `cach_dung`.

Cách quay: mỗi động tác một clip, 5–8 giây, quay dọc, sản phẩm luôn trong khung. Muốn nói thông số nào thì cần một cảnh cận hoặc cảnh đang dùng.

### Quay đủ loại cảnh
Blueprint cần cảnh cho từng bước, không chỉ cảnh xoay hộp. Nên có thêm: tay đang dùng sản phẩm, sản phẩm đặt ở nơi hay dùng (bàn làm việc, trong túi), thao tác thật chứng minh được điều muốn nói, sản phẩm cạnh vật quen để thấy kích cỡ. Thiếu cảnh nào thì phần A4 và A5 ghi rõ "nên quay thêm".

**Nên có bạn trong khung hình.** [TikTok Shop](https://seller-vn.tiktok.com/university/essay?knowledge_id=804038757336849&lang=vi-VN) nêu loạt video chỉ có sản phẩm hoặc bàn tay, kèm giọng máy, là một ví dụ về nội dung lặp lại. Lúc quay thì đừng nói: tiếng gốc bị tắt và thay bằng giọng AI, nên miệng cử động sẽ lệch lời. Quay lúc đang đeo, đang bấm, đang nhìn sản phẩm là hợp nhất. Người khác lọt vào hình thì phải được họ đồng ý, không thì bỏ tick `DUNG_CANH_CO_MAT` hoặc loại đoạn đó trong `duyet.html`.

### Blueprint: dàn ý từ video bán tốt
Phần A4 đọc bộ video học `suongvideo/out/gen/state/factory.db` (do notebook tìm gen trội tạo ra), chọn video bán tốt cùng loại hàng, chấm điểm, rồi rút ra **dàn ý**: mở đầu kiểu gì, nói những ý nào theo thứ tự nào, phải cho thấy gì, gỡ băn khoăn nào. Không lấy hình, tiếng, lời hay thông số của video học.

Bước nào cần thông tin bạn chưa khai (giá, số liệu, lợi ích) thì máy thay bằng bước khác và ghi lý do. Vì vậy `THONG_TIN` càng đủ thì lời càng ít phải tả vỏ hộp.

### Không dùng blueprint (bảng gen trội)
Bỏ tick `THEO_BLUEPRINT` ở A1 thì máy viết theo bảng gen như trước. Notebook tìm gen trội ghi kết quả vào `suongvideo/out/gen/bang_gen_troi.md`. Phần A5 tự đọc file đó, bạn không phải chép gì. Thứ tự ưu tiên:

1. Thế hệ mới nhất trong `suongvideo/out/evolution/<mã>/the_he_<N>/`, nếu có.
2. Bảng gen trội `suongvideo/out/gen/bang_gen_troi.json` hoặc `.md`.
3. Không có cả hai thì dùng công thức khởi điểm của dự án.

Máy chỉ lấy **công thức**: kiểu mở đầu, ý chính, kiểu hình, cấu trúc, độ dài. Không lấy hình, tiếng hay lời của video học; câu nào trùng từ 6 từ liền với lời video học thì bị trả lại.

Gen nào chưa làm được thì A5 ghi rõ lý do. Ví dụ `Chưa dùng được gen “nói giá ngay câu đầu”: chưa có thông tin này trong ô THONG_TIN` nghĩa là bạn cần khai giá.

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
| **A3** | Tách clip thành đoạn, dán nhãn, bỏ khúc trống | Nên duyệt nhãn (xem dưới) |
| **A4** | Lập blueprint từ video học, in ra bằng chữ thường | **Đọc, điền số thứ tự vào `DUYET_BLUEPRINT`** rồi chạy tiếp từ A4. Chỉ làm một lần |
| **A5** | Chọn cảnh cho từng bước, viết lời, sửa câu hỏng, chấm điểm | Không. Lần đầu lâu, lần sau dùng lại |
| **A6** | Đọc và chọn kịch bản | Đọc, muốn đổi thì điền mã kịch bản |
| **A7** | Đọc giọng, ghép mỗi câu với một cảnh | **Đọc lại từng câu**, nhất là con số |
| **A8** | Dựng video, kiểm lỗi (QA), chấm điểm | Xem các dòng `Cảnh báo:`, `QA:` và `Nên xem lại câu` |
| **A9** | Xem video | Xem hết video, bật tiếng |
| **A10** | Duyệt video, xem video nào trùng nhau | Điền mã vào `DUYET` hoặc `BO`, rồi chạy riêng ô này |

**Lần đầu, Run all dừng ở A4** để bạn đọc blueprint. Điền `DUYET_BLUEPRINT`, ví dụ `1,3` hoặc `tất cả`, bấm vào ô A4 rồi chọn **Runtime → Run cell and below**. Bản nào không hợp thì điền số vào `BO_BLUEPRINT`, máy lập bản khác. Số trong hai ô này chỉ tính một lần, để sẵn cũng không duyệt hay bỏ nhầm bản khác; muốn đổi thêm thì điền mã đầy đủ `BP1_…`. Duyệt xong thì các phiên sau không phải duyệt lại.

**Đã duyệt blueprint thì Run all chạy thẳng tới A10, không dừng cho bạn chọn kịch bản.** Muốn tự chọn kịch bản thì đợi chạy xong, điền mã ở A6 rồi chạy lại từ A6.

**Duyệt nhãn sau A3:** tải `suongvideo/out/<mã>/nhan/duyet.html` về máy, mở bằng trình duyệt, sửa đoạn sai, bấm **Tải duyet.json**, đưa file đó lên lại thư mục `nhan`. Sau đó tick `KICH_BAN_MOI` và chạy lại A1, A3, A5 trở đi.

## 3. Các ô ở phần A1

| Ô | Điền gì |
|---|---|
| `TEN_SAN_PHAM` | Tên để viết vào lời thoại, bắt đầu bằng loại hàng, ví dụ `tai nghe hổ vằn`. Hai từ đầu ("tai nghe") phải có trong 3 câu đầu của kịch bản |
| `THONG_TIN` | Những gì đúng với hàng thật, cách nhau bằng `;`. Ví dụ `giá 1.709.000đ; pin 6 giờ` |
| `SAN_PHAM` | Mã viết liền, trùng tên thư mục trong `source`. `hopsac` ứng với `source/hopsac/` |
| `GIONG` | Giọng đọc |
| `SO_VIDEO` | Số video muốn dựng. Lần đầu để `1` |
| `THEO_BLUEPRINT` | Để tick. Bỏ tick thì viết theo bảng gen trội như trước |
| `KICH_BAN_MOI` | Tick khi có thêm clip, sửa nhãn hoặc đổi thông tin, và muốn viết lại kịch bản. Xong thì bỏ tick |
| `DUNG_CA_CANH_REVIEW` | Tick khi thiếu cảnh. Dùng cả cảnh hơi mờ nên phải xem kỹ |
| `DUNG_CANH_CO_MAT` | Để tick khi người trong clip là bạn hoặc người lớn đã đồng ý lên video. Đổi ô này thì chạy lại từ A3 |
| `KENH`, `QUYEN` | Bỏ trống. Chỉ dùng với ZIP video của kênh (mục 7) |
| `NHANH_CODE` | Để `plan-a-blueprint` |

**Về `THONG_TIN`:**
- Câu nào có con số không khai ở đây thì kịch bản đó không được dựng. Đơn vị cũng phải đúng: khai `pin 6 giờ` thì câu "6 ngày" bị trả lại. Số nằm trong `TEN_SAN_PHAM` thì không cần khai.
- Viết số giống cách kịch bản viết: khai `1.709.000đ` thì câu ghi `1709000đ` vẫn bị chặn.
- Tính năng, lời khen không thấy được trên hình ("bass sâu", "đeo êm") cũng phải khai thì máy mới được nói.
- Đổi `THONG_TIN` thì chạy lại A1 rồi A5 trở đi, để kịch bản có sẵn được kiểm lại theo thông tin mới.
- Mỗi lần chạy đều phải điền lại, vì lần sau để trống thì thông tin cũ hết hiệu lực.

## 4. Chọn kịch bản ở phần A6

Mỗi blueprint đã duyệt cho một kịch bản, tối đa 3. Mỗi câu ghi kèm bước của nó, ví dụ **tình huống dùng**, **lợi ích**. Cuối kịch bản có mục **Nên quay thêm hoặc khai thêm**: đó là các bước máy phải dùng cảnh tạm vì chưa có cảnh hợp.

- **DANG**: không có lỗi lời và điểm kỹ thuật từ 7/10. Bản tốt nhất đứng đầu; ô `KICH_BAN` để trống thì notebook lấy bản đó.
- **SUA**: có lỗi lời, hoặc điểm thấp. Không có bản DANG nào thì notebook lấy bản chỉ bị điểm thấp; bản có lỗi lời không bao giờ tự dựng. Bạn đọc thấy ổn thì điền mã, ví dụ `KB03`.
- Lời quá ngắn cho video 15 giây cũng bị trả lại. 3 câu đầu không gọi tên sản phẩm cũng vậy.
- Dòng `chung 6/9 cảnh với …` nghĩa là hai kịch bản dùng lại phần lớn hình của nhau. Vẫn dựng được, nhưng chỉ nên đăng một bản, hoặc quay thêm cảnh rồi viết lại.
- Trước khi trả kịch bản, máy chỉ viết lại **câu bị lỗi**, câu đã đạt giữ nguyên. Câu giữa sửa mãi không được thì bỏ, nên kịch bản có thể ngắn hơn dự định.
- **HUY**: không dựng được (chỉ có ở kịch bản viết từ video của kênh).

Mỗi kịch bản có lỗi thì lý do ghi ngay bên dưới. Máy kiểm hai lớp: quy tắc cứng (số, đơn vị, từ cấm, độ dài) rồi một model đọc từng câu xem có ý nào không thấy trên hình và chưa khai. Model có thể sót hoặc bắt nhầm, nên bạn vẫn phải đọc.

**Điểm máy chấm chỉ để tham khảo**: chưa được đối chiếu với điểm người chấm. Kịch bản được chấm từ lời và mô tả cảnh; video được chấm lại từ khung hình ở A8.

Sửa tay `scripts/latest.json` thì chạy lại A5 để kiểm lại câu đã sửa.

Chọn nhiều kịch bản: `KB03,KB07`. Sau đó chạy lại **A6, A7, A8, A9**.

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

**Duyệt ở A10:** điền mã kịch bản (`KB01`, tính video dựng gần nhất) hoặc tên video. Dòng `TRÙNG` ở A8 nghĩa là cả lời lẫn cảnh gần giống một video trước, không nên đăng cả hai trên cùng một kênh. Dòng `GẦN GIỐNG` nghĩa là lời khác nhưng từ nửa số cảnh trở lên giống nhau: TikTok Shop vẫn có thể coi là [video lặp lại](https://seller-vn.tiktok.com/university/essay?knowledge_id=5393782430680848&lang=vi-VN), và từ 5 video như vậy trong 7 ngày thì bị giới hạn số video gắn giỏ.

## 6. Khi bị dừng

Nhìn dòng `Dừng:` hoặc dòng `KHÔNG lập được kế hoạch` phía trên lỗi đỏ. Sửa xong thì chạy lại từ phần được ghi trong bảng.

| Phần | Thông báo | Cách sửa | Chạy lại từ |
|---|---|---|---|
| A2 | `git clone` lỗi | Kiểm tra mạng và ô `NHANH_CODE` ở A1 | A2 |
| A2 | `Chưa bật GPU` | Chọn GPU ở Change runtime type | Run all |
| A3 | `chưa có clip nào trong …` | Kiểm tra thư mục trên Drive và ô `SAN_PHAM` | A1 rồi A3 |
| A4 | `chưa duyệt blueprint nào` | Bình thường ở lần đầu. Đọc rồi điền `DUYET_BLUEPRINT` | A4 |
| A4 | `chưa có bộ video học` | Chạy notebook tìm gen trội trước, hoặc bỏ tick `THEO_BLUEPRINT` | A1 rồi A4 |
| A4 | `chưa ghi được việc duyệt` | `NGUOI_DUYET` phải là người có vai reviewer trong `configs/team.yaml` | A4 |
| A5 | `mới có … cảnh dùng được` | Quay thêm, hoặc duyệt thêm cảnh | A3 |
| A7 | `không có kịch bản nhãn DANG` | Điền một mã SUA ở A6, hoặc tick `KICH_BAN_MOI` | A6, hoặc A1 rồi A5 |
| A7 | `có số … chưa khai ở ô THONG_TIN` | Số đúng thì khai thêm. Số sai thì chọn kịch bản khác | A1 rồi A5 |
| A7 | `kho cảnh chưa có cảnh nào dùng được` | Tick `DUNG_CA_CANH_REVIEW`, hoặc tải thêm video | A1 rồi A7 |
| A7 | `không có cảnh nào đủ dài và hợp nội dung` | Như trên, hoặc chọn kịch bản khác | A1 rồi A7 |
| A7 | `thiếu cảnh khác nhau` | Như trên. Mỗi câu cần một cảnh riêng | A1 rồi A7 |
| A8 | `CHẶN: thời lượng …` | Video phải dài 15–60 giây. Chọn kịch bản khác | A6 |
| A8 | `không tải được font phụ đề` | Lỗi mạng, thử lại | A8 |
| A8 | `KHÔNG đạt QA` | Đọc các dòng `QA:`, xem video trong `qa_khong_dat/` | A6, chọn kịch bản khác |

- **Đổi ô nào ở A1 thì phải chạy lại ô A1 trước**, rồi mới chạy phần cần làm.
- **Quay thêm** thì chép clip vào cùng thư mục, tick `KICH_BAN_MOI`, chạy lại A1 rồi từ A3. Clip cũ không phải dán nhãn lại.
- **Colab ngắt kết nối** thì chọn Run all lại. Kịch bản và cảnh đã xử lý được lưu trên Drive nên không phải làm lại từ đầu, nhưng cài máy ở A2 thì phải chạy lại.
- **Lỗi khác:** gửi tên phần (ví dụ A7) và khoảng 20 dòng cuối cùng cho người hỗ trợ.

## 7. Dùng video của kênh đã đồng ý

Khi không có thư mục `source/<mã>/`, notebook dùng `suongvideo/footage/footage_<mã>.zip`:

1. Bấm đúp `tai_video.cmd` trong thư mục dự án, dán link video của kênh, ghi chủ kênh đồng ý ở đâu, ngày nào.
2. Đợi tải xong rồi kiểm tra file ZIP đã có trên Drive.
3. Ở A1, điền `KENH` (ví dụ `@tainghehovan`) và `QUYEN` (ví dụ `đồng ý qua Zalo ngày 16/12`).

Chỉ dùng video của kênh đã cho phép. Video tham khảo của người khác không được đưa vào đây.
