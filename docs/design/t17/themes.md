# Hiệu ứng thời tiết, trang trí lễ và ánh sáng theo nhạc cho T17

Nghiên cứu kỹ thuật và thử nghiệm cục bộ ngày 18/12/2026. Bốn chủ đề dưới đây là bản thử độc lập. Các tên cấu hình trong phần thiết kế chưa có trong CLI hiện tại.

## Quyết định đề xuất

Giữ FFmpeg làm bộ ghép và mã hóa. Thêm một danh sách lớp hình theo chủ đề vào T17. Cho phép ghép một chủ đề với một preset nhấn ngắn, ví dụ tuyết Noel đi cùng Clean Review. Khi lô video dùng chung phong cách, tạo lớp trong suốt một lần rồi tái sử dụng. Chỉ vẽ lại khi cần thay chuyển động, đổi bố cục hoặc khớp những mốc nhạc mới.

Câu hỏi kỹ thuật là liệu một chủ đề có thể chạy qua nhiều cảnh, có nhiều lớp đồng thời, bám nhạc và tắt ở đoạn đo sản phẩm mà vẫn giữ đúng thời lượng và âm thanh hay không. Kết quả trên một clip tổng hợp xác nhận có thể làm được ở độ phân giải gốc. Chưa kiểm chứng trên footage thật có chữ, người nói, nhiều sản phẩm, nhiều tỷ lệ khung hay hàng trăm lượt render.

### Vì sao thay `sparkle` bằng `snow.mov` chưa đủ

- [planner.py](../../../src/production/effects/planner.py) giới hạn yêu cầu trong 120 khung, tương đương 4 giây ở 30 fps. Luật tránh va chạm loại các sự kiện chồng nhau. Các hiệu ứng trong nhóm LIGHT còn có khoảng cách tối thiểu 300 khung.
- [assets.py](../../../src/production/effects/assets.py) chỉ thay đồ họa thuộc ART. PNG có thể lặp, MOV chưa được tự lặp. [graph.py](../../../src/production/effects/graph.py) cắt lớp theo cửa sổ từng sự kiện. Việc chẻ tuyết thành nhiều sự kiện ngắn có thể làm tuyết giật về vị trí ban đầu.
- [inputs.py](../../../src/production/effects/inputs.py) bảo vệ chữ ở dải dưới khi chạy pipeline. Bản thử đã xem thủ công phần nền trên và dưới của clip quạt không có chữ. Các tọa độ này không áp dụng tự động cho video khác.

## Ba cách làm và khi nào nên chọn

| Cách làm | Phù hợp | Giới hạn |
|---|---|---|
| FFmpeg và hình vector ASS | Đường viền, biểu tượng, một vài ngôi sao, làm mờ, đổi độ sáng | Khó chỉnh nhiều hạt, độ sâu và tương tác ánh sáng qua biểu thức dài. Có thể dùng cho gói đơn giản |
| PNG hoặc MOV trong suốt dựng sẵn và FFmpeg | Khung lễ cố định, lớp tuyết hay mưa lặp, hàng loạt video dùng chung phong cách | Cần kiểm tra alpha, điểm nối vòng lặp, vùng chữ, quyền sử dụng. Chuyển động đã dựng bị cố định |
| Vẽ từng khung RGBA bằng Python và Skia rồi đưa sang FFmpeg | Đèn chạy theo nhạc, bông tuyết có gió và kích thước riêng, thay đổi theo seed hoặc hình học cảnh | Tốn công vẽ lại. Tách bước tạo lớp khỏi bước ghép và lưu lớp dùng chung nếu hình học không đổi |

