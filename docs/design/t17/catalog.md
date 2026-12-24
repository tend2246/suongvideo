# T17 · Chọn hiệu ứng theo cảnh

[Trở về task](../../tasks/T17.md) · [Cách lập lịch và kiểm tra](engine.md)

Đây là danh mục thiết kế cho đội dựng và lập trình viên. Các khoảng số đều là **[GĐ] khởi điểm để thử**, chưa phải chuẩn đã duyệt hay cam kết an toàn. Đơn vị là khung ở 30 fps và pixel ở 1080×1920. Khi thay đổi profile, quy đổi thời gian và kích thước theo trục tương ứng. Quy tắc bảo vệ hình luôn ưu tiên hơn preset.

## 1. Chọn phong cách nhìn thấy được

Cùng một cảnh đặt quạt lên điện thoại, người xem cần thấy rõ thao tác gắn. Chỉ chọn một điểm nhấn. Với bản sạch, phóng nhẹ lúc khớp ngàm. Bản gaming dùng hai góc sáng chạy tới vị trí ngàm. Bản lạnh cho vệt xanh lướt trong phần nền trống. Khi máy đo hiện số, cả ba cùng trở về hình gốc. Không thêm sương bám lên thiết bị hay giả lập kết quả nhiệt độ.

| Preset | Bảng màu trang trí | Mở đầu | Thân bài | Kết | Tránh |
|---|---|---|---|---|---|
| `clean_review` | Trắng, vàng #FFC933 | `punch_zoom` | `slow_push` hoặc `corner_brackets` | `focus_ring` | Rung và tách màu |
| `gaming_rgb` | Cyan #20D9FF, tím #965AFF | `punch_zoom` hoặc `rgb_split` | `wipe_left`, `edge_glow`, `rgb_split` | `corner_brackets` | Chồng sáng lên LED đang nháy |
| `ice_cooling` | Xanh #71D9FF, trắng | `light_sweep` | `cool_shadows`, `cold_ribbon` hoặc `edge_glow` | `corner_brackets` | Đổi màu vật cần so sánh |
| `viral_pop` | Cam #FF9254, hồng #EF79C1 | `bounce_zoom` | `slide_up`, `speed_lines` | `pointer` | Che phụ đề động |
| `high_energy` | Vàng #FFD43B, xanh #427DFF | `micro_shake` | `strip_glitch`, `radial_wipe`, `echo_trail` | `focus_ring` | Dùng chung rung và glitch |
| `luxury` | Champagne #E1C595, kem | `slow_push` | `warm_midtones`, `light_sweep`, `sparkle` | `corner_brackets` | Cắt giật và màu mạnh |
| `cinematic` | Xanh đậm #243B53, hổ phách #F2BD80 | `slow_pull` | `film_curve`, `soft_vignette`, `blur_join` hoặc `lut_mix` | `soft_border` | Tối mất chi tiết ở nền đen |
| `flash_sale` | Vàng #FFD64A, xanh #1B6656 | `saturation_lift` | `circle_open`, `micro_pan`, `accent_bar` | `pointer` hoặc `focus_ring` | Chớp toàn hình, nút tương tác giả, giá hay đồng hồ giả |

Bảng chỉ ra các lựa chọn cho từng phần, không áp hết một hàng. Một cảnh không có điểm neo hợp lệ có thể giữ nguyên. CTA chỉ đánh dấu vùng nội dung được đội dựng cung cấp, không tự thêm giá, phần trăm, tồn kho hoặc cam kết.

## 2. 30 hiệu ứng và công thức

**Ký hiệu** · ★ là tập nhỏ cần cho demo đầu. Lớp 1 là camera trên từng slot, 2 là điểm nối, 3 là màu, 4 là biến đổi hình, 5 là trang trí. Mọi lớp đều dưới phụ đề. Mỗi công thức cần test ảnh đầu/giữa/cuối riêng. Tên ID là hợp đồng cấu hình, không đưa tên filter tùy ý từ YAML vào lệnh.

