# Plan B: review thực trạng, nghiên cứu liên quan và hướng tách scene/shot

Ngày 20/12/2026. Phạm vi: Pipeline B (nhân vật Vy, sản phẩm 1571AM). Báo cáo phân tích, chưa đổi code, chưa ghi quyết định.

## 1. Kết luận

1. **Nên tách shot, nhưng lợi ích chính không phải là cắt nhanh hơn.** Lợi ích là đổi việc khó (AI vẽ Vy cầm hộp có chữ) thành hai việc dễ: Vy nói một mình, và cận cảnh tay thật cầm hộp thật. Hai hình nối nhau bằng cú cắt.
2. **Plan B hiện có "cảnh" nhưng chưa có "shot".** Một câu thoại = một clip = một khung hình, ở cả notebook lẫn code chính. Bước "Scene/Shot Planner" trong đặc tả mục 13.2 chưa được viết.
3. **Vy đang chiếm quá nhiều hình.** Video tai nghe bán tốt trong bộ học gần như toàn cận tay cầm sản phẩm. Nghiên cứu trên tạp chí lớn cũng cho kết quả cùng hướng.
4. **Việc nên làm trước:** quay khoảng 1 phút tay thật cầm hộp 1571AM bằng điện thoại, rồi chỉ dùng AI cho 2 cú máy của Vy. Ước tính khoảng 24 phút GPU L4 cho video 19 giây.

## 2. Thực trạng

### Đã xem tận mắt

| Thứ đã xem | Kết quả |
|---|---|
| 5 clip Vy của video `thu_01` (LTX, L4) | Mặt khá giống nhau. Cả 5 clip đều là trung cảnh, nhìn máy, tường xám. Vy cười khép miệng trong khi giọng đọc đang nói (cảnh 1: miệng khép từ giây 1,4, giọng nói tới giây 3,5). Cảnh 1 nhắm mắt ở giây 1–2. Cảnh 3 định "bỏ hộp vào túi" nhưng ra cảnh cài cúc áo. Cảnh 8 tự mọc thêm cửa sổ |
| Tai nghe Vy đeo ở cảnh 1 và 8 | Do AI tự vẽ, không phải hàng thật, trái tinh thần D-072 |
| Thử A (Vy nói, có audio) | Đây là clip Vy tốt nhất hiện có. Miệng cử động suốt câu, dừng ở khoảng giây 3,3 trong khi giọng dừng ở giây 3,4. Đo thô chưa chứng minh được khớp từng chữ (p = 0,33 so với giọng ghép sai), cần người nghe |
| Thử C (Vy cầm hộp, LTX) | Dùng ảnh ghép số 2. Hỏng từ ảnh ghép, trước khi tới LTX: hộp nhỏ, bàn tay xòe không nắm hộp, chữ không đọc được. Miệng gần như đóng suốt. Ảnh ghép số 1 còn lòi thêm một tai nghe |
| H3 cảnh 1 (Vy cầm hộp) | Tay cầm tự nhiên, nhưng chữ trên hộp méo. Đã bỏ vì chi phí (D-076) |

Video `thu_01` đủ 9 cảnh đã ghép và nằm trên Drive (file trên 10 MB nên mình chỉ xem được từng clip, chưa xem bản ghép).

### Thời gian GPU

Giờ lưu file trên Drive cho thấy clip ngắn hay dài tốn gần như nhau:

| Số khung | 65 | 81 | 81 | 97 |
|---|---|---|---|---|
| Thời gian | 402 giây | 418 giây | 418 giây | 429 giây |

Suy ra **khoảng 5,8 phút trong 7 phút mỗi clip là phần cố định**, vì notebook gọi lại LTX từ đầu cho từng cảnh. Nếu mỗi shot là một clip riêng thì 12 shot mất khoảng 84 phút, và khoảng 144 phút nếu có nhép miệng (12 phút một clip). Vì vậy phải **quay một cú máy rồi cắt thành nhiều shot**, không sinh từng shot. Số này dựa trên 4 clip.

### Nhịp cắt của 107 video học trên máy

| Chỉ số | Kết quả |
|---|---|
| Video quay một mạch, không cắt | 30/107 (28%) |
| Video có cắt: độ dài một shot | trung vị 2,25 giây; nửa giữa từ 1,6 đến 3,2 giây |
| Video có cắt: số shot trong 30 giây | trung vị 11,5 |
| Bán tốt (42) so với bán kém (15) | Khác biệt độ dài shot **không có ý nghĩa** (p = 0,66) |

**Dữ liệu của mình không chứng minh cắt nhanh thì bán tốt hơn.** Thứ nổi bật là nội dung shot:

- 4 video tai nghe bán tốt có cắt cảnh, 60 shot: khoảng 54 shot là tay cầm hoặc chạm sản phẩm, chỉ 1 shot thấy rõ mặt người.
- 9 video hổ vằn (cùng loại hàng): không video nào có người nói thẳng vào máy. Kênh bán nhiều nhất trong nhóm quay một mạch, tay cầm hộp trước khay hàng.

Giới hạn: mình đếm bằng mắt. 4 video kia chỉ từ 2 kênh và bán hàng giá rẻ. Nhóm hổ vằn mỗi video chỉ bán 1–19 món.

## 3. Review code

| # | Chỗ | Vấn đề | Ảnh hưởng khi tách shot |
|---|---|---|---|
| 1 | `src/production/pipeline_b.py:156` `_library_match` | Tìm ảnh cũ theo bối cảnh, tư thế, trang phục, **bỏ qua góc máy**; `camera_id` cũng không được lưu. Đã chạy kiểm: góc `toan` và `can_canh` trả về cùng một ảnh | Hai shot khác cỡ khung nhận cùng một ảnh. Phải sửa trước |
| 2 | `src/production/pipeline_b.py:362` | Quá 3 ảnh mới là báo lỗi dừng | 9–12 shot không chạy được nếu mỗi shot cần một ảnh |
| 3 | `src/production/pipeline_b.py:369` | Mỗi ảnh chỉ tham chiếu nhân vật và sản phẩm, không tham chiếu shot trước cùng cảnh | Nền, áo, ánh sáng trôi giữa các shot |
| 4 | `src/production/motion_clip.py:74` | Mọi clip ghi cứng cỡ cảnh `trung` | Không kiểm được luật đổi cỡ khung |
| 5 | `src/production/pipeline_a.py:172` | Mỗi slot thoại nhận đúng 1 clip (Pipeline B dùng chung đoạn này) | Không cắt hình giữa câu được |
| 6 | Tác vụ V2 | Chỉ chấm từng ảnh với ảnh gốc, không so các shot với nhau | Lệch nền hoặc lệch áo không bị phát hiện |
| 7 | `colab_kich_ban_vy`, ô 4 | Mỗi cảnh vẽ mới từ chữ với seed khác, không dùng ảnh tham chiếu | Nguyên nhân trực tiếp của việc trôi nền và tóc |
| 8 | `colab_kich_ban_vy`, ô 7 | Câu lệnh ép "mouth mostly closed", không đưa audio vào | Vy cười trong khi giọng đang nói |
| 9 | `colab_kich_ban_vy`, ô 8 | Luôn cắt ở cuối câu, chèn 0,3 giây lặng | Nhịp đều đều kiểu trình chiếu |
| 10 | Kịch bản mẫu ô 1 | Nói chống ồn, xuyên âm, nối 3 thiết bị, nhưng phiếu `data/input/tainghe/san_pham_pro3_1571am.md` **chưa tick dòng nào** | Trái quy tắc của chính phiếu đó |

Pipeline B chính thức chưa nối vào `pipeline run` và chưa chạy thật lần nào. Toàn bộ kết quả thật đến từ notebook.

## 4. Nghiên cứu: câu hỏi của mình và câu trả lời

Nơi đăng đã đối chiếu qua DOI. Các tạp chí dưới đây thường được xếp Q1, nhưng mình **chưa tra SJR/JCR** từng tạp chí. CVPR, NeurIPS, IJCAI, CHI là hội nghị nên không có hạng Q. Phần lớn bài mình đọc tóm tắt; STAGE, AnchorCrafter, OmniShow và IJRM 2019 thì đọc thêm các đoạn liên quan trong toàn văn.

### RQ1. Hình nào bán được hàng: mặt người hay tay cầm sản phẩm?