[SkCanvas](https://skia.org/docs/user/api/skcanvas_overview/) cung cấp thao tác vẽ đường, hình và biến đổi tọa độ. [FFmpeg Filters](https://ffmpeg.org/ffmpeg-filters.html#overlay) có thể ghép lớp bằng alpha. [maskedmerge](https://ffmpeg.org/ffmpeg-filters.html#maskedmerge) có thể trả vùng cần giữ nguyên về hình gốc dựa trên mặt nạ. Với đèn trên nền đen, có thể thử [blend](https://ffmpeg.org/ffmpeg-filters.html#blend-1) chế độ screen trên hai luồng RGB đồng nhất, không áp dụng phép trộn RGB trực tiếp trên các kênh YUV.

## Bốn mẫu đã dựng

| Chủ đề | Hình và chuyển động | Phương án triển khai |
|---|---|---|
| Giáng sinh | Cành thông, quả châu, dây đèn vàng, tuyết nhỏ và bông gần xoay nhẹ | Khung PNG và tuyết MOV riêng. Đổi màu đèn, cỡ hạt và hướng gió theo gói. Chừa khoảng trống giữa |
| Tết | Đèn lồng lắc, hoa đào ở mép, cánh hoa rơi | Đổi khung theo độ lớn sản phẩm. Trong cảnh cận 3–6 giây đã hạ cụm hoa dưới xuống 130 px trên ảnh cao 1280 px |
| Đèn bar | Tia xanh và hồng tím quét chéo, vệt sáng dưới chân, cột sáng theo nhịp | Nhạc mẫu tự tạo có kick mỗi 0,5 giây. Dùng một xung mềm mỗi hai kick. Các cột sáng là đồ họa mô phỏng, chưa phân tích phổ âm thanh |
| Mưa bão | Hạt mưa xiên, tốc độ và độ dài khác nhau, mây, gợn nước, tia sét ở góc | Tách mưa nền lặp khỏi tia sét điều khiển theo mốc. Hạ độ đậm quanh sản phẩm. Không dùng để gợi ý khả năng chống nước của thiết bị |

Mưa ở đây là đồ họa cách điệu. [Garg và Nayar, Photorealistic Rendering of Rain Streaks](https://cave.cs.columbia.edu/old/publications/pdfs/Garg_TOG06.pdf) cho thấy vệt mưa thực thay đổi theo hướng chiếu sáng và góc nhìn. Nếu cần độ chân thực cao hơn, ưu tiên độ sâu, hướng sáng và mặt nạ vật thể trước khi tăng số lượng hạt.

## Thử nghiệm và mức tin cậy

Nguồn là một clip quạt RGB tự dựng, 5 cảnh, 15 giây, 720 × 1280, 30 fps. FFmpeg 6.0 trên Windows. Bốn mẫu được vẽ từ hình học bằng Skia, xuất luồng RGBA vào FFmpeg. Mẫu thứ năm dùng MOV tuyết lặp. Tất cả là bản xem trước, không đi qua cổng phê duyệt đăng bài.

- Cả 5 file đều giải mã được 450 khung, PTS đúng lưới 30 fps, thời lượng hình và tiếng cùng 15 giây. SHA-256 của luồng AAC sao chép trùng nguồn ở cả 5 file.
- Trong [6,9) giây, lớp chủ đề bị tắt. SSIM của đoạn đó so với nguồn sau nén nằm trong khoảng 0,994970–0,995007. Không cam kết giống từng pixel sau H.264. Một phép thử riêng dùng lớp màu đồng nhất và so MD5 trước nén khớp cả 90 khung trong đoạn khóa.
- Bộ sàng lọc 9 × 16 ô của [qa.py](../../../src/production/effects/qa.py) không báo vùng chớp nghi vấn trên 5 bản. Đây chỉ là bước lọc sơ bộ. Mặt nạ mềm quanh tâm vẫn cho phép một ít hạt và tia sáng phủ viền sản phẩm. Cần mask chính xác nếu yêu cầu giữ nguyên màu hoặc chữ.
- Mẫu tuyết tái sử dụng có 180 khung, dài 6 giây, MOV QTRLE ARGB, khoảng 15,6 MB. Hai trạng thái được tính ở giây 0 và 6 trùng nhau. Một lần đo tạo lớp mất 13,22 giây, ghép vào clip 15 giây mất 3,14 giây. Script PowerShell cho MP4 có cùng SHA-256 với bản ghép mẫu. Không suy rộng tốc độ này sang Full HD hoặc sang chủ đề khác.
- Thử nghiệm này kiểm tra kỹ thuật. Chưa có bằng chứng về tác động đến tỷ lệ xem hết, nhấp hay doanh thu.

## Hợp đồng đề xuất cho bản triển khai

Ví dụ thiết kế, chưa đọc được bằng lệnh `effects` hiện tại.

```yaml
effects:
  enabled: true
  preset: clean_review
  seed: 45
  theme:
    id: christmas
    version: 1
    clock: output_frames
    protect: [proof, captions, price, product]
    layers:
      - {asset: snow_far, loop: true, opacity: 0.40, z: 10}
      - {asset: pine_frame, loop: false, opacity: 0.92, z: 20}
      - {asset: snow_near, loop: true, opacity: 0.24, z: 30}
```

1. Danh mục tài nguyên ánh xạ mã sang file, SHA-256, quyền, phiên bản, kiểu alpha, kích thước, fps, thời lượng vòng và chi phí ánh sáng. Kiểm tra tài nguyên trước khi lập kế hoạch và trước render. Định dạng thử là PNG và MOV alpha. Khi trao đổi với phần mềm dựng có thể thử [ProRes 4444 và alpha_bits](https://ffmpeg.org/ffmpeg-codecs.html#ProRes).
2. Ghi `theme_layers` riêng cạnh `events`. Đồng hồ tính theo khung đầu ra, chạy liên tục qua điểm cắt. Ẩn lớp trong đoạn khóa nhưng vẫn tiến thời gian. Giới hạn số lớp, tổng mức sáng và vùng che phủ chung cho cả chủ đề và hiệu ứng ngắn. Giữ quy tắc bảo vệ hiện có. Khi chưa có dữ liệu vùng an toàn thì cần người duyệt.
3. Luồng ghép dự kiến là dựng cảnh và chuyển động camera, hiệu chỉnh màu, lớp môi trường và trang trí, đồ họa nhấn, cuối cùng là chữ ASS. Tính mặt nạ trong tọa độ sau crop và zoom. Nếu sản phẩm di chuyển, dùng hộp theo cảnh hoặc keyframe trước khi cân nhắc tự tracking. Không có mask thì không thể cam kết tuyết chỉ nằm sau sản phẩm.
4. Với nguồn MP4 đã dựng, dùng [stream_loop](https://ffmpeg.org/ffmpeg.html#Main-options) trước input MOV, giới hạn lớp theo số khung đầu ra, `repeatlast=0:eof_action=pass`, chỉ lấy âm thanh nguồn. Tách trường hợp PNG tĩnh, MOV lặp và MOV chỉ chạy một lần. Với A/B, giữ nguyên luồng tiếng đã trộn. Tránh nén trung gian.
5. Với đèn nhạc, ưu tiên mốc nhạc T16 đã đổi sang timeline đầu ra. Khi thiếu, có thể phân tích BGM riêng bằng [librosa.beat.beat_track](https://librosa.org/doc/0.11.0/generated/librosa.beat.beat_track.html) với `units="time"`. Áp đúng điểm trim, tốc độ, lần lặp và độ trễ rồi đổi sang khung. Chỉ có BPM thì chưa biết chính xác phách đầu. Khi tín hiệu không rõ, dùng chuyển động êm hoặc mốc thủ công.
6. Tắt chủ đề có xung sáng và rung khi giảm chuyển động. Tránh trắng toàn màn hình, đỏ bão hòa nhấp nháy và nhiều nguồn chớp trùng nhau. Tham chiếu [WCAG 2.2, 2.3.1](https://www.w3.org/WAI/WCAG22/Understanding/three-flashes-or-below-threshold.html) và [2.3.2](https://www.w3.org/WAI/WCAG22/Understanding/three-flashes.html). Chọn mục tiêu thiết kế bảo thủ tối đa ba chớp trong mọi cửa sổ một giây, kể cả đoạn nối vòng, ưu tiên mức thấp hơn. Đây là hướng dẫn cho nội dung web, không phải chứng nhận cho TikTok. [photosensitivity](https://ffmpeg.org/ffmpeg-filters.html#photosensitivity) là bộ lọc giảm chớp, không chứng minh đầu ra an toàn.
7. Ghi manifest theo từng bản gồm seed, hash tài nguyên, mốc nhạc, cửa sổ ẩn, nguyên nhân bỏ lớp và kết quả kiểm tra. Cùng gói nhưng khác nền hoặc nhạc vẫn phải duyệt lại bản ghép. Có thể chọn gói bằng lịch chiến dịch, múi giờ và ngày do đội vận hành khai báo. Tết âm lịch cần khai đúng theo năm.

## Thứ tự nên làm

- **Đợt 1** — thêm lớp PNG và MOV lặp, khóa vùng chữ và cảnh chứng minh, thử Noel và Tết trên clip thật có phụ đề, cảnh cận và cảnh toàn. Tắt theme phải giữ nguyên hành vi cũ.
- **Đợt 2** — thêm lớp hạt và lưu lại theo seed, độ phân giải, fps, phiên bản và tham số. Kiểm tra biên lặp, giây 6 và 9, trường hợp clip dài hơn lớp, asset hết hạn, thiếu alpha và âm thanh lạ.
- **Đợt 3** — thêm nhạc và đèn bar với phép kiểm tổng ánh sáng, thử cả bài có nhịp thay đổi. Đo trung vị ba lượt ở 1080 × 1920 trên nguồn 15 và 60 giây, so cùng encoder với T17 tắt. Chỉ đưa vào chạy lô sau khi người dựng duyệt màu, chữ và bằng chứng.