| # | ID | Lớp | Công thức và giới hạn đầu tiên |
|---|---|---:|---|
| 01 | ★ `saturation_lift` | 3 | `eq` saturation 1,03–1,10, 18–60 khung. Không áp vào màu sản phẩm cần đối chiếu. |
| 02 | ★ `cool_shadows` | 3 | `colorbalance` tăng kênh xanh ở vùng tối 0,02–0,06, giữ độ sáng. 18–60 khung. |
| 03 | `warm_midtones` | 3 | `colorbalance` thêm đỏ trung gian 0,02–0,04, 18–60 khung. |
| 04 | `film_curve` | 3 | `curves` đường cong S nhẹ, cố định hai đầu 0 và 1. Trộn 10–25% với nguồn trọn cảnh phù hợp. |
| 05 | `lut_mix` | 3 | `split → lut3d → blend`, LUT .cube đã xác nhận SDR, tỉ lệ 0,10–0,30. Thiếu LUT có thể chọn 04 nếu policy cho phép. |
| 06 | `soft_vignette` | 3 | `vignette` góc π/12–π/8, tâm theo điểm ngắm. Bỏ khi sản phẩm sát mép. |
| 07 | ★ `punch_zoom` | 1 | `zoompan` d=1, fps và size tường minh. 1 → 1,04–1,08 → 1 trong 9–15 khung. |
| 08 | ★ `slow_push` | 1 | Zoom tiến 1 → 1,03–1,05 trên cả cảnh 30–120 khung. Kết thúc tại cut để không bật về đột ngột. |
| 09 | `slow_pull` | 1 | Đảo đường zoom của 08, bắt đầu ngay tại cut. |
| 10 | `bounce_zoom` | 1 | Mốc 1 → 1,07 → 1,02 → 1 trong 12–18 khung. Không phóng nhỏ xuống dưới 1. |
| 11 | `micro_shake` | 1 | Scale dư trước rồi crop dao động tắt dần, biên 2–6 px, 6–9 khung. Không xoay khung. |
| 12 | `micro_pan` | 1 | Scale dư 3%, crop dịch ngang 8–22 px trong 24–60 khung, giới hạn tọa độ trong nguồn. |
| 13 | ★ `rgb_split` | 4 | `rgbashift` lệch đỏ và xanh hai phía 2–4 px, 4–7 khung. Giới hạn ở một lần nhấn, không đảo màu liên tục. |
| 14 | `strip_glitch` | 4 | Cắt 1–2 dải ngang hẹp, dịch tối đa 8 px rồi overlay trong 4–6 khung. Cấm qua mặt, chữ và proof. |
| 15 | `echo_trail` | 4 | `tmix` 3 khung, ưu tiên hình hiện tại, 6–10 khung. Reset ở cut, không kéo vệt sang cảnh kế. |
| 16 | ★ `edge_glow` | 5 | Viền hình chữ nhật từ `drawbox` trên lớp alpha, `gblur` sigma 4–10, opacity đỉnh 0,12–0,22, 12–24 khung. Chỉ một nhịp sáng mềm. |
| 17 | ★ `light_sweep` | 5 | Gradient mềm tạo bằng `geq` trên vùng nhỏ, trượt ngang một lần 15–24 khung, opacity 0,08–0,16. |
| 18 | `soft_border` | 5 | Viền tĩnh mảnh 2–4 px bằng `drawbox`, 18–45 khung, xuất hiện và tắt mềm. |
| 19 | `sparkle` | 5 | Đốm sáng alpha trong nền trống, 15–30 khung, opacity ≤ 0,22. Không lặp chớp. |
| 20 | `cold_ribbon` | 5 | Dải xanh trong suốt bên ngoài sản phẩm, 18–36 khung. Thiếu asset thì dùng 17 khi đủ vùng. |
| 21 | `speed_lines` | 5 | Vệt tốc độ ở rìa vùng trống, 8–14 khung, opacity ≤ 0,20. |
| 22 | ★ `corner_brackets` | 5 | Bốn góc khung rỗng tạo bằng 8 đoạn `drawbox`, nét 2–5 px, 15–36 khung. Tọa độ cố định. |
| 23 | ★ `focus_ring` | 5 | Vòng tròn rỗng từ mask `geq`, bán kính theo cạnh ngắn của vùng, 15–30 khung. Không mô phỏng nút bấm. |
| 24 | `pointer` | 5 | PNG alpha hoặc hình vẽ đã duyệt, chỉ vào chi tiết do người dựng đánh dấu, 18–36 khung. |
| 25 | `accent_bar` | 5 | Thanh màu đặc ngắn trong vùng trống, 15–36 khung. Không hiển thị thanh tiến độ giả. |
| 26 | `wipe_left` | 2 | `xfade=transition=wipeleft`, 5–9 khung. |
| 27 | `slide_up` | 2 | `xfade=transition=slideup`, 6–10 khung. |
| 28 | `circle_open` | 2 | `xfade=transition=circleopen`, 7–12 khung. |
| 29 | `radial_wipe` | 2 | `xfade=transition=radial`, 7–12 khung. |
| 30 | `blur_join` | 2 | `xfade=transition=hblur`, 6–10 khung. Nếu build thiếu transition thì giữ cut, không chồng thêm fade T16. |

**Tạo đường chuyển động.** Với sự kiện D ≥ 2 khung, tại khung k dùng u = k/(D−1) theo thời gian cục bộ. Nhấn một lần dùng `sin(πu)²`, đi một chiều dùng `u²(3−2u)`. Khung đầu và cuối của nhấn phải trở về mức nền. Zoom bám điểm ngắm đã chuyển sang tọa độ sau crop. Không có tọa độ tin cậy thì từ chối zoom có nguy cơ mất sản phẩm. Nếu filter không cho đánh giá theo khung thì tạo nhánh đã xử lý rồi trộn bằng mask thay đổi theo thời gian.