| Bài | Trả lời | Áp dụng |
|---|---|---|
| Hartmann và cộng sự, *The Power of Brand Selfies*, **Journal of Marketing Research** 2021 ([DOI](https://doi.org/10.1177/00222437211037258)) | Hơn 250.000 bài đăng. Ảnh có mặt người được nhiều like hơn. Ảnh chỉ thấy tay cầm sản phẩm tạo nhiều ý định mua hơn và tỷ lệ bấm quảng cáo cao hơn | Vy để mở đầu và chốt; phần giữa là tay và hộp |
| Luangrath và cộng sự, *Observing Product Touch*, **Journal of Marketing Research** 2022 ([DOI](https://doi.org/10.1177/00222437211059540)) | 8 thí nghiệm. Thấy tay chạm sản phẩm làm tăng cảm giác sở hữu và giá trị cảm nhận. Có tay mà không chạm thì chưa đủ | Tay phải xoay, lật, chỉ vào chi tiết |
| Yang, Zhang, Zhang, *Engagement That Sells*, **Marketing Science** 2025 ([DOI](https://doi.org/10.1287/mksc.2021.0107)) | Khoảng 20.000 quảng cáo TikTok. Doanh số tăng khi sản phẩm nằm đúng chỗ cuốn mắt nhất của video; video cuốn hút chưa chắc bán được | Cho hộp xuất hiện ngay trong hook |

Cả ba không nghiên cứu nhân vật AI và không làm ở Việt Nam.

### RQ2. Cắt shot thế nào để người xem không thấy gãy?

| Bài | Trả lời | Áp dụng |
|---|---|---|
| Wals và cộng sự, *Visual complexity and scene cuts*, **Journal of the Academy of Marketing Science** 2026 ([DOI](https://doi.org/10.1007/s11747-025-01137-x)) | Theo dõi mắt, 2.520 lượt xem, 42 video. Cảnh ngắn và hình đơn giản giữ chú ý tốt hơn | Mỗi shot một ý, nền gọn |
| Li, Shi, Wang, *Video mining*, **Int. Journal of Research in Marketing** 2019 ([DOI](https://doi.org/10.1016/j.ijresmar.2019.02.004)) | Hình thay đổi nhiều hơn thì có lợi, nhưng lợi ích giảm dần | Không cần cắt dày hơn mức 2 giây |
| Magliano, Zacks, *Continuity editing*, **Cognitive Science** 2011 ([DOI](https://doi.org/10.1111/j.1551-6709.2011.01202.x)) | Đứt **hành động** mới làm người xem thấy sang đoạn khác. Đứt không gian hay thời gian ảnh hưởng nhỏ | Vy đưa mắt xuống bàn → cắt sang tay cầm hộp. Đây là cơ sở để thay cảnh "Vy cầm hộp" |
| Smith, Henderson, *Edit Blindness*, **Journal of Eye Movement Research** 2008 ([DOI](https://doi.org/10.16910/jemr.2.2.6)) | Khoảng 1/4 cú cắt trong cùng cảnh không bị nhận ra, lên 1/3 khi cắt đúng lúc có chuyển động | Cắt khi tay hoặc đầu đang cử động |
| Leake và cộng sự, **ACM Transactions on Graphics** 2017 ([DOI](https://doi.org/10.1145/3072959.3073653)); B-Script, **CHI** 2019 ([DOI](https://doi.org/10.1145/3290605.3300311)) | Chọn shot tự động bằng luật dựng phim gắn với từng câu thoại. Chèn hình minh họa theo lời giúp video cuốn hơn (110 người thử) | Lập kế hoạch shot theo lời bằng luật, không cần train |

### RQ3. Giữ Vy, áo, nền giống nhau qua các shot?

| Bài | Trả lời | Áp dụng |
|---|---|---|
| STAGE, **CVPR** 2026 ([DOI](https://doi.org/10.1109/cvpr54509.2026.00069)) | Làm bảng phân cảnh gồm **khung đầu và khung cuối** cho mỗi shot rồi mới sinh video. Khi bỏ phần nhớ shot trước, nhân vật đổi diện mạo và bối cảnh nhảy từ đêm sang ngày | Đúng lỗi của mình. LTX đã hỗ trợ đặt nhiều khung hình mốc, nên mượn được ý tưởng mà không cần model mới |
| OneStory, **CVPR** 2026 ([DOI](https://doi.org/10.1109/cvpr54509.2026.01510)); SubjectAnchor, **ACM MM** 2026 ([DOI](https://doi.org/10.1145/3767308.3836018)) | Sinh shot sau dựa trên khung hình chọn từ shot trước | Vẽ một ảnh gốc cho cảnh, các góc khác sửa từ ảnh đó |
| HoloCine, MultiShotMaster, **CVPR** 2026 ([1](https://doi.org/10.1109/cvpr54509.2026.00051), [2](https://doi.org/10.1109/cvpr54509.2026.01519)) | Sinh cả chuỗi shot trong một lần | Chưa chọn: không chen được hình hộp thật, hỏng một shot phải làm lại cả chuỗi, và D-076 vừa cho thấy giới hạn chi phí |
| TalkCuts, **NeurIPS** 2025 ([DOI](https://doi.org/10.52202/085713-0646)) | Người nói chuyện với nhiều cỡ khung, dùng LLM làm đạo diễn chọn cú máy | Gần nhất với phần Vy nói; tham khảo cách mô tả cú máy |

### RQ4. AI vẽ người cầm đúng sản phẩm được chưa?

| Bài | Trả lời | Áp dụng |
|---|---|---|
| AnchorCrafter, **IEEE TVCG** 2026 ([DOI](https://doi.org/10.1109/tvcg.2026.3662720)) | Đúng bài toán bán hàng bằng người ảo. Cần **quay hơn 1 phút video thật cho mỗi sản phẩm**, train thêm 3–4 giờ, và diễn viên làm mẫu động tác | Nếu đã quay được 1 phút hàng thật thì dùng luôn đoạn đó, không cần train |
| Re-HOLD, **CVPR** 2025 ([DOI](https://doi.org/10.1109/cvpr52734.2025.01635)) | Tay chạm vật là phần khó nhất, phải điều khiển riêng vị trí tay và vị trí vật | Giải thích vì sao ghép bằng một câu lệnh (thử C) ra sai |
| OmniShow, **ICML** 2026 ([arXiv](https://arxiv.org/abs/2604.11804)) | Gộp ảnh, giọng và tư thế; đánh giá trên clip 5 giây | Theo dõi; chưa kiểm có chạy được trên máy mình không |

Các bài này đo độ giống của vật nói chung. Mình chưa thấy bài nào bảo đảm chữ nhỏ in trên hộp giữ đúng.

## 5. Tách scene như quay phim

### Bốn tầng

| Tầng | Nghĩa | Luật |
|---|---|---|
| **Scene** (cảnh) | Một nơi, một bộ áo, một ánh sáng | Khóa bằng **một ảnh gốc**. Video 20 giây chỉ cần 1 scene |
| **Take** (cú máy) | Một lần bấm máy = một clip AI hoặc một đoạn quay thật | Clip AI 4–5 giây, dùng lại cho 2–3 shot |
| **Shot** | Một đoạn hình trong bản dựng | 1,3–3 giây, hai shot liền nhau phải khác cỡ khung |
| **Lời** | Một dải giọng liền mạch | Độc lập với shot: được cắt hình giữa câu |

Hiện tại bốn tầng này bị dính làm một.

### Đã dựng thử: cùng lời, cùng nguyên liệu, chỉ khác cách cắt

Hai file trong `data/plan_b_shot_thu/`, không tốn GPU:

| | `ban_cu_1_cau_1_canh.mp4` | `ban_moi_tach_shot.mp4` |
|---|---|---|
| Số shot | 4 | 8 |
| Độ dài trung bình một shot | 3,7 giây | 1,8 giây |
| Sản phẩm thật xuất hiện lần đầu | giây 4,0 | giây 1,0 |
| Thời gian thấy sản phẩm thật | 35% | 53% |

- Shot chèn che được đoạn Vy nhắm mắt ở giây 1–2. Lỗi của AI được giấu bằng dựng phim, không phải render lại.
- Phóng 1,4 lần từ một clip ra được cận mặt, nên một take cho hai shot. Ở 1080p hình hơi mềm nhưng vẫn dùng được; muốn phóng sâu hơn thì phải render clip ở 1088x1920.
- **Còn lộ:** Vy đứng trước tường xám còn hộp nằm trên bàn gỗ, trông như hai nơi khác nhau. Cần vẽ Vy ngồi sau chiếc bàn gỗ tương tự.
- **Còn lộ:** miệng Vy vẫn không khớp lời, vì dùng lại clip cũ.

Đây là bản thử nội bộ, không đăng: câu đầu nói chống ồn, là thông tin chưa được xác nhận.

### Shot list đề xuất (19 giây, 1 scene, 9 shot)

> Cập nhật 23/12/2026: nên đổi shot 1 và 2 để mở bằng sản phẩm, và bỏ biểu cảm cười của Vy. Lý do ở `plan_b_tong_quan_nghien_cuu.md`.

Lời chỉ nói thứ nhìn thấy được trên hộp. Scene: bàn gỗ sáng, nền phòng đơn giản, Vy áo thun trắng.

| # | Lời đang chạy | Hình | Cỡ | Giây | Nguồn |
|---|---|---|---|---|---|
| 1 | "Khoan mua tai nghe vội, | Vy ngồi sau bàn, nói với máy, tay dưới mép bàn | trung | 1,3 | Take A (AI) |
| 2 | xem kỹ cái hộp này đã." | Tay đặt hộp xuống bàn | cận | 1,6 | Quay thật |
| 3 | "Đây là mẫu 1571AM, | Tay cầm mặt trước, nghiêng nhẹ | cận | 2,3 | Quay thật |
| 4 | còn nguyên tem niêm phong." | Vy nhìn xuống phía hộp, hộp ngoài khung | cận mặt | 1,5 | Take A, phóng 1,4 lần |
| 5 | "Lật từng cạnh cho bạn coi, tem vẫn liền." | Tay xoay cạnh bên | đặc tả | 2,4 | Quay thật |
| 6 | "Đáy hộp là cổng sạc Type-C." | Tay lật xuống đáy | đặc tả | 3,0 | Quay thật |
| 7 | "Cả hộp nằm gọn trong lòng bàn tay, | Bàn tay khép quanh hộp | cận | 2,0 | Quay thật |
| 8 | bỏ túi là đi." | Bỏ hộp vào túi, không thấy mặt | trung cận | 1,6 | Quay thật |
| 9 | "Muốn xem kỹ hơn thì bấm vào giỏ hàng nhé." | Vy nói chốt | trung | 3,0 | Take B (AI) |

Vy chiếm khoảng 31%, sản phẩm khoảng 69%. AI chỉ làm 2 take có nhép miệng, khoảng 24 phút L4, so với khoảng 35 phút của `thu_01` (5 clip, không nhép miệng).

Chưa quay được thì tạm dùng 5 ảnh có sẵn trong `san_pham_1571am/` như bản thử, trừ shot 2, 7, 8. Đây chỉ là giải pháp tạm: D-073 đã ghi là muốn bỏ cảnh ảnh tĩnh phóng to.

### So các hướng

| Hướng | Đúng chữ trên hộp | GPU | Đánh giá |
|---|---|---|---|
| **Vy nói (AI) + tay thật cầm hộp** | Đúng 100% | ~24 phút L4 | **Chọn** |
| Mỗi shot một clip AI | Không chắc | ~84–144 phút L4 | Không |
| AI vẽ Vy cầm hộp | Sai ở cả 2 model đã thử | ~12 phút (LTX), 38–48 phút A100 (H3) mỗi clip | Dừng thử C |
| Model sinh nhiều shot một lần | Không chắc | Chưa đo | Theo dõi |

Hướng này cũng khớp đặc tả mục 13.4: mặt hàng lý tính dùng cảnh AI thay cảnh sản phẩm thật thì bị trừ điểm R-3.

## 6. Kế hoạch

1. **Quay hàng thật** (khoảng 15 phút, điện thoại dọc, một chiếc bàn): 6 động tác của shot 2, 3, 5, 6, 7, 8, mỗi động tác 5 giây, quay 2 lần.
2. **Notebook mới theo shot:** đầu vào là bảng scene/take/shot; vẽ một ảnh gốc của scene; chạy 2 take có audio; ffmpeg cắt theo bảng.
3. **Chấm bản đầu** theo các mốc khởi điểm sau (mình đề xuất, chưa có căn cứ dữ liệu): miệng khớp khi nghe thử, không thấy nhảy bối cảnh, sản phẩm hiện trong 2 giây đầu, thấy sản phẩm từ 50% thời lượng.
4. **Đạt rồi mới đưa vào code chính:** thêm bảng shot vào `pipeline_b.py`, sửa mục 1–5 ở phần 3, thêm gen riêng của B (tỷ lệ shot Vy/sản phẩm, độ dài shot) vào vòng tiến hóa.

### Cần bạn quyết

- Có hộp 1571AM trong tay để quay không? Ảnh có sẵn cho thấy từng có người cầm chụp, nhưng Q-010 vẫn ghi là chưa có hàng.
- Có mở một hộp để quay không? D-072 cấm mở hộp, trong khi phần lớn shot của video bán tốt là hộp mở và lấy tai nghe ra.
- Dòng nào trong phiếu sản phẩm đã kiểm trên hàng thật? Chưa tick thì kịch bản không được nói.
- Plan B trộn cảnh quay thật thì vẫn gắn nhãn AI (D-049), và Vy không được nói như người đã dùng (cổng G-5).

## 7. Những gì chưa kiểm

- Chưa nghe âm thanh của bất kỳ clip nào, nên chưa kết luận về khớp miệng tiếng Việt.
- Chưa đo độ giống mặt bằng số, chỉ nhìn bằng mắt.
- Chưa biết 2 take có nhép miệng có giữ được mặt Vy khi đổi sang nền bàn gỗ không.
- Không có bài nào chứng minh trực tiếp rằng nhân vật AI cộng tay thật bán được hàng trên TikTok Shop Việt Nam. Phải tự đo khi đăng.
