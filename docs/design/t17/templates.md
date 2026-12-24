# T17 · Dựng nhanh với 32 template

Sau khi cài dự án và FFmpeg, phần áp template chỉ dùng CPU, Python và FFmpeg trên máy. Không cần API key, không gửi video lên mạng, không gọi mô hình, không tiêu token. Tạo kịch bản, làm giọng đọc, tạo hình 3D hoặc tải tư liệu là công việc riêng. Nếu đã có giọng và nhạc trong MP4 thì T17 giữ chúng và có thể trộn thêm âm nhấn.

## Cách nhanh nhất trên Windows

1. Mở thư mục `suongvideo`. Nếu chưa có `.venv`, chạy `CAI_DAT.bat`. Kiểm tra [FFmpeg và FFprobe](../../tasks/T17.md#chay-thu). Cần FFmpeg có libass, libx264 và bộ lọc âm thanh. Dùng Segoe UI Black và Consolas nếu muốn kiểu chữ giống bản thử trên Windows.
2. Chọn một MP4 có quyền sử dụng. Cần 9:16 dọc, SDR, pixel vuông, không xoay, 30 hoặc 60 fps cố định, dài tối đa 180 giây, một luồng hình và một luồng tiếng khớp thời lượng. Nên thử clip 6–20 giây trước.
3. Kéo **một** MP4 vào [T17.cmd](../../../T17.cmd). Hoặc nhấp đúp file lệnh, kéo video vào cửa sổ hiện ra rồi Enter. Chọn `1` để dựng mẫu AERO hoặc `1,4,10` để so AERO, Noel và bar. Dùng danh sách hiện trên máy nếu đã chỉnh YAML.
4. Khi chưa có hồ sơ, nhập đúng loại quyền `owned` (tự tạo), `shop_owned` (của shop) hoặc `licensed` (được cấp phép), rồi ghi rõ căn cứ. Nếu chưa có quyền, nhấn Enter để dừng. Công cụ lưu mã SHA-256 vào `ten-video.rights.json`. Đối với giấy phép có hạn, bổ sung trường `expires_at` theo ISO 8601 kèm múi giờ trong hồ sơ trước khi chạy. Không dùng video tham khảo trong reference_cache để xuất bản.
5. Nếu thiếu `ten-video.markers.json`, nhập `none` khi chưa có chữ trên hình. Nếu đã có chữ, nhập `burned`. Nhập vùng được vẽ theo bốn số từ 0 đến 1, lần lượt trái, trên, phải, dưới. Ví dụ `0.06,0.08,0.94,0.82` cho video chưa có chữ hoặc `0.08,0.10,0.92,0.62` nếu phía dưới đã có chữ và vùng phía trên trống. Vùng này giới hạn đồ họa và tiêu đề. Intro và chuyển cảnh biến đổi toàn khung, nên dùng vùng bảo vệ ở bước 6 nếu có chi tiết cần giữ nguyên.
6. Nhập giây cần giữ nguyên, ví dụ `2-4,6-7.5`, hoặc Enter khi không có. Khi chưa có chữ, nhập thêm câu mở và câu kết tối đa 24 ký tự mỗi câu. Enter dùng câu mặc định của từng mẫu. Hai file JSON lưu cạnh video và được dùng lại. Muốn thay nội dung, chỉnh markers trước lần tiếp theo.
7. Đợi chương trình in đường dẫn. Mở **preview.mp4** khi chọn một bản, **index.html** khi chọn nhiều bản. Các thư mục mới nằm dưới `data/runs/t17`. Xem lại video có tiếng, kiểm tra số liệu, vùng chữ, lời nhắc, độ sáng và quyền trước khi dùng. Không có bước tự đăng.

Khi video có phụ đề dính vào hình, T17 chỉ trang trí vùng đã cho phép. Muốn sử dụng đủ intro, chuyển cảnh và phụ đề mới, nên dùng nguồn sạch hoặc đặt template trước bước đốt phụ đề trong pipeline.

## Chọn phong cách

Các số theo thứ tự mặc định. Mỗi dòng trong [effects_templates.yaml](../../../configs/effects_templates.yaml) là một cách phối cụ thể.

| Số | Mã | Dùng thử khi cần |
|---|---|---|
| 01 | aero_review | Khung trượt, xé giấy, tuyết và số vàng như mẫu AERO |
| 02 | frost_lab | Vòng sáng, kéo màu, tuyết công nghệ |
| 03 | winter_glow | Mở rèm, tuyết và giấy xé |
| 04 | noel | Đèn Giáng sinh, tuyết và ruy băng |
| 05 | noel_gold | Mở hình thoi, đèn vàng, giấy xé |
| 06 | tet_lantern | Đèn lồng đỏ và ruy băng |
| 07 | tet_blossom | Hoa xuân rơi, chuyển giấy |
| 08 | mid_autumn | Đèn lồng, vòng tròn lan rộng |
| 09 | new_year | Khung phóng lớn, pháo giấy và tia sáng |
| 10 | club_neon | Chùm đèn xanh hồng và vệt màu |
| 11 | club_laser | Tia laser tím xanh, quét chéo |
| 12 | storm | Mưa xiên, sét và xé giấy |
| 13 | rainy_night | Mưa đêm, chuyển mờ |
| 14 | ember | Tàn lửa bay lên |
| 15 | cyber_scan | Vệt quét, số điện tử và góc ngắm |
| 16 | arcade | Ô pixel rơi |
| 17 | speed_run | Vệt tốc độ, vòng nổ |
| 18 | match_day | Quét dọc, tia tốc độ và dải chéo |
| 19 | product_macro | Cận sản phẩm, góc ngắm, chuyển mờ |
| 20 | blueprint | Vạch kẻ, giấy xé |
| 21 | studio_gold | Bokeh vàng và quét sáng |
| 22 | sunset | Hạt sáng màu ấm |
| 23 | valentine | Trái tim hồng và vòng sáng |
| 24 | sakura | Hoa hồng rơi và mờ nhẹ |
| 25 | bubble_pop | Bóng tròn và khung phóng |
| 26 | ocean | Bong bóng xanh và mở vòng |
| 27 | halloween | Dơi, hình thoi, quét chéo |
| 28 | autumn | Lá thu và xé giấy |
| 29 | countdown | Đường quét và pháo giấy. Nhập số đếm riêng trong lines |
| 30 | retro_tape | Vạch màn hình và lệch màu |
| 31 | night_sky | Sao xoay, mở hình thoi |
| 32 | minimal_white | Góc trắng, khung phóng, mờ nhẹ |

## Dùng PowerShell

Mở PowerShell tại thư mục repo. Dùng phiên đã cài môi trường. Tên thư mục đích mỗi lần phải mới.

```powershell
$env:Path = "$PWD\.venv\Scripts;$PWD\.venv\media-tools\ffmpeg\binaries\bin;$env:Path"
python -X utf8 -m src.orchestrator effects doctor
python -X utf8 -m src.orchestrator effects list
python -X utf8 -m src.orchestrator effects quick --input "D:\Video\demo.mp4"
```

Sau khi có đủ JSON, dùng trực tiếp các lệnh sau tùy nhu cầu.

```powershell
$clip = "D:\Video\demo.mp4"
python -X utf8 -m src.orchestrator effects apply --input $clip --template aero_review --seed 42 --out-dir data/runs/aero-01
python -X utf8 -m src.orchestrator effects variants --input $clip --templates aero_review,storm,noel --seed 42 --out-dir data/runs/compare-01
python -X utf8 -m src.orchestrator effects variants --input $clip --template aero_review --count 3 --out-dir data/runs/alt-01
python -X utf8 -m src.orchestrator effects variants --input $clip --templates all --out-dir data/runs/gallery-01
python -X utf8 -m src.orchestrator effects batch --input-dir "D:\Video" --template club_neon --no-text --no-sfx --out-dir data/runs/batch-01
```

- `variants` tạo trang xem thử cục bộ. Chọn mẫu để phát, gõ từ khóa để lọc, chép tên hoặc lệnh. `--templates all` render đủ 32 bản toàn thời lượng nên tốn thời gian và dung lượng. Các bản cùng template với `--count` luân phiên kiểu mở và cách phối.
- `--no-sfx` bỏ âm nhấn tổng hợp. Luồng tiếng đầu vào vẫn được mã hóa lại khi xuất. `--no-text` bỏ câu mở, câu kết và dòng chữ trong markers. Các họa tiết số điện tử vẫn có thể xuất hiện.
- `--intensity low|medium|high` điều khiển mật độ hạt và khoảng cách giữa chuyển cảnh. `--reduced-motion` dùng góc khung nhẹ, không có intro động, chuyển mạnh, âm nhấn hay tiêu đề bật. Tự động giảm hiệu ứng nếu phát hiện nguồn nhấp nháy.
- `--seed 42` giúp chạy lại cùng cách bố trí hạt trên cùng nguồn. `--preset` và `--presets` cũ vẫn dùng được. Nếu chỉ muốn xem kế hoạch, thay `apply` bằng `plan`. Dùng `effects apply --plan data/runs/plan-01/effects_plan.json --out-dir data/runs/replay-01` để dựng đúng bản đã lập. Kế hoạch cũ sẽ bị từ chối nếu nguồn, mốc, cấu hình hoặc quyết định không còn khớp.

## Tùy chỉnh lời và mốc

Ví dụ `demo.markers.json` cho **video 15 giây**. Lưu UTF-8. Không đặt mốc ngoài thời lượng. Nhập dấu chấm thập phân, không dùng thẻ ASS. Mỗi dòng tối đa 24 ký tự. T17 không nghe và tự viết lại nội dung thoại.

```json
{
  "version": 1,
  "captions": "none",
  "clear": [{"start_sec": 0, "end_sec": 15, "rect": [0.06, 0.08, 0.94, 0.84]}],
  "protected": [{"start_sec": 6, "end_sec": 9, "kind": "proof", "rect": [0, 0, 1, 1]}],
  "hook": "ĐỐ ANH EM",
  "outro": "XANH HAY TÍM?",
  "anchors": [
    {"id": "chapter", "kind": "cut", "time_sec": 5.03},
    {"id": "first-note", "kind": "sfx", "time_sec": 9.15}
  ],
  "lines": [
    {"start_sec": 1.8, "end_sec": 3.2, "top": "CHIẾC QUẠT NÀY", "bottom": "CÓ MẤY CÁNH?"},
    {"start_sec": 4.8, "end_sec": 5.9, "top": "TUA CHẬM", "bottom": "LẠI NHÉ"}
  ]
}
```

Các dòng `lines` xếp tăng dần, không đè nhau. Dòng nhập tay trùng khoảng mở hoặc kết sẽ thay câu mặc định ở khoảng đó. Các mốc `sfx` thêm chuông ngắn nếu không trùng âm nhấn khác. Không đánh dấu cảnh cần bảo vệ chỉ bằng `clear`. Dùng `protected` với `kind: proof` để bỏ toàn bộ lớp hiệu ứng ở đoạn đó. Quạt giảm tốc, đếm đúng cánh và đổi màu đèn theo hình học ở video AERO là hoạt ảnh của nguồn 3D. Template không tự nhận diện vật thể trong một MP4 bất kỳ.

## Thiết kế và tích hợp

- [Bộ lập lịch](../../../src/production/effects/templates.py) chạy trên mốc 30 fps của T17. Đầu tiên chọn intro tối đa 42 khung. Ưu tiên mốc cut do người dựng nhập, sau đó đến ranh giới cảnh FFmpeg phát hiện. Clip liền mạch từ 96 khung có thể dùng một điểm chuyển theo mốc manual/drop hoặc gần 36% thời lượng. Các chuyển tiếp theo được giãn 9, 5 hoặc 3 giây tùy cường độ. Mốc do T16 giữ và vùng bảo vệ có ưu tiên cao hơn.
- [Bộ ghép](../../../src/production/effects/graph.py) giữ khung cuối cảnh trước dưới mặt nạ giấy và mở hai mép trong 22 khung. Phần giữa giảm màu rồi trở lại màu. Kỹ thuật này không cần cắt bớt video hoặc dịch tiếng. [Đồ họa ASS](../../../src/production/effects/template_art.py) ghép hạt và chữ sau lớp hình. [Âm nhấn](../../../src/production/effects/sound.py) tổng hợp trên máy ở 48 kHz, gồm tiếng lướt, tiếng xé, tiếng bật và chuông.
- Để phối mẫu riêng, thêm một tên duy nhất trong YAML gồm 7 trường theo thứ tự intro, chuyển cảnh, họa tiết, màu chính, màu phụ, câu mở, câu kết. Tái sử dụng các tên hiệu ứng sẵn có. Dùng màu hex có dấu # trong nháy, đặt tên mẫu bằng chữ thường và gạch dưới. Giữ các mặc định nếu chỉ muốn đổi lời từng video.
- Trong [production.yaml](../../../configs/production.yaml), đổi `effects.enabled` thành `true` và `effects.preset` thành tên mẫu. Chỉ bật `effects.sfx: true` nếu muốn trộn âm nhấn vào tiếng của pipeline. Phụ đề do pipeline đảm nhiệm, template không đốt thêm chữ. Khi tắt, pipeline giữ cách dựng cũ. Các bước khác của pipeline có thể có phí riêng.

## Đọc kết quả

`summary.json` liệt kê các nguồn và bản dựng. `effects_plan.json` chứa sự kiện, tham số và lý do bỏ qua. `qa_report.json` kiểm tra thời lượng, độ sáng và âm thanh. Mã 3 là cần duyệt, kể cả khi bản nháp đã xuất thành công. Nếu không có MP4, xem `reason`, vùng an toàn và phụ đề. Mã 1 là lỗi nguồn hoặc QA. File `failed.mp4` bị loại khỏi thư viện. Mã 2 là sai lệnh, thiếu công cụ hoặc thư mục đã tồn tại. Kiểm tra tự động không bảo đảm an toàn nhạy sáng và không thay được người duyệt.
