# Plan B: nghiên cứu khác đang giải các lỗi của mình thế nào

Ngày 23/12/2026. Bổ sung cho `plan_b_tach_shot.md`. Lần này đi theo từng lỗi còn tồn tại của plan B và ưu tiên bài tạp chí.

## Cách làm

- **Tìm bài:** lọc chỉ mục học thuật OpenAlex, chỉ lấy bài tạp chí, xếp theo trích dẫn. Lọc riêng 10 tạp chí marketing và hệ thống thông tin hàng đầu (JM, JMR, Marketing Science, Management Science, ISR, MISQ, JAMS, IJRM, Journal of Advertising, JCR).
- **Xác minh:** mọi bài dưới đây đã đối chiếu tên tạp chí, năm, số trang qua DOI.
- **Hạng Q:** tra trực tiếp trên SJR được Journal of Marketing Research là Q1 (2025). Sau đó SJR chặn tra tự động bằng kiểm tra bot, và mình không vượt qua. Các tạp chí còn lại ghi "Q1 thường được xếp", tức theo hiểu biết chung, **chưa tra**. Hội nghị (CVPR, ICCV, NeurIPS) không có hạng Q, chỉ dùng khi tạp chí chưa có bài.
- **Mức đọc:** phần lớn là tóm tắt và mô tả thiết kế nghiên cứu. Đã đọc thêm toàn văn ở AnchorCrafter, STAGE, OmniShow và IJRM 2019 (lần trước).

## Tóm tắt

1. **Nhân vật AI tạo được sự chú ý, nhưng thuyết phục mua kém người thật.** Riêng các lời khen về cảm giác chạm (đeo êm, cầm chắc tay) thì kém rõ rệt khi do nhân vật AI nói.
2. **Chưa có nhóm nào giải xong bài "người AI cầm đúng sản phẩm có chữ".** Hướng tốt nhất vẫn cần quay video thật của sản phẩm. Bằng chứng marketing cũng ủng hộ tay thật chạm sản phẩm.
3. **Mở video bằng sản phẩm, đừng mở bằng mặt người.** Nghiên cứu livestream bán hàng và gen trội của chính bộ học cùng chỉ một hướng.
4. **Mặt người bán nên bình thản, không cười suốt.** Câu lệnh hiện tại của notebook ép Vy cười nhẹ.
5. **Thước đo tiến hóa đang chọn đúng:** đơn trên lượt xem tốt hơn lượt bấm. Thế hệ nhỏ vẫn đủ để học.
6. **Nhép miệng tiếng Việt chưa có nghiên cứu nào.** Thanh điệu gần như không hiện trên môi, nên chấm nhép miệng theo âm môi, không theo thanh điệu.

## Câu hỏi nghiên cứu và lỗi của mình

| RQ | Câu hỏi | Lỗi plan B liên quan |
|---|---|---|
| RQ1 | Nhân vật AI có bán được hàng không, nên để nói gì? | Vai trò của Vy, lời thoại |
| RQ2 | Làm sao để người AI cầm đúng sản phẩm, đúng chữ? | Thử C, chữ méo trên hộp |
| RQ3 | Làm video 30–60 giây thế nào? | Clip chỉ khoảng 5 giây |
| RQ4 | Nhép miệng và nét mặt thế nào thì ổn? | Miệng khớp tiếng Việt, Vy cười khi nói |
| RQ5 | Viết kịch bản không bịa và duyệt thế nào? | Kịch bản 9 cảnh chưa duyệt, claim chưa tick |
| RQ6 | Học từ số liệu đăng bài thế nào? | Plan B chưa nối vòng tiến hóa |
| RQ7 | Gắn nhãn AI thế nào cho đỡ mất lòng tin? | D-049, cổng G-5 |

## RQ1. Nhân vật AI có bán được hàng không?

**Người ta làm gì:** thí nghiệm so nhân vật ảo với người thật, đo thái độ và ý định mua. Chưa có nghiên cứu nào đo doanh số thật của nhân vật AI.