**Tài nguyên ngoài.** 05, 19, 20, 21, 24 cần tệp đã kiểm duyệt. 16, 17, 22 và 23 tạo đồ họa bằng filter, không cần PNG. Gói mở rộng có thể chứa nhiều kiểu cho mỗi ID. Mỗi asset khai ID, phiên bản, đường dẫn tương đối, codec, kích thước, FPS, số khung, alpha, vùng hình thực, khả năng lặp, quyền, ngày hết hạn, bằng chứng và SHA-256. V1 ưu tiên PNG RGBA và MOV alpha đã kiểm tra. Bỏ âm thanh asset. Tránh các cạnh đen do nhầm alpha thẳng với alpha nhân sẵn. Thử trên nền trắng, xám và đen.

## 3. Chính sách phối

| Tham số thử nghiệm | Low | Medium | High |
|---|---:|---:|---:|
| Số lần nhấn tối đa trong bất cứ 10 giây nào | 2 | 4 | 6 |
| Khoảng cách tối thiểu giữa hai đầu nhấn | 60 khung | 36 khung | 24 khung |
| Số lớp T17 đồng thời, tính cả màu | 1 | 2 | 2 |
| Zoom tối đa | 1,04 | 1,08 | 1,08 |
| Chuyển cảnh nâng cao trong 10 giây | 0 | 1 | 2 |
| Xung sáng cục bộ trong 10 giây | 0 | 1 | 1 |

- Nhấn gồm camera, biến đổi hình và trang trí. Màu tính theo số lớp. Điểm nối tính hạn mức riêng và giữ trống từ 3 khung trước đến 3 khung sau cửa sổ nối. Đếm bằng cửa sổ trượt [t,t+300), không chia khối 10 giây cố định.
- Xung sáng là một lần tăng rồi giảm, không lặp, không phủ toàn ảnh. Vùng tác động kể cả quầng mờ phải nằm trong vùng được phép. Không đặt liền hai thay đổi sáng bằng cách đổi ID hiệu ứng. High chỉ tăng cơ hội nhấn, không nới giới hạn sáng.
- `reduced_motion` chỉ cho phép đường màu tĩnh nhẹ đã duyệt hoặc viền tĩnh 18, 22, 25. Không rung, zoom, vệt, glow, nhấp nháy hay xfade T17. Nếu T16 hoặc nguồn đã có chuyển động mạnh, ghi rõ phạm vi và yêu cầu duyệt, không tự nhận là toàn bộ video đã giảm chuyển động.
- Không chồng chuyển động camera lên motion clip của B hoặc lên camera T16. Với cut trên MP4, chỉ nhận hiệu ứng không cần hai nguồn và không di chuyển chữ đốt sẵn. Quá ít chỗ cho preset thì báo lý do.
- Đọc vùng an toàn theo preset phụ đề hiện hành. Mặc định hiện tại ở 1080×1920 là trái/phải 60, trên 220, dưới 380 px. Vùng này không thay thế hộp chữ thật. Nhãn dài hoặc chữ pop cần tính cả scale đỉnh, nét và bóng. Đọc lại [cấu hình](../../../configs/subtitle_styles.yaml) khi đổi độ phân giải.
- Bảo vệ bằng chứng luôn áp dụng. Không tự chế thêm biểu tượng băng, điện hoặc nhiệt độ để thể hiện công dụng chưa được xác minh.

## 4. Cách duyệt phong cách

1. Chọn một clip tự quay có thao tác tay, LED, màn hình số và phụ đề dài. Chạy bản sạch, gaming và lạnh trên cùng timing và âm lượng. Giữ bản gốc cạnh các bản đã xử lý.
2. Dừng ở trước, giữa và sau mỗi sự kiện. Kiểm tra mép tóc, tay, logo, số liệu, dấu tiếng Việt và nhãn quảng cáo. Kiểm tra vùng đo đặc biệt ở lần cắt vào và ra.
3. Xem toàn đoạn trên điện thoại, một lần có tiếng và một lần tắt tiếng. Đánh dấu mốc gây mỏi mắt, hiệu ứng che hành động, âm thanh không trùng hình hoặc người xem không đọc kịp.
4. Ghi phiếu theo từng bản gồm nguồn, preset, seed, mốc lỗi, lý do, quyết định giữ/sửa/bỏ. Một lỗi che số đo, thay đổi cảm nhận màu quan trọng hoặc sai thông tin đủ để loại bản đó. Thử nghiệm hiệu quả bán hàng là bước riêng sau khi đạt chất lượng hình.
