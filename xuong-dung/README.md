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

## Tự xuất MP4 bằng OpenReel, có mẫu mưa và sấm sét

**Cách nhanh nhất trên Windows** — cài Google Chrome, chạy lại `CAI_DAT.bat` một lần khi cập nhật nhánh này. Kéo **một ZIP** từ thư mục `suongvideo/xuong_dung` trên Drive vào `AUTO_EDIT.bat`. Giữ nguyên ZIP chứa `du_an.json` và thư mục `lop/`. Xưởng dùng mẫu `storm` mặc định, tự mở Chrome ẩn, xuất và kiểm tra MP4. Không cần mở `CHAY.bat`, đăng nhập TikTok hay cung cấp khóa AI.

Khi thấy **Đã tạo**, vào `kho/AutoEdit/<mã dự án>-<mẫu>-<thời điểm>/`. Mỗi lần chạy có thư mục riêng.

- `video.mp4` là bản xem. Chỉ dùng file này sau khi có thông báo thành công.
- `project.oreel` chứa cả media và timeline. Muốn chỉnh lại, mở một dự án trong trình sửa rồi dùng menu **Tệp** để mở gói OpenReel. Hai lớp **Mưa và sét** và **Mưa và tiếng sấm** chỉnh được độc lập. Các bản chạy tự động tách riêng khỏi kho duyệt và không tự đăng.
- Mẫu `storm` có chớp sáng. Mốc sét phụ thuộc thời lượng và vị trí các cảnh, cách nhau ít nhất 2,5 giây. Cảnh quá ngắn có thể chỉ có mưa.

Ví dụ PowerShell trong thư mục `xuong-dung`. Thay tên ZIP theo file đã tải.

```powershell
$zip = "$HOME\Downloads\PA_hopsac_KB01_1226-170008.zip"
.\AUTO_EDIT.bat "$zip"
.\AUTO_EDIT.bat "$zip" --mau shop
.\AUTO_EDIT.bat "$zip" --mau nhe
.\AUTO_EDIT.bat "$zip" --mau storm --chi-du-an
```

Chọn một lệnh sau dòng khai báo ZIP. `shop` và `nhe` chỉ áp màu và chuyển cảnh. `--chi-du-an` dừng sau khi tạo gói chỉnh sửa. Để dựng lần lượt các ZIP Plan A trong một thư mục riêng, chạy đoạn sau.

```powershell
$env:XUONG_KHONG_DUNG = "1"
try {
    foreach ($file in Get-ChildItem "$HOME\Downloads" -Filter "PA_*.zip" -File) {
        .\AUTO_EDIT.bat "$($file.FullName)" --mau storm
        if ($LASTEXITCODE -ne 0) { throw "Lỗi khi dựng $($file.Name)" }
    }
} finally {
    Remove-Item Env:XUONG_KHONG_DUNG -ErrorAction SilentlyContinue
}
```

Nếu thiếu thư viện Python, Playwright hoặc trình sửa, chạy `CAI_DAT.bat lai` với mạng Internet. Nếu chỉ thấy `project.oreel` hoặc `video.part.mp4` khi yêu cầu xuất MP4, kiểm tra lỗi trong cửa sổ lệnh, Chrome, FFmpeg và dung lượng trống. Thời gian chờ OpenReel xuất MP4 là 25 phút. Có thể mở gói đã tạo và xuất tay.

## Auto Edit trong OpenReel (Plan A và B)

1. Mở Xưởng bằng `CHAY.bat`, nhập ZIP tách lớp và chọn **Mở trình chỉnh sửa** như trước.
2. Khi chưa có bản sửa, Xưởng áp mẫu `shop` lên lớp Cảnh. Mỗi cảnh có Contrast và Saturation nhẹ. Đầu và cuối video có fade. Các điểm cắt lần lượt dùng Zoom, Whip Pan phải, Color Split, Push, Film Burn, Whip Pan trái, Cross Zoom và Crossfade. Chuỗi này lặp lại nếu có thêm cảnh.
3. Bấm vào hiệu ứng hoặc chuyển cảnh để chỉnh trong OpenReel. Muốn xem lại timeline từ Colab, chọn **Bản gốc**. Nếu sửa tiếp từ bản gốc, cơ chế tự lưu của Xưởng sẽ lưu thay đổi đó như bình thường.
4. Bấm **Xuất → Xuất video** để tạo MP4. Auto Edit không tự xuất hay đăng TikTok.

Xưởng giữ nguyên thời lượng, giọng đọc, nhạc, phụ đề và nhãn AI. Hiệu ứng nằm trên hình có sẵn. Xưởng bỏ qua điểm cắt lệch quá 1 ms hoặc quá ngắn để có ít nhất 2 khung hình hiệu ứng trong giới hạn 1/3 cảnh. MP4 đơn và dự án đã có bản lưu riêng vẫn mở như cũ.

Để đổi mẫu, đóng máy chủ đang chạy rồi mở PowerShell trong thư mục `xuong-dung` và chạy hai dòng sau.

```powershell
$env:XUONG_AUTO_EDIT = "nhe"
.\CHAY.bat
```

- `nhe` dùng màu dịu hơn, luân phiên Crossfade, Wipe và Slide.
- `off` tắt Auto Edit. Giá trị không nhận diện được cũng tắt hiệu ứng.
- `shop` là mặc định. Biến trên chỉ áp dụng cho cửa sổ PowerShell hiện tại và tiến trình con.

Đổi mẫu không ghi đè bản sửa đã lưu. Chức năng này chạy cục bộ, không gọi AI. Các template dựng MP4 của T17 bên dưới vẫn chạy độc lập.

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