| Bài | Kết quả |
|---|---|
| Lou và cộng sự, *Journal of Advertising* 2022 ([DOI](https://doi.org/10.1080/00913367.2022.2149641)) | Nhân vật ảo tốt cho nhận biết và hình ảnh thương hiệu, nhưng **thiếu sức thuyết phục mua**: thiếu chân thật, ít giống người xem, quan hệ một chiều yếu |
| Franke và cộng sự, *Journal of Advertising* 2023 ([DOI](https://doi.org/10.1080/00913367.2022.2154721)) | Người xem khó nhận ra nhân vật ảo nhưng vẫn thích người thật hơn. Nhân vật ảo được cái mới lạ. Hiệu quả tùy độ hợp giữa nhân vật và loại hàng |
| Zhou, Yan, Jiang, *Journal of Marketing* 2023 ([DOI](https://doi.org/10.1177/00222429231203699)) | Người xem tin nhân vật ảo **nhìn và nghe** như người thật, nhưng **không tin nó cảm nhận được bằng tay**, mùi hay vị. Lời khen về cảm giác chạm làm ý định mua giảm; khen về hình hoặc tiếng thì không giảm |
| Thomas, Fowler, *Journal of Advertising* 2020 ([DOI](https://doi.org/10.1080/00913367.2020.1810595)) | Nhân vật AI đem lại lợi ích thương hiệu như người nổi tiếng. Nhưng khi một nhân vật AI gặp phốt, người xem quy cho mọi nhân vật AI |
| Pan và cộng sự, phân tích gộp 251 bài, *JAMS* 2024 ([DOI](https://doi.org/10.1007/s11747-024-01052-7)) | Với hành vi mua thật, cách người giới thiệu giao tiếp quan trọng nhất; với ý định mua, giá trị thông tin của bài đăng quan trọng nhất |

Các tạp chí trên thường được xếp Q1.

**Áp dụng:**
- Vy hợp làm hook gây chú ý và chốt, không gánh phần thuyết phục.
- **Lời của Vy chỉ nói về hình và tiếng**: nhìn gọn, màu hộp, âm thanh. Lời về cảm giác (đeo êm, cầm nhẹ) đặt trên shot tay thật.
- Gen `review_trai_nghiem` (kể trải nghiệm dùng) vốn đã bị đánh dấu nên tránh trong `configs/evolution.yaml`. Nghiên cứu này cho thêm lý do, ngoài cổng G-5.

## RQ2. Người AI cầm đúng sản phẩm, đúng chữ

**Người ta làm gì:** ba hướng.

| Hướng | Bài | Cần gì | Hợp với mình? |
|---|---|---|---|
| Học riêng từng sản phẩm | AnchorCrafter, *IEEE TVCG* 2026 ([DOI](https://doi.org/10.1109/tvcg.2026.3662720)) | Hơn 1 phút video thật mỗi sản phẩm, train thêm 3–4 giờ, người làm mẫu động tác. Đã quay được video thật thì dùng luôn video đó | Không |
| Dựng 3D tay và vật | GraspDiff, *IEEE TVCG* 2024 ([DOI](https://doi.org/10.1109/tvcg.2024.3466190)); ArtHOI, *IEEE TPAMI* 2026 ([DOI](https://doi.org/10.1109/tpami.2026.3747767)) | Mô hình 3D của sản phẩm; ra tư thế cầm, chưa ra video quảng cáo | Không (3D đã bỏ ở D-068) |
| Điều khiển chữ khi vẽ ảnh | WordCon, *IEEE TCSVT* 2026 ([DOI](https://doi.org/10.1109/tcsvt.2026.3686871)) | Chỉ cho ảnh tĩnh, chữ Latin; chưa có bài tạp chí nào giữ chữ đúng trong video | Chưa |

Bằng chứng từ phía người xem ủng hộ tay thật: thấy **tay chạm** sản phẩm, với động tác cho thấy chi tiết, làm tăng cảm giác sở hữu và giá trị cảm nhận (Luangrath và cộng sự, *Journal of Marketing Research* 2022, [DOI](https://doi.org/10.1177/00222437211059540), Q1 trên SJR).

**Áp dụng:** dừng hướng để AI vẽ Vy cầm hộp. Cận cảnh tay thật quay bằng điện thoại, như Plan A đang làm từ D-079.

## RQ3. Video 30–60 giây

**Người ta làm gì:** hai hướng.

| Hướng | Bài | Ghi chú |
|---|---|---|
| Một cú máy dài, chống trôi hình | Helios, *IEEE TPAMI* 2026 ([DOI](https://doi.org/10.1109/tpami.2026.3750238)); LSTD, *IEEE TMM* 2026 ([DOI](https://doi.org/10.1109/tmm.2026.3651052)); GLC-Diffusion, *ACM TOMM* 2026 ([DOI](https://doi.org/10.1145/3794855)) | Helios ra được video cả phút, nhưng là model 14B chạy trên H100; chưa thấy chạy được trên L4 |
| Nhiều shot ngắn | STAGE, OneStory, HoloCine (CVPR 2026, đã nêu ở báo cáo trước) | Hợp với LTX hiện có |

Từ phía quảng cáo:
- Cho thương hiệu xuất hiện **từng nhịp ngắt quãng**, cùng tổng thời lượng, làm người xem ít bỏ ngang hơn (Teixeira, Wedel, Pieters, *Marketing Science* 2010, [DOI](https://doi.org/10.1287/mksc.1100.0567)). Đây là cơ sở cho việc xen shot sản phẩm vào giữa các shot Vy.
- Cắt cảnh từ một đoạn dài theo phản ứng người xem thì ra clip ngắn hiệu quả, đã kiểm bằng thí nghiệm thực tế (Liu và cộng sự, *Journal of Marketing* 2018, [DOI](https://doi.org/10.1509/jm.16.0048)).

**Áp dụng:** giữ hướng nhiều shot. Video dài một cú máy chưa khả thi với L4.

## RQ4. Nhép miệng và nét mặt

**Người ta làm gì:** sinh mặt nói theo giọng (Jamaludin và cộng sự, *IJCV* 2019, [DOI](https://doi.org/10.1007/s11263-019-01150-y)). Độ khớp thường chấm bằng SyncNet; nhiều bài chỉ ra thước đo này lệch với cảm nhận người xem.

| Bài | Kết quả | Áp dụng |
|---|---|---|
| Chen, Massaro, *JASA* 2008 ([DOI](https://doi.org/10.1121/1.2839004)) | Thanh điệu tiếng Trung gần như không nhìn ra trên môi (chỉ hơn đoán mò một chút); thông tin nằm ở cổ và đầu | Chấm nhép miệng tiếng Việt theo âm môi: b, m, ph, và vần cuối -p, -m, -ng như "không", "chống". Không cần môi thể hiện dấu |
| Bharadwaj và cộng sự, *Journal of Marketing* 2022 ([DOI](https://doi.org/10.1177/00222429211013042)) | 99.451 lượt chào hàng livestream ghép với đơn thật. **Mọi biểu cảm, kể cả vui, đều làm giảm đơn hàng** ở giữa phần chào hàng; người bán nên giữ mặt bình thản. Mặt người nên xuất hiện **ít ở đầu**, tăng dần rồi giảm | Bỏ "gentle smile" khỏi câu lệnh LTX. Mở video bằng sản phẩm |
| Yin, Jia, Zheng, *Journal of Marketing Research* 2021 ([DOI](https://doi.org/10.1177/00222437211025054)) | Quay chậm cảnh người dùng sản phẩm làm hàng kém hấp dẫn; với cảnh không có người thì ngược lại | Không quay chậm Vy |
| Jia, Kim, Ge, *Journal of Marketing* 2020 ([DOI](https://doi.org/10.1177/0022242920925054)) | Sản phẩm chuyển động nhanh trong video trông nhỏ hơn | Muốn nhấn "hộp nhỏ gọn" thì cho shot hộp chuyển động nhanh |

Chưa có bài nào sinh mặt nói tiếng Việt. Nguồn tiếng Việt gần nhất là bộ dữ liệu nghe nhìn ViCocktail (Interspeech 2025, hội nghị, [arXiv](https://arxiv.org/abs/2506.04635)).

Nghiên cứu livestream đo các buổi bán kéo dài, không phải video 20 giây. Thứ tự "sản phẩm trước, mặt sau" vẫn nên thử lại bằng số liệu của mình.

## RQ5. Kịch bản không bịa, có người duyệt

| Bài | Kết quả | Áp dụng |
|---|---|---|
| Ji và cộng sự, *ACM Computing Surveys* 2023 ([DOI](https://doi.org/10.1145/3571730)) | Tổng quan về chuyện model bịa nội dung. Bài toán "viết từ dữ liệu" giảm bịa bằng cách ép lời theo nguồn và kiểm lại từng ý với nguồn | Đúng cách D-078 đang làm: chỉ viết từ thông tin đã khai, chặn câu có số chưa khai |
| Reisenbichler và cộng sự, *Marketing Science* 2022 ([DOI](https://doi.org/10.1287/mksc.2022.1354)) | Máy viết, người biên tập sửa lại. Bản đó thắng bài của chuyên gia trong thí nghiệm thực tế. Vai trò người biên tập vẫn bắt buộc | Duyệt kịch bản theo kiểu máy đưa ra vài bản tốt nhất, người sửa rồi chọn, không bắt duyệt từng bản |

**Áp dụng:** kịch bản 9 cảnh cũ không nên duyệt nguyên bản, vì nó nói các tính năng chưa được tick trong phiếu sản phẩm.

## RQ6. Học từ số liệu đăng bài

| Bài | Kết quả | Áp dụng |
|---|---|---|
| Schwartz, Bradlow, Fader, *Marketing Science* 2017 ([DOI](https://doi.org/10.1287/mksc.2016.1023)) | Thử luân phiên các mẫu quảng cáo, học theo từng thành phần của mẫu, trên 750 triệu lượt hiển thị: khách mới tăng 8%. Nếu tối ưu theo lượt bấm thay vì khách thật thì **mất khoảng 10%** | Giữ `success_metric: units_per_view`, đừng đổi sang lượt xem hay lượt thích |
| Feit, Berman, *Marketing Science* 2019 ([DOI](https://doi.org/10.1287/mksc.2019.1194)) | Thử nghiệm để chọn phương án có lãi cần cỡ mẫu nhỏ hơn nhiều so với kiểm định thống kê | Thế hệ 10 video là hợp lý; không cần chờ đủ ý nghĩa thống kê mới chọn |
| Heitmann và cộng sự, *Journal of Marketing* 2026 ([DOI](https://doi.org/10.1177/00222429251356993)) | Tinh chỉnh model tạo ảnh theo thước đo marketing thì ảnh đạt hoặc vượt quảng cáo làm thủ công | Hướng xa: dùng điểm của video đã đăng để chỉnh model, khi đã đủ dữ liệu |
| Kapoor, Kumar, *Marketing Science* 2025 ([DOI](https://doi.org/10.1287/mksc.2023.0494)) | Video do AI tạo, cá nhân hóa theo người nhận, gửi cho hơn 21.000 người qua WhatsApp: tỷ lệ bấm cao hơn 6–9 điểm phần trăm. Tác giả cảnh báo một phần có thể do mới lạ | Theo dõi xem hiệu quả có giảm dần qua các thế hệ không |
| Hartmann, Exner, Domdey, *IJRM* 2025 ([DOI](https://doi.org/10.1016/j.ijresmar.2024.09.002)) | Ảnh AI vượt ảnh người làm về chất lượng và độ thật; quảng cáo banner thử thực tế có tỷ lệ bấm cao hơn tới 50% | Ảnh AI tĩnh đã ổn; điểm yếu của mình nằm ở video và tay cầm |

Các tạp chí trên thường được xếp Q1.

**Áp dụng:** nối Plan B vào vòng tiến hóa với các gen riêng: tỷ lệ shot Vy so với sản phẩm, mở bằng gì, độ dài shot.

## RQ7. Gắn nhãn AI

| Bài | Kết quả |
|---|---|
| Le và cộng sự, *Psychology & Marketing* 2026 ([DOI](https://doi.org/10.1002/mar.70175)) | Nói rõ AI làm phần nào trong quảng cáo thì người xem tin cách làm quảng cáo hơn, và thái độ với quảng cáo tốt hơn |
| Campbell và cộng sự, *Journal of Advertising* 2021 ([DOI](https://doi.org/10.1080/00913367.2021.1909515)) | Khung phân tích phản ứng với quảng cáo dùng deepfake và nội dung AI |

**Áp dụng:** nhãn ghi rõ vai trò, ví dụ "Nhân vật do AI tạo, hình sản phẩm quay thật", thay vì chỉ "Nội dung do AI tạo". Cách ghi này cũng khớp cổng G-5.

## Phải đổi gì trong kế hoạch

| # | Thay đổi | Căn cứ |
|---|---|---|
| 1 | **Shot 1 là sản phẩm**, Vy vào từ shot 2 (đổi shot list trong `plan_b_tach_shot.md`) | Bharadwaj JM 2022; gen `mo_dau: khoe_san_pham` là gen nền thế hệ 1 trong `configs/evolution.yaml` |
| 2 | Câu lệnh LTX: mặt bình thản thay cho cười nhẹ | Bharadwaj JM 2022 |
| 3 | Vy chỉ nói về hình và tiếng; lời về cảm giác đặt trên shot tay thật | Zhou JM 2023; Luangrath JMR 2022 |
| 4 | Không quay chậm Vy; shot hộp có thể nhanh để nhấn sự nhỏ gọn | Yin JMR 2021; Jia JM 2020 |
| 5 | Nhãn AI ghi rõ vai trò | Le P&M 2026 |
| 6 | Giữ thước đo đơn trên lượt xem; theo dõi hiệu ứng mới lạ giảm dần | Schwartz MS 2017; Kapoor MS 2025 |

**Mâu thuẫn cần bạn quyết:** gen demo nền của thế hệ 1 là `kieu_demo: mo_hop` (mở hộp), trong khi D-072 cấm mở hộp. Nếu giữ D-072 thì plan B đang bỏ đúng kiểu demo mà bộ học cho là thắng.

## Nghiên cứu chưa trả lời được, phải tự đo

- Nhân vật AI cộng tay thật có bán được trên TikTok Shop Việt Nam không: không có bài nào đo doanh số thật của kiểu video này.
- Nhép miệng tiếng Việt của LTX đạt chưa: phải nghe và chấm theo âm môi.
- Sản phẩm trước hay Vy trước trong 20 giây: nghiên cứu đo livestream dài, cần A/B trên video của mình.
- Hạng Q của các tạp chí ngoài JMR: chưa tra được trên SJR.
