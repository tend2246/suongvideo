# Xưởng Dựng

Phần mềm chạy trên máy Windows, nằm ngoài Colab. Colab (Plan A hoặc Plan B) chỉ dựng video; Xưởng Dựng nhận kết quả đã tách lớp, cho sửa như CapCut, rồi gửi lên TikTok qua API chính thức.

```
Colab (Plan A / Plan B)  ──►  Google Drive: suongvideo/xuong_dung/*.zip
                                        │
                                        ▼
                    Xưởng Dựng: quản lý dự án ─► trình sửa ─► bản xuất MP4 ─► TikTok
```

## Cài đặt (một lần, khoảng 5 phút, cần khoảng 2 GB trống)

1. Cài [Python 3.11 trở lên](https://www.python.org/downloads/) (đã thử với 3.12 và 3.14), [Node.js bản LTS](https://nodejs.org), [Git](https://git-scm.com/download/win).
2. Cài ffmpeg: `winget install Gyan.FFmpeg`
3. Bấm đúp `CAI_DAT.bat`, chờ tới dòng "Xong".

Mỗi lần dùng: bấm đúp `CHAY.bat`. Trình duyệt mở `http://localhost:8765/xuong/`. Nên dùng Chrome hoặc Edge. Đóng cửa sổ đen là tắt.

## Dựng hiệu ứng T17 cho Plan A

Giữ nguyên cả repo, gồm cả thư mục cha chứa `src/` và `configs/`. Nếu đã cài Xưởng từ trước, chạy lại `xuong-dung/CAI_DAT.bat` để cài thêm thư viện và khởi động lại Xưởng.

1. Nhập ZIP Plan A tách lớp từ Colab. Trong dự án, mở **Dựng hiệu ứng T17**.
2. Chọn một trong 32 mẫu, khai đúng quyền sử dụng và điền nguồn. Bấm **Dựng bản nháp T17**.
3. Dùng **Xem video** để kiểm tra các mốc cảnh báo rồi chọn **Tải MP4**. Mỗi bản lưu riêng trong `kho/<mã dự án>/t17/`. Khi đăng nhớ bật nhãn AI cho giọng đọc.

T17 dùng các lớp gốc từ Colab. Các chỉnh sửa trong OpenReel chỉ có trong bản xuất từ trình chỉnh sửa. Dựng nháp T17 giữ nguyên trạng thái duyệt. Nút đăng TikTok của Xưởng vẫn dùng bản đang chọn trong trình phát chính.

Để xử lý cả thư mục ZIP, xem [hướng dẫn T17 hàng loạt](../docs/tasks/T17.md#zip).

## Làm một video

1. **Trên Colab**: mở một trong ba notebook trong thư mục `notebooks`. Dựng xong là gói tách lớp tự vào Drive, không phải chạy thêm ô nào:
   - **Plan A theo đặc tả** (`plan_a_theo_dac_ta.ipynb`): viết kịch bản theo dàn ý rút từ video bán tốt. Lần đầu dừng ở A4 để bạn đọc và duyệt dàn ý. Dựng ở A8, duyệt video ở A10.
   - **Plan A bản trước** (`plan_a_tach_lop.ipynb`): viết theo bảng gen trội. Dựng ở A7, duyệt ở A9.
   - **Cả hai bản Plan A**: phần dựng video xuất gói cho mọi video vừa dựng, kể cả video không đạt kiểm lỗi, để bạn sửa tay. Video đã bỏ thì gói được cất vào `xuong_dung/da_bo/`, Xưởng không tự nhận.
   - **Plan B**: ô 8 xuất gói. Muốn xuất lại ở phiên khác thì chỉ cần chạy ô cuối cùng (tick `XUAT_LAI`), không cần GPU. Mỗi clip Vy làm dư 0,5 giây ở cuối để kéo dài được; đổi ở `DU_CLIP` (ô 1), để 0 thì ô 7 chạy nhanh hơn một chút.
   - Hashtag điền ở `HASHTAG` (A1 hoặc ô 1). Mô tả đăng tự soạn từ câu mở đầu và câu mời cuối của video, sửa lại được trong Xưởng.
2. **Đưa gói về máy**, một trong hai cách:
   - Có [Google Drive cho máy tính](https://www.google.com/drive/download/): Xưởng tự thấy gói mới trong `suongvideo/xuong_dung`. Nếu thư mục `suongvideo` là thư mục được chia sẻ, vào Drive trên web, chuột phải vào nó, chọn **Sắp xếp → Thêm lối tắt**, đặt vào Drive của tôi. Xưởng không tự thấy thì bấm **Thư mục nhận từ Colab** ở góc dưới bên trái để chỉ đường.
   - Không có: tải file ZIP từ Drive rồi kéo thả vào cửa sổ Xưởng.
3. **Sửa**: chọn dự án, bấm **Mở trình chỉnh sửa**. Mọi thay đổi tự lưu sau 8 giây. **Bản gốc** mở lại đúng bản từ Colab.
4. **Xuất**: bấm **Xuất** ở góc trên bên phải, rồi **Xuất video** (đừng bấm **Xuất nhanh**: nút đó xuất theo cỡ của cảnh gốc, có thể thấp hơn 1080×1920). Video tự về Xưởng, không vào thư mục Tải xuống. Mỗi lần xuất là một bản riêng, bản cũ vẫn còn.
5. **Đăng**: bấm **Về Xưởng để đăng**, đọc các mục cần xem lại, rồi **Đăng TikTok…**
6. **Duyệt (Plan A)**: duyệt ngay trong Xưởng, sau khi đã sửa, thay cho phần Duyệt video trong notebook.
   - Dự án ở bước **Sẵn sàng đăng** hoặc **Đã đăng** là đã duyệt. Xuất video xong thì dự án tự sang bước **Sẵn sàng đăng**.
   - **Bỏ dự án** là bỏ video, trừ khi video đã đăng.
   - Máy có Google Drive cho máy tính thì Plan A tự đọc kết quả ở phần dựng và phần duyệt. Không có thì bấm **Chép kết quả duyệt** ở góc dưới bên trái, rồi dán vào ô `TU_XUONG` ở phần duyệt (A9, hoặc A10 ở bản theo đặc tả).

### Các lớp trong trình sửa

| Lớp | Nội dung |
|---|---|
| Nhãn AI | Chữ "Nhân vật do AI tạo" trên hình (chỉ Plan B) |
| Phụ đề | Mỗi dòng một khối, sửa chữ được, có từ nhấn màu vàng |
| Cảnh | Hình từng cảnh, chưa in phụ đề. Plan A có dư tối đa 1 giây mỗi đầu, clip của Plan B dư khoảng 0,5 giây ở cuối để kéo dài |
| Giọng đọc | Giọng riêng của từng cảnh |
| Nhạc nền | Nhạc, tự nhỏ lại khi có giọng (nếu bản dựng có nhạc) |

Dời, cắt hay xóa một cảnh thì giọng, phụ đề và nhãn của cảnh đó đi theo. Muốn sửa riêng từng lớp, tắt nút mắt xích trên thanh công cụ.

- **Xóa cảnh và khép khoảng trống**: chọn cảnh, bấm `Shift+Delete`. Bấm `Delete` thì khoảng trống còn lại.
- **Thêm nhạc**: bấm **Nhập**, chọn file, rồi menu `…` của file → **Thêm vào dòng thời gian**. Nhạc dài hơn hình thì thanh dưới góc trái hiện nút **Cắt nhạc theo hình**. Chọn khối nhạc, vào tab **Âm thanh** để giảm âm lượng; bản dựng của Colab để nhạc khoảng 15–20%.

## Kết nối TikTok (một lần)

Bạn phải tự làm phần này vì cần tài khoản của bạn.

1. Vào [developers.tiktok.com/apps](https://developers.tiktok.com/apps/), tạo ứng dụng, bật **Login Kit** (nền tảng Desktop) và **Content Posting API**.
2. Thêm địa chỉ chuyển hướng `http://localhost:8765/tiktok/callback/`.
3. Xin các quyền `user.info.basic`, `video.upload`, `video.publish`.
4. Ở Xưởng, bấm **Kết nối TikTok**, dán Client key và Client secret, lưu, rồi đăng nhập. Khóa nằm trong Windows Credential Manager, không ghi ra file.

### TikTok cho phép tới đâu

| Cách gửi | Kết quả | Giới hạn |
|---|---|---|
| **Gửi vào nháp** (mặc định) | Video vào hộp thư của app TikTok, bạn mở lên gắn giỏ hàng rồi bấm đăng | Tối đa 5 bản nháp đang chờ trong 24 giờ. Không gửi kèm được mô tả: Xưởng có nút chép để dán |
| **Đăng thẳng** | Lên thẳng trang cá nhân | Ứng dụng chưa qua duyệt của TikTok chỉ đăng được ở chế độ "Chỉ mình tôi" |

TikTok không duyệt công cụ chỉ dùng cho tài khoản của chính mình hay nhóm mình, nên đừng trông vào việc đăng công khai thẳng từ máy. API cũng không có chỗ gắn giỏ hàng. Vì hai lý do đó, **gửi vào nháp** là cách nên dùng. Chi tiết và nguồn: [docs/NGHIEN_CUU.md](docs/NGHIEN_CUU.md).

**Nhãn nội dung AI**: bật cho mọi video của cả hai Plan (Plan B có nhân vật AI, Plan A có giọng đọc AI). Đăng thẳng thì Xưởng tự bật và không cho tắt. Gửi vào nháp thì bạn phải tự bật trong app TikTok, vì API không gửi kèm được nhãn; Xưởng nhắc ở trang dự án và trước khi gửi.

## Dữ liệu nằm ở đâu

Mọi thứ ở thư mục `kho/`, mỗi dự án một thư mục con: `goc/` (gói từ Colab, không bao giờ bị sửa), `sua/` (bản đang sửa và một bản trước đó), `xuat/` (các bản MP4). **Bỏ dự án** chỉ chuyển vào `kho/_thung_rac`. `kho/` không được đẩy lên GitHub.

## Cho người sửa code

| Đường dẫn | Việc |
|---|---|
| `loi_colab/xuat_tach_lop.py` | Đọc kết quả Plan A/B, ghi gói `xuong-dung/1`. Chỉ đọc, không đụng quy trình cũ |
| `loi_colab/tao_notebook.py` | Tạo lại các notebook khi notebook gốc hoặc `xuat_tach_lop.py` thay đổi: `python loi_colab/tao_notebook.py --nguon <repo suongvideo ở nhánh fix/plan-a> --nguon-blueprint <repo ở nhánh plan-a-blueprint>` |
| `xuong/` | Máy chủ FastAPI, kho dự án, đổi gói sang dự án OpenReel, API TikTok, giao diện |
| `editor/va.py` | Tải OpenReel đúng commit đã thử, vá, build vào `editor_dist/` |
| `editor/xuong/` | Cầu nối: mở, tự lưu, nhận bản xuất |

```
.venv\Scripts\python -m pip install pytest ruff
.venv\Scripts\python -m pytest
.venv\Scripts\ruff check .
```

Trình sửa là [OpenReel Video](https://github.com/Augani/openreel-video) (giấy phép MIT). Danh sách phần mềm bên thứ ba: [GIAY_PHEP_BEN_THU_BA.md](GIAY_PHEP_BEN_THU_BA.md).
