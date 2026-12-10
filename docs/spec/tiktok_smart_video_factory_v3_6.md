# ĐẶC TẢ KỸ THUẬT TỔNG THỂ (TECHNICAL SPECIFICATION)

# Pool-Based Smart Video Factory v3.6

**Hệ thống tìm video đang bán tốt, phân tích công thức sáng tạo, sản xuất và đăng video TikTok Shop gắn giỏ theo cơ chế tiến hóa**

| Thuộc tính | Giá trị |
|---|---|
| Phiên bản | `v3.6 – Pilot-First Sales Video Factory + Local Model Gateway + Reference Media Analysis` |
| Phiên bản nền | `v3.5 – Pilot-First Sales Video Factory + Local Model Gateway` |
| Ngày cập nhật | 10/12/2026 |
| Tài liệu được hợp nhất | (1) Đặc tả hành trình lấy video top trend theo mặt hàng v1.0; (2) Đặc tả bộ đánh giá video tốt theo từng mặt hàng; (3) Yêu cầu từ buổi thảo luận với chuyên gia (mục 1.5) |
| Trạng thái | Bản chốt để triển khai theo giai đoạn; mục gắn **[GĐ]** là giả định phải xác minh (mục 27) |
| Nền tảng sản xuất | Python, SQLite, FFmpeg; mọi model (LLM, VLM, embedding, ASR) gọi qua Model Gateway, mặc định chạy local (mục 11.9) |
| Hai phương thức sản xuất | Pipeline A – Real Footage + AI Voiceover; Pipeline B – Consistent AI Character |
| Nguyên tắc tối ưu | Học từ video đã bán được, tạo nhiều biến thể với chi phí ≤ 5.000đ/video, để GMV Max chọn lọc, hiệu chỉnh bằng dữ liệu bán thật |

## Tóm tắt

1. **Đầu ra kinh doanh:** hàng trăm video gắn giỏ trên các kênh đúng ngành để GMV Max tự thử và dồn ngân sách cho video hiệu quả.
2. **Giai đoạn 1 – Pilot 100 video (làm ngay, mục 23.1):** đưa link sản phẩm → lấy 10 video bán tốt nhất của sản phẩm → mỗi video gốc cho một blueprint 1:1 → sản xuất video mới cùng phong cách, không dùng lại hình và tiếng của video gốc → duyệt mẫu → đăng lên kênh gắn giỏ → đo tỷ lệ video được GMV Max phân bổ chi tiêu và ROI. Quy mô: 10 sản phẩm × 10 video.
3. **Giai đoạn 2 – Mở rộng sau khi pilot đạt:** giám sát danh mục (chế độ B), dựng bộ đánh giá theo mặt hàng qua quy trình 8 bước, hiệu chỉnh J10, tiến hóa nhiều thế hệ, 100 video/ngày trên nhiều kênh.
4. **Giai đoạn 3 – Các module vận hành (mục 26, đặc tả sau):** booking KOC, tự tối ưu GMV Max, chăm sóc khách hàng, vận hành gian hàng. Không triển khai song song với giai đoạn 1–2.
5. **Chi phí mục tiêu:** ≤ 5.000đ/video toàn phần ở trạng thái ổn định; với model local, Pipeline A ước tính ≈ 440–1.705đ/video, Pipeline B dạng ảnh AI ≈ 2.830–5.295đ/video (mục 22.13).
6. **Model:** mọi tác vụ LLM, VLM, embedding, ASR chạy local mặc định qua Model Gateway; gán API cho từng tác vụ bằng `configs/models.yaml` sau khi qua cổng kiểm định (mục 11.9, 11.10).
7. **Video tham khảo:** tải video tham khảo theo URL lấy từ D1 về máy để phân tích lời thoại, khung hình và dựng storyboard; xóa file ngay sau khi phân tích; không dùng lại hình, tiếng, nguyên văn của video gốc; chặn video mới giống video gốc (mục 5.3, 5.8, 8.1, 17.6; quyết định D-013).

## Lịch sử phiên bản

### v3.5 → v3.6

| Mã | Thay đổi | Mục |
|---|---|---|
| N1 | Nguồn D7: tải video tham khảo theo URL đã có từ D1 hoặc D5 để phân tích trên máy; không đăng nhập, không proxy, giãn cách 15 giây, tối đa 200 video/ngày; xóa file ngay sau khi phân tích; nhóm chấp nhận rủi ro điều khoản (D-013) | 1.5, 5.1, 5.3, 5.8, 25 |
| N2 | J8a dựng storyboard từ file: Pass 2 (S1) và Pass 3 (V3) chạy cho video tham khảo; storyboard của người vận hành chỉ còn là đường dự phòng, L2 điền mẫu từ phần mô tả | 7.3, 8.1, 11.9 |
| N3 | Lời thoại nguyên văn và mã băm khung hình của video gốc lưu nội bộ, chỉ dùng cho gom cụm reup và chống chép; không đưa vào các tác vụ viết. Chặn video mới khi độ giống lời với video gốc ≥ 0,85 hoặc có khung hình trùng mã băm | 5.3, 16.4, 17.6 |
| N4 | Kết quả thử FastMoss 10/12/2026: credit đo được; kỳ chỉ 7/14/28/90 ngày và lọc theo ngày đăng, pilot dùng 90 ngày; không có số đơn; `is_ad` theo từng video; `video_search` thay bảng xếp hạng video; luật đánh dấu hàng quà tặng, giá ảo; chuẩn hóa đơn vị giá; nhãn `is_brand_official`; `source_updated_at` | 5.2, 5.4–5.6, 5.9, 22.8, 22.9, 27 |
| N5 | Cột mới của `discovered_videos`: trạng thái tải, mã băm file, ngày tải, ngày xóa, lời thoại nội bộ, mã băm khung hình, `is_ad`, `is_brand_official`, `source_updated_at` | 18.1 |
| N6 | CLI `reference fetch/analyze/purge`, `storyboard draft`; test REF-01…06, DISC-05…07; quy tắc 21, 24 sửa, thêm 30; giả định G29–G31; G1–G4, G9, G10, G18, G27, G28 ghi kết quả | 21, 24, 25, 27 |

### v3.4 → v3.5

| Mã | Thay đổi | Mục |
|---|---|---|
| M1 | Model Gateway: mọi lệnh gọi LLM, VLM, embedding, ASR đi qua một cổng; đổi model chỉ sửa `configs/models.yaml`; danh mục tác vụ L1–L10, V1–V3, E1, S1 | 11.9, 19.6 |
| M2 | Model local mặc định cho máy 6 GB VRAM: `qwen3.5:4b` (chữ và ảnh), Vietnamese_Embedding, PhoWhisper; các ô API để trống | 11.9, 22.4 |
| M3 | Cổng kiểm định model theo từng tác vụ trước khi chạy thật | 11.10 |
| M4 | Bảng `model_calls`, `model_qualifications`; cột `llm_model`, `model_id` đổi thành `model_ref` | 18.1 |
| M5 | FastMoss: tên tool theo FastMoss CLI; nhóm giá credit; giá trả tháng; dùng bản thử 3 ngày để xác minh giả định và lấy dữ liệu pilot | 5.2, 22.8, 23.1 |
| M6 | Đơn giá: ảnh Gemini 3.1 Flash Image (Batch 1K 0,034 USD/ảnh); TTS Chirp 3: HD miễn phí 1 triệu ký tự/tháng; model local 0đ | 22.8, 22.13, 22.14 |
| M7 | CLI `models`, `source probe`; test MODEL-01…07, SRC-01; quy tắc 28–29; giả định G24–G28; bước P0 của pilot | 21, 23.1, 24, 25, 27 |

### v3.3 → v3.4

| Mã | Thay đổi | Mục |
|---|---|---|
| S1 | Roadmap theo giai đoạn; Pilot 100 video lên đầu; chế độ B, quy trình 8 bước, kappa, J10 lùi sau pilot | 23 |
| S2 | CQI chỉ có quyền chặn khi hồ sơ đánh giá ở trạng thái `production`; trước đó CQI là tư vấn, chỉ cổng tuân thủ được chặn | 7.1, 7.10 |
| S3 | m = chi phí/đơn bình quân của chiến dịch (tổng chi ÷ tổng đơn); thêm luật cắt 20% tệ nhất trong top N theo chi tiêu; ROI mục tiêu theo ngành; cửa sổ hôm qua và 7 ngày | 4.6, 7.10 |
| S4 | Thêm nhãn `KHONG_CAN`: video không được GMV Max phân bổ chi tiêu sau N ngày là tín hiệu âm | 7.10, 10.7 |
| S5 | Đăng bài chỉ qua đường hợp lệ; mặc định gói đăng + người đăng và gắn giỏ trong app | 1.4, 17.4 |
| S6 | Người duyệt theo mẫu: duyệt blueprint, video đầu tiên của mỗi blueprint, 10% ngẫu nhiên; ngành đặc biệt duyệt 100% | 16.6 |
| S7 | Chế độ blueprint 1:1 cho pilot | 8.2, 8.5 |
| S8 | J8a thêm storyboard theo cảnh và kịch bản diễn giải; người vận hành điền khi nguồn không trả đủ | 7.3 |
| S9 | Chi phí pilot: chỉ chế độ A, ≈ 230 credit, gói Basic | 22.14 |
| T1 | KPI và mô hình chi phí sản xuất trên mỗi video; trần chi phí trước khi render | 2.2, 22.13 |
| T2–T4 | Module Publishing & Channel Manager: shop, kênh, tài khoản quảng cáo, khớp kênh–sản phẩm, hàng chờ, hạn mức, kiểm tra trùng lặp | 17 |
| T5 | Cổng G-7: nhân vật xinh đẹp, cuốn hút, sexy vừa phải; chặn nội dung gợi dục | 7.5, 9.4 |
| T6 | Lệnh một bước `pipeline run` cho pilot | 21 |
| T7 | Loại quyền `shop_owned` cho ảnh và thông tin listing của shop mình | 5.8, 9.3 |
| T8 | Mục giữ chỗ cho giai đoạn 3; nội dung đặc tả sau | 26 |
| T9 | Bảng yêu cầu hệ thống và truy vết | 1.5 |
| T10 | KPI pilot | 2.6 |
| X1–X3 | Bỏ quy tắc duyệt 100% video hồ sơ `preset`; bỏ câu cấm tự động đăng; bỏ phần lịch sử chi tiết v3.1 → v3.2 | 16.6, 1.4 |

### Các phiên bản trước

- **v3.4:** Pilot 100 video lên đầu; CQI tư vấn trước trạng thái `production`; m bình quân chiến dịch và hai luật cắt; nhãn `KHONG_CAN`; Module Publishing; cổng G-7; blueprint 1:1; storyboard J8a; mô hình chi phí sản xuất.
- **v3.3:** Discovery sales-first (J0–J10, chế độ A/B, nguồn D1–D6; D7 thêm ở v3.6), TrendScore thay `viral_score`, Module 2B Video Evaluation Engine, blueprint chỉ từ `MAU_HOC`, Critic dùng CQI, cổng pháp lý theo ngành, mô hình chi phí Discovery.
- **v3.2:** chuyển từ modular video generator sang Discovery-First Evolutionary Video Factory; tách relevance/viral/transfer; Creative Blueprint; Evolution Engine; hai pipeline A/B; bỏ mục đích né phát hiện trùng lặp; QLoRA/DPO để ngoài MVP.

---

# 1. Mục tiêu, phạm vi và nguyên tắc thiết kế

## 1.1. Mục tiêu chính

Xây dựng hệ thống có khả năng:

1. Nhận thông tin một sản phẩm đang bán.
2. Lấy video đang bán tốt của chính sản phẩm và của mặt hàng qua nguồn dữ liệu có giấy phép; chỉ tìm theo từ khóa khi thiếu ứng viên.
3. Thu thập và sàng lọc video TikTok tham khảo từ các nguồn có thể truy cập hợp lệ.
4. Xác định video nào **đúng sản phẩm**, video nào **cùng ngành hàng**, video nào chỉ **có format sáng tạo đáng học hỏi**.
5. Xếp hạng video dựa trên độ liên quan, doanh số và tốc độ tăng (TrendScore), và khả năng chuyển giao công thức sáng tạo.
6. Đánh giá chất lượng nội dung bằng bộ tiêu chí riêng của từng mặt hàng; video trượt cổng tuân thủ không bao giờ được dùng làm mẫu học; ngưỡng CQI chỉ có quyền loại khi hồ sơ đánh giá đã ở trạng thái `production`.
7. Phân tích nhóm video mẫu học thành `Creative Blueprint` có cấu trúc.
8. Kết hợp blueprint với footage/character assets hợp lệ để tạo quần thể video.
9. Thực hiện mutation, crossover, selection và giữ lại các genome có kết quả tốt.
10. Sản xuất số lượng lớn với chi phí thấp bằng cách tái sử dụng footage, audio, subtitle, prompt và tài sản đã có.
11. Đăng video lên kênh đã gắn giỏ, cùng ngành với sản phẩm, qua đường đăng hợp lệ, trong hạn mức đăng của từng kênh.
12. Thu thập hiệu suất sau khi đăng (chi tiêu, chi phí/đơn, ROI trên GMV Max) và đưa dữ liệu về Evolution Engine và bộ đánh giá để hiệu chỉnh.
13. Giữ chi phí ≤ 5.000đ/video toàn phần và năng suất 100 video/ngày ở giai đoạn 2.

## 1.2. Hai phương thức sản xuất

### Pipeline A – Real Footage + AI Voiceover

- Footage do người dùng sở hữu, tự quay hoặc có quyền sử dụng.
- Người trong video không cần nói trước camera.
- AI phân tích cảnh, lựa chọn thứ tự cảnh, viết lời thoại và tạo voiceover.
- Không yêu cầu lip-sync.
- Dùng hiệu ứng, subtitle và nhạc nền đơn giản.
- Phù hợp với review sản phẩm thật, unboxing, demo, silent try-on, outfit showcase và product showcase.

### Pipeline B – Consistent AI Character

- Xây dựng một hoặc nhiều nhân vật AI có `character_id` và Character Bible.
- Danh tính hình ảnh, giọng nói, tính cách và phong thái được khóa theo từng nhân vật.
- AI tạo kịch bản, hình ảnh, bối cảnh và chuyển động.
- Có thể dùng voiceover hoặc lip-sync tùy format.
- Sản phẩm phải được thể hiện sát sản phẩm thật và thông tin listing; không được sinh thêm tính năng hoặc kết quả không có thật.

Hai pipeline dùng chung Discovery, Blueprint, Genome, Evolution, Product Claims, Policy Guard và Performance Feedback. Không ép chúng dùng chung mọi gene kỹ thuật: Pipeline A có gene footage/shot sequence; Pipeline B có gene character pose, scene, wardrobe và motion.

## 1.3. Nguyên tắc thiết kế

- **Discovery-first:** tìm đúng video tham khảo là bước tạo lợi thế lớn nhất; không chỉ chờ người dùng đưa URL.
- **Product-centric, not keyword-only:** sản phẩm được biểu diễn bởi tên, mã, loại, tính năng, use case, vấn đề khách hàng và hình ảnh nhận diện.
- **Search broadly, rank carefully:** tìm nhiều nhóm truy vấn nhưng phân loại và xếp hạng độc lập.
- **Separate popularity from sales:** viral không đồng nghĩa bán được hàng. Dùng chỉ số affiliate khi có quyền truy cập; không suy diễn đơn hàng từ view.
- **Sales-first trend:** video top trend được đo bằng doanh số và tốc độ tăng của chính video, xác nhận qua ít nhất 2 lần đo; view là thước đo phụ.
- **Pilot trước, mở rộng sau:** làm xong và chứng minh quy trình video (pilot 100 video) rồi mới mở rộng; không triển khai song song các module vận hành.
- **Học từ video đã bán được:** video đã được chứng minh bán tốt là nguồn học chính; tiêu chí nội dung chỉ được loại video khi đã kiểm định trên dữ liệu của chính mặt hàng.
- **Kết quả thật thắng điểm dự đoán:** khi video đã đủ dữ liệu bán, nhãn kết quả quyết định; CQI chỉ giải thích vì sao.
- **So trong cùng mặt hàng:** mọi điểm số được chuẩn hóa và đánh giá trong nhóm so sánh của cùng mặt hàng; mỗi mặt hàng có trọng số, ngưỡng và tiêu chí bổ sung riêng.
- **Cổng không bù bằng điểm:** video trượt một cổng tuân thủ thì không xếp hạng, không làm mẫu học, không được đăng, dù điểm nội dung cao.
- **Zero-shot first:** ưu tiên prompt + schema + retrieval trước fine-tuning.
- **Evolution over one-shot perfection:** tạo quần thể đủ đa dạng, đánh giá, chọn lọc và cải thiện qua thế hệ.
- **Cheap before expensive:** metadata filtering trước VLM; blueprint trước full render; chỉ render candidate đã qua QA.
- **Reuse assets:** tái sử dụng clip, audio, voice reference, character reference và template khi phù hợp.
- **Traceability:** mọi video đầu ra phải truy ngược được product, source blueprint, genome, parent, mutation và assets.
- **Truth and rights first:** claim phải có nguồn; asset phải có nguồn/quyền; biến đổi kỹ thuật không thay thế quyền sử dụng.
- **Human approval at critical points:** hệ thống có thể tự động hóa nhiều bước nhưng không mặc định tự đăng hoặc tự phê duyệt claim nhạy cảm.

## 1.4. Ngoài phạm vi MVP

- Fine-tune QLoRA/DPO ngay từ đầu.
- Đăng video bằng cách giả lập thao tác, vượt hạn mức nền tảng, hoặc dùng API đăng bài sai mục đích được cấp phép; đường đăng hợp lệ ở mục 17.4.
- Tự động thu thập mọi video TikTok bất kể điều khoản truy cập; bot tự viết truy cập web/app TikTok; xoay IP; vượt CAPTCHA.
- Tải, sao chép hoặc tái sử dụng hình, tiếng, footage của video tham khảo; video mới chỉ học cấu trúc và viết lại nội dung.
- Tạo bản sao của video tham khảo bằng cách thay đổi màu, lật hình hoặc crop để né phát hiện trùng lặp.
- Xây dựng hệ thống analytics thay thế TikTok Shop Seller Center.
- Cam kết một video chắc chắn viral hoặc có đơn hàng.

## 1.5. Yêu cầu hệ thống và truy vết

Yêu cầu tổng hợp từ buổi thảo luận với chuyên gia (mốc thời gian theo bản ghi).

| Mã | Yêu cầu | Mốc ghi âm | Đáp ứng ở mục |
|---|---|---|---|
| Y1 | Có hàng trăm video gắn giỏ để GMV Max tự thử và dồn ngân sách cho video hiệu quả, cắt video chuyển đổi thấp | 00:07–01:10, 39:44 | 1.1, 17, 23.1 |
| Y2 | Chỉ cần đưa link sản phẩm: hệ thống lấy khoảng 10 video bán tốt nhất của sản phẩm, mỗi video gốc cho một video mới cùng phong cách (lời viết lại hấp dẫn hơn, giọng mới, chữ trên màn hình, nhân vật ưa nhìn cầm sản phẩm), các video không trùng nhau | 44:48–46:43, 47:59 | 7.3, 8.2, 8.5, 13, 17.6, 21 |
| Y3 | Pilot: 10 sản phẩm bán chạy nhất của một shop × 10 video = 100 video, đăng lên kênh đã gắn giỏ do chuyên gia cấp; chuyên gia chạy quảng cáo thử để đo tỷ lệ video được phân bổ chi tiêu; đạt thì đóng gói, tự động hóa | 52:24–54:48 | 2.6, 23.1 |
| Y4 | Khoảng 5.000đ/video, 100 video/ngày; đối thủ công bố 2.000–2.600đ/video | 45:13, 47:07, 49:37 | 2.2, 22.13 |
| Y5 | Sản xuất xong tự đẩy lên kênh; đăng trên nhiều kênh | 48:38, 53:07 | 17 |
| Y6 | Video tốt là video đã bán được; không có tiêu chí cố định; học theo video đã chứng minh | 35:40–37:40, 50:00–50:23 | 1.3, 7.1, 7.10 |
| Y7 | Kênh chỉ đăng video gắn giỏ; người xem của kênh phải đúng ngành của sản phẩm | 18:00–18:28, 41:45–43:11 | 17.3 |
| Y8 | ROI = GMV/chi phí quảng cáo, mục tiêu theo ngành; cắt video có chi phí/đơn > 1,5 lần trung bình hoặc 20% tệ nhất; chỉ xét top ~100 video theo chi tiêu; xem hôm qua và 7 ngày | 06:45–07:24, 11:13, 19:35–23:09 | 4.6, 7.10 |
| Y9 | Giai đoạn sau, không làm song song: booking KOC; tự tối ưu GMV Max hằng ngày có người phê duyệt; chăm sóc khách hàng; vận hành gian hàng; nhiều shop | 02:20–06:12, 13:12–27:25, 25:16, 28:07–29:18, 53:49 | 17.2 (nhiều shop); 26 (đặc tả sau) |
| Y10 | Mua dữ liệu từ nền tảng thống kê (FastMoss, Kalodata), không tự cào TikTok | 05:29–06:12 | 5.1 |

Quyết định khi yêu cầu chạm giới hạn chính sách:

| Yêu cầu gốc | Cách đáp ứng trong đặc tả | Lý do |
|---|---|---|
| Tải video top về, dùng lại hình và tiếng để dựng video mới (39:03, 44:48) | Tải video về chỉ để phân tích lời thoại, khung hình, storyboard và xóa ngay sau đó (mục 5.3); học cấu trúc qua storyboard và kịch bản diễn giải; hình lấy từ footage của shop, ảnh listing của shop, hoặc cảnh AI; lời và giọng viết lại; chặn video mới giống video gốc (mục 17.6) | Bản quyền của người tạo; nội dung không nguyên bản không được lên For You [5][7]. Việc tải về trái điều khoản nền tảng [4][44]; nhóm chấp nhận rủi ro này (D-013) |
| Nhân vật nữ xinh đẹp, cuốn hút, sexy vừa phải để kéo view (47:59) | Đáp ứng theo cổng G-7: danh sách được phép và không được, mốc "vừa phải" là mức ảnh thời trang mặc ra phố | Quảng cáo TikTok cấm nội dung gợi dục [28]; GMV Max là quảng cáo |
| Sản xuất xong tự đăng lên kênh (48:38) | Gói đăng + người đăng và gắn giỏ trong app; công cụ lập lịch bên thứ ba đã được TikTok duyệt nếu gắn được giỏ | Hướng dẫn Direct Post API không chấp nhận công cụ chỉ đăng lên tài khoản do nhóm tự quản lý [29] |
| Dùng AI thao tác thay người trên Ads Manager để tắt video (12:20–24:15) | Thuộc giai đoạn 3, đặc tả sau (mục 26) | Ngoài phạm vi giai đoạn 1–2 |


---

# 2. KPI và yêu cầu phi chức năng (NFR)

Các con số dưới đây là **mục tiêu thiết kế ban đầu**. Chỉ được chuyển thành cam kết sau khi benchmark trên cùng thiết bị, dataset, model version và pipeline.

## 2.1. KPI cấp hệ thống

| Chỉ số | Mục tiêu ban đầu | Cách đo |
|---|---:|---|
| Search coverage | 5–8 nhóm query cho một sản phẩm khi J2C chạy | Số nhóm query có kết quả hợp lệ |
| Candidate pool | ≥ 50 ứng viên sau lọc cứng J4/danh mục/run; 100–500 video thô khi nguồn cho phép | Tổng video ID duy nhất |
| Discovery deduplication | Không giữ trùng video ID trong cùng lần chạy | Unique video ID / tổng record |
| Deep analysis (J8a) | Chỉ video mới vào Top Trend, Trend nhờ quảng cáo, Hook + mẫu đối chứng 10 video/danh mục/tuần; chế độ A: top 3–5/sản phẩm; pilot: top 10/sản phẩm | Số video có `video_features` mới |
| Candidate generation | 30–120 genome/lô thử nghiệm cấu hình | Số genome hợp lệ |
| Full render | Chỉ render subset đã qua pre-render QA | Tỷ lệ render / candidate |
| Asset reuse | Tăng dần theo số batch | Tỷ lệ asset được tái sử dụng |
| JSON/schema validity | 100% sau validation/retry | Candidate hợp lệ / candidate trả về |
| Clip ID validity | 100% ID thuộc inventory đã truy vấn | ID hợp lệ / tổng ID |
| Claim traceability | 100% claim định lượng có nguồn hoặc bị chặn | Claim có `claim_ref` / claim định lượng |
| Output format | 1080×1920, 30fps, H.264/AAC mặc định | FFprobe |
| Reproducibility | Có manifest/config/model version cho mọi run | Tỷ lệ run có manifest hoàn chỉnh |

## 2.2. KPI chi phí và tốc độ

**Mục tiêu v3.4 (theo yêu cầu Y4):** chi phí toàn phần ≤ 5.000đ/video ở trạng thái ổn định, năng suất 100 video/ngày; mốc so sánh 2.000–2.600đ/video do đối thủ công bố. Chi phí toàn phần gồm phần chia của Discovery, LLM, TTS, tạo ảnh/video AI, render. Mô hình chi phí và trần chi phí trước khi render ở mục 22.13. Mục tiêu `$0.005/video` và `25–50 giây/video` của v3.1 chỉ còn là mục tiêu nghiên cứu.

Phải tách chi phí theo giai đoạn:

- Discovery provider/API cost.
- LLM/VLM inference cost.
- TTS cost.
- AI image/video generation cost (Pipeline B).
- GPU/CPU runtime cost.
- Storage và bandwidth.
- Failed job/retry cost.

Báo cáo riêng:

1. `cost_per_candidate`: chi phí tạo một genome/plan.
2. `cost_per_rendered_video`: chi phí render một file hoàn chỉnh.
3. `cost_per_published_video`: chi phí để có một video được duyệt và đăng.
4. `cost_per_winner`: tổng chi phí thử nghiệm chia cho số video được xác định là winner theo tiêu chí đã chọn.

Thời gian cũng cần đo theo `p50`, `p90`, `p95` thay vì một con số đơn.

Chi phí Discovery & Evaluation đo bằng credit nguồn dữ liệu và token LLM theo từng run (mục 22.7–22.12). Hai đơn giá theo dõi chính:

5. `vnd_per_confirmed_trend_video`: chi phí trên mỗi video top trend đã xác nhận qua ≥ 2 lần đo.
6. `vnd_per_mau_hoc`: chi phí trên mỗi video đạt nhãn `MAU_HOC`. Đây là đơn giá chính của Discovery vì chỉ `MAU_HOC` đi tiếp sang Blueprint.

## 2.3. Các chỉ số chất lượng

- `relevance_precision@K`: tỷ lệ video trong Top K thực sự có liên quan theo đánh giá thủ công.
- `trend_rank_quality`: mức tương quan giữa thứ hạng TrendScore và tăng trưởng doanh số thực tế của video ở các lần đo sau.
- `blueprint_usefulness`: tỷ lệ blueprint được người dùng/chuyên gia chấp nhận để tạo video.
- `visual_audio_alignment`: tỷ lệ slot mà hình ảnh phù hợp với lời thoại.
- `claim_grounding_rate`: tỷ lệ claim được gắn nguồn hợp lệ.
- `render_success_rate`: tỷ lệ render hoàn tất và qua FFprobe.
- `post_publish_metrics_coverage`: tỷ lệ video có metric được cập nhật sau đăng.

Không dùng một điểm Critic để thay thế toàn bộ các chỉ số này.

## 2.4. Tính ổn định

- Mọi stage phải có timeout, retry có giới hạn và log lỗi.
- Stage nặng có thể chạy bằng process riêng để giải phóng tài nguyên sau khi kết thúc.
- Không lưu dữ liệu quan trọng duy nhất trong Colab ephemeral storage.
- Job phải có trạng thái `queued/running/succeeded/failed/cancelled`.
- Các stage có thể chạy lại từ artifact trung gian mà không cần chạy lại toàn bộ pipeline.

## 2.5. KPI Discovery và Evaluation

| KPI | Định nghĩa | Ngưỡng khởi điểm |
|---|---|---|
| `precision@20` | Tỷ lệ video Top Trend được người duyệt xác nhận đúng mặt hàng và đúng là đang bán tốt (mẫu 20/danh mục/tháng) | ≥ 0,7 |
| Rò rỉ reup | Số video `REPOST` lọt vào Top Trend | 0 |
| Độ đầy đủ | Trung bình `score_completeness` của Top Trend | ≥ 0,8 |
| Độ tươi | Trung vị tuổi lần đo mới nhất của Top Trend | ≤ `refresh_hours` |
| Tỷ lệ xác nhận | Tỷ lệ video Top Trend có ≥ 2 lần đo | 100% |
| Đồng thuận người–người | Cohen's kappa từng tiêu chí, 2 người, ≥ 30 video | ≥ 0,6 |
| Đồng thuận LLM–người | Kappa giữa LLM và điểm thống nhất của người | ≥ 0,6 khi phát hành; < 0,5 ở lần kiểm hằng tháng là cảnh báo |
| Phân biệt trên mẫu chuẩn | AUC của `CQI_cat` giữa Top Trend và nhóm dưới trung vị | ≥ 0,65 |
| Phân biệt trên video tự làm | AUC của `CQI_cat` giữa `TOT_CHUYEN_DOI` và `KEM` | ≥ 0,6 |
| Ổn định chấm | Lệch CQI trung bình khi chấm lại 20 video cùng phiên bản | ≤ 0,05 |
| Tỷ lệ trúng (sau J10) | Video tự làm `TOT_CHUYEN_DOI` / video tự làm có nguồn gốc ghi rõ, tách theo `eval_label` của video tham khảo | Nhóm theo mẫu `MAU_HOC` cao hơn nhóm đối chứng |

Các ngưỡng trong bảng là giá trị khởi điểm; điều chỉnh khi có dữ liệu từ 3 mặt hàng trở lên.

## 2.6. KPI pilot 100 video

| KPI | Định nghĩa | Ngưỡng khởi điểm |
|---|---|---|
| Tỷ lệ được phân bổ chi tiêu | Số video pilot có chi tiêu ≥ `S_min` trong 7 ngày đầu chạy GMV Max / số video đã đăng | Báo cáo; so với video sẵn có của shop cùng sản phẩm |
| ROI nhóm pilot | GMV từ video pilot / chi tiêu quảng cáo cho video pilot | ≥ ROI mục tiêu của ngành (hồ sơ danh mục) |
| Chi phí/đơn | Chi phí/đơn của nhóm pilot so với m của chiến dịch | ≤ 1,0 × m |
| Tỷ lệ `TOT_CHUYEN_DOI` | Số video `TOT_CHUYEN_DOI` / số video có đủ dữ liệu | Báo cáo theo sản phẩm, theo video gốc |
| Chi phí sản xuất | Tổng chi phí pilot / số video đã đăng | Pipeline A ≤ 5.000đ; Pipeline B báo cáo riêng |
| Thời gian | Từ lúc đưa link đến lúc có 10 video sẵn sàng đăng cho một sản phẩm | Đo và báo cáo |
| Tuân thủ | Số video bị nền tảng gỡ, hạn chế hoặc cảnh cáo | 0 |

**Điều kiện kết thúc pilot thành công:** ROI nhóm pilot ≥ ROI mục tiêu của ngành và không video nào bị gỡ do vi phạm. Chuyên gia là người xác nhận cuối.

---

# 3. Kiến trúc tổng thể và luồng dữ liệu

## 3.1. Luồng end-to-end

```text
PRODUCT INPUT (link / product_id)  hoặc  CATEGORY (category_id)
    │
    ▼
MODULE 0 – PRODUCT INTELLIGENCE
    ├─ Product profile + product claims + evidence
    ├─ J1 Category profile: nhịp, W, refresh, price_band, 5 trục, eval_profile_id
    └─ Search query expansion (chỉ dùng cho J2C)
    │
    ▼
MODULE 1 – TREND DISCOVERY & COLLECTION
    ├─ J0 Khởi tạo run + kiểm ngân sách credit
    ├─ J2A theo sản phẩm │ J2B bảng xếp hạng danh mục │ J2C từ khóa (có điều kiện)
    │  J2D nhạc/hashtag đang lên (thủ công) │ J2E nhập URL tay
    ├─ J3 Chuẩn hóa ID + khử trùng + gom cụm reup
    ├─ J5 Lần đo (snapshot) + chỉ số doanh số, tốc độ
    └─ Candidate pool (D1–D7, rights = reference_only)
    │
    ▼
MODULE 2 – RELEVANCE & TREND RANKING
    ├─ J4 Lọc cứng
    ├─ Relevance class A/B/C/D/X
    ├─ J6 TrendScore theo nhóm so sánh
    ├─ J7 trend_label + danh sách Top Trend / Trend nhờ quảng cáo / Hook / Theo dõi / Mẫu đối chứng
    └─ Creative transfer score
    │
    ▼
MODULE 2B – VIDEO EVALUATION ENGINE
    ├─ J8a Trích đặc trưng nội dung (cache)
    ├─ J8b Chấm theo eval_profile: cổng → A, C → CQI_cat → eval_label
    ├─ J9 Insight cấp danh mục + báo cáo + báo cáo chi phí
    └─ Chỉ video MAU_HOC đi tiếp
    │
    ▼
MODULE 3 – CREATIVE BLUEPRINT
    ├─ Tổng hợp từ J8a + video_eval của video MAU_HOC
    ├─ Phân tích media sâu (ASR, scene) chỉ khi quyền media cho phép
    └─ Creative Blueprint + evidence + confidence
    │
    ▼
MODULE 4 – ASSET POOL & GENOME SEEDING
    ├─ Real footage pool (Pipeline A)
    ├─ Character Bible + AI asset pool (Pipeline B)
    ├─ Blueprint Gene Pool
    └─ Zero-shot Initial Population
    │
    ▼
MODULE 5 – EVOLUTION ENGINE
    ├─ Mutation
    ├─ Crossover
    ├─ Validation
    ├─ Pre-publish fitness = cổng + CQI_cat (eval_profile) + điểm kỹ thuật → DANG / SUA / HUY
    ├─ Diversity / elite / exploration selection
    └─ Next generation
    │
    ▼
MODULE 6 – PRODUCTION COMPILER
    ├─ Pipeline A: real footage + voiceover
    └─ Pipeline B: consistent AI character + AI scenes
    │
    ▼
MODULE 7 – QA / HUMAN APPROVAL (theo mẫu) / RENDER / TRẦN CHI PHÍ
    │
    ▼
MODULE 9 – PUBLISHING & CHANNEL MANAGER
    ├─ Khớp kênh–sản phẩm (cùng ngành, kênh đã gắn giỏ)
    ├─ Kiểm tra trùng lặp với video gốc và giữa các video của mình
    ├─ Hàng chờ, hạn mức đăng/kênh/ngày
    └─ Gói đăng → người đăng + gắn giỏ trong app → ghi video_id
    │
    ▼
PUBLISHED VIDEO + RUN MANIFEST
    │
    ▼
MODULE 8 – PERFORMANCE FEEDBACK
    ├─ GMV Max: chi tiêu, chi phí/đơn, ROI, tỷ lệ xem 2s/6s (D4); Shop Creative Hub (D3)
    ├─ Nhãn kết quả: CHUA_DU_DU_LIEU / KHONG_CAN / TOT_CHUYEN_DOI / TOT_CHU_Y / TRUNG_BINH / KEM
    ├─ Experiment context
    └─ J10 Hiệu chỉnh: trọng số TrendScore + phiên bản mới của eval_profile
    │
    ├──────────────► EVOLUTION ENGINE (next generation)
    └──────────────► MODULE 2 + MODULE 2B (trọng số, ngưỡng)
```

## 3.2. Ba tầng hệ thống

| Tầng | Trách nhiệm | Thành phần |
|---|---|---|
| Intelligence | Tìm video đang bán tốt, đánh giá và hiểu nội dung hiệu quả | Product Intelligence, Trend Discovery, Ranking, Video Evaluation, Blueprint |
| Evolution | Tạo, biến đổi, chọn lọc gene | Genome, Mutation, Crossover, Selection, Fitness |
| Production | Biến genome thành video và đưa lên kênh | Pipeline A/B, TTS, FFmpeg, optional Remotion, QA, Publishing & Channel Manager |

Performance Feedback là lớp nối từ kết quả thực tế trở lại Evolution và trở lại bộ chấm điểm của tầng Intelligence (J10).

Hai bộ đánh giá dùng chung một lớp kết quả:

| Đối tượng | Lớp dự đoán | Lớp kết quả |
|---|---|---|
| Video cào về (reference) | `CQI_cat` theo hồ sơ mặt hàng | TrendScore (J6) |
| Video tự làm (genome/run) | `CQI_cat` theo cùng hồ sơ + điểm kỹ thuật | Nhãn kết quả GMV Max (mục 7.10) |

## 3.3. Nguyên tắc pipeline theo stage

Mỗi stage phải có hợp đồng dữ liệu rõ ràng:

- `input.json` hoặc artifact đầu vào.
- `output.json` hoặc artifact đầu ra.
- `manifest.json` ghi model/provider/version/config.
- `status.json` hoặc trạng thái job.
- `logs/` có lỗi và thời gian thực thi.

Stage có thể gọi qua CLI module độc lập (`python -m src.stages.<name>`). Stage nhẹ có thể chạy trong cùng process. Stage nặng về GPU nên tách process hoặc dùng model server lâu dài tùy trade-off giữa giải phóng VRAM và cold-start.

**Không giả định** `subprocess` tự giải phóng tuyệt đối mọi bộ nhớ trong mọi backend. Cần kiểm tra process/model server thực tế và theo dõi VRAM/RAM.

---

# 4. Module 0 – Product Intelligence & Search Query Planner

**Mục tiêu:** biến sản phẩm hiện tại thành một hồ sơ có thể dùng để tìm video theo nhiều góc độ, không phụ thuộc duy nhất vào tên sản phẩm; gắn sản phẩm vào hồ sơ danh mục quyết định cách thu thập (nhịp, cửa sổ, chu kỳ làm mới) và cách chấm (hồ sơ đánh giá).

## 4.1. Đầu vào sản phẩm

Có thể nhận:

- URL listing TikTok Shop hoặc URL sản phẩm.
- Tên/mã sản phẩm do người dùng nhập.
- Hình ảnh sản phẩm.
- Thông số từ nhà sản xuất hoặc listing.
- Danh mục sản phẩm.
- Thông tin khách hàng mục tiêu và vấn đề cần giải quyết.

Không yêu cầu mọi trường đều có ngay từ đầu. Những trường quan trọng bị thiếu phải được đánh dấu `unknown`, không tự bịa.

## 4.2. `product_profile.json`

```json
{
  "product_id": "memo_cx08_20w",
  "sku_code": "CX08",
  "product_name": "Tên sản phẩm",
  "brand": "Thương hiệu nếu có",
  "category_path": ["phụ kiện", "thiết bị điện tử"],
  "category_id": "",
  "category_level": 3,
  "price": null,
  "price_band": "P0-33 | P33-66 | P66-100",
  "listing_image_refs": [],
  "model_aliases": [],
  "verified_attributes": [],
  "unverified_attributes": [],
  "pain_points": [],
  "use_cases": [],
  "target_audiences": [],
  "visual_identifiers": [],
  "competitor_terms": [],
  "source_urls": [],
  "region": "VN",
  "language": "vi"
}
```

## 4.3. Product Claims & Evidence

Mỗi claim quan trọng cần có nguồn:

- `claim_id`.
- `product_id`.
- `claim_type`: specification, material, compatibility, performance, warranty, price, availability, other.
- `claim_value`.
- `source_url` hoặc `source_asset_id`.
- `verified_at`.
- `expires_at` nếu claim có thể thay đổi.
- `verification_status`: verified, unverified, expired, disputed.

Claim về giá, khuyến mãi, hàng tồn, lượt bán và chính sách bảo hành cần được xác minh tại thời điểm sử dụng. LLM không được tự tạo số liệu khi nguồn không có.

## 4.4. Search Query Expansion

**Vai trò trong v3.3:** đường thu thập chính là theo sản phẩm (J2A) và theo bảng xếp hạng danh mục (J2B) của nguồn D1. Query Planner chỉ phục vụ J2C, chạy khi J2A + J2B cho < 50 ứng viên sau lọc cứng J4; tối đa 5 từ khóa × 1 trang mỗi run. Bộ từ khóa J2C ưu tiên các nhóm: tên loại sản phẩm, thuộc tính, vấn đề khách gặp, tình huống dùng.

Query Planner dùng template + LLM zero-shot để tạo nhóm truy vấn. Nên giữ cả query gốc và lý do sinh query để đánh giá query nào hiệu quả.

| Nhóm query | Mục đích | Ví dụ với quạt mini |
|---|---|---|
| Exact product | Tìm đúng tên/mã sản phẩm | tên thương hiệu + model |
| Brand/model aliases | Tìm cách gọi khác | tên rút gọn, tên viết sai phổ biến |
| Product category | Tìm video cùng nhóm | quạt mini cầm tay |
| Feature/attribute | Tìm tính năng | quạt mini pin lâu, quạt mini êm |
| Pain point | Tìm nhu cầu | nóng khi đi đường, nóng ở văn phòng |
| Use case | Tìm ngữ cảnh | quạt đi du lịch, quạt để bàn |
| Review/demo format | Tìm định dạng bán hàng | review quạt, test quạt, unbox quạt |
| Creative format | Tìm cấu trúc sáng tạo | trả lời bình luận, so sánh, POV, silent review |
| Adjacent category | Tìm format có khả năng chuyển giao | video giới thiệu phụ kiện hoặc đồ cá nhân có cấu trúc tương tự |

Với thời trang, query nên bao gồm loại trang phục, kiểu dáng, hoàn cảnh mặc, phối đồ, try-on haul, outfit check, mix-and-match và các từ ngữ người dùng thực tế hay tìm.

### Quy tắc Query Planner

1. Không sinh hàng loạt truy vấn chỉ khác thứ tự từ.
2. Ưu tiên truy vấn có ý định rõ ràng.
3. Mỗi query có `query_group`, `locale`, `language`, `intent`, `generated_by` và `created_at`.
4. Lưu lại số kết quả duy nhất và độ chính xác của từng query.
5. Query có precision thấp được giảm ưu tiên; query hiệu quả được tái sử dụng.
6. Không xem video format-match là bằng chứng sản phẩm có cùng tính năng.

## 4.5. Đầu ra

- `product_profile.json`.
- `product_claims.json`.
- `search_queries.json`.
- Danh sách query được đánh trọng số ưu tiên.
- `category_profile.json` và `product_context.json` (J1, mục 4.6).

## 4.6. J1 – Chuẩn hóa mặt hàng và hồ sơ danh mục

**Mục tiêu:** gắn sản phẩm vào danh mục của nguồn dữ liệu và chọn tham số thu thập, tham số chấm theo mặt hàng.

**Đầu vào:** link sản phẩm hoặc `product_id`; tên, giá, thuộc tính từ trang sản phẩm; cây danh mục của nguồn D1 (0 credit).

**Xử lý:**

1. Giải mã link → `product_id` (1 credit nếu cần gọi chi tiết sản phẩm).
2. Ánh xạ `category_id` cấp 1–3. Không ánh xạ được cấp 3 thì dùng cấp 2 và ghi `category_level = 2`.
3. Tính `price_band` = phân vị giá của sản phẩm trong danh mục: `P0-33 | P33-66 | P66-100`.
4. Đọc hoặc tạo hồ sơ danh mục:

```yaml
category_profile:
  category_id: "..."
  category_level: 3
  nhip: nhanh | vua | cham
  W_days: 7 | 14 | 30
  refresh_hours: 12 | 24 | 48
  metric_chinh: ORD | GMV
  axes:                       # 5 trục phân loại (mục 7.7); T5 lấy theo price_band của từng sản phẩm
    T1: thap | cao
    T2: ly_tinh | cam_tinh
    T3: nhin_la_biet | phai_dung
    T4: thuong | co_dieu_kien | dac_biet
  eval_profile_id: "..."      # hồ sơ đánh giá của mặt hàng (mục 7)
  eval_profile_status: preset | calibrated | production
  t_peak_days: null           # cập nhật ở J9 khi đủ dữ liệu
  event_window: false         # true nếu W chứa ngày sale lớn
  ads:                        # tham số đo kết quả GMV Max, đặt theo shop × danh mục (mục 7.10)
    roi_target: null          # ROI mục tiêu của ngành = GMV / chi phí quảng cáo; chuyên gia nhập
    cpo_cut_multiplier: 1.5   # cắt khi chi phí/đơn > 1,5 × m
    cut_bottom_pct: 20        # hoặc thuộc 20% chi phí/đơn cao nhất
    top_n_by_spend: 100       # chỉ xét N video chi tiêu nhiều nhất
    eval_windows_days: [1, 7] # hôm qua và 7 ngày
    khong_can_days: 7         # [GĐ] G21
```

Giá trị khởi điểm của nhịp:

| Nhịp | Áp dụng | W (ngày) | Refresh | Chỉ số chính |
|---|---|---|---|---|
| Nhanh | price_band P0–33; thời trang, phụ kiện, đồ ăn vặt, đồ chơi trend | 7 | 12h | ORD, tốc độ tăng đơn |
| Vừa | Mặc định | 14 | 24h | GMV, GPM |
| Chậm | price_band P66–100 trong điện tử, gia dụng lớn, nội thất | 30 | 48h | GMV, GPM, share_cat |

Hiệu chỉnh khi danh mục có ≥ 20 trend đã xác nhận:

```text
W       = clamp(2 × t_peak_days, 7, 30)
refresh = clamp(W × 24h / 14, 12h, 72h)
refresh = max(refresh, update_interval_hours của nguồn)
```

- Trường `claim_risk` của đặc tả hành trình v1.0 được thay bằng trục T4 và các cổng của hồ sơ đánh giá.
- Danh mục chưa có hồ sơ đánh giá: chọn hồ sơ mẫu gần nhất trong 7 nhóm (mục 7.8), `eval_profile_status = preset`.

**Đầu ra:** `category_profile.json`, `product_context.json`.

**Chi phí:** 0–1 credit.

---

# 5. Module 1 – Trend Discovery & Video Collector

**Mục tiêu:** tìm video đang bán tốt của sản phẩm và của mặt hàng, xây dựng candidate pool có số liệu doanh số, số liệu tương tác và metadata đủ để lọc, xếp hạng và đánh giá.

**Định nghĩa video top trend của một mặt hàng:** video gắn sản phẩm thuộc mặt hàng đó, đăng tại VN, nằm trong cửa sổ W ngày, có điểm doanh số và tốc độ tăng ở nhóm đầu của nhóm so sánh, được xác nhận qua **≥ 2 lần đo** cách nhau ≥ 12 giờ, và là **bản gốc**.

**Ba cấp dữ liệu:** Mặt hàng (danh mục 3 cấp) → Sản phẩm (`product_id`) → Video (`video_id`).

## 5.1. Nguồn dữ liệu và adapter

Hệ thống không khóa vào một nhà cung cấp duy nhất. Tất cả nguồn phải implement interface chung `VideoDiscoveryProvider` (mục 5.2).

### Nguồn được dùng

| Mã | Nguồn | Dữ liệu lấy được | Truy cập | Chi phí tiền mặt |
|---|---|---|---|---|
| D1 | API dữ liệu TikTok Shop bên thứ ba có giấy phép (mặc định: FastMoss qua MCP/CLI; thay thế: Kalodata, EchoTik, Tabcut) | Bảng xếp hạng video/sản phẩm theo danh mục, vùng, kỳ; video của từng sản phẩm; chi tiết video; GMV, đơn ước tính; view; tương tác; phân tích nội dung | API key | Theo credit (mục 22.8) |
| D2 | TikTok Creative Center | Top Products theo vùng/danh mục/kỳ; Top Ads (CTR percentile, phân tích từng giây); hashtag, nhạc, creator đang lên | Người thao tác, desktop, đăng nhập | 0 |
| D3 | Seller Center: Shop Creative Hub, Partner API Analytics | GMV, đơn theo video gắn link sản phẩm của shop; hiệu suất sản phẩm | OAuth seller | 0 |
| D4 | Ads Manager / API for Business (báo cáo GMV Max) | Chi tiêu, ROI, chi phí/đơn, tỷ lệ xem 2s/6s **[GĐ] G11** theo từng video quảng cáo | OAuth advertiser | 0 |
| D5 | Nhập URL tay | Video thấy trên For You, tab Shop, tab video ở trang sản phẩm | Người dùng | 0 |
| D6 | LLM/VLM qua Model Gateway (mặc định model local `qwen3.5:4b`; API gán theo tác vụ, mục 11.9) | Trích đặc trưng nội dung, chấm theo hồ sơ đánh giá, viết nhận định từ số liệu đã tính | Local: không cần khóa; API: khóa trong `.env` | Local: 0; API: theo token (mục 22.8) |
| D7 | File video tham khảo, tải theo URL đã có từ D1 hoặc D5 (mục 5.3) | Audio cho S1 (lời thoại có mốc giây), khung hình cho V3, storyboard | `yt-dlp`, không đăng nhập, giới hạn tốc độ | 0; dung lượng ổ đĩa tạm thời |

Top Ads (D2) là dữ liệu quảng cáo, không đại diện toàn bộ video organic; luôn nằm ở nhóm so sánh riêng.

### Nguồn không dùng

- Bot tự viết tìm kiếm hoặc duyệt tiktok.com hoặc app để tìm video; xoay IP; vượt CAPTCHA; đăng nhập tài khoản để tải; tài khoản không được phép. Ngoại lệ duy nhất là D7: tải từng URL đã biết theo mục 5.3.
- Research API (chỉ cho nghiên cứu phi thương mại [8]) và Commercial Content API (chỉ dữ liệu EU [9]).
- Dịch vụ cào hoặc actor bên thứ ba không công bố điều khoản thu thập dữ liệu.

Điều khoản TikTok cấm trích xuất dữ liệu bằng công cụ tự động khi chưa được chấp thuận [4][44]. D7 trái điều khoản này; nhóm chấp nhận rủi ro (D-013) và giới hạn phạm vi theo mục 5.3. Adapter phải tắt được nguồn vi phạm điều khoản hoặc không còn hoạt động; `terms_reviewed_at` bắt buộc điền trước khi bật nguồn.

### Nguyên tắc rút ra từ thuật toán và chính sách

| # | Căn cứ | Quy tắc áp dụng |
|---|---|---|
| N1 | For You xếp hạng theo điểm dự đoán tương tác của **từng người dùng** [5] | Không có bảng xếp hạng chung; trend đo bằng số liệu cộng dồn (doanh số, view, tốc độ tăng) |
| N2 | Tín hiệu nội dung gồm thời điểm đăng, vùng, ngôn ngữ, nhạc, độ dài, hashtag [5] | Lọc vùng VN, tiếng Việt; dùng nhạc và hashtag làm vật mang trend |
| N3 | Số follower và thành tích quá khứ không phải yếu tố trực tiếp [6] | Không lọc theo follower; chuẩn hóa view theo follower để tìm video thắng nhờ nội dung |
| N4 | Chỉ video đủ điều kiện mới vào nhóm đề xuất; nội dung sao chép không có thay đổi sáng tạo không được lên For You [5][7] | Gom cụm reup, chỉ giữ bản gốc (J3); cổng G-1 (mục 7.5) |
| N5 | Hệ thống thay các video quá giống nhau, như dùng chung nhạc, để đa dạng hóa [5] | Đo mức bão hòa của từng cụm nội dung; điểm trừ R-4 |
| N6 | GMV Max dùng mọi video (tự nhiên, quảng cáo, affiliate) và đẩy cả traffic tự nhiên cho video affiliate [11][12] | Tách riêng nhóm video bán nhờ quảng cáo (`PAID_DRIVEN`) |
| N7 | Điều khoản cấm thu thập tự động khi chưa được chấp thuận [4]; giới hạn của Research API và Commercial Content API [8][9] | Chỉ dùng nguồn D1–D7; D7 theo giới hạn ở mục 5.3 |

## 5.2. Provider interface

```python
from typing import Protocol, Iterable

class VideoDiscoveryProvider(Protocol):
    provider_name: str

    def search(self, query: str, region: str, limit: int) -> Iterable[dict]:
        ...

    def get_video_metadata(self, video_url: str) -> dict:
        ...

    def get_metric_snapshot(self, video_url: str) -> dict:
        ...

    # Bổ sung v3.3 cho nguồn D1
    def rank_videos_by_category(self, category_id: str, region: str,
                                period_days: int, sort_by: str, page: int) -> Iterable[dict]:
        ...

    def rank_products_by_category(self, category_id: str, region: str,
                                  period_days: int, page: int) -> Iterable[dict]:
        ...

    def list_product_videos(self, product_id: str, period_days: int,
                            sort_by: str, page: int) -> Iterable[dict]:
        ...

    def analyze_content(self, video_id: str) -> dict:
        ...

    def credit_balance(self) -> int:
        ...
```

Không phải provider nào cũng hỗ trợ mọi method. Mỗi nguồn khai báo năng lực trong `configs/discovery_sources.yaml`:

```yaml
fastmoss_mcp:
  enabled: true
  access: cli                     # FastMoss CLI `fastmoss call --tool <tên> --args-file <json>`; MCP dùng chung khóa và credit [35]
  plan: trial                     # trial | basic | pro | max
  region_supported: [VN]          # G1 đạt (10/12/2026)
  page_size_max: 10               # G2 đạt: tối đa 10 bản ghi/trang, 500 trang
  update_interval_hours: 24       # [GĐ] G5; đọc `updated_at_ts` của video (mục 5.6)
  period_days_allowed: [7, 14, 28, 90]   # kỳ lọc theo ngày đăng video (Q-003); -1 trả rỗng
  pilot_period_days: 90
  tools:                          # credit đo 10/12/2026: ≈ 1 credit/lệnh có dữ liệu [GĐ] G3
    product_detail:     {tool: product_detail_info,      credit: 1}
    category_match:     {tool: search_category_by_words, credit: 0}
    product_search:     {tool: product_search,           credit: 1}   # chọn sản phẩm pilot
    product_video_list: {tool: product_video_list,       credit: 1}   # J2A; G18 đạt; có `is_ad`, `window_gmv`
    product_rank:       {tool: product_rank_top_selling, credit: 1}   # J2B; đánh dấu hàng quà tặng (mục 5.9)
    category_rank:      {tool: market_category_ranking,  credit: 3}
    video_search:       {tool: video_search,             credit: 1}   # J2B thay xếp hạng video (G28), J2C
    video_detail:       {tool: video_detail_analysis,    credit: 1}   # J5, J2E; có `updated_at_ts`
    video_trend:        {tool: video_data_trends,        credit: 2}   # J5 từ giai đoạn 2 [GĐ] G3
    product_trend:      {tool: product_sales_trend,      credit: 2}   # J5 từ giai đoạn 2 [GĐ] G3
    video_script:       {tool: video_script_info,        credit: 2}   # không dùng: rỗng với 6/6 video thử (G4)
    product_overview:   {tool: product_overview,         credit: 3}   # không dùng cho pilot: `is_ad` có trong danh sách video
  capabilities:
    video_rank_by_category: true  # qua video_search: lọc product_category_id + region + create_time_range, sắp units_sold (G28)
    product_rank_by_category: true
    product_video_list: true
    video_detail: true
    content_analysis: false       # G4, G9, G10 không đạt; lời thoại và khung hình lấy từ D7 (mục 5.3)
    keyword_search: true
    trending_music_hashtag: false # lấy thủ công từ D2
    download_video: false         # FastMoss không cấp file; file lấy qua reference_fetcher (D7)
    comments: false
    orders: false                 # chỉ có số món bán (Q-001)
  price_unit:                     # chuẩn hóa ra đồng theo `price_display`; trường số khác đơn vị giữa các tool
    product_detail_info: dong
    product_rank_top_selling: nghin_dong
    video_search: nghin_dong
    video_detail_analysis: nghin_dong
  rate_limit_per_min: 40          # Basic 40, Pro 60, Max 80–100; bản thử 40
  zero_result_free: true          # lời thoại rỗng không trừ; danh sách rỗng có thể bị trừ [GĐ] G3
  max_credits_per_run: 100        # bản thử: 100 credit mỗi đợt 24 giờ
  retry_limit: 2
  save_raw: true                  # lưu phản hồi thô theo source_payload_path (mục 5.5)
  terms_reviewed_at: null         # bắt buộc điền trước khi bật

reference_fetcher:                # D7 – mục 5.3
  enabled: true
  tool: yt-dlp
  url_sources: [fastmoss_mcp, manual_urls]   # chỉ URL đã có trong discovered_videos
  min_interval_sec: 15
  max_videos_per_day: 200
  login: false
  cookies: false
  proxy: null
  on_block: stop_and_fallback_operator      # 403, 429, trang xác minh, CAPTCHA → dừng lô
  cache_dir: data/reference_cache/
  delete_after_analysis: true
  keep: [media_sha256, transcript_text, frame_phashes_json, storyboard, video_features]
  terms_risk_accepted: D-013
```

## 5.3. `yt-dlp` và nguồn D7 – tải video tham khảo để phân tích

Từ v3.6 (D-013), `yt-dlp` tải video tham khảo về máy để phân tích. Đây không phải Discovery Engine: việc tìm và chọn video thuộc Discovery Provider (D1, D5).

Quy tắc của `src/discovery/reference_fetcher.py`:

1. Chỉ tải URL đã có trong `discovered_videos` (từ D1 hoặc D5) và chỉ video được chọn cho J8a (mục 7.3). Không tìm kiếm, không duyệt trang, không lấy bình luận hay hồ sơ người dùng trên TikTok.
2. Không đăng nhập, không dùng cookie, không proxy, không xoay IP, không vượt CAPTCHA.
3. Giới hạn tốc độ: tối thiểu 15 giây giữa hai lần tải, tối đa 200 video/ngày (`reference_fetcher` trong `configs/discovery_sources.yaml`).
4. Bị chặn (HTTP 403/429, trang xác minh, CAPTCHA) → dừng lô, ghi `download_status = blocked`, chuyển video sang storyboard của người vận hành (mục 7.3). Không thử lại bằng cách khác.
5. File lưu ở `data/reference_cache/<video_id>/`, chỉ tiến trình phân tích đọc. Không đưa vào `media_assets`, `clips` hay thư mục asset nào.
6. Phân tích xong (Pass 2, Pass 3 và J8a đã ghi `video_features`) → xóa ngay file video, audio và khung hình trích ra; ghi `media_deleted_at`, `download_status = deleted`. Lệnh `reference purge` xóa mọi file còn sót và chạy cuối mỗi lô.
7. Giữ lại nội bộ: `media_sha256`, `transcript_text` (lời thoại nguyên văn có mốc giây), `frame_phashes_json` (mã băm khung hình), storyboard, `video_features`. `transcript_text` và `frame_phashes_json` chỉ dùng cho gom cụm reup (J3) và kiểm tra chống chép (mục 17.6); không đưa vào prompt của L5, L6, L7, L9.
8. `media_rights_status` vẫn là `reference_only`; rights guard chặn mọi asset có nguồn này (mục 9.3, 16.4).

Các trường hợp khác vẫn dùng `yt-dlp` như trước: URL do người dùng nhập, video do người dùng sở hữu, video được chủ sở hữu cấp quyền.

Điều khoản TikTok cấm trích xuất nội dung bằng công cụ tự động khi chưa được chấp thuận và cấm dùng nội dung của người dùng khác cho mục đích thương mại khi chưa được phép [4][44]. Nhóm chấp nhận rủi ro này cho giai đoạn pilot (D-013); xem lại trước giai đoạn 2 **[GĐ] G7**.

## 5.4. Hai chế độ vận hành và discovery modes

| | Chế độ A – Tra cứu theo sản phẩm | Chế độ B – Giám sát danh mục |
|---|---|---|
| Kích hoạt | Người dùng đưa link hoặc `product_id` | Lịch chạy theo hồ sơ danh mục |
| Câu hỏi trả lời | 10 video bán tốt nhất của sản phẩm này, đang lên hay đang tắt | Mặt hàng này có video nào đang lên, kiểu nội dung nào đang thắng |
| Chặng chạy | J0 → J1 → J2A → J3 → J4 → J5 → J6 → J7 → J8a → J8b → J9 (rút gọn) | J0 → J10 đầy đủ, lặp theo chu kỳ |
| Kết quả lần đầu | Danh sách sơ bộ sau 1 lần đo, `xac_nhan = false` | Danh sách đầy đủ |
| Kết quả xác nhận | Sau lần đo thứ 2 (≈ 24 giờ) | Mỗi chu kỳ |
| Hồ sơ đánh giá | Dùng hồ sơ của danh mục; chưa có thì hồ sơ mẫu, gắn `profile_status = preset` | Dựng hồ sơ qua quy trình 8 bước sau ≈ 2 tuần chạy (mục 7.9) |
| Chi phí | ≈ 6 credit / sản phẩm | ≈ 470–1.380 credit / danh mục / tháng (gồm mẫu đối chứng) |

**Biến thể pilot của chế độ A** (giai đoạn 1, mục 23.1):

- J2A lấy video của sản phẩm đăng trong 90 ngày, sắp theo GMV cộng dồn của video (`window_gmv`), 1 trang (10 video); thiếu thì lấy hết số có. Kỳ của FastMoss lọc theo ngày đăng video và chỉ nhận 7/14/28/90 ngày (G18, Q-003).
- 1 lần đo; không chờ lần đo thứ 2, vì câu hỏi của pilot là "video nào đã bán được", không phải "video nào đang lên".
- D7 tải cả 10 video; J8a chạy cho cả 10 video, storyboard dựng từ file, file xóa ngay sau đó (mục 5.3, 7.3).
- Không mở rộng sang sản phẩm tương đương; không chạy J2C.
- Sản phẩm pilot phải có ≥ 10 video trong danh sách 90 ngày; kiểm bằng 1 lệnh `product_video_list` trước khi chốt danh sách. Sản phẩm bán chủ yếu qua LIVE có thể không có video.
- Video của tài khoản shop hoặc thương hiệu gắn `is_brand_official = true` (mục 5.5); chính sách dùng loại video này làm blueprint chờ chuyên gia (Q-008).
- Chi phí ≈ 2–3 credit/sản phẩm (1 chi tiết sản phẩm + 1–2 danh sách video); tải và phân tích video trên máy 0 credit.

Ánh xạ discovery mode của v3.2:

| Mode v3.2 | Trong v3.3 |
|---|---|
| `product_search` | Chế độ A: J2A, mở rộng sang sản phẩm tương đương; J2C khi thiếu ứng viên |
| `category_sweep` | Chế độ B: J2B + J2A cho top sản phẩm của danh mục |
| `format_search` | J2C nhóm từ khóa format, chỉ khi thiếu ứng viên; quota `format_match` ở J7 |
| `manual_import` | J2E |
| `refresh_metrics` | J5 theo `refresh_hours` của hồ sơ danh mục |
| `scheduled_discovery` | Lịch chế độ B |

## 5.5. Metadata chuẩn hóa

Mỗi video record cần giữ:

- `video_id` hoặc ID chuẩn hóa từ URL.
- `canonical_url`.
- `provider` và `provider_record_id`.
- `creator_id`, `creator_name`, `follower_count` nếu có.
- `caption`, `hashtags`, `mentioned_products`, `sound_id`.
- `product_ids`, `category_id`, `category_level`.
- `posted_at`, `duration_sec`, `region`, `language` nếu có.
- `views`, `likes`, `comments`, `shares`, `saves`, `gmv`, `orders` khi provider cung cấp. FastMoss chỉ có số món bán (`units_sold`); `orders = null` (Q-001).
- `observed_at` cho thời điểm thu thập.
- `source_paths`: `product | category | keyword | carrier | manual`.
- `cluster_id`, `is_original`, `bao_hoa` (J3).
- `first_seen_at`.
- `source_payload_path` để lưu raw response khi điều khoản cho phép.
- `access_status`, `media_rights_status` (mặc định `reference_only`), `download_status` (`none | fetched | blocked | failed | deleted`), `media_sha256`, `media_fetched_at`, `media_deleted_at` (mục 5.3).
- `is_ad` của từng video (D1); `is_brand_official` khi creator là tài khoản của shop hoặc thương hiệu.
- `source_updated_at`: thời điểm nguồn cập nhật số liệu của video lần cuối (`updated_at_ts` của FastMoss).
- Giá chuẩn hóa ra đồng theo `price_display`; trường giá dạng số khác đơn vị giữa các tool (`price_unit`, mục 5.2).

Dữ liệu thiếu phải để `NULL`; không điền giá trị ước đoán vào trường dữ liệu gốc.

## 5.6. Metric snapshots (J5)

Không ghi đè số liệu cũ. Mỗi lần lấy số liệu tạo một snapshot:

```json
{
  "video_id": "VIDEO_001",
  "observed_at": "2026-12-09T12:00:00Z",
  "window_days": 7,
  "gmv": null, "orders": null, "views": 125000,
  "likes": 4200, "comments": 180, "shares": 390, "saves": null,
  "followers": 28000, "ad_flag": null, "ad_gmv": null,
  "provider": "fastmoss_mcp", "call_type": "rank | list | detail", "raw_ref": "",
  "source_updated_at": null
}
```

Quy tắc lấy lần đo:

1. **Ưu tiên lấy lần đo từ trang bảng xếp hạng/danh sách vừa gọi ở J2** (không tốn thêm credit).
2. Chỉ gọi chi tiết video cho video đang theo dõi mà không có mặt trong các trang đã lấy.
3. Không gọi lại một video nếu lần đo gần nhất mới hơn `update_interval_hours` của nguồn.
4. **Đo chu kỳ cập nhật của nguồn:** nếu 2 lần đo liên tiếp của ≥ 80% video giống hệt nhau thì `update_interval_hours ×= 2` (tối đa 48).
5. Số liệu thiếu để `null`, không nội suy.
6. Hai lần đo có cùng `source_updated_at` tính là một lần đo; không tính tốc độ tăng từ cặp này. Ngày 10/12/2026, một video thử có số liệu 16 ngày chưa cập nhật **[GĐ] G5**.

Snapshot thứ hai trở đi mới cho phép tính tốc độ tăng trong khoảng quan sát. Công thức chỉ số ở mục 6.4.

**Chi phí J5:** 1 credit/video cần gọi chi tiết.

## 5.7. Deduplication và gom cụm reup (J3)

Ưu tiên khử trùng theo thứ tự:

1. Chuẩn hóa canonical URL.
2. Provider video ID.
3. Platform video ID nếu có.
4. Hash của metadata/caption khi ID không có.

Gộp bản ghi trùng ID, giữ danh sách `source_paths`; đánh dấu video đã thấy ở run trước bằng `first_seen_at`.

Gom cụm reup khi cùng sản phẩm (hoặc cùng danh mục cấp 3) và thỏa ≥ 2 điều kiện:

- Khoảng cách hash ảnh trung bình của ảnh bìa/khung hình ≤ ngưỡng cấu hình.
- Độ giống lời thoại ≥ 0,8 (khi đã có lời thoại từ D7).
- Cùng nhạc và |chênh độ dài| ≤ 1 giây.

Kết quả:

- Bản đăng sớm nhất trong cụm là `is_original = true`; các bản còn lại nhận `trend_label = REPOST` và trượt cổng G-1.
- Cụm có ≥ 5 bản trong 7 ngày → `bao_hoa = true` (dùng cho `S_conf` và điểm trừ R-4).
- Các bản đăng lại vẫn giữ record nguồn trong `duplicate_cluster_id` để quan sát độ phủ và ngày đăng; không xóa.

**Đầu ra:** `videos_dedup.jsonl`, `clusters.json`. **Chi phí:** 0 credit.

## 5.8. Quyền và provenance

Video tham khảo không mặc nhiên là footage được phép tái sử dụng. Mặc định:

- `reference_only`: được lưu URL/metadata và kết quả phân tích; file video tải tạm để phân tích và xóa ngay sau đó (mục 5.3); không dùng làm asset đầu ra.
- `licensed`: có giấy phép hoặc quyền sử dụng được ghi nhận.
- `owned`: do người dùng sở hữu.
- `shop_owned`: ảnh, mô tả, thông số trong listing của shop do mình vận hành hoặc shop đã đồng ý bằng văn bản; ghi `shop_id` và người xác nhận.
- `permission_pending`: chưa rõ quyền; gồm ảnh listing của shop khác.
- `restricted`: không được tải hoặc sử dụng lại.

Chỉ asset `owned`, `licensed` hoặc `shop_owned` mới được đưa vào production pool. Với nội dung tham khảo chỉ có URL/metadata, Analyzer phải trích xuất ý tưởng ở mức khái quát, không sao chép nguyên văn thoại, trình tự độc đáo hoặc footage.

Đầu ra phân tích (lời thoại nguyên văn từ S1, mã băm khung hình, storyboard) được lưu nội bộ để chấm lại khi hồ sơ đánh giá đổi phiên bản và để kiểm tra chống chép (mục 17.6). Lời thoại nguyên văn không đưa vào prompt của các tác vụ viết (L5, L6, L7, L9). Các trường hiển thị cho người dùng (`hook_dien_giai`, `evidence`, insight) phải diễn giải ý, không chép nguyên văn lời thoại nguồn. TikTok Shop VN cấm đăng lại video của người khác mà không có chỉnh sửa sáng tạo mới [18]; danh sách đầu ra phục vụ học cấu trúc, không phục vụ đăng lại.

## 5.9. Discovery orchestration (J0, J2)

Một run chạy theo thứ tự cố định: J0 → J1 (mục 4.6) → J2 → J3 (mục 5.7) → J4 → J5 (mục 5.6) → J6 → J7 (mục 6) → J8a → J8b → J9 (mục 7) → J10 (mục 7.11, khi đủ điều kiện).

### J0 – Khởi tạo run và kiểm ngân sách

- **Đầu vào:** chế độ (A/B), danh sách `product_id` hoặc `category_id`, `configs/*.yaml`, số dư credit (lệnh kiểm số dư của nguồn, 0 credit).
- **Xử lý:**
  1. Ước tính credit của run bằng mô hình ở mục 22.9.
  2. So với ngân sách ngày (mục 22.12). Vượt thì hạ cấp run theo thứ tự ở mục 22.12.
  3. Ghi `run_manifest.json` trạng thái `running`; ghi phiên bản `scoring.yaml` và phiên bản các `eval_profile` sẽ dùng.
- **Đầu ra:** `run_manifest.json`. **Chi phí:** 0 credit.
- **Lỗi & fallback:** số dư không đọc được → dùng số dư lần trước trừ phần đã ghi nhận; ghi cảnh báo.

### J2A – Theo sản phẩm (ưu tiên 1, chạy ở cả A và B)

- **Đầu vào:** `product_id`; với chế độ B là top 5 sản phẩm theo tăng trưởng đơn của danh mục.
- **Xử lý:**
  1. Lấy danh sách video gắn sản phẩm đăng trong kỳ W, sắp theo GMV cộng dồn của video. Kỳ của nguồn lọc theo ngày đăng và chỉ nhận 7/14/28/90 ngày; W làm tròn lên mức gần nhất. Chế độ A lấy 20 video đầu (2 trang); chế độ B lấy 10 video đầu (1 trang/sản phẩm); biến thể pilot dùng kỳ 90 ngày.
  2. Nếu < 10 video có doanh số > 0: lấy bảng xếp hạng sản phẩm của danh mục (1 credit), chọn tối đa 2 sản phẩm tương đương, lấy video của chúng (1 credit/sản phẩm).
  3. **Sản phẩm tương đương:** cùng danh mục cấp 3; giá trong [0,7; 1,4] × giá sản phẩm gốc; Jaccard thuộc tính ≥ 0,5 hoặc cosine embedding tên ≥ 0,8.
- **Đầu ra:** `candidates_A.jsonl` (gắn `source_path = product`, `is_equivalent`).
- **Chi phí:** 2 credit + 3 credit khi mở rộng.

### J2B – Theo bảng xếp hạng danh mục (chế độ B)

1. Xếp hạng video của danh mục bằng `video_search`: lọc `product_category_id`, `region = VN`, `create_time_range` theo kỳ, `is_ecommerce = true`; sắp `units_sold` (nguồn không cho sắp theo GMV); `N_RANK = 50` video mỗi kỳ; phân trang bằng `next_search_after` (G28). Bộ lọc khớp khi video gắn ít nhất 1 sản phẩm thuộc danh mục, nên chỉ giữ video có sản phẩm thuộc danh mục trong `linked_products`.
2. Kỳ lấy theo nhịp:
   - Nhanh: kỳ 1 ngày (2 lần/ngày) + kỳ 7 ngày (1 lần/ngày).
   - Vừa: kỳ 1 ngày + kỳ 7 ngày (1 lần/ngày) + kỳ W (3 ngày/lần).
   - Chậm: kỳ 7 ngày (2 ngày/lần) + kỳ W (3 ngày/lần).
3. Bảng xếp hạng sản phẩm của danh mục, 20 sản phẩm đầu (2 trang), dùng làm đầu vào J2A. Đánh dấu `nghi_qua_tang = true` và loại khỏi đầu vào J2A khi: tên có từ "quà tặng", "không bán", "thư cảm ơn", "tri ân"; danh mục cấp 3 là Gifts & Wrapping; hoặc hoa hồng 0% kèm giá có 4 chữ số cuối là 8888 hoặc 9999. Ngày 10/12/2026, 8/10 sản phẩm đầu bảng xếp hạng ngày của VN có dấu hiệu này.
4. Danh mục cấp 3 có < 30 video → lấy ở cấp 2.

**Đầu ra:** `candidates_B.jsonl`. **Chi phí:** bảng ở mục 22.9.

### J2C – Theo từ khóa (có điều kiện)

- **Điều kiện chạy:** J2A + J2B cho < 50 ứng viên sau J4.
- **Xử lý:** bộ từ khóa từ Query Planner (mục 4.4); tối đa 5 từ khóa × 1 trang. Kết quả rỗng không tốn credit.
- **Chi phí:** ≤ 5 credit.

### J2D – Theo nhạc/hashtag đang lên (thủ công, 1 lần/tuần/danh mục)

- Người vận hành mở Creative Center (D2), vùng VN, lấy nhạc/hashtag đang lên; nhập vào `trend_carriers.csv`.
- Hệ thống giữ những mục xuất hiện trong ≥ 3 video của J2A/J2B.
- Danh sách này là đầu vào của tiêu chí A-7 (mục 7.6). Tuần chưa nhập thì A-7 = `null`.
- **Chi phí:** 0 credit, ≈ 15 phút/danh mục/tuần.

### J2E – Nhập URL tay (bất kỳ lúc nào)

- Dán URL vào `manual_urls.csv`; hệ thống gọi chi tiết video (1 credit/URL).

### Lỗi & fallback của J2

Nguồn D1 lỗi → thử lại tối đa 2 lần với backoff → chuyển nguồn D1 thay thế nếu bật → còn lỗi thì run chỉ dùng D5 và đánh dấu `degraded`. Khi gặp rate limit hoặc access block, tạm dừng theo backoff; không tăng request để vượt hạn chế.

## 5.10. Discovery acceptance artifact

```text
data/discovery/
├── profiles/
│   ├── category/<category_id>.json
│   └── eval/<profile_id>/<version>.yaml
├── runs/<run_id>/
│   ├── run_manifest.json
│   ├── candidates_*.jsonl
│   ├── videos_dedup.jsonl
│   ├── clusters.json
│   ├── filter_log.json
│   ├── snapshots.jsonl
│   ├── metrics.jsonl
│   ├── scored.jsonl
│   ├── shortlist_*.json
│   ├── video_features.jsonl
│   ├── video_eval.jsonl
│   ├── category_insight_*.json
│   ├── insight_report_*.md
│   ├── cost_report_<run_id>.json
│   └── cost_report_<run_id>.md
├── cache/
│   ├── d1_raw/<video_id>.json
│   ├── video_features/<video_id>_<schema_version>.json
│   ├── video_eval/<video_id>_<profile_version>.json
│   └── snapshots/<video_id>.jsonl
├── calibration/<yyyymm>.json
└── monthly/<yyyymm>/cost_report.md
```

`run_manifest.json`:

```json
{
  "run_id": "", "mode": "A|B", "started_at": "", "ended_at": "", "status": "",
  "targets": {"product_ids": [], "category_ids": []},
  "configs_hash": "", "scoring_version": "",
  "eval_profile_versions": {"<profile_id>": "<version>"},
  "model_refs": {"L2": "ollama/qwen3.5:4b@<digest>"}, "model_status": {"L2": "qualified"},
  "sources": [{"name": "", "status": "", "calls": 0, "credits": 0, "errors": 0}],
  "counts": {"candidates": 0, "after_dedup": 0, "after_filter": 0, "repost": 0,
             "top_trend": 0, "watch": 0, "deep_analyzed": 0, "control_sample": 0,
             "evaluated": 0, "mau_hoc": 0, "loai_cong": 0},
  "degraded": false, "warnings": []
}
```

**Kiểm tra trước khi đánh dấu run `succeeded`:**

- Mọi video trong danh sách đầu ra có `video_id`, `observed_at`, `source`.
- Không có số liệu tự điền.
- Tổng credit ghi nhận khớp số dư nguồn trước/sau run (lệch ≤ 2 credit).
- `cost_report` và `run_manifest` tồn tại và hợp lệ theo schema.
- Mọi `video_eval` ghi `profile_version`.

---

# 6. Module 2 – Product Relevance & Trend Ranking Engine

**Mục tiêu:** không nhầm video nhiều view với video đang bán tốt, và không nhầm video đang bán tốt với video đáng học hỏi cho sản phẩm hiện tại.

## 6.1. Các điểm độc lập

Mỗi video có các điểm tách riêng, không gộp thành một tổng:

| Điểm | Đo gì | Tính ở |
|---|---|---|
| `relevance_score` + `relevance_class` | Video liên quan tới sản phẩm đến mức nào | Mục 6.2, 6.9 |
| `TrendScore` | Doanh số, động lượng và độ tin dữ liệu của video so với nhóm so sánh. Thay cho `viral_score` của v3.2 | J6, mục 6.5 |
| `creative_transfer_score` | Công thức thể hiện có thể chuyển giao cho sản phẩm hiện tại tới mức nào | Mục 6.8, 6.9 |
| `CQI_cat` + `eval_label` | Nội dung có đủ yếu tố kéo chú ý và tạo niềm tin theo chuẩn của mặt hàng, và có qua cổng tuân thủ không | Module 2B, mục 7 |

`data_confidence` (= `S_conf`) và `asset_access_score` được lưu riêng, không gộp vào các điểm trên.

## 6.2. Product relevance classes

| Class | Tên | Định nghĩa | Công dụng |
|---|---|---|---|
| A | `direct_match` | Đúng sản phẩm, model hoặc listing | Học cách trình bày chính sản phẩm |
| B | `equivalent_match` | Sản phẩm tương đương về loại/tính năng/nhu cầu | Học cách bán cùng loại sản phẩm |
| C | `category_match` | Cùng ngành hàng nhưng khác sản phẩm | Học insight và cách chứng minh lợi ích |
| D | `format_match` | Sản phẩm khác nhưng format hình thức hữu ích | Học hook/visual/storytelling/pacing |
| X | `irrelevant` | Không đủ liên quan | Loại khỏi phân tích sâu |

`format_match` không đồng nghĩa với cùng thông số hay hiệu quả sản phẩm.

Gán class theo đường thu thập trước, rồi mới dùng điểm:

| Điều kiện | Class |
|---|---|
| `product_ids` của video chứa `product_id` đang xét (J2A) | `direct_match` |
| Video của sản phẩm tương đương theo quy tắc J2A bước 3 (`is_equivalent = true`) | `equivalent_match` |
| Video từ J2B cùng danh mục cấp 3 (hoặc cấp 2 khi đã hạ cấp) | `category_match` |
| Video từ J2C nhóm từ khóa format hoặc J2E, khác danh mục | `format_match` hoặc `irrelevant` theo `relevance_score` |

## 6.3. J4 – Lọc cứng

Giữ video thỏa đủ:

- Vùng VN; tiếng Việt hoặc không lời.
- Có gắn sản phẩm.
- Tuổi ≤ W.
- Không phải slideshow ảnh, không phải đoạn cắt livestream.
- Sản phẩm không thuộc danh sách cấm hoặc hạn chế quảng cáo trong cổng cấp sản phẩm của hồ sơ đánh giá (mục 7.8).
- Có số liệu doanh số hoặc có ≥ 2 lần đo view.

**Đầu ra:** `videos_filtered.jsonl` + `filter_log.json` (lý do loại từng video). **Chi phí:** 0 credit.

## 6.4. Chỉ số doanh số và tăng trưởng

Δt tính bằng ngày; k là lần đo hiện tại.

```text
GPM        = 1000 × GMV_W / VIEW_W
vel_G      = ΔGMV / Δt
vel_O      = ΔORD / Δt
vel_V      = ΔVIEW / Δt
acc_G      = vel_G(k) / max(ε, vel_G(k−1))
acc_V      = vel_V(k) / max(ε, vel_V(k−1))
share_cat  = GMV_W(video) / GMV_W(danh mục)
eng        = (shares + comments + saves) / VIEW_W
reach      = VIEW_W / max(followers, 1000)
ad_share   = GMV quảng cáo / GMV_W     (unknown nếu nguồn không có)
```

- Chỉ có 1 lần đo: `vel_G ≈ GMV_W / tuổi_ngày`, `conf_flag = single_snapshot`. Đây là tốc độ trung bình từ lúc đăng, không phải tốc độ hiện tại; video loại này chỉ được nhãn `WATCH`.
- `event_window = true`: thay `GMV_W` bằng `share_cat` trong mọi so sánh.

**Đầu ra:** `metrics.jsonl`.

## 6.5. J6 – Nhóm so sánh và TrendScore

**Nhóm so sánh (cohort):** danh mục cấp 3 × `price_band` × nhóm tuổi (0–3 / 4–7 / 8–W ngày) × loại phân phối (tự nhiên / nhờ quảng cáo) × nguồn dữ liệu. Nhóm < 30 video → bỏ `price_band` → lên cấp 2. Top Ads và video organic luôn ở nhóm riêng.

Đổi mọi chỉ số sang bách phân vị `p(·)` trong nhóm:

```text
S_sales    = 0.40·p(vel_O nếu metric_chinh = ORD, ngược lại vel_G)
           + 0.30·p(share_cat) + 0.30·p(GPM)
S_momentum = 0.50·p(vel_V) + 0.30·p(acc_V) + 0.20·p(eng)
S_conf     = completeness × min(1, n_lan_do / 3) × (0.8 nếu bao_hoa, ngược lại 1)
TrendScore = S_conf × (0.65·S_sales + 0.35·S_momentum)
```

- `completeness` = tỷ lệ trường có dữ liệu. Thiếu một chỉ số thì chia lại trọng số trên các chỉ số còn lại và ghi `score_completeness`.
- `trend_pct` = bách phân vị của TrendScore trong nhóm so sánh, tính trên các video không phải `REPOST`.
- Trọng số nằm trong `configs/trend_scoring.yaml`, có phiên bản; chỉ J10 được đổi (mục 7.11).

**Đầu ra:** `scored.jsonl`. **Chi phí:** 0 credit.

## 6.6. J7 – Nhãn xu hướng

Mỗi video nhận một `trend_label`, xét từ trên xuống:

| Nhãn | Điều kiện |
|---|---|
| `REPOST` | Từ J3 |
| `PAID_DRIVEN` | `ad_flag = true` hoặc `ad_share ≥ 0,5` |
| `VIRAL_NO_SALE` | p(vel_V) ≥ 0,9 và p(GPM) ≤ 0,3 |
| `RISING` | Tuổi ≤ W/2, p(vel_G) ≥ 0,8, acc_G ≥ 1,0 ở 2 lần đo gần nhất |
| `WINNER` | p(GMV_W) ≥ 0,9 và 0,7 ≤ acc_G < 1,0 |
| `COOLING` | acc_G < 0,7 hai lần đo liên tiếp |
| `WATCH` | 1 lần đo, TrendScore thuộc top 20% nhóm |

**Định nghĩa "top 20%" dùng chung cho toàn hệ thống:** `trend_pct ≥ 0,8` trong nhóm so sánh, không xét video `REPOST`. Bộ đánh giá (mục 7.10) dùng đúng định nghĩa này.

`trend_label` (Module 2) và `eval_label` (Module 2B) là hai trường riêng; không trường nào ghi đè trường kia.

## 6.7. J7 – Danh sách đầu ra

Mỗi danh mục (chế độ B):

| Danh sách | K | Thành phần | Quy tắc |
|---|---|---|---|
| Top Trend | 20 | `RISING ∪ WINNER`, sắp theo TrendScore | Tối đa 2/creator, 3/sản phẩm, 2/cụm nội dung; ≥ 40% `RISING` nếu đủ |
| Trend nhờ quảng cáo | 10 | `PAID_DRIVEN` có `S_sales` cao + Top Ads của danh mục (D2) | Nhóm so sánh riêng |
| Hook | 10 | `VIRAL_NO_SALE` | Dùng để học phần mở đầu |
| Theo dõi | — | `WATCH` | Giữ tối đa 3 ngày |
| Mẫu đối chứng | 10/tuần | Ngẫu nhiên trong nhóm ngoài top 20%, ít nhất một nửa dưới trung vị TrendScore; khi hồ sơ danh mục đang `preset`, lấy toàn bộ dưới trung vị; không lấy `REPOST` | Đầu vào của J8a để tính lift (mục 7.12), dựng mẫu chuẩn (mục 7.9) và tìm `CHUA_PHAN_PHOI` (mục 7.10) |

Chế độ A: danh sách theo sản phẩm, K = 10; lần 1 trả kết quả sơ bộ sắp theo `0.6·p(GMV_W) + 0.4·p(GPM)`, gắn `xac_nhan = false`; lần đo thứ 2 sau 24h mới gắn nhãn. Biến thể pilot: sắp theo GMV 30 ngày, không chờ lần đo thứ 2 (mục 5.4).

**Cụm nội dung:** gom theo nhạc + nhóm độ dài (≤ 15s, 16–30s, 31–60s, > 60s) + embedding lời thoại + nhãn format từ J8a.

**Quota theo relevance class:** trong Top Trend của chế độ A giữ thứ tự ưu tiên `direct_match` → `equivalent_match` → `category_match`; giữ tối thiểu 1 suất `format_match` khi có video `format_match` đạt top 20%. Tỷ lệ quota cấu hình theo ngành hàng.

Danh sách Top Trend là danh sách xu hướng. Video chỉ được dùng làm mẫu học sau khi Module 2B gắn `eval_label = MAU_HOC`.

**Đầu ra:** `shortlist_<category_id>.json`, `shortlist_product_<product_id>.json`. **Chi phí:** 0 credit.

## 6.8. Creative Transfer Score

Đánh giá các yếu tố:

- Format có phù hợp với ngành hàng không?
- Hook đánh vào pain point có liên quan không?
- Có thể trình bày bằng footage/AI assets hiện có không?
- Có thể thay sản phẩm mà không làm mất logic nội dung không?
- Video có visual sequence dễ triển khai không?
- Blueprint có bằng chứng đủ rõ để tái tạo về mặt cấu trúc không?

Ví dụ: video silent try-on có thể là `format_match` có `creative_transfer_score` cao đối với sản phẩm thời trang, dù không đúng SKU.

Creative transfer chấm sau J8a, chỉ cho video có `eval_label = MAU_HOC`, vì cần đặc trưng nội dung.

## 6.9. Relevance score và transfer score có thể giải thích

MVP dùng class rules trước (mục 6.2), sau đó mới tính score 0–1 trong từng class. Điểm khởi đầu:

```text
relevance_score =
    0.35 * product_name_or_model_match
  + 0.20 * product_attribute_match
  + 0.20 * use_case_or_pain_point_match
  + 0.15 * visual_product_match
  + 0.10 * caption_hashtag_context_match
```

- Exact SKU/model match có thể nâng thẳng class lên `direct_match`.
- `visual_product_match` chỉ có khi có frame hoặc metadata hình ảnh đủ tốt; nếu không, không được tự giả định.
- Trọng số được renormalize khi một tín hiệu không có sẵn và phải lưu `score_completeness`.
- Kết quả classifier quan trọng hoặc confidence thấp cần đưa vào review set để tạo dữ liệu đánh giá.

Creative transfer score:

```text
creative_transfer_score =
    0.30 * format_fit
  + 0.25 * hook_transferability
  + 0.20 * visual_sequence_feasibility
  + 0.15 * product_pain_point_fit
  + 0.10 * production_asset_availability
```

Hai công thức này chỉ là baseline interpretable. Sau khi có tập video được gán nhãn thủ công và hiệu suất thực tế, có thể điều chỉnh trọng số.

## 6.10. Ranking policy và shortlist pseudocode

Không xếp hạng bằng một tổng điểm thiếu giải thích. Quy trình mặc định:

1. Loại `irrelevant` và video trượt lọc cứng J4.
2. Chia kết quả theo relevance class.
3. Trong mỗi nhóm, xếp hạng theo TrendScore và `S_conf`.
4. Gắn `trend_label`, lập các danh sách J7 với quota đa dạng.
5. Chuyển video mới vào danh sách và mẫu đối chứng sang Module 2B.
6. Chấm creative transfer cho video `MAU_HOC`.

Dashboard phải hiển thị lý do video được chọn, ví dụ: `direct_match + RISING + MAU_HOC`, `category_match + WINNER + THANG_NGOAI_NOI_DUNG`.

```python
videos = deduplicate_and_cluster(normalized_results)            # J3
videos = hard_filter(videos, category_profile, eval_profile)     # J4
for video in videos:
    video.relevance_class, video.relevance_score = classify_relevance(video, product)
    video.metrics = compute_metrics(video, snapshots)            # J5
cohorts = build_cohorts(videos, category_profile)                # J6
for video in videos:
    video.trend_score, video.s_conf, video.trend_pct = score_trend(video, cohorts)
    video.trend_label = label_trend(video)                       # J7

lists = build_lists(videos, quotas=category_profile.quotas)      # Top Trend, Paid, Hook, Watch
control = sample_control(videos, n_per_week=10)                  # mẫu đối chứng
to_evaluate = new_entries(lists) + control                       # → Module 2B
```

Không sử dụng một điểm làm key duy nhất. Ranking report phải có giải thích top factors và dữ liệu còn thiếu.

---

# 7. Module 2B – Video Evaluation Engine

**Mục tiêu:** quyết định video nào là "video tốt" của một mặt hàng. Video được chấm theo bộ tiêu chí lõi dùng chung, điều chỉnh bằng hồ sơ riêng của mặt hàng, rồi hiệu chỉnh lại bằng số liệu bán thật. Một bộ đánh giá dùng cho cả hai chiều: chấm video cào về để chọn mẫu học, và chấm video tự làm trước khi đăng.

Cơ sở bằng chứng của các tiêu chí: tổng hợp 25 nghiên cứu về yếu tố video ngắn và chất lượng video TikTok Việt Nam [24].

## 7.1. Định nghĩa video tốt

Một video là tốt khi qua đủ cổng tuân thủ, có điểm chất lượng nội dung (`CQI_cat`) đạt ngưỡng của mặt hàng, và — khi đã có số liệu — nằm trong nhóm đầu về kết quả thực tế của chính mặt hàng đó.

| Lớp | Đo gì | Dùng cho | Nguồn số liệu |
|---|---|---|---|
| Cổng tuân thủ | Vi phạm chính sách, luật quảng cáo, claim sai, reup | Mọi video | Phiếu chấm, Product Claims |
| Lớp dự đoán (CQI) | Nội dung có đủ yếu tố kéo chú ý và tạo niềm tin hay không | Video cào về; video tự làm trước khi đăng | Chấm bằng LLM/VLM + người duyệt |
| Lớp kết quả | Video có bán được hay không | Video cào về: TrendScore (mục 6.5). Video tự làm: chi phí/đơn, ROI trên GMV Max | J6, J10 |

**Nguyên tắc:**

1. Kết quả thật thắng điểm dự đoán. Khi video đã đủ dữ liệu bán, lớp kết quả quyết định; CQI chỉ giải thích vì sao.
2. Chỉ so trong cùng mặt hàng. Mỗi mặt hàng có trọng số, ngưỡng và tiêu chí bổ sung riêng.
3. Tách hai mục tiêu. Điểm Chú ý (A) và Điểm Chuyển đổi (C) chấm riêng; affiliate ưu tiên C.
4. Cổng không bù bằng điểm. Video trượt một cổng thì không xếp hạng, dù CQI cao.
5. Tiêu chí phải chấm lặp lại được. Mỗi tiêu chí có mô tả mức 0/1/2; hai người chấm độc lập phải đạt Cohen's kappa ≥ 0,6.
6. Tiêu chí phải có căn cứ và phải tách được video thắng/thua. Sau hiệu chỉnh, tiêu chí không phân biệt được thì giảm trọng số hoặc bỏ.
7. Một bộ đánh giá cho cả hai chiều: video cào về và video tự làm.
8. **Quyền chặn theo trạng thái hồ sơ.** Cổng tuân thủ luôn có quyền chặn. Ngưỡng CQI chỉ có quyền loại video khi hồ sơ đánh giá của mặt hàng ở trạng thái `production` (đã qua bước 8, mục 7.9). Ở trạng thái `preset` và `calibrated`, CQI là tư vấn: được tính, được lưu, dùng để xếp thứ tự ưu tiên và để học, nhưng không loại video (cờ `cqi_advisory = true`).

## 7.2. Kiến trúc ba tầng và công thức điểm

Bộ đánh giá của mỗi mặt hàng = tầng lõi dùng chung + mô-đun riêng của mặt hàng + trọng số học từ số liệu bán thật.

| Tầng | Gồm | Ai/cái gì thay đổi nó | Tần suất |
|---|---|---|---|
| 1. Lõi | 7 cổng chung, 16 tiêu chí (A-1…A-8, C-1…C-8), 4 điểm trừ (R-1…R-4) | Người quản lý bộ đánh giá, khi có bằng chứng mới | 1 quý/lần |
| 2. Mô-đun mặt hàng | Cổng pháp lý của ngành; 2–5 tiêu chí bổ sung; cách đọc riêng mức 0/1/2; hệ số nhân trọng số; ngưỡng CQI; α | Quy trình 8 bước (mục 7.9) | Khi mở mặt hàng mới; xem lại 1 tháng/lần |
| 3. Hiệu chỉnh | Trọng số học từ video cào về (TrendScore) và video tự làm (chi phí/đơn) | Tự động, có người duyệt (J10) | Mỗi 30 video tự làm mới hoặc 1 tháng/lần |

**Công thức điểm của một mặt hàng** (điểm tiêu chí s ∈ {0, 1, 2}; tiêu chí `null` không tính):

```text
A_cat = Σ_{i∈A} w_i·s_i / (2·Σ_{i∈A} w_i)
C_cat = Σ_{i∈C} w_i·s_i / (2·Σ_{i∈C} w_i)
CQI_cat = max(0, α_cat·A_cat + (1 − α_cat)·C_cat − Σ r_k)
cqi_completeness = Σ w_i (tiêu chí có điểm) / Σ w_i (mọi tiêu chí)
```

- A_cat, C_cat gồm tiêu chí lõi và tiêu chí bổ sung của mặt hàng thuộc nhóm tương ứng.
- α_cat mặc định 0,4; thay đổi theo hồ sơ mặt hàng (mục 7.7).
- `cqi_completeness < 0,7` → phiếu chấm phải có người duyệt bổ sung trước khi gắn nhãn.

**Trộn trọng số mặc định với trọng số học từ dữ liệu:**

```text
w_i = (n0·w_prior_i + n·w_data_i) / (n0 + n),   n0 = 50
```

- n = số video có kết quả thật của mặt hàng; trong 50 video đầu, trọng số mặc định còn chiếm phần lớn.
- `w_data` lấy từ độ tách thắng/thua của từng tiêu chí (mục 7.11), chuẩn hóa về cùng tổng với `w_prior`.

## 7.3. J8a – Trích đặc trưng nội dung

**Phạm vi:**

- Video **mới vào** danh sách Top Trend, Trend nhờ quảng cáo, Hook.
- Mẫu đối chứng 10 video/danh mục/tuần (mục 6.7).
- Chế độ A: top 3–5 video của sản phẩm; biến thể pilot: cả 10 video (mục 5.4).
- Video tự làm: chạy trên `edit_plan` và file render của chính hệ thống, không tốn credit nguồn; kết quả lưu ở `data/runs/<genome_id>/features.json`, không vào bảng `video_features`.

Không phân tích lại video đã có đặc trưng: cache theo `video_id` + `schema_version`.

**Đầu vào:**

- Lời thoại có mốc giây từ S1 (PhoWhisper) chạy trên file tải về (D7, mục 5.3) **[GĐ] G30**.
- Khung hình trích từ file (Pass 3, mục 8.1): V3 chấm A-5, A-6, C-2 và mô tả cảnh cho storyboard.
- Metadata video và ảnh bìa từ D1. FastMoss không trả lời thoại hay khung hình (G4, G9, G10 không đạt, 10/12/2026).
- `trend_carriers.csv` (J2D), `product_context.json` (ảnh listing, thuộc tính) của sản phẩm gắn giỏ.

**Đầu ra:** `video_features.jsonl`, theo schema:

```json
{
  "video_id": "",
  "schema_version": "j8a-v1",
  "sample_role": "top_trend | paid_trend | hook | control | product_lookup",
  "hook_type": "cau_hoi|neu_van_de|ket_qua_truoc|so_sanh|phan_ung|gia_khuyen_mai|mo_hop|thu_test|tinh_huong_pov|khac",
  "hook_dien_giai": "diễn giải ý mở đầu, không chép nguyên văn",
  "lo_san_pham_giay": 0.0,
  "format": "review_noi|demo_dung_thu|try_on|mo_hop|so_sanh|truoc_sau|ke_chuyen|tra_loi_binh_luan|showcase_khong_loi|khac",
  "kieu_loi": "voiceover|noi_truoc_camera|khong_loi|chi_chu_tren_man_hinh",
  "do_dai_giay": 0,
  "so_canh": 0,
  "asl_giay": 0.0,
  "cta_type": "mem|truc_tiep|khuyen_mai|khong_co",
  "cta_giay": 0.0,
  "nhac_gia": false,
  "nhac_khuyen_mai": false,
  "chu_tren_man_hinh": false,
  "claims": [{"tom_luoc": "", "claim_type": "thong_so|cong_dung|ket_qua|gia|bao_hanh|khac", "giay": 0.0}],
  "video_ai": null,
  "storyboard": [
    {"tu_giay": 0.0, "den_giay": 2.5, "loai_canh": "can|trung|toan|pov|man_hinh",
     "hanh_dong": "mô tả diễn giải hành động", "san_pham_hien": true,
     "chu_tren_man_hinh": "diễn giải ý của chữ, không chép nguyên văn", "kieu_chu": "tieu_de|phu_de|nhan_manh|khong",
     "chuyen_canh": "cat|truot|zoom|khong", "nhip_nhac": "cham|vua|nhanh|khong_nhac"}
  ],
  "kich_ban_dien_giai": [
    {"phan": "hook|body|proof|cta", "tu_giay": 0.0, "den_giay": 3.0, "y_chinh": "ý của đoạn, viết lại, không chép nguyên văn"}
  ],
  "nhac_mood": "",
  "storyboard_source": "media | operator | mixed",
  "transcript_has_timestamps": false,
  "keyframe_count": 0,
  "d1_raw_ref": "",
  "confidence": 0.0
}
```

**Storyboard và kịch bản diễn giải** là đầu vào chính để dựng lại phong cách ở blueprint 1:1 (mục 8.2). Quy tắc:

- Mặc định dựng từ file tải về (D7): S1 cho lời thoại có mốc giây, Pass 3 cho cảnh và khung hình; `storyboard_source = media`.
- Không tải được (`download_status = blocked | failed`): `storyboard_source = operator`. Người vận hành xem video trên TikTok, mô tả bằng lời của mình (gõ hoặc nói; bản nói chuyển chữ bằng S1); L2 điền mẫu trên từ phần mô tả; người vận hành duyệt. ≈ 2–5 phút/video **[GĐ] G17**. L2 chỉ điền trường có căn cứ trong phần mô tả, thiếu thì để `null`.
- Mọi trường mô tả là diễn giải; không chép nguyên văn lời thoại hoặc chữ trên màn hình của video gốc. Lời thoại nguyên văn chỉ nằm ở `discovered_videos.transcript_text` (mục 5.3).

**Lỗi & fallback:** không tải được và chưa có storyboard của người vận hành → chỉ phân tích metadata + ảnh bìa, `confidence ≤ 0,5`; các tiêu chí cần lời thoại để `null` ở J8b.

**Chi phí:** 2 credit/video (D1) + token LLM (J8a và J8b chạy chung một lần gọi, mục 22.9).

## 7.4. J8b – Chấm theo hồ sơ đánh giá

J8a và J8b chạy trong cùng một lần gọi LLM; đầu ra tách hai khối để cache riêng. Khi hồ sơ đánh giá lên phiên bản mới, chấm lại từ `video_features` và dữ liệu thô D1 đã lưu, không gọi lại nguồn D1 (0 credit, chỉ tốn token).

**Xử lý:**

1. Nạp `eval_profile` của danh mục (phiên bản đang dùng; danh mục chưa có thì hồ sơ mẫu, `profile_status = preset`).
2. Xét cổng chung G-1…G-7 (mục 7.5) và cổng ngành (mục 7.8). Video trượt → ghi `gates_failed`, nhãn `LOAI_CONG` (video cào về) hoặc `HUY` (video tự làm); dừng chấm.
3. Chấm từng tiêu chí lõi và tiêu chí bổ sung theo neo 0/1/2; mỗi điểm kèm `evidence` gồm mốc giây và mô tả diễn giải.
4. Tiêu chí thiếu đầu vào để `null`, không chấm 0:
   - Không có lời thoại có mốc thời gian → A-1, A-3, C-1, C-4, C-6 chấm từ khung hình và metadata nếu đủ, không đủ thì `null`.
   - Không có khung hình → A-2, A-5, A-6, C-2 = `null`.
   - Tuần chưa có `trend_carriers` → A-7 = `null`.
   - Chưa có phân vị ASL của Top Trend cùng mặt hàng → A-8 = `null`.
5. Tính điểm trừ R-1…R-4 (R-4 lấy từ `bao_hoa` của J3).
6. Tính `A_cat`, `C_cat`, `CQI_cat`, `cqi_completeness` (mục 7.2).
7. Gắn `eval_label` theo mục 7.10.

**Với video cào về, cổng G-3 xét như sau:** claim đối chiếu được với listing của sản phẩm gắn giỏ thì xét đạt/trượt; không đối chiếu được thì ghi `unverified`, không trượt cổng, nhưng claim đó không được chuyển sang Blueprint và R-2 áp dụng nếu là claim định tính không có hình chứng minh.

**Người chấm:** trường `by` của từng điểm là `llm` hoặc `human`. Bắt buộc người chấm khi:

- `cqi_completeness < 0,7`;
- mặt hàng thuộc T4 = Đặc biệt;
- video nằm trong mẫu kiểm đồng thuận (mục 7.11);
- tiêu chí đã bị chuyển về người chấm do kappa LLM–người không đạt.

## 7.5. Cổng tuân thủ chung

| Mã | Cổng | Căn cứ | Guard tương ứng (mục 11.6) |
|---|---|---|---|
| G-1 | Không phải bản reup hoặc nội dung không nguyên bản | Chính sách nội dung TikTok [7] | `PlatformGuard`; J3 |
| G-2 | Sản phẩm trong video khớp sản phẩm gắn giỏ (mẫu, màu, phiên bản) | Chính sách TikTok Shop [2] | `VisualTruthGuard` |
| G-3 | Mọi claim định lượng hoặc tuyệt đối có `claim_ref` đã xác minh | Luật Quảng cáo [19]; chính sách TikTok Shop [2] | `ClaimGuard` |
| G-4 | Nội dung AI trông như thật có nhãn AI | Chính sách AIGC TikTok Shop [1] | `AIGCDisclosureGuard` |
| G-5 | Lời thoại không tự xưng đã dùng khi không có trải nghiệm thật | Luật Quảng cáo sửa đổi 2025, hiệu lực 01/01/2026 [22] | `ContentGuard` |
| G-6 | Không dùng giá hoặc quà tặng gây hiểu lầm (thao túng giá, vòng quay may rủi) | Chính sách nội dung TikTok Shop 2026 [23] | `ContentGuard` |
| G-7 | Mức hấp dẫn vừa phải: cho phép nhân vật xinh đẹp, cuốn hút, sexy vừa phải; chặn mọi mục trong danh sách "Không được" dưới bảng | Chính sách nội dung người lớn của quảng cáo TikTok [28]; GMV Max chạy bằng quảng cáo | `ContentGuard` |

**Chi tiết cổng G-7.** Đáp ứng yêu cầu Y2: nhân vật nữ xinh đẹp, cuốn hút, sexy ở mức vừa phải.

Được phép:

- Nhân vật nữ trưởng thành, xinh đẹp; trang điểm, kiểu tóc, phong cách thời trang.
- Trang phục thời trang thông dụng, ôm dáng, mức mặc ra phố, hợp bối cảnh và sản phẩm.
- Biểu cảm tự tin, cuốn hút; nhìn vào camera, cười, tạo dáng kiểu người mẫu thời trang.
- Giọng nói ngọt, thân thiện.

Không được (một mục là trượt cổng):

- Khung hình hoặc chuyển động máy tập trung vào ngực, mông, đùi.
- Tư thế, cử chỉ khêu gợi; động tác mang tính tình dục.
- Đồ lót, đồ bơi hoặc hở da quá mức, trừ khi sản phẩm thuộc đúng ngành đó.
- Lời, chữ, nhạc, hashtag có ẩn ý tình dục.
- Nhân vật trông chưa đủ 18 tuổi.

Mốc "vừa phải": trang phục và dáng đứng ở mức ảnh thời trang mặc ra phố.

Thực thi:

- VLM đối chiếu từng video với danh sách "Không được": vi phạm một mục → trượt cổng; nghi ngờ → cờ `g7_review`, chuyển người duyệt (mục 16.6).
- Áp dụng cho cả video cào về và video tự làm, cả người thật và nhân vật AI.
- Nhân vật AI trông như người thật vẫn phải có nhãn AI (G-4) và không được tự nhận đã dùng sản phẩm (G-5).

## 7.6. Thư viện tiêu chí lõi

### 16 tiêu chí chấm điểm

| Mã | Tiêu chí | Neo 0 / 1 / 2 | Cách đo | Trọng số mặc định |
|---|---|---|---|---|
| A-1 | Hook 0–3 giây | Không có / chỉ giới thiệu / tò mò, khẩn cấp, nêu vấn đề hoặc kết quả trước | LLM trên lời + khung đầu | 2 |
| A-2 | Sản phẩm trong 6 giây đầu | Sau giây 6 / cảnh tĩnh / trong thao tác hoặc tình huống | `lo_san_pham_giay` | 2 |
| A-3 | Cường độ cảm xúc | Trung tính / một điểm nhấn / có cao trào | LLM theo thời gian | 3 |
| A-4 | Giải trí | Đọc thông số / rời rạc / xem như nội dung thường | LLM | 3 |
| A-5 | Người thật | Không / tay hoặc giọng / mặt người | VLM | 1 |
| A-6 | Hình thức quay | Toàn cảnh / cận-trung cảnh / thêm POV hoặc ngôi thứ hai và chữ trên màn hình | VLM, OCR | 1 |
| A-7 | Bắt trend | Không / nhạc hoặc hashtag đang lên / định dạng trend của ngành | So `sound_id`, hashtag với `trend_carriers` | 1 |
| A-8 | Nhịp cắt | Ngoài P10–P90 / trong P10–P90 / trong P25–P75 của Top Trend cùng mặt hàng | `asl_giay` so phân vị J9 | 1 |
| C-1 | Thông tin cụ thể | Tính từ chung chung / 1–2 ý cụ thể / từ 3 ý cụ thể | LLM đếm mệnh đề | 3 |
| C-2 | Chứng minh bằng hình | Chỉ lời / cận chi tiết / thao tác dùng thật có kết quả nhìn thấy | VLM + LLM | 3 |
| C-3 | Tình huống sử dụng | Không bối cảnh / rời rạc / vấn đề → giải quyết | LLM | 2 |
| C-4 | Độ tin người dẫn | Nói quá / chung chung / cụ thể, có cả hạn chế hoặc chuyên môn | LLM | 3 |
| C-5 | Phù hợp người dẫn – sản phẩm | Lệch / trung tính / người dùng điển hình | LLM theo hồ sơ sản phẩm | 2 |
| C-6 | Tương tác xã hội | Không / nói với người xem / trả lời bình luận thật | LLM + sticker bình luận | 3 |
| C-7 | CTA, tiện lợi mua | Không / chung / chỉ giỏ hàng, mẫu, giá | `cta_type` | 2 |
| C-8 | Ưu đãi, giá | Không / chung / cụ thể, có thật | `nhac_gia`, `nhac_khuyen_mai` | 1 |

C-2 có thêm căn cứ: video cảnh sử dụng tạo ý định mua cao hơn video ngoại hình sản phẩm (Cheng, Shao & Zhang, 2022). C-4 có thêm: trực quan hóa thông tin sản phẩm và độ tin người đăng cùng tác động lên ý định mua (Zhai và cộng sự, 2022). Căn cứ còn lại nằm ở [24].

### Điểm trừ

| Mã | Rủi ro | Trừ |
|---|---|---|
| R-1 | Gây phiền: ép mua, lặp câu, âm thanh gắt | 0,10 |
| R-2 | Claim định tính không có hình chứng minh | 0,15 |
| R-3 | Nhân vật hoặc cảnh AI thay cho cảnh sản phẩm thật ở sản phẩm thực dụng | 0,15 |
| R-4 | Thuộc cụm nội dung đã bão hòa | 0,05 |

### Ánh xạ sang Critic rubric của v3.2

| Trục Critic v3.2 | Trong v3.3 |
|---|---|
| Hook clarity/attention (25%) | A-1, A-2 |
| Product clarity/proof (20%) | C-1, C-2 |
| CTA/structure (10%) | C-7, C-3 |
| Visual–audio alignment (25%) | Điểm kỹ thuật (mục 11.7), không thuộc CQI |
| Naturalness and pacing (20%) | Điểm kỹ thuật (mục 11.7); nhịp cắt thuộc A-8 |

## 7.7. Phân loại mặt hàng theo 5 trục

Mỗi mặt hàng được xếp trên 5 trục; mỗi trục nhân trọng số của một vài tiêu chí lõi. Đây là trọng số khởi điểm, sẽ bị thay dần bằng trọng số học từ dữ liệu (công thức trộn ở mục 7.2).

| Trục | Mức | Cách xác định | Điều chỉnh | Căn cứ | Mức bằng chứng |
|---|---|---|---|---|---|
| T1. Rủi ro mua | Thấp / Cao | Cao khi giá thuộc P66–100 của danh mục, dùng lâu dài, hoặc ảnh hưởng sức khỏe, an toàn | Cao: C-1, C-2, C-4 × 1,5; A-3 × 0,75; α = 0,3 | Thông tin chỉ tăng chia sẻ khi sản phẩm rủi ro cao (Tellis và cộng sự, 2019) | Trung bình |
| T2. Lý tính – cảm tính | Lý tính / Cảm tính | Lý tính: mua vì công năng. Cảm tính: mua vì thích, phong cách, trải nghiệm | Lý tính: C-1, C-2 × 1,25, R-3 áp dụng. Cảm tính: A-3, A-4, C-3 × 1,25 | Nhãn AI làm giảm tính xác thực ở sản phẩm thực dụng (Yang và cộng sự, 2026); một nghiên cứu khác không thấy loại sản phẩm điều tiết tác động của video ngắn (EUR, 2024) | Thấp, kết quả trái chiều |
| T3. Kiểm chứng trước khi mua | Nhìn là biết / Phải dùng mới biết | Nhìn là biết: kiểu dáng, kích cỡ, công dụng thấy ngay. Phải dùng: mùi, vị, hiệu quả trên da, độ bền | Nhìn là biết: C-2 × 1,25. Phải dùng: C-4, C-5, C-6 × 1,25 | Video cảnh sử dụng giúp đánh giá sản phẩm tốt hơn video ngoại hình (Cheng và cộng sự, 2022); niềm tin và vai trò dẫn dắt ý kiến quyết định mua [24] | Trung bình |
| T4. Mức quản lý pháp lý | Thường / Có điều kiện / Đặc biệt | Có điều kiện: mỹ phẩm, thực phẩm thường. Đặc biệt: thực phẩm bảo vệ sức khỏe, dinh dưỡng trẻ em | Thêm cổng riêng (mục 7.8); C-1 chỉ tính ý có trong nội dung đã công bố hoặc đăng ký | Văn bản pháp luật [19][20][22] | Bắt buộc |
| T5. Mức giá trong danh mục | P0–33 / P33–66 / P66–100 | `price_band` từ J1 | P0–33: A-3, C-8 × 1,25, α = 0,5. P66–100: theo T1 | Mua ngẫu hứng qua thích thú và khuyến mãi [24] | Trung bình |

**Quy tắc áp dụng:**

1. Nhân lần lượt các hệ số của 5 trục vào trọng số mặc định.
2. Giới hạn mỗi trọng số trong [0,5; 5].
3. α lấy giá trị nhỏ nhất trong các trục có quy định α (ưu tiên chuyển đổi khi có xung đột); không trục nào quy định thì α = 0,4.
4. Ghi lại mức của từng trục vào `eval_profile` để truy lại vì sao trọng số thay đổi.

## 7.8. Hồ sơ đánh giá mẫu cho 7 nhóm mặt hàng

Bảy hồ sơ là điểm xuất phát cho bước 1 của quy trình (mục 7.9); mỗi mặt hàng cụ thể vẫn phải đi hết 8 bước. Tiêu chí bổ sung chấm 0/1/2 và cộng vào nhóm C với trọng số 2, trừ khi ghi khác. Tiêu chí bổ sung là giả thuyết, được giữ hay bỏ ở bước 5–7.

| Nhóm | T1 | T2 | T3 | T4 | α | Ngưỡng CQI khởi điểm |
|---|---|---|---|---|---|---|
| Thời trang, phụ kiện | Thấp | Cảm tính | Nhìn là biết | Thường | 0,5 | 0,55 |
| Làm đẹp, chăm sóc cá nhân | Cao | Cảm tính | Phải dùng | Có điều kiện | 0,3 | 0,60 |
| Điện tử, phụ kiện công nghệ | Cao | Lý tính | Nhìn là biết | Thường | 0,3 | 0,60 |
| Nhà cửa, đời sống | Thấp | Lý tính | Nhìn là biết | Thường | 0,4 | 0,55 |
| Thực phẩm, đồ uống | Thấp | Cảm tính | Phải dùng | Có điều kiện | 0,5 | 0,55 |
| Thực phẩm bảo vệ sức khỏe | Cao | Lý tính | Phải dùng | Đặc biệt | 0,3 | 0,65 |
| Mẹ và bé | Cao | Lý tính | Phải dùng | Đặc biệt (dinh dưỡng trẻ) / Thường (đồ dùng) | 0,3 | 0,65 |

T5 lấy theo từng sản phẩm. α = 0,5 của thời trang và thực phẩm giả định sản phẩm ở mức giá P0–33; sản phẩm ở mức giá khác tính lại α theo quy tắc ở mục 7.7. Ngưỡng khởi điểm được thay bằng ngưỡng tính ở bước 7.

### Thời trang, phụ kiện

- **Cổng riêng:** màu, chất liệu, họa tiết trong video khớp ảnh listing (G-2 áp dụng chặt).
- **F-1 Mặc trên người:** mức 2 = thấy form khi đi, xoay, ngồi.
- **F-2 Thông tin size:** mức 2 = nêu chiều cao, cân nặng người mặc và size đang mặc.
- **F-3 Phối đồ:** mức 2 = từ 2 cách phối hoặc 2 hoàn cảnh mặc.
- **F-4 Chất liệu cận cảnh:** mức 2 = cận vải dưới ánh sáng thật, thấy độ dày hoặc co giãn.
- Căn cứ: giải trí là điểm yếu của video thời trang; trải nghiệm theo tình huống [24].

### Làm đẹp, chăm sóc cá nhân

- **Cổng riêng:** không claim điều trị hay tác dụng như thuốc; không hứa kết quả tức thì (TikTok Shop xếp các câu kiểu "trắng da ngay lập tức" vào vi phạm [23]); không dùng hình trước–sau không có bằng chứng.
- **B-1 Thử trên da thật:** mức 2 = thấy kết cấu, màu trên da tại chỗ.
- **B-2 Đối tượng phù hợp:** mức 2 = nêu loại da/tóc hợp và không hợp.
- **B-3 Không filter lên vùng thử:** mức 2 = ánh sáng tự nhiên, không làm mịn da trên vùng thử.
- **B-4 Thời gian dùng:** mức 2 = nói rõ đã dùng bao lâu khi nhắc kết quả. Trọng số 3.

### Điện tử, phụ kiện công nghệ

- **Cổng riêng:** mọi thông số (công suất, dung lượng, chuẩn kết nối) có `claim_ref`; so sánh với thương hiệu khác phải có căn cứ.
- **E-1 Demo có số đo:** mức 2 = chức năng chính kèm kết quả đo được (đồng hồ đo, % pin, thời gian). Trọng số 3.
- **E-2 Tương thích:** mức 2 = nêu thiết bị hoặc cổng dùng được và không dùng được.
- **E-3 Kích thước thật:** mức 2 = cầm tay hoặc đặt cạnh vật quen thuộc.

### Nhà cửa, đời sống

- **H-1 Vấn đề trong nhà thật:** mức 2 = vấn đề và cách giải quyết quay trong bối cảnh nhà ở thật.
- **H-2 Kích thước, lắp đặt:** mức 2 = nêu kích thước và cách lắp hoặc cất gọn.
- **H-3 Kết quả vật lý:** mức 2 = kết quả trước–sau quay liền một cảnh, không dựng bằng AI.

### Thực phẩm, đồ uống

- **Cổng riêng:** có tên thực phẩm và tên, địa chỉ tổ chức chịu trách nhiệm (thông tin bắt buộc theo Nghị định 342/2025/NĐ-CP [20]); không nói công dụng chữa bệnh.
- **D-1 Phản ứng khi ăn uống thật:** mức 2 = cận cảnh ăn/uống và phản ứng tự nhiên. Nhóm A, trọng số 2.
- **D-2 Thành phần, hạn dùng, quy cách:** mức 2 = nêu đủ ba thông tin này.
- **D-3 Kết cấu cận cảnh:** mức 2 = thấy rõ độ giòn, sệt, nước. Nhóm A, trọng số 1.

### Thực phẩm bảo vệ sức khỏe

- **Cổng riêng:**
    - Có cụm "Thực phẩm bảo vệ sức khỏe" và khuyến cáo "Thực phẩm này không phải là thuốc và không có tác dụng thay thế thuốc chữa bệnh" [20].
    - Nội dung nằm trong nội dung quảng cáo đã đăng ký với cơ quan quản lý.
    - Không dùng hình ảnh, danh nghĩa bác sĩ, nhân viên y tế [21].
    - Không claim giảm cân cường điệu.
- **S-1 Đúng câu chữ đã đăng ký:** mức 2 = công dụng nói đúng câu chữ trong hồ sơ đăng ký. Trọng số 3.
- Video nhóm này luôn qua người duyệt trước khi đăng; không tự động hóa khâu phê duyệt.

### Mẹ và bé

- **Cổng riêng:**
    - Loại hẳn khỏi danh sách sản xuất: sữa thay thế sữa mẹ cho trẻ dưới 24 tháng, dinh dưỡng bổ sung cho trẻ dưới 6 tháng, bình bú và vú ngậm nhân tạo thuộc danh mục cấm quảng cáo [19].
    - Thức ăn bổ sung cho trẻ dưới 24 tháng: phần đầu nêu rõ đây là thức ăn bổ sung ăn cùng sữa mẹ cho trẻ trên 6 tháng, kèm khuyến cáo sữa mẹ là thức ăn tốt nhất [20].
    - Hình ảnh trẻ em phù hợp với chính sách nội dung có trẻ vị thành niên của TikTok Shop.
- **M-1 Độ tuổi phù hợp:** mức 2 = nêu rõ độ tuổi dùng.
- **M-2 An toàn:** mức 2 = chất liệu hoặc chứng nhận có `claim_ref`. Trọng số 3.
- **M-3 Thao tác dùng thật:** mức 2 = thấy cách dùng từ đầu đến cuối.

Phần pháp lý là tóm tắt để dựng cổng, không thay tư vấn pháp lý; cần đối chiếu toàn văn trước khi vận hành **[GĐ] G16**.

## 7.9. Quy trình 8 bước dựng bộ đánh giá cho một mặt hàng

Một mặt hàng mới đi qua 8 bước; bộ đánh giá chỉ được dùng ở trạng thái `production` khi điểm CQI phân biệt được video thắng và video thua của chính mặt hàng đó. Bước 7 chưa đạt thì quay lại bước 5; sau khi phát hành, nếu điểm không còn tách được video trúng và trượt thì cũng quay lại bước 5.

| Bước | Đầu vào | Việc làm | Đầu ra | Điều kiện qua bước |
|---|---|---|---|---|
| 1 | Tên mặt hàng, `category_id` (J1) | Chọn hồ sơ mẫu gần nhất (mục 7.8); chọn mục tiêu chuyển đổi hay chú ý | `eval_profile` khởi tạo, α; `status = preset` | Có `category_id` và hồ sơ mẫu |
| 2 | Giá, công dụng, đối tượng dùng của sản phẩm | Chấm 5 trục (mục 7.7) | Hệ số nhân trọng số | Đủ 5 trục có giá trị |
| 3 | Luật quảng cáo, chính sách TikTok Shop | Lập cổng riêng của ngành | Danh sách cổng | Mỗi cổng ghi văn bản căn cứ |
| 4 | Kết quả J7 + J8a của danh mục (≈ 2 tuần chạy chế độ B) | Lấy 30 Top Trend, 15 `VIRAL_NO_SALE`, 15 video dưới trung vị TrendScore từ mẫu đối chứng; bỏ `REPOST` | Mẫu chuẩn 60 video | Có ≥ 40 video; thiếu thì lấy thêm ở danh mục cấp 2 |
| 5 | Mẫu chuẩn | Hai người và LLM so nhóm thắng với nhóm thua; tính lift các trường J8a | 2–5 tiêu chí bổ sung, neo 0/1/2 riêng | Mỗi tiêu chí mới có lift ≥ 1,3 hoặc có căn cứ nghiên cứu |
| 6 | 30 video trong mẫu | Hai người chấm độc lập; LLM chấm cùng 30 video | Kappa từng tiêu chí | Kappa người–người và LLM–người ≥ 0,6; chưa đạt thì viết lại neo |
| 7 | CQI của 60 video | Tính AUC giữa Top Trend và nhóm dưới trung vị; đặt ngưỡng | AUC, ngưỡng CQI; `status = calibrated` | AUC ≥ 0,65; chưa đạt quay lại bước 5 |
| 8 | Bộ đánh giá v1 | Dùng ở J8b và cho video tự làm; mỗi 30 video tự làm hoặc 1 tháng: trộn trọng số, tính AUC theo nhãn trúng/trượt (J10) | Phiên bản mới của `eval_profile`; `status = production` | AUC thực tế ≥ 0,6; thấp hơn quay lại bước 5 |

- **Ngưỡng CQI ở bước 7:** giá trị làm lớn nhất chỉ số Youden (tỷ lệ nhận đúng video thắng trừ tỷ lệ nhận nhầm video thua), làm tròn 0,05, không thấp hơn 0,5.
- Cỡ mẫu 60, AUC 0,65 và 0,6 là giá trị khởi điểm **[GĐ] G15**; điều chỉnh khi có dữ liệu từ 3 mặt hàng trở lên.
- **Trạng thái hồ sơ:** `preset` (hồ sơ mẫu, chưa kiểm định) → `calibrated` (qua bước 7) → `production` (qua bước 8). Kết quả chấm bằng hồ sơ `preset` luôn ghi rõ là chưa kiểm định.
- **Giờ công dựng một hồ sơ:** bước 6 ≈ 4 giờ (2 người × 30 video × ≈ 4 phút/video **[GĐ] G12**).

## 7.10. Ngưỡng, nhãn kết luận và cách ra quyết định

Mỗi video nhận đúng một `eval_label` theo một trong ba tình huống. `ngưỡng` là ngưỡng CQI của mặt hàng; "top 20%" theo định nghĩa ở mục 6.6. Quyền chặn của CQI theo nguyên tắc 8 ở mục 7.1.

### Video cào về (dùng để học)

**Khi hồ sơ ở trạng thái `production`:**

| TrendScore | CQI | Nhãn | Cách dùng |
|---|---|---|---|
| Top 20% nhóm so sánh | ≥ ngưỡng | `MAU_HOC` | Đưa vào Creative Blueprint |
| Top 20% | < ngưỡng | `THANG_NGOAI_NOI_DUNG` | Kiểm tra quảng cáo, follower, giá; không sao cấu trúc |
| Dưới top 20% | ≥ ngưỡng | `CHUA_PHAN_PHOI` | Dùng cho nhánh thử nghiệm |
| Dưới top 20% | < ngưỡng | `LOAI` | Không dùng |
| Bất kỳ | Trượt cổng | `LOAI_CONG` | Không dùng; ghi cổng bị trượt; đếm vào insight I13 |

**Khi hồ sơ ở trạng thái `preset` hoặc `calibrated` (gồm toàn bộ pilot):**

| Điều kiện | Nhãn | Cách dùng |
|---|---|---|
| Trượt cổng | `LOAI_CONG` | Không dùng |
| Top 20% (chế độ B) hoặc thuộc top 10 video theo GMV của sản phẩm (biến thể pilot), và không có nguyên nhân ngoài nội dung | `MAU_HOC`, `cqi_advisory = true` | Đưa vào Creative Blueprint; CQI dùng để xếp thứ tự ưu tiên |
| Như trên nhưng có nguyên nhân ngoài nội dung | `THANG_NGOAI_NOI_DUNG` | Không sao cấu trúc |
| Dưới top 20%, CQI ≥ ngưỡng | `CHUA_PHAN_PHOI` | Nhánh thử nghiệm |
| Còn lại | `LOAI` | Không dùng |

**Nguyên nhân ngoài nội dung** (xét theo thứ tự, có một là đủ):

1. `trend_label = PAID_DRIVEN` hoặc `ad_share ≥ 0,5`, khi video không thuộc nhóm so sánh quảng cáo.
2. p(reach) ≤ 0,2 trong nhóm so sánh: view chủ yếu đến từ lượng follower lớn **[GĐ] G21**.
3. Có `event_window = true` và video chỉ thắng trong ngày sale lớn.

Video `trend_label = PAID_DRIVEN` vẫn được chấm trong nhóm so sánh quảng cáo; `MAU_HOC` từ nhóm này gắn thêm cờ `paid_reference = true`.

### Video tự làm, trước khi đăng

**Khi hồ sơ ở trạng thái `production`:**

| Nhãn | Điều kiện | Hành động |
|---|---|---|
| `DANG` | Qua mọi cổng; CQI ≥ ngưỡng; không tiêu chí trọng số ≥ 3 nào bị 0 điểm; điểm kỹ thuật đạt (mục 11.7) | Đưa vào hàng chờ đăng |
| `SUA` | Qua mọi cổng; CQI trong [ngưỡng − 0,10; ngưỡng) hoặc có tiêu chí trọng số ≥ 3 bị 0 điểm hoặc điểm kỹ thuật chưa đạt | Sửa đúng tiêu chí thấp, tối đa 2 vòng, rồi chấm lại |
| `HUY` | Trượt cổng hoặc CQI < ngưỡng − 0,10 hoặc vẫn `SUA` sau 2 vòng | Không đăng |

**Khi hồ sơ ở trạng thái `preset` hoặc `calibrated`:**

| Nhãn | Điều kiện | Hành động |
|---|---|---|
| `DANG` | Qua mọi cổng; điểm kỹ thuật đạt; chi phí ước tính ≤ trần (mục 22.13) | Đưa vào hàng chờ đăng; lưu CQI để học |
| `SUA` | Qua mọi cổng; điểm kỹ thuật chưa đạt | Sửa slot lỗi, tối đa 2 vòng |
| `HUY` | Trượt cổng hoặc vẫn `SUA` sau 2 vòng | Không đăng |

### Video tự làm, sau khi đăng và chạy GMV Max

Tham số lấy từ `category_profile.ads` của cặp shop × danh mục (mục 4.6):

- **m** = chi phí/đơn bình quân của chiến dịch chứa video trong cửa sổ đánh giá = tổng chi tiêu ÷ tổng đơn **[GĐ] G23**. Đây là cách chuyên gia đang dùng (Y8); không dùng trung vị.
- **Cửa sổ đánh giá:** 7 ngày gần nhất; nhãn hằng ngày dùng thêm số liệu hôm qua để phát hiện xu hướng.
- **Phạm vi xét `KEM`:** top N video theo chi tiêu trong chiến dịch (mặc định N = 100); video ngoài top N chi tiêu thấp nên không xét cắt.
- **`S_min = 3 × m`:** chi tiêu tối thiểu để kỳ vọng khoảng 3 đơn.
- **ROI** = GMV ÷ chi tiêu; ghi cho từng video và so với `roi_target` của ngành.

| Nhãn | Điều kiện | Nhãn winner của Evolution |
|---|---|---|
| `CHUA_DU_DU_LIEU` | Video đăng chưa đủ `khong_can_days` ngày và chi tiêu < `S_min` | — (exploration) |
| `KHONG_CAN` | Đã đủ `khong_can_days` ngày (mặc định 7) chạy GMV Max mà chi tiêu < `S_min`: GMV Max không phân bổ ngân sách cho video | — (tín hiệu âm yếu) |
| `TOT_CHUYEN_DOI` | Chi tiêu ≥ `S_min` và chi phí/đơn ≤ m | `winner_conversion`; thêm `winner_balanced` nếu tỷ lệ xem 2s hoặc 6s thuộc top 30% của mặt hàng |
| `TOT_CHU_Y` | Chi phí/đơn > m nhưng tỷ lệ xem 2 giây hoặc 6 giây thuộc top 30% của mặt hàng **[GĐ] G11** | `winner_attention` |
| `TRUNG_BINH` | m < chi phí/đơn ≤ 1,5m, không thuộc `TOT_CHU_Y`, không thuộc 20% tệ nhất | — |
| `KEM` | Trong top N theo chi tiêu và (chi phí/đơn > 1,5m hoặc thuộc 20% chi phí/đơn cao nhất) | — |

`KEM` dùng hai luật cắt chuyên gia đang dùng trên GMV Max: 1,5 lần mức bình quân và 20% tệ nhất; hai hệ số nằm trong hồ sơ danh mục để đổi theo ngành. `S_min`, top 30% và `khong_can_days` là giá trị khởi điểm **[GĐ] G15, G21**.

### Kết luận "video tốt"

- **Trước khi có số liệu:** video tốt = `DANG` (tự làm) hoặc `MAU_HOC` (cào về).
- **Sau khi có số liệu:** video tốt = `TOT_CHUYEN_DOI`; `TOT_CHU_Y` là video tốt phụ, dùng để học phần mở đầu; `KHONG_CAN` và `KEM` là video không tốt.
- **Khi hai lớp mâu thuẫn** (CQI cao mà `KEM` hoặc `KHONG_CAN`, CQI thấp mà `TOT_CHUYEN_DOI`): kết quả thật quyết định nhãn; video đó được đưa vào tập hiệu chỉnh ưu tiên.

## 7.11. Hiệu chỉnh, kiểm định và J10

### Thước đo

| Thước đo | Cách tính | Ngưỡng | Khi không đạt |
|---|---|---|---|
| Đồng thuận người–người | Cohen's kappa từng tiêu chí, 2 người, ≥ 30 video | ≥ 0,6 | Viết lại neo 0/1/2 |
| Đồng thuận LLM–người | Kappa giữa LLM và điểm thống nhất của người; kiểm hằng tháng trên 20 video ngẫu nhiên | ≥ 0,6 khi phát hành; < 0,5 khi kiểm tra hằng tháng là cảnh báo | Sửa prompt chấm; tiêu chí đó chuyển về người chấm |
| Phân biệt trên mẫu chuẩn | AUC của `CQI_cat`: Top Trend so với nhóm dưới trung vị | ≥ 0,65 | Quay lại bước 5 |
| Phân biệt trên video tự làm | AUC của `CQI_cat`: `TOT_CHUYEN_DOI` so với `KEM` | ≥ 0,6 | Quay lại bước 5 |
| Ổn định | Chấm lại 20 video ngẫu nhiên mỗi tháng bằng cùng phiên bản (dùng chung mẫu kiểm kappa) | Lệch CQI trung bình ≤ 0,05 | Kiểm tra thay đổi của model LLM, khóa phiên bản model |

Giờ công kiểm hằng tháng: ≈ 1 giờ/danh mục (20 video × ≈ 3 phút **[GĐ] G12**).

### Học trọng số từ dữ liệu

1. **Dưới 160 video có nhãn trúng/trượt:** dùng AUC đơn biến của từng tiêu chí.

```text
w_i_data = max(0, AUC_i − 0.5) × 10
```

2. **Từ 160 video trở lên** (khoảng 10 video trúng cho mỗi tiêu chí): hồi quy logistic có phạt L2 trên điểm các tiêu chí; hệ số âm đặt về 0.
3. Chuẩn hóa `w_data` về cùng tổng với `w_prior`, rồi trộn theo công thức ở mục 7.2.

### Giữ, giảm, bỏ tiêu chí

- AUC_i ≤ 0,55 khi n ≥ 100: trọng số về 0,5.
- AUC_i ≤ 0,55 khi n ≥ 200: bỏ tiêu chí bổ sung của mặt hàng; tiêu chí lõi giữ ở trọng số 0,5 và đưa vào đợt xem lại theo quý.
- Lift ≥ 1,3 lặp lại ở 2 đợt liên tiếp cho một đặc điểm chưa có trong bộ: đề xuất thành tiêu chí bổ sung mới, đi lại bước 6–7.

### Phát hành phiên bản mới

1. Phiên bản mới chấm song song với phiên bản đang dùng trên 30 video kế tiếp.
2. Chuyển sang phiên bản mới nếu AUC không thấp hơn và kappa LLM–người không giảm.
3. Ghi lý do, cỡ mẫu, AUC trước/sau vào lịch sử của `eval_profile`.
4. Phiếu chấm cũ giữ nguyên; chấm lại tạo phiếu mới gắn phiên bản mới (từ cache, 0 credit).

### Kiểm soát nhiễu khi học từ số liệu bán

- Chỉ so video cùng mặt hàng, cùng tài khoản quảng cáo và cùng giai đoạn đăng.
- Loại video `PAID_DRIVEN` và video có ngày sale lớn (`event_window = true`) khỏi tập học trọng số từ video cào về.
- Video `CHUA_DU_DU_LIEU` không dùng để học. Video `KHONG_CAN` không vào phép tính AUC `TOT_CHUYEN_DOI` so với `KEM`, nhưng được tính là trượt trong tỷ lệ trúng của J10.

### J10 – Vòng hiệu chỉnh bằng số liệu thật

- **Điều kiện chạy:** có ≥ 30 video tự sản xuất có nguồn gốc ghi rõ từ video tham khảo nào (`seed_blueprint_ids` → `source_video_ids`), và đã chạy GMV Max; sau đó chạy mỗi 30 video tự làm mới hoặc 1 tháng/lần. 100 video pilot là tập dữ liệu J10 đầu tiên, chạy sau khi cả 100 video đã qua `khong_can_days` ngày.
- **Đầu vào:** báo cáo GMV Max theo từng video (D4), Shop Creative Hub (D3), `video_eval` của video tự làm và của video tham khảo.
- **Xử lý:**
  1. Gắn nhãn kết quả cho video tự làm (mục 7.10).
  2. Tính tỷ lệ `TOT_CHUYEN_DOI` theo `trend_label` và `eval_label` của video tham khảo, theo nhóm so sánh, theo format.
  3. So với nhóm đối chứng: một phần video tự làm lấy mẫu tham khảo ngẫu nhiên trong Top Trend bất kể `eval_label` (tỷ lệ cấu hình, mặc định 20% **[GĐ] G13**). Phép so `MAU_HOC` với nhóm đối chứng là phép kiểm cho biết CQI có giá trị thêm so với TrendScore hay không.
  4. Trọng số TrendScore: thành phần có AUC tách trúng/trượt cao nhất được tăng trọng số, mỗi lần ≤ 0,1; ghi phiên bản mới của `trend_scoring.yaml`.
  5. Hồ sơ đánh giá: học trọng số, kiểm AUC, phát hành phiên bản mới theo các quy tắc trên.
  6. So GMV của D1 với D3 cho sản phẩm của shop; lệch > 30% thì giảm `S_conf` của nguồn đó trong danh mục đó.
- **Đầu ra:** `calibration_<yyyymm>.json`, phiên bản mới của `configs/trend_scoring.yaml` và `eval_profile`.
- **Chi phí:** 0 credit.

## 7.12. J9 – Insight cấp danh mục và báo cáo

**Đầu vào:** `scored.jsonl`, `shortlist_*.json`, `video_features.jsonl`, `video_eval.jsonl`, lịch sử các run.

**Xử lý:** tính các insight dưới đây; LLM viết phần nhận định từ số liệu đã tính (LLM không tự tạo số); cập nhật `t_peak_days` vào hồ sơ danh mục; ghi phân vị P10/P25/P75/P90 của `asl_giay` trong Top Trend vào `eval_profile` (đầu vào của A-8).

| Mã | Insight | Cách tính |
|---|---|---|
| I1 | Trạng thái mặt hàng | Phân bố nhãn `RISING` / `WINNER` / `COOLING`; tổng GMV video kỳ W so với kỳ trước |
| I2 | Vòng đời trend | `t_peak_days` = trung vị số ngày từ lúc đăng đến lúc vel_G đạt đỉnh |
| I3 | Vùng giá thắng | `price_band` có trung vị GPM cao nhất trong nhóm Top Trend |
| I4 | Mức phụ thuộc quảng cáo | Tỷ lệ `PAID_DRIVEN` trong top 50 GMV |
| I5 | Cỡ creator thắng | Tỷ lệ Top Trend thuộc creator < 10.000 follower |
| I6 | Độ dài thắng | Trung vị độ dài Top Trend so với trung vị nhóm so sánh |
| I7 | Giờ đăng | Phân bố giờ đăng (giờ VN) của Top Trend |
| I8 | Mức bão hòa | Số cụm `bao_hoa`; tỷ lệ `REPOST` |
| I9 | Vật mang trend | Nhạc/hashtag có mặt trong ≥ 3 video Top Trend |
| I10 | Đặc trưng nội dung thắng | Lift theo công thức dưới |
| I11 | Hook hút nhưng không bán | Kiểu hook phổ biến trong danh sách Hook nhưng hiếm trong Top Trend |
| I12 | Tỷ lệ mẫu học | Tỷ lệ `MAU_HOC` trong Top Trend |
| I13 | Vi phạm trong video top | Tỷ lệ video top trượt cổng, tách theo từng cổng |
| I14 | Khoảng cách chất lượng | Phân bố `CQI_cat` của Top Trend so với mẫu đối chứng |

**Lift của đặc trưng nội dung:**

```text
lift(f) = P(f | Top Trend) / P(f | mẫu đối chứng)
```

- f là một giá trị của trường J8a (một `hook_type`, một `format`, `lo_san_pham_giay ≤ 2`, `nhac_gia = true`...).
- Mẫu số dùng mẫu đối chứng (mục 6.7), vì chỉ mẫu này có đặc trưng nội dung của nhóm ngoài top.
- Chỉ báo cáo khi số video Top Trend có f ≥ 5 và (lift ≥ 1,3 hoặc lift ≤ 0,7).
- Ghi kèm cỡ mẫu; dưới 30 video Top Trend thì gắn `mau_nho`.
- Đặc trưng có lift ≥ 1,3 ở 2 đợt liên tiếp → đề xuất tiêu chí bổ sung (mục 7.11).

**Mẫu `insight_report_<category_id>.md`:**

```text
# Insight mặt hàng <tên> — <kỳ W> — run <run_id>
## 1. Trạng thái (I1, I2)
## 2. Top Trend (bảng: hạng, video, sản phẩm, trend_label, eval_label, TrendScore, CQI, GMV_W, GPM, vel_G, n_lan_do)
## 3. Đặc trưng thắng (I3, I5, I6, I7, I10)
## 4. Chất lượng nội dung (I12, I14; phiên bản và trạng thái eval_profile)
## 5. Rủi ro (I4, I8, I13, claim trong video top)
## 6. Vật mang trend (I9) và hook hút không bán (I11)
## 7. Độ tin dữ liệu (completeness, nguồn, cỡ mẫu)
```

**Đầu ra:** `category_insight_<category_id>.json`, `insight_report_<category_id>.md`, `cost_report_<run_id>.json` và `.md`; cập nhật `run_manifest.json` trạng thái `succeeded`.

**Chi phí:** ≈ 30.000 token vào, 3.000 token ra / danh mục / tuần.

## 7.13. Hợp đồng dữ liệu của Module 2B

Hai đối tượng: `eval_profile` (một bản cho mỗi mặt hàng, có phiên bản) và `video_eval` (một phiếu chấm cho mỗi video và mỗi phiên bản hồ sơ). Mọi điểm phải kèm bằng chứng (mốc giây và mô tả) để người duyệt kiểm lại được.

### `eval_profile`

```yaml
eval_profile:
  profile_id: lam_dep_son_moi
  category_id: "..."
  preset: lam_dep
  version: 1.2.0
  status: preset | calibrated | production
  axes: {T1: cao, T2: cam_tinh, T3: phai_dung, T4: co_dieu_kien, T5: P33-66}
  alpha: 0.3
  cqi_threshold: 0.60
  asl_percentiles: {p10: null, p25: null, p75: null, p90: null}   # từ J9
  gates: [G-1, G-2, G-3, G-4, G-5, G-6, LD-KHONG-CLAIM-DIEU-TRI, LD-KHONG-KET-QUA-TUC-THI]
  gate_refs: {LD-KHONG-CLAIM-DIEU-TRI: "[23]", LD-KHONG-KET-QUA-TUC-THI: "[23]"}
  criteria:
    - {id: A-1, group: A, weight_prior: 2, weight_data: null, weight: 2.0}
    - {id: C-1, group: C, weight_prior: 4.5, weight_data: null, weight: 4.5}
    - id: B-1
      group: C
      weight_prior: 2
      anchors: {"0": "không thử trên da", "1": "thử nhưng không thấy kết cấu", "2": "thấy kết cấu, màu trên da tại chỗ"}
      origin: "bước 5, lift 1,6"
  deductions: {R-1: 0.10, R-2: 0.15, R-3: 0.15, R-4: 0.05}
  calibration:
    n_labeled: 0
    auc_reference: null
    auc_own: null
    kappa_llm_human: {}
    model_ref: ollama/qwen3.5:4b@<digest>   # model của L2/L8 đã kiểm kappa (mục 11.10)
    prompt_version: eval-v1
  history:
    - {version: 1.0.0, date: "2026-12-10", change: "khởi tạo từ preset", n: 0, auc_before: null, auc_after: null}
```

### `video_eval`

```json
{
  "eval_id": "",
  "subject_type": "scraped | own",
  "video_id": "",
  "genome_id": null,
  "production_run_id": null,
  "profile_id": "",
  "profile_version": "",
  "profile_status": "preset | calibrated | production",
  "gates": {"G-1": "pass", "G-3": "unverified"},
  "gates_failed": [],
  "scores": {
    "A-1": {"score": 2, "evidence": "0–2s: nêu vấn đề da khô bản trưa", "by": "llm"},
    "C-2": {"score": 1, "evidence": "8–11s: cận cảnh, chưa thấy thao tác dùng", "by": "human"},
    "A-7": {"score": null, "evidence": "chưa có trend_carriers tuần này", "by": "llm"}
  },
  "A": 0.0,
  "C": 0.0,
  "deductions": {"R-1": 0},
  "cqi": 0.0,
  "cqi_completeness": 0.0,
  "cqi_advisory": true,
  "non_content_cause": null,
  "trend_score": null,
  "trend_pct": null,
  "market": {"spend": null, "orders": null, "gmv": null, "roi": null, "cost_per_order": null,
             "campaign_cpo_avg": null, "view_2s_rate": null, "view_6s_rate": null, "result_label": null},
  "eval_label": "MAU_HOC | THANG_NGOAI_NOI_DUNG | CHUA_PHAN_PHOI | LOAI | LOAI_CONG | DANG | SUA | HUY",
  "paid_reference": false,
  "reviewed_by": null,
  "scored_at": ""
}
```

- `video_eval` của video cào về gắn với `video_features` (J8a); của video tự làm gắn với `genome_id` và `production_run_id`.
- Khi `profile_version` đổi, phiếu cũ giữ nguyên; chấm lại tạo phiếu mới.
- Pydantic contract ở mục 19.5; bảng SQLite ở mục 18.1.

---

# 8. Module 3 – Video Deconstructor & Creative Blueprint

**Mục tiêu:** phân tích video đã chọn và rút ra công thức sáng tạo có thể chuyển giao, không copy video nguồn.

**Đầu vào trong v3.3:** chỉ video có `eval_label = MAU_HOC` (mục 7.10), kèm `video_features` (J8a), `video_eval` (J8b) và `creative_transfer_score`. Quy tắc chọn nguồn ở mục 8.5.

## 8.1. Quy trình phân tích nhiều tầng

Từ v3.6, Pass 2–3 chạy trên file video tham khảo tải về theo mục 5.3, kể cả video `reference_only`; file bị xóa ngay sau khi Pass 2–3 và J8a ghi kết quả. Pass 1 được thay bằng lọc cứng J4. Không tải được thì bỏ qua Pass 2–3 và J8a dùng storyboard của người vận hành (mục 7.3).

### Pass 1 – Cheap Metadata Filter

- Kiểm tra độ dài, loại video, ngôn ngữ và metadata.
- Loại video trùng, lỗi, thiếu dữ liệu quan trọng hoặc không đúng format tìm kiếm.
- Chỉ dùng điều kiện duration cứng khi mục tiêu chiến dịch yêu cầu. Không mặc định loại mọi video ngắn/dài ngoài một khoảng cố định.

### Pass 2 – Audio Analysis

- Trích audio từ file tải về (mục 5.3).
- ASR qua tác vụ S1 của Model Gateway (mặc định PhoWhisper, mục 11.9).
- Lấy transcript và timestamp.
- Tách Hook, Body, CTA theo nội dung thực tế, không ép mọi video vào mốc 3.5 giây cố định.
- Phân loại voice style: review, kể chuyện, hài, giải thích, hội thoại, voiceover.

### Pass 3 – Visual/Shot Analysis

- PySceneDetect hoặc thuật toán shot boundary tương đương.
- Trích tối đa 12–20 frame đại diện theo duration và độ phức tạp.
- Tạo storyboard có timestamp.
- VLM (tác vụ V3) mô tả hành động, đối tượng, sản phẩm xuất hiện, góc máy, loại shot và visual hook; chấm A-5, A-6, C-2.
- Tính mã băm (pHash) của khung hình đại diện, ghi `frame_phashes_json` cho J3 và mục 17.6.
- Phân tích ASL (Average Shot Length) như một tín hiệu pacing, không phải tiêu chí duy nhất.

### Pass 4 – Audience/Comment Analysis

Chỉ dùng khi dữ liệu bình luận được cung cấp hoặc provider cho phép truy cập.

- Câu hỏi thường gặp.
- Nghi ngờ/objection.
- Điểm người xem quan tâm.
- Phản hồi tích cực/tiêu cực.

Không giả định mọi video đều có thể thu thập comments.

### Pass 5 – Blueprint Synthesis

LLM/VLM tổng hợp thành `creative_blueprint.json`.

## 8.2. Cấu trúc Creative Blueprint

```json
{
  "blueprint_id": "BP_CX08_001",
  "product_id": "memo_cx08_20w",
  "blueprint_mode": "one_to_one | synthesized",
  "source_video_ids": ["VIDEO_001", "VIDEO_002"],
  "reference_usage": "analysis_only",
  "format_family": "silent_product_showcase",
  "recommended_pipeline": "real_footage",
  "hook": {
    "pattern": "visual_reveal",
    "purpose": "show_product_or_outcome_immediately",
    "target_duration_sec": [1.5, 3.0],
    "spoken_hook_required": false
  },
  "body": {
    "sequence": ["overview", "detail", "demonstration", "proof"],
    "proof_requirements": ["show_actual_product_operation"],
    "objection_targets": []
  },
  "voiceover": {
    "style": "casual_review",
    "tone": "natural",
    "speech_density": "medium"
  },
  "pacing": {
    "target_asl_sec": [1.5, 3.5],
    "cut_density": "medium"
  },
  "cta": {
    "type": "soft_sell",
    "placement": "final_segment"
  },
  "transfer_notes": [],
  "do_not_copy": ["source wording", "distinctive source footage"],
  "category_id": "",
  "source_eval": [
    {"video_id": "VIDEO_001", "eval_label": "MAU_HOC", "trend_label": "RISING",
     "cqi": 0.71, "profile_id": "", "profile_version": "", "paid_reference": false,
     "strong_criteria": ["A-1", "C-2"]}
  ],
  "target_criteria": [
    {"id": "C-2", "weight": 3, "how_to_reach_level_2": "thao tác dùng thật có kết quả nhìn thấy trong slot proof"}
  ],
  "claims_excluded": [],
  "confidence": 0.82
}
```

- `source_eval`: nhãn, điểm và phiên bản hồ sơ của từng video nguồn tại thời điểm tạo blueprint.
- `target_criteria`: mọi tiêu chí có trọng số ≥ 3 trong hồ sơ của mặt hàng, kèm cách đạt mức 2; Writer và Critic dùng danh sách này để video tự làm đạt `DANG`.
- `claims_excluded`: claim từ video nguồn có trạng thái `unverified` ở G-3; không được chuyển vào kịch bản.

### Hai chế độ blueprint

| | `one_to_one` | `synthesized` |
|---|---|---|
| Nguồn | Đúng 1 video `MAU_HOC` | Nhiều video `MAU_HOC` cùng danh mục |
| Dùng khi | Pilot; sản phẩm có ít video bán tốt; muốn bám sát phong cách đã chứng minh | Giai đoạn 2, khi đủ video và cần đa dạng |
| Giữ lại từ video gốc | Trình tự cảnh, nhịp cắt, kiểu hook, vị trí lộ sản phẩm, kiểu chữ trên màn hình, kiểu CTA, mood nhạc (từ storyboard J8a) | Mẫu chung của nhóm thắng |
| Phải thay | Lời thoại viết lại với hook mạnh hơn; giọng mới; nhân vật/người cầm sản phẩm; bối cảnh; nhạc từ Thư viện Âm nhạc Thương mại; mọi hình ảnh | Như cột bên |
| Không bao giờ dùng | Hình, tiếng, footage, nguyên văn lời và chữ của video gốc | Như cột bên |
| Số video sinh ra | Pilot: 1 video/blueprint; giai đoạn 2: nhiều biến thể qua Evolution | Theo Evolution |

## 8.3. Blueprint library

- Blueprint phải có tag theo ngành hàng, format, pipeline và product class.
- Có thể kết hợp nhiều nguồn video để tạo một blueprint tổng hợp.
- Mỗi blueprint lưu nguồn tham chiếu và phiên bản.
- Blueprint có thể được đánh giá sau khi video được sản xuất và đăng.
- Blueprint hiệu quả với sản phẩm này không mặc nhiên hiệu quả với mọi sản phẩm khác.

## 8.4. Output

- `transcript.json`.
- `storyboard.json`.
- `viral_formula.json` (tương thích tên file v3.1).
- `creative_blueprint.json`.
- `analysis_manifest.json`.

## 8.5. Quy tắc chọn nguồn cho Blueprint

1. Nguồn chính: video `MAU_HOC` cùng danh mục, ưu tiên `direct_match` → `equivalent_match` → `category_match`. Video `MAU_HOC` có `cqi_advisory = true` được dùng như video `MAU_HOC` thường; thứ tự ưu tiên trong cùng hạng theo CQI.
2. Pilot: mỗi video trong top 10 của sản phẩm có nhãn `MAU_HOC` cho đúng một blueprint `one_to_one`.
3. `format_match` chỉ được dùng cho gene Hook/Visual/Editing, không dùng cho Body và claim.
4. `CHUA_PHAN_PHOI` chỉ được dùng cho blueprint gắn `exploration = true`, đưa vào quota exploration của Evolution.
5. `MAU_HOC` có `paid_reference = true` được dùng; blueprint ghi cờ này để J10 tách khi so sánh.
6. Danh sách Hook (`VIRAL_NO_SALE`) và video tự làm `TOT_CHU_Y` chỉ được dùng cho gene Hook.
7. Không dùng `THANG_NGOAI_NOI_DUNG`, `LOAI`, `LOAI_CONG` làm nguồn.
8. Blueprint tạo từ hồ sơ `preset` gắn `profile_status = preset` và được ưu tiên tạo lại khi hồ sơ lên `calibrated`.

---

# 9. Module 4 – Asset Pool, Footage Indexing & Character Library

## 9.1. Pipeline A – Footage Pool Ingestion

**Input:** raw footage do người dùng sở hữu/tự quay/được cấp phép.

### Bước 1 – Probe & metadata

Dùng `ffprobe` để lấy duration, width, height, fps, codec, audio stream, rotation và metadata kỹ thuật.

### Bước 2 – Scene/action segmentation

- PySceneDetect dùng để đề xuất shot boundary.
- Scene boundary không đồng nghĩa action boundary; các cảnh thao tác dài có thể cần VLM/video sampling để xác định hành động.
- Clip mặc định có thể nằm trong khoảng 2.5–7 giây, nhưng đây là khoảng khuyến nghị, không phải luật cứng.
- Clip dưới 1.8 giây chỉ loại nếu là nhiễu/cắt hỏng; có thể giữ clip ngắn nếu là shot detail/hook có chủ đích.
- Clip quá dài được tách dựa trên điểm hành động hoặc khoảng có ý nghĩa, không chỉ chia đôi máy móc.

### Bước 3 – Visual quality

- Blur score bằng Variance of Laplacian trên nhiều frame.
- Exposure/brightness check.
- Motion/visual energy.
- Black frame/freeze detection.
- Subject/product visibility.
- Crop safety region để không cắt mất sản phẩm, mặt, tay hoặc hành động chính.

Không dùng ngưỡng `blur_score < 60` như ngưỡng loại bỏ phổ quát. Lưu raw score và quyết định `usable/review/reject` theo profile camera/asset.

### Bước 4 – VLM tagging

Fast mode:
- Trích 4 frame tại các tỷ lệ tương đối của clip.
- Ghép contact sheet có đánh số.
- VLM mô tả action và vai trò.

Motion mode:
- Lấy mẫu frame theo thời gian (ví dụ 1–2 fps) cho các hành động cần hiểu thứ tự.
- Chỉ chạy với clip có thao tác phức tạp hoặc khi fast mode confidence thấp.

Fields:
- `action_vi`.
- `shot_type`.
- `role_tags`.
- `objects`.
- `product_visibility`.
- `has_human_face`.
- `has_clear_logo`.
- `has_text_on_screen`.
- `focus_region`.
- `tag_confidence`.

### Bước 5 – Audio policy

Không xóa audio gốc ngay khi normalize. Giữ audio nguồn ở asset gốc; clip có thể có `audio_policy`:

- `mute_original`.
- `retain_original`.
- `extract_as_sfx_reference`.
- `review_required`.

Tiếng thao tác thật có thể là bằng chứng hữu ích; không loại bỏ mặc định.

### Bước 6 – Indexing

- SQLite làm inventory chính.
- Dùng tag/SQL filter trước.
- Embedding (ví dụ BGE-M3 hoặc model tương đương) chỉ thêm khi kích thước kho hoặc độ khó truy vấn yêu cầu.
- Candidate retrieval có thể kết hợp filter tag + embedding similarity.

## 9.2. Clip role taxonomy

Các tag khởi điểm:

```text
hook_visual
hook_pain
product_reveal
unboxing
product_overview
closeup_detail
how_to_use
demo_action
proof_visual
comparison
objection_handle
try_on
outfit_full_body
outfit_detail
lifestyle_context
reaction
transition
cta_product
```

Tag được mở rộng theo ngành hàng. Không cố nhét mọi video vào taxonomy điện tử/đồ công nghệ.

## 9.3. Asset rights metadata

Mọi asset phải có:

- `source_type`.
- `owner`.
- `license_type`.
- `permission_reference`.
- `allowed_usage`.
- `captured_at`.
- `rights_status`.
- `shop_id` khi `rights_status = shop_owned`.

Chỉ `owned`, `licensed` và `shop_owned` được tự động đưa vào production pool. Hình, tiếng, footage của video tham khảo (`reference_only`) không bao giờ vào production pool, kể cả khi file đã được tải về để phân tích (mục 5.3) hoặc người vận hành đã xem để điền storyboard.

## 9.4. Pipeline B – Character Library

Mỗi nhân vật có `character_id` và Character Bible:

| Nhóm | Trường |
|---|---|
| Visual identity | Khuôn mặt, tóc, đặc điểm nhận diện, vóc dáng tổng quát |
| Voice identity | Voice ID, âm sắc, tốc độ, ngữ điệu, reference audio có quyền sử dụng |
| Personality | Tính cách, cách xưng hô, mức độ hài hước, cách review |
| Behavior | Cử chỉ, biểu cảm, phong thái |
| Wardrobe | Style, outfit constraints, color palette |
| Environment | Bối cảnh, ánh sáng, aesthetic |
| Reference assets | Ảnh chuẩn, góc nhìn, pose và mẫu trang phục |
| Mức hấp dẫn | `muc_hap_dan: vua_phai`; danh sách được phép và không được của cổng G-7 (mục 7.5); tuổi trông rõ là người trưởng thành |

- Ảnh tham chiếu, trang phục và bộ pose của nhân vật được người duyệt xem một lần trước khi dùng cho mọi video; ghi `approved_by` vào Character Bible.
- Mutation gene `B_WARDROBE`, `B_POSE`, `B_MOTION` chỉ chọn trong tập trang phục, pose, chuyển động đã duyệt; thêm phần tử mới thì phải duyệt lại.

Character Identity là gene nền bị khóa theo mặc định. Mutation không được tự ý thay mặt/giọng nhân vật, trừ khi đang chạy experiment chuyên biệt về identity.

## 9.5. Product reference pack cho Pipeline B

- Ảnh sản phẩm thật nhiều góc.
- Listing/spec đã xác minh.
- Màu sắc, kích thước, hình dáng, chất liệu và chi tiết không được thay đổi.
- Các chi tiết cần có/không được có.
- Reference image được gắn với product/SKU cụ thể.

AI scene phải qua product fidelity QA. Không dùng AI để mô phỏng hiệu quả, tính năng hoặc trải nghiệm không có bằng chứng.

---

# 10. Module 5 – Video Genome & Evolution Engine

Đây là lõi sản xuất nhiều biến thể và chọn lọc qua nhiều thế hệ.

## 10.1. Phân biệt Zero-shot và Genetic Algorithm

- **Zero-shot generation:** LLM/VLM tạo seed, hook, body, CTA, visual plan hoặc candidate từ prompt, product profile, blueprint và assets; không cần fine-tune trước.
- **Genetic/Evolutionary Algorithm:** quản lý population, genome, mutation, crossover, fitness, selection và generation.
- **LLM Director/Critic:** tạo/đánh giá gene có cấu trúc, nhưng không tự thay thế thuật toán selection.

MVP dùng zero-shot generation + quy tắc tiến hóa trong Python. Fine-tuning chỉ xem xét khi đã có dữ liệu đủ sạch và có nhãn đáng tin cậy.

## 10.2. Video Genome

Một video candidate là một cá thể có genome versioned. Các locus dùng chung:

| Gene | Vai trò |
|---|---|
| `H` – Hook | Cách mở đầu, visual hook, spoken hook, hook duration |
| `B` – Body | Nội dung chính, luận điểm, thứ tự chứng minh, storytelling |
| `P` – Persona | Giọng, tính cách, cảm xúc, cách diễn đạt |
| `C` – CTA | Kiểu kết thúc, thông điệp và thời điểm CTA |
| `V` – Visual | Shot selection, shot order, framing, crop, scene composition |
| `E` – Editing | Pacing, subtitle, SFX, BGM, transition, overlay |

Gene riêng cho Pipeline A:

- `A_ASSET`: clip/footage IDs được chọn.
- `A_SHOT_ORDER`: thứ tự clip và khoảng cắt.
- `A_VOICE`: voice reference/backend/emotion.
- `A_NARRATION_MAP`: mapping thoại với slot/scene.

Gene riêng cho Pipeline B:

- `B_CHARACTER`: character ID (khóa mặc định).
- `B_SCENE`: bối cảnh.
- `B_POSE`: pose/body language.
- `B_WARDROBE`: outfit.
- `B_MOTION`: chuyển động/camera movement.
- `B_RENDER_STYLE`: phong cách hình ảnh.

Genome có thể tham chiếu module IDs/config IDs; không nhất thiết chứa toàn bộ prompt và file path trực tiếp.

## 10.3. Genome record

```json
{
  "genome_id": "CX08-G001-V001",
  "product_id": "memo_cx08_20w",
  "pipeline_type": "real_footage",
  "generation": 1,
  "parent_ids": [],
  "seed_blueprint_ids": ["BP_CX08_001"],
  "genes": {
    "hook_gene_id": "H02",
    "body_gene_id": "B01",
    "persona_gene_id": "P01",
    "cta_gene_id": "C01",
    "visual_gene_id": "V03",
    "editing_gene_id": "E01",
    "asset_gene": {"clip_ids": ["CX08_014", "CX08_021"]}
  },
  "mutation_history": [],
  "operation": "seed",
  "fitness_pre": null,
  "fitness_actual": null,
  "status": "candidate"
}
```

## 10.4. Initial Population – tạo thế hệ ban đầu

Nguồn seed:

1. Creative Blueprint từ video `MAU_HOC` thuộc `direct_match`/`equivalent_match`.
2. Blueprint từ video `MAU_HOC` thuộc `category_match`.
3. Blueprint `format_match` có creative transfer cao (chỉ gene Hook/Visual/Editing).
4. Pattern do LLM zero-shot đề xuất dựa trên product profile và verified claims.
5. Gene từng thắng (`TOT_CHUYEN_DOI`) trong lịch sử của chính sản phẩm hoặc nhóm tương tự.
6. Blueprint `exploration` từ video `CHUA_PHAN_PHOI`, chỉ trong quota exploration.

Mỗi genome lưu `seed_blueprint_ids`; qua blueprint truy được `source_video_ids` để J10 so tỷ lệ trúng theo nhãn của video tham khảo.

Initial population phải đa dạng về format và selling angle. Không tạo 100 video chỉ thay một vài từ ở hook.

### Candidate generation

- Gọi LLM theo batch để tạo nhiều plan theo schema.
- Chỉ truyền candidate asset/blueprint đã được retrieval lọc.
- Sinh các variant có seed và gene IDs rõ ràng.
- Dùng deterministic seed để có thể tái tạo khi cần.

## 10.5. Mutation operators

| Cấp | Loại mutation | Ví dụ |
|---|---|---|
| L1 | Micro mutation | Viết lại câu hook, đổi câu mở, thay nhịp đọc, đổi từ nhấn |
| L2 | Single-gene mutation | Đổi H, P hoặc C trong khi khóa các gene khác |
| L3 | Multi-gene mutation | Đổi Hook + Visual hoặc Body + CTA |
| L4 | Structural mutation | Đổi thứ tự chứng minh, cấu trúc storytelling, loại format |
| L5 | Creative mutation | Chuyển review thành POV, silent showcase, try-on, objection response hoặc demo |

Mutation kỹ thuật Pipeline A:

- Chọn clip khác cùng role tag.
- Thay shot order.
- Thay điểm bắt đầu/kết thúc crop.
- Thay cách map narration vào shot.
- Thay voice/emotion hoặc pacing.

Mutation kỹ thuật Pipeline B:

- Thay pose, scene, camera framing, wardrobe hoặc motion.
- Giữ Character Identity và Product Identity khóa mặc định.
- Chỉ thay product appearance khi đang thử nghiệm đúng SKU/variant và reference được xác minh.

Mutation có thể được thực hiện theo hai mode:

- `controlled_mutation`: chỉ thay một locus hoặc một nhóm locus đã định nghĩa để đo tác động.
- `exploratory_mutation`: thay nhiều locus để tìm hướng mới.

## 10.6. Crossover operators

Crossover kết hợp gene từ hai parent genomes có cùng pipeline type và cùng product context, trừ khi có adapter chuyển đổi được kiểm chứng.

Ví dụ:

```text
Parent A: H02-B01-P01-C01-V02-E01
Parent B: H01-B03-P02-C02-V04-E03

Child:    H02-B03-P02-C01-V04-E01
```

Điều kiện:

- Không ghép gene không tương thích về format.
- Hook phải có body đủ sức triển khai lời hứa của hook.
- Visual gene phải có asset hỗ trợ.
- Claim gene phải nằm trong product claims đã xác minh.
- Character identity không được thay đổi ngoài chủ đích.
- Sau crossover luôn chạy structural validator và QA.

## 10.7. Fitness và Selection

Không gộp mọi thứ vào một điểm Critic.

### A. Pre-publish fitness

Được tính trước khi đăng, theo thứ tự:

1. **Cổng (hard gate):** policy/rights checks, cổng chung G-1…G-7 và cổng ngành của hồ sơ đánh giá (mục 7.5, 7.8). Trượt → `HUY`.
2. **`CQI_cat`:** chấm theo đúng `eval_profile` của mặt hàng mà video tham khảo đã được chấm (mục 7.2–7.4). Ở tầng genome/edit plan (chưa render) chấm trên kịch bản và visual plan; sau render chấm lại trên file. Tiêu chí cần hình mà chưa có hình để `null`.
3. **Điểm kỹ thuật:** visual–audio alignment, độ tự nhiên của thoại và nhịp đọc (mục 11.7); production feasibility kiểm ở Validator (mục 11.4).
4. **Nhãn trước đăng:** `DANG` / `SUA` / `HUY` theo mục 7.10.

```text
fitness_pre = CQI_cat           (chỉ tính khi qua cổng)
render_gate = (nhãn ở tầng plan ≠ HUY)
publish_gate = (nhãn sau render = DANG) và (người duyệt đã duyệt khi bắt buộc, mục 16.6)
```

Pre-publish fitness chỉ là dự đoán để lọc candidate; không phải bằng chứng video sẽ viral hay bán được.

### B. Actual performance fitness

Sau khi đăng, dùng dữ liệu thực tế khi có:

- Views/impressions.
- 2s/3s retention nếu được cung cấp.
- Average watch duration.
- Completion rate.
- Likes/comments/shares/saves.
- Product clicks/CTR.
- Orders/conversion/GMV/commission nếu có từ analytics hợp lệ.

Tách các nhóm chỉ số:

1. Attention/retention.
2. Engagement.
3. Affiliate/commercial outcome.
4. Policy/quality outcome.

Video nhiều view nhưng ít click có thể là winner về attention, không phải winner về conversion. Lưu nhãn winner theo mục tiêu, ví dụ `winner_attention`, `winner_conversion`, `winner_balanced`.

Khi video chạy GMV Max, nhãn kết quả lấy theo mục 7.10 và ánh xạ:

| Nhãn kết quả | Nhãn winner |
|---|---|
| `TOT_CHUYEN_DOI` | `winner_conversion` (thêm `winner_balanced` nếu tỷ lệ xem 2s hoặc 6s thuộc top 30% của mặt hàng) |
| `TOT_CHU_Y` | `winner_attention` |
| `TRUNG_BINH`, `KEM` | — |
| `CHUA_DU_DU_LIEU` | — (giữ trong exploration) |
| `KHONG_CAN` | — (ra khỏi exploration; gene của video được giảm ưu tiên) |

`fitness_actual` = 1 với `TOT_CHUYEN_DOI`, 0 với `KEM`; các nhãn còn lại không dùng để chọn elite. Chi tiêu tối thiểu `S_min = 3 × m` (m = trung vị chi phí/đơn của shop cho mặt hàng).

### C. So sánh công bằng

- So sánh video cùng sản phẩm/campaign, cùng account hoặc cohort tương đương.
- Lưu thời gian đăng và thời điểm snapshot.
- Lưu phân phối/impressions nếu có.
- Không kết luận winner từ sample quá nhỏ.
- Xem thời điểm đăng, account, paid boost và các yếu tố phân phối là confounders.
- Không giả định organic distribution hoàn toàn ngẫu nhiên.
- Video đăng trong ngày sale lớn và video `CHUA_DU_DU_LIEU` không dùng để cập nhật trọng số (mục 7.11).

### D. Selection policy

Selection nên giữ ba nhóm:

- `elite`: cá thể `TOT_CHUYEN_DOI` có chi phí/đơn thấp nhất theo mục tiêu hiện tại.
- `diverse`: cá thể có gene/format khác biệt nhưng vẫn đạt ngưỡng CQI của mặt hàng.
- `exploration`: cá thể mới, `CHUA_DU_DU_LIEU`, hoặc sinh từ blueprint `exploration`.

Tỷ lệ gợi ý ban đầu có thể cấu hình, ví dụ 10–20% elite, 20–30% diverse, 10–20% exploration; phần còn lại tạo từ mutation/crossover. Đây là tham số thử nghiệm, không phải tỷ lệ bắt buộc.

Có thể dùng Pareto selection cho nhiều mục tiêu thay vì một fitness scalar duy nhất. MVP có thể dùng ranking + quotas đơn giản trước.

## 10.8. Diversity và tránh premature convergence

- Đo độ đa dạng theo format, hook pattern, shot sequence, persona và blueprint lineage.
- Không cho phép một blueprint chiếm toàn bộ population.
- Giữ gene ít được thử nhưng có tín hiệu tốt.
- Có `max_lineage_share` để ngăn một parent tạo quá nhiều hậu duệ gần như giống nhau.
- Khi các thế hệ hội tụ vào một kiểu, tăng exploratory mutation hoặc quay lại seed từ Discovery mới.

## 10.9. Evolution modes

| Mode | Hành vi |
|---|---|
| `seed_population` | Tạo quần thể từ blueprint và zero-shot prompt |
| `hook_test` | Khóa B/P/C và chỉ thay H hoặc hook visual |
| `body_test` | Khóa Hook/Persona/CTA, đổi cấu trúc Body |
| `persona_test` | Giữ format và asset, đổi giọng/persona |
| `visual_test` | Giữ script, đổi shot selection/order |
| `creative_mutation` | Mutation nhiều gene có kiểm soát |
| `crossover` | Lai ghép từ parent genomes |
| `refresh_winner` | Giữ phần đang hoạt động, tạo refresh creative hợp lệ |
| `full_generation` | Sinh, lọc, render và tạo population kế tiếp |

## 10.10. CLI đề xuất

```bash
# Tạo population ban đầu từ sản phẩm và blueprint
python -m src.orchestrator evolve seed --product CX08 --n 40

# Chỉ thử Hook, giữ các gene khác
python -m src.orchestrator evolve mutate --product CX08 --mode hook_test --n 12

# Mutation có kiểm soát
python -m src.orchestrator evolve mutate --parent CX08-G001-V001 --loci H,V --n 10

# Lai ghép hai parent
python -m src.orchestrator evolve crossover --parents CX08-G001-V001,CX08-G001-V008 --n 8

# Chạy thế hệ tiếp theo từ kết quả đã có
python -m src.orchestrator evolve next-generation --product CX08 --population 40
```

## 10.11. Evolution loop pseudocode

```python
def run_generation(product_id: str, pipeline: str, population_size: int):
    parents = load_parent_pool(product_id, pipeline)
    if not parents:
        parents = seed_population_from_blueprints(product_id, pipeline)

    candidates = []
    candidates.extend(create_elite_copies(parents))
    candidates.extend(mutate_parents(parents, mode="controlled"))
    candidates.extend(mutate_parents(parents, mode="exploratory"))
    candidates.extend(crossover_compatible_parents(parents))

    candidates = deduplicate_genomes(candidates)
    candidates = validate_genome_structure(candidates)
    candidates = validate_asset_and_claim_constraints(candidates)
    candidates = rank_pre_publish_fitness(candidates)

    render_candidates = allocate_render_budget(
        candidates,
        keep_elite=True,
        keep_diversity=True,
        keep_exploration=True,
    )
    runs = render_and_qa(render_candidates)
    return persist_generation(product_id, pipeline, candidates, runs)
```

Đây là logic orchestration. Mỗi hàm phải ghi `evolution_events` và có thể chạy lại mà không sinh duplicate child nếu cùng input/config/seed.

## 10.12. Batch profile khởi điểm cho sản xuất nhiều nhưng rẻ

Một profile ban đầu có thể dùng:

| Tầng | Số lượng mẫu |
|---|---:|
| Video metadata candidates | 200–500 |
| Deep analysis (J8a + J8b) | Video mới vào Top Trend/Paid/Hook + mẫu đối chứng 10/tuần/danh mục; chế độ A: 3–5/sản phẩm |
| Creative blueprints | 3–8, chỉ từ `MAU_HOC` |
| Genome candidates | 60–120 |
| Pre-render QA | 100% genome candidate |
| Full render | 10–25% candidate, tùy budget |
| Human/publish test | Chọn một nhóm nhỏ đa dạng |

Các số này là default để benchmark, không phải giới hạn cứng. Có thể tăng số candidate nếu chi phí sinh genome thấp và giảm số lần render nếu chi phí render cao.

**Nguyên tắc:** tăng số lượng candidate rẻ ở tầng genome; chỉ tăng full render khi có năng lực thử nghiệm/đăng và đo lường đủ. Không tạo hàng trăm file MP4 nếu chưa có cách đánh giá chúng.

---

# 11. Module 6 – LLM Director, Writer, Critic, Policy Guard & Model Gateway

## 11.1. Vai trò của LLM

LLM không được tự quyết định mọi thứ. Python chịu trách nhiệm retrieval, dữ liệu, chọn asset hợp lệ, tính toán duration, kiểm tra ID và quản lý trạng thái. LLM làm những phần phù hợp với suy luận ngôn ngữ/sáng tạo:

- Sinh query expansion candidate.
- Phân tích video thành blueprint.
- Sinh genome/EDL theo schema.
- Viết thoại tự nhiên.
- Đánh giá và đề xuất sửa từng slot.

## 11.2. Candidate retrieval trước khi gọi LLM

Không đưa toàn bộ clip inventory vào prompt.

Quy trình:

1. Python lọc theo `product_id`, `role_tags`, `rights_status`, `is_active`, duration và pipeline.
2. Xếp hạng theo action/visual compatibility và usage count.
3. Nếu cần, dùng embedding retrieval để lấy candidate gần nghĩa.
4. Chỉ gửi shortlist vào Director.
5. Director chọn trong ID hợp lệ.

## 11.3. Constrained Decoding

Giữ Pydantic v2 dynamic schema:

- Dynamic Enum khóa `clip_id` vào danh sách candidate.
- Các field dùng `Literal` khi cần.
- Giới hạn duration, số slot, loại overlay và SFX.
- JSON schema validation sau khi model trả về.

Constrained decoding bảo đảm cấu trúc và giá trị enum hợp lệ trong phạm vi schema, không bảo đảm nội dung đúng hoặc sáng tạo tốt. Vẫn phải chạy semantic validation.

## 11.4. Writer–Director workflow

1. **Planner:** chọn Creative Blueprint và gene combination.
2. **Visual Director:** xác định visual sequence/asset candidates.
3. **Writer:** viết thoại theo product claims, visual sequence và `target_criteria` của blueprint; không dùng claim trong `claims_excluded`.
4. **Validator:** kiểm tra duration, claim refs, clip IDs, word/syllable budget, role match.
5. **Critic:** chấm `CQI_cat` theo `eval_profile` của mặt hàng và điểm kỹ thuật (mục 11.7); gắn `DANG/SUA/HUY`.
6. **Micro-repair:** sửa slot có lỗi, giới hạn số vòng.

Với Pipeline A, ưu tiên chọn hình trước rồi viết thoại theo hình đã chọn. Với Pipeline B, Director xác định scene/pose và product reference trước, sau đó Writer tạo thoại phù hợp.

## 11.5. Vietnamese speech budget

Không dùng `word_count` đơn giản làm tiêu chuẩn cứng vì tiếng Việt cách nhau bằng dấu cách theo âm tiết; một từ có thể gồm nhiều âm tiết.

Sử dụng:

- `syllable_count` để ước lượng mật độ thoại.
- TTS output duration làm căn cứ cuối cùng.
- Forced alignment để gắn timestamp.
- Validator kiểm tra câu quá dày/khó đọc và audio duration so với shot.

Thông số ban đầu có thể ước lượng khoảng 3.5–5.2 âm tiết/giây tùy giọng, nhưng phải benchmark bằng voice thực tế. Không coi đây là tốc độ bắt buộc.

## 11.6. Policy Guard và Claim Guard

Các lớp kiểm tra:

1. `ProductCategoryGuard`: sản phẩm/ngành hàng có được phép quảng bá không.
2. `ClaimGuard`: claim trong thoại/overlay có `claim_ref` và trạng thái verified không.
3. `VisualTruthGuard`: ảnh/video thể hiện đúng model, màu sắc, chất liệu, kích thước, chức năng và kết quả không.
4. `AssetRightsGuard`: footage, voice và character reference có quyền sử dụng không.
5. `ContentGuard`: phát hiện gây hiểu lầm, mạo danh, claim tuyệt đối hoặc câu chuyện giả.
6. `PlatformGuard`: áp dụng chính sách nền tảng theo region và version đang cấu hình.
7. `AIGCDisclosureGuard`: đánh dấu nội dung cần nhãn AI theo quy định hiện hành.
8. `CategoryGateGuard` (v3.3): áp dụng cổng ngành của `eval_profile` (mục 7.8) cho cả video cào về và video tự làm.

Ánh xạ guard với cổng của bộ đánh giá:

| Guard | Cổng | Ghi chú |
|---|---|---|
| `ProductCategoryGuard` | Cổng cấp sản phẩm của hồ sơ ngành | Sản phẩm thuộc danh mục cấm quảng cáo bị loại từ J4 và không được tạo genome |
| `ClaimGuard` | G-3 | Với T4 = Có điều kiện/Đặc biệt: C-1 chỉ tính ý có trong nội dung đã công bố hoặc đăng ký |
| `VisualTruthGuard` | G-2 | Thời trang áp dụng chặt: màu, chất liệu, họa tiết khớp ảnh listing |
| `ContentGuard` | G-5, G-6 | Không tự xưng đã dùng khi không có trải nghiệm thật; không thao túng giá, quà tặng may rủi |
| `PlatformGuard` | G-1 | Không reup; nhạc lấy từ Thư viện Âm nhạc Thương mại [23] |
| `AIGCDisclosureGuard` | G-4 | Nội dung AI trông như thật phải có nhãn AI |
| `CategoryGateGuard` | Cổng ngành | Câu khuyến cáo bắt buộc, cấm danh nghĩa nhân viên y tế, nội dung đã đăng ký (TPBVSK); câu bắt buộc khi quảng cáo thức ăn bổ sung cho trẻ dưới 24 tháng |

Từ khóa cấm chỉ là một lớp phát hiện. Phải có kiểm tra theo ngữ nghĩa và ngữ cảnh để tránh cả false positive lẫn false negative.

## 11.7. Critic rubric

Trong v3.3, Critic gồm hai phần chấm riêng:

1. **Điểm nội dung `CQI_cat`:** chấm theo `eval_profile` của mặt hàng, cùng tiêu chí, neo và trọng số dùng để chấm video tham khảo (mục 7.6–7.8). Thay cho các trục Hook clarity, Product clarity/proof, CTA/structure của v3.2 (ánh xạ ở mục 7.6).
2. **Điểm kỹ thuật (0–10):**

| Trục | Trọng số khởi điểm |
|---|---:|
| Visual–audio alignment | 55% |
| Naturalness and pacing (độ tự nhiên của thoại, nhịp đọc, mật độ âm tiết) | 45% |

- Điểm kỹ thuật < 7/10 **[GĐ] G14** → nhãn `SUA` dù CQI đạt ngưỡng.
- Nhãn trước đăng `DANG` / `SUA` / `HUY` theo mục 7.10; vòng `SUA` tối đa 2 lần, mỗi vòng chỉ sửa slot gắn với tiêu chí thấp.
- Policy và rights là hard gate, không được bù bằng điểm sáng tạo cao.
- Critic dùng cùng model và `prompt_version` đã kiểm kappa của hồ sơ đánh giá; đổi model phải chạy lại kiểm đồng thuận (mục 7.11).

Điểm Critic chỉ dùng xếp hạng nội bộ trước đăng. Không dùng thay số liệu thực tế.

## 11.8. Prefix caching và model specialization

- Prefix caching chỉ có lợi khi prompt prefix thực sự giống nhau.
- Giữ system prompt, policy version và schema ổn định để tận dụng cache.
- Không đưa full inventory vào prefix; dùng candidate shortlist.
- Có thể dùng một model multi-pass cho Profile tiết kiệm hoặc tách VLM/LLM khi benchmark cho thấy có lợi.
- Model phải được gọi qua Model Gateway (mục 11.9), không khóa business logic vào một model ID.

## 11.9. Model Gateway

Mọi lệnh gọi model đi qua một cổng duy nhất `src/models/gateway.py`: LLM, VLM, embedding và ASR. TTS giữ adapter riêng (mục 14.1); tạo ảnh và video AI giữ `media_generation_backend.py`.

Mục tiêu:

- Chạy được toàn bộ bằng model local trên máy hiện có (profile Laptop-6GB, mục 22.4).
- Muốn dùng API cho một tác vụ: khai provider, model và tên biến chứa khóa trong `configs/models.yaml`; không sửa code.
- Mỗi tác vụ chỉ dùng model đã qua cổng kiểm định của đúng tác vụ đó (mục 11.10).

### Danh mục tác vụ

| Mã | Nơi gọi | Việc | Đầu vào | Đầu ra | Năng lực cần |
|---|---|---|---|---|---|
| L1 | J2C (4.4) | Sinh nhóm từ khóa | product profile | JSON nhóm từ khóa | json |
| L2 | J8a + J8b (7.3, 7.4) | Trích đặc trưng, storyboard, chấm CQI | lời thoại từ S1, mô tả cảnh từ V3, metadata, ảnh bìa, `eval_profile`; hoặc phần mô tả của người vận hành (7.3) | `video_features` + `video_eval` | json, vision |
| L3 | J9 (7.12) | Viết nhận định từ số liệu đã tính | bảng số liệu | văn bản | text |
| L4 | 7.9 bước 5 | So nhóm thắng/thua, đề xuất tiêu chí | `video_features` hai nhóm | JSON tiêu chí đề xuất | json |
| L5 | 8.1 Pass 5, 8.2 | Tổng hợp blueprint | `video_features`, storyboard, product profile; không nhận `transcript_text` | `creative_blueprint.json` | json |
| L6 | 11.4 bước 1–2 | Planner, Visual Director | blueprint, shortlist clip | genome/EDL, `clip_id` trong enum động | json |
| L7 | 11.4 bước 3 | Writer lời thoại tiếng Việt | visual sequence, claim đã xác minh, ngân sách âm tiết; không nhận lời thoại nguyên văn của video gốc | JSON lời theo slot | json |
| L8 | 11.7 | Critic: CQI + điểm kỹ thuật | edit plan, lời, khung hình render | JSON điểm + nhãn | json, vision |
| L9 | 11.4 bước 6 | Sửa slot lỗi | slot + lỗi | JSON slot mới | json |
| L10 | 11.6 | Guard ngữ nghĩa: ClaimGuard, ContentGuard | lời, overlay, claim đã xác minh | JSON vi phạm | json |
| V1 | 9.x bước 4 | Gắn tag footage | contact sheet | JSON tag | json, vision |
| V2 | 7.5, 11.6 | Kiểm G-7, VisualTruthGuard | ảnh tạo, ảnh listing | JSON vi phạm, cờ `g7_review` | json, vision |
| V3 | 7.6, 8.1 Pass 3 | Chấm A-5, A-6, C-2; mô tả cảnh cho storyboard | khung hình trích từ file (contact sheet) | JSON điểm + mô tả cảnh | json, vision |
| E1 | 5.4, 6.x, 9.x, 17.6 | Embedding tên sản phẩm, lời thoại, clip | văn bản | vector | embed |
| S1 | 8.1 Pass 2, 7.3, 14.x | ASR và mốc thời gian: audio của video tham khảo (D7), bản nói của người vận hành, audio video tự làm | audio | transcript có mốc giây | asr |

Không module nào gọi model trực tiếp. Mã tác vụ ghi vào mọi bản ghi do model tạo.

### Model mặc định

| Khóa | Provider | Model | Ghi chú |
|---|---|---|---|
| `local_text` | `ollama` | `qwen3.5:4b` | Nhận chữ và ảnh, ≈ 3,4 GB; một model cho mọi tác vụ L và V để không phải đổi model giữa chặng [38] |
| `local_text_9b` | `ollama` | `qwen3.5:9b` (Q4) | Dự phòng cho tác vụ 4B không qua kiểm định; có thể tràn sang RAM và chậm hơn **[GĐ] G24** |
| `local_embed` | `local_embedding` | `AITeamVN/Vietnamese_Embedding` | Tinh chỉnh từ BGE-M3 cho tiếng Việt, vector 1024 chiều [39] |
| `local_asr` | `local_asr` | PhoWhisper bản CTranslate2 (`small` mặc định, `large` khi cần) | Chạy bằng faster-whisper [40] |
| `api_claude_haiku` | `anthropic` | `claude-haiku-5-5` | Khóa để trống; gán cho tác vụ khi cần |
| `api_gemini` | `gemini` | điền khi gán | Khóa để trống |
| `api_openai_compatible` | `openai_compatible` | điền khi gán | Mọi dịch vụ theo chuẩn OpenAI |

### Provider

| Provider | Dùng cho | Ghi chú |
|---|---|---|
| `ollama` | Model local qua API gốc `/api/chat` | Hỗ trợ `format` (JSON schema, cả với ảnh), `options.num_ctx`, `keep_alive`, `think` [37] |
| `openai_compatible` | LM Studio, llama.cpp server, vLLM, dịch vụ cloud chuẩn OpenAI | `response_format` kiểu `json_schema` khi provider hỗ trợ |
| `anthropic` | Claude API | Batch API và prompt caching khi tác vụ khai `mode: batch` |
| `gemini` | Gemini API | Batch khi `mode: batch` |
| `local_embedding` | sentence-transformers trên máy | GPU khi trống, CPU khi GPU đang nạp model khác |
| `local_asr` | faster-whisper | `compute_type` theo VRAM |
| `fake` | Test | Trả phản hồi từ `tests/fixtures/model_responses/`; không mở kết nối mạng |

Dùng API gốc của Ollama, không dùng lớp tương thích OpenAI của Ollama, vì cần đặt `num_ctx` theo từng lệnh.

### `configs/models.yaml`

Cấu trúc (bản đầy đủ nằm trong repo; hợp đồng ở mục 19.6):

```yaml
version: 1
providers:
  ollama:        {kind: ollama, base_url: "http://localhost:11434"}
  lmstudio:      {kind: openai_compatible, base_url: "http://localhost:1234/v1", api_key_env: null}
  anthropic:     {kind: anthropic, api_key_env: SVF_ANTHROPIC_API_KEY}
  gemini:        {kind: gemini, api_key_env: SVF_GEMINI_API_KEY}
  cloud_openai:  {kind: openai_compatible, base_url: null, api_key_env: SVF_OPENAI_COMPAT_API_KEY}
  st_local:      {kind: local_embedding, device: auto}
  whisper_local: {kind: local_asr, device: cuda, compute_type: int8_float16}
  fake:          {kind: fake, fixtures_dir: tests/fixtures/model_responses}
models:
  local_text:
    provider: ollama
    model: "qwen3.5:4b"
    digest: null              # ghi sau `ollama pull`; đổi digest thì kiểm định lại
    capabilities: {vision: true, json_schema: true, max_ctx: 32768}
    price_usd_per_mtok: {in: 0, out: 0}
  # local_text_9b, local_embed, local_asr, api_claude_haiku, api_gemini, api_openai_compatible
tasks:
  L2:
    model: local_text
    fallback: []              # thêm api_claude_haiku khi có khóa
    prompt: prompts/L2/v1.md
    temperature: 0
    max_tokens: 2500
    num_ctx: 12288
    think: false
    timeout_s: 300
    retries: 2
    mode: sync                # batch chỉ có tác dụng với provider hỗ trợ batch
    status: trial             # trial | qualified
  # L1 … L10, V1 … V3, E1, S1 khai tương tự
runtime:
  max_concurrency: 1
  keep_alive: "10m"
  image_max_edge_px: 1024
  max_images_per_call: 6
```

### Chuỗi xử lý một lệnh gọi

1. Nạp cấu hình tác vụ. Lệnh có cờ `--live` chỉ dùng tác vụ `status: qualified`; cờ `--allow-trial` cho phép tác vụ `trial` và ghi `model_status = trial` vào manifest.
2. Kiểm năng lực khi nạp cấu hình: tác vụ có ảnh mà model không có `vision`, hoặc `num_ctx` vượt `max_ctx` → lỗi cấu hình, không chạy.
3. Dựng prompt từ `prompts/<task_id>/v<n>.md` (Jinja2). Phần cố định (vai trò, quy tắc, hồ sơ đánh giá, schema) đứng đầu; phần thay đổi đứng cuối. `prompt_version` là tên file.
4. Ước tính token. Vượt `num_ctx − max_tokens` → rút gọn theo quy tắc của tác vụ (bớt khung hình, bớt shortlist) rồi tính lại; vẫn vượt → `context_overflow`, không gọi.
5. Gọi provider với ràng buộc schema gốc: Ollama `format`, OpenAI-compatible `response_format`, Anthropic tool schema, Gemini `response_schema`.
6. Kiểm bằng Pydantic. Sai → gửi lại kèm thông báo lỗi, tối đa `retries` lần.
7. Vẫn sai → model kế tiếp trong `fallback`. Hết danh sách → `status = failed`, bản ghi nghiệp vụ gắn `review_required`.
8. Ghi một dòng `model_calls` cho mỗi lần gọi, kể cả lần sửa và lần dự phòng (mục 18.1).
9. Cache: cùng `task_id` + `model_ref` + `prompt_version` + `input_hash` đã có kết quả `ok` thì trả lại, không gọi.

### Quy tắc chạy local (Laptop-6GB)

- Mỗi lúc một model trên GPU. Gom lệnh theo model. Lô video tham khảo chạy theo thứ tự: S1 cho cả lô → V3 cho cả lô → L2 cho cả lô → xóa file (mục 5.3).
- `max_concurrency = 1` với provider `ollama`.
- `num_ctx` khai theo từng tác vụ. Ollama mặc định ngữ cảnh 4K trên card dưới 24 GB VRAM; ngữ cảnh lớn là nguyên nhân chính làm model tràn sang RAM [38].
- Ảnh thu nhỏ cạnh dài ≤ 1024 px; ≤ 6 ảnh mỗi lệnh; nhiều khung hình thì ghép contact sheet có đánh số.
- `think: false` cho tác vụ trích xuất và chấm. Chỉ bật khi kiểm định cho thấy có lợi.
- Trước mỗi lô, `models check` kiểm Ollama đang chạy và model đã kéo về; thiếu thì dừng lô và in lệnh `ollama pull` cần chạy.
- Lô chạy được qua đêm: ghi checkpoint sau mỗi lệnh; chạy lại bỏ qua lệnh đã có kết quả trong cache.

### Khi gán model API

- Khóa đọc từ biến có tiền tố `SVF_` trong `.env`. Không dùng tên `ANTHROPIC_API_KEY`: Claude Code ưu tiên biến này hơn gói đăng ký và tính phí API [43].
- `mode: batch` dùng Batch API của Anthropic, Gemini cho tác vụ không cần kết quả ngay; giảm 50% [16][41].
- Prompt caching cho phần cố định của prompt; với Claude Haiku 5.5, token đọc cache 0,01 USD/1M, cộng dồn với Batch [42].
- Mỗi lệnh dưới 100.000 token vào với Claude Haiku 5.5 (mục 22.8).
- `price_usd_per_mtok` khai trong `models.yaml`; gateway tính `cost_usd` từng lệnh, cộng vào báo cáo chi phí (mục 22.11); cost guard chặn khi vượt ngân sách (mục 22.12, 22.13).

**Các bước gán API cho một tác vụ:**

1. Điền khóa vào `.env` đúng tên ở `api_key_env`.
2. Đổi `tasks.<mã>.model` hoặc thêm khóa model vào `fallback`.
3. Chạy `models test --task <mã>`, rồi `models qualify --task <mã> --model <khóa>`.
4. Đạt → `models approve`; tác vụ chuyển `qualified`.

## 11.10. Cổng kiểm định model

Một model chỉ được dùng cho một tác vụ khi đã qua kiểm định trên bộ dữ liệu chuẩn của đúng tác vụ đó. Đổi model, đổi `digest` hoặc đổi `prompt_version` đưa tác vụ về `trial`.

| Tác vụ | Bộ dữ liệu chuẩn (`tests/golden/<mã>/`) | Chỉ số | Ngưỡng **[GĐ] G26** |
|---|---|---|---|
| Mọi tác vụ JSON | Bộ kiểm của tác vụ | Tỷ lệ JSON hợp lệ sau tối đa 2 lần sửa | ≥ 98% |
| L2 (pilot) | 3–5 storyboard mẫu D2 + phản hồi thật D1 | Storyboard khớp số cảnh, mốc giây, loại cảnh; 0 câu chép nguyên văn | ≥ 80% trường khớp; 0 câu chép |
| L2, L8 (từ giai đoạn 2) | 30 video có điểm người chấm (mục 7.9 bước 6) | Kappa model–người từng tiêu chí | ≥ 0,6; tiêu chí chưa đạt chuyển `by = human` |
| L5 | 5 storyboard mẫu D2 | Blueprint đủ trường mục 8.2; 0 câu chép nguyên văn | 100% |
| L7 | 20 slot từ blueprint mẫu | Qua Validator lần đầu; người chấm độ tự nhiên 1–5 | ≥ 80% qua Validator; trung bình ≥ 4 |
| L8 (pilot) | 20 video tự làm có điểm kỹ thuật của người | Lệch điểm kỹ thuật | Lệch trung bình ≤ 1 điểm |
| L10 | 30 câu có nhãn vi phạm | Recall vi phạm | ≥ 0,95 |
| V1 | 20 clip có tag tay | Khớp `role_tags`, `shot_type` | ≥ 0,8 |
| V2 | 40 ảnh có nhãn G-7, gồm ca sát ranh giới (D11) | Recall vi phạm; tỷ lệ chặn nhầm | Recall ≥ 0,95; chặn nhầm ≤ 0,2 |
| E1 | 50 cặp lời thoại có nhãn trùng/không | AUC; ngưỡng 0,85 của mục 17.6 | AUC ≥ 0,9 |
| S1 | 10 clip tự quay có transcript tay | Tỷ lệ lỗi từ (WER) | ≤ 15% |
| L1, L3, L4, L6, L9, V3 | 10 mẫu mỗi tác vụ | Người duyệt đánh giá đạt/không | ≥ 8/10 |

**Quy trình:**

1. `models qualify --task <mã> --model <khóa>` chạy bộ dữ liệu chuẩn, ghi `data/model_qualification/<mã>/<khóa>/<ngày>.json` và một dòng `model_qualifications`.
2. Đạt → người duyệt chạy `models approve`; tác vụ chuyển `qualified`. Không đạt → giữ `trial`; gán model dự phòng hoặc chuyển phần đó cho người.
3. Kiểm lại hằng tháng cùng mẫu 20 video của kiểm ổn định (mục 7.11). Tụt dưới ngưỡng → `trial`.
4. Critic và J8b dùng đúng model và `prompt_version` đã kiểm kappa của hồ sơ đánh giá (mục 11.7).
5. Tác vụ V2 chưa `qualified` → mọi ảnh của Pipeline B có cờ `g7_review` và qua người duyệt.

---

# 12. Pipeline A – Real Footage + AI Voiceover

**Mục tiêu:** sản xuất video review/showcase bằng footage người thật hoặc sản phẩm thật, không cần người trong video nói. AI đảm nhiệm voiceover, kịch bản, chọn cảnh và dựng.

## 12.1. Các format được hỗ trợ

- `human_review_silent`: người thật thao tác/review nhưng không nói.
- `silent_try_on`: người mẫu thử trang phục, đi lại, xoay người, thay outfit.
- `product_showcase`: cận cảnh và tổng quan sản phẩm.
- `unboxing`: mở hộp và kiểm tra phụ kiện.
- `how_to_demo`: thao tác sử dụng.
- `lifestyle_broll`: sản phẩm trong bối cảnh sử dụng.

## 12.2. Pipeline flow

```text
Creative Blueprint + Product Profile
        │
        ▼
Asset Retrieval (rights-filtered)
        │
        ▼
Visual Director (scene order + shot duration)
        │
        ▼
Script Writer (voiceover follows selected visuals)
        │
        ▼
Claim / Syllable / Duration Validation
        │
        ▼
TTS Generation
        │
        ▼
Forced Alignment (optional if TTS timings are reliable)
        │
        ▼
Clip Fitting + Subtitle + BGM/SFX
        │
        ▼
FFmpeg Render + QA
```

## 12.3. Nguyên tắc hình trước, thoại sau

Visual Director tạo danh sách slot trước:

- Slot đang hiển thị cảnh gì?
- Hành động thực tế là gì?
- Sản phẩm/chi tiết nào đang thấy rõ?
- Thời lượng cảnh có thể sử dụng?
- Claim nào có thể nói dựa trên hình và Product Claims?

Sau đó Writer viết thoại khớp cảnh. Tránh nói “chất vải mềm”, “không nhăn”, “pin dùng cả ngày” nếu footage hoặc nguồn xác thực không chứng minh được.

## 12.4. Audio-driven clip fitting

Với slot có audio duration `D` và clip usable length `L`:

- Nếu `L >= D`: chọn khoảng cắt phù hợp trong clip, tránh cắt mất hành động chính.
- Nếu `0.85D <= L < D`: chỉ tăng/giảm tốc trong ngưỡng chất lượng cấu hình, mặc định không vượt quá khoảng 1.15x trừ khi clip cho phép.
- Nếu `L < 0.85D`: tìm backup clip cùng role tag hoặc chia thoại thành nhiều slot; không kéo clip quá mức để lấp thời gian.
- Khi visual action kết thúc trước thoại, có thể giữ frame/insert detail shot nhưng phải qua QA.

## 12.5. Mapping narration và visual

Mỗi slot phải có:

- `clip_id`.
- `visual_action`.
- `voiceover_vi`.
- `claim_refs`.
- `audio_duration_sec` sau TTS.
- `clip_start_sec`, `clip_end_sec`.
- `alignment_status`.
- `fallback_clip_ids`.

## 12.6. Output

- `edit_plan.json`.
- `voice_master.wav`.
- `word_timestamps.json` (nếu alignment chạy thành công).
- `subtitles.ass`.
- `<genome_id>.mp4`.
- `run_manifest.json`.

---

# 13. Pipeline B – Consistent AI Character

**Mục tiêu:** xây dựng nhân vật AI cố định, có nhận diện và giọng nói nhất quán, rồi sản xuất nhiều video quanh nhân vật đó.

## 13.1. Character consistency

- `character_id` cố định theo channel/series.
- Character Bible lưu nhận diện hình ảnh/voice/personality.
- Lưu reference images và prompt versions.
- Dùng adapter cho image generation/video generation, không khóa kiến trúc vào một vendor.
- Không thay đổi khuôn mặt/giọng tùy tiện giữa các video cùng series.
- Lưu seed, model version, reference asset IDs và generation config.

## 13.2. Pipeline flow

```text
Creative Blueprint + Product Profile + Character Bible
        │
        ▼
Scene/Shot Planner
        │
        ▼
Product Reference Pack + Prompt Builder
        │
        ▼
AI Image/Video Generation
        │
        ▼
Character Consistency Check
        │
        ▼
Product Fidelity / Claim Check
        │
        ▼
Script + Voice Generation
        │
        ▼
Scene Assembly + Subtitle + Audio Mix
        │
        ▼
FFmpeg Render + QA + AI Disclosure Check
```

## 13.3. AI Character Genome

Ngoài gene dùng chung `H/B/P/C/V/E`, Pipeline B có:

- `character_id` – khóa mặc định.
- `scene_id` – bối cảnh.
- `pose_id` – tư thế.
- `wardrobe_id` – trang phục.
- `motion_id` – chuyển động.
- `camera_id` – góc máy/chuyển động camera.
- `render_style_id` – phong cách hình ảnh.

Mutation có thể thay scene, pose, wardrobe, motion và camera; chỉ thay Character Identity khi có experiment riêng.

## 13.4. Product fidelity

- Dùng ảnh reference sản phẩm thật.
- Kiểm tra đúng màu, hình dáng, logo/chi tiết, kích thước tương đối, số lượng và phụ kiện.
- Không tự thêm túi, nút, cổng, chức năng hoặc chi tiết không tồn tại.
- Không tạo kết quả trước/sau hoặc hiệu quả phi thực tế.
- Với thời trang, kiểm tra màu sắc, chất liệu và độ vừa vặn; không để AI làm thay đổi thuộc tính sản phẩm gây hiểu nhầm.
- Cảnh AI minh họa phải được phân biệt với trải nghiệm thật; không dựng nhân vật như người mua thật đã trải nghiệm nếu điều đó không xảy ra (cổng G-5).

### Liên kết với bộ đánh giá

- Mặt hàng T2 = Lý tính: cảnh AI thay cho cảnh sản phẩm thật bị trừ R-3 (0,15). Ưu tiên Pipeline A cho nhóm này.
- Nhân vật AI trông như người thật phải có nhãn AI (G-4).
- Nhân vật nữ xinh đẹp, cuốn hút, sexy vừa phải theo yêu cầu Y2; ranh giới theo cổng G-7 (mục 7.5); thông số khóa trong Character Bible (mục 9.4).
- Thực phẩm bảo vệ sức khỏe: nhân vật AI không được mang hình ảnh, trang phục hoặc danh nghĩa bác sĩ, nhân viên y tế.
- Mẹ và bé: hình ảnh trẻ em do AI tạo theo chính sách nội dung có trẻ vị thành niên của TikTok Shop; sản phẩm thuộc danh mục cấm quảng cáo không được tạo genome.

## 13.5. Disclosure

Mỗi run phải có `aigc_status` và `disclosure_required`. Hệ thống không tự khẳng định nhãn AI luôn luôn bắt buộc hoặc không bắt buộc; quyết định theo chính sách nền tảng hiện hành, loại nội dung và phạm vi áp dụng. Nếu cần nhãn, QA phải chặn xuất bản khi thiếu.

## 13.6. Cost strategy for Pipeline B

- Cache character reference và scene assets có thể tái sử dụng.
- Batch generation theo cùng prompt prefix và cùng character.
- Chỉ tạo lại scene bị lỗi, không tạo lại toàn bộ video.
- Tách preview độ phân giải thấp với final render.
- Dùng image-to-video/scene reuse khi phù hợp và có quyền.
- Lưu model/provider cost cho từng scene.

### Trần chi phí của Pipeline B (v3.4)

Video AI sinh trọn thời lượng vượt xa mục tiêu 5.000đ/video (mục 22.13). Pipeline B vận hành theo thứ tự ưu tiên:

1. **B-ảnh (mặc định):** mỗi sản phẩm tạo một thư viện ảnh nhân vật cầm/dùng sản phẩm từ ảnh tham chiếu sản phẩm (qua QA product fidelity), dùng lại cho nhiều video; mỗi video thêm tối đa 2–3 ảnh mới; chuyển động bằng pan/zoom/chuyển cảnh trong FFmpeg.
2. **B-video ngắn:** chỉ dùng video AI cho đoạn hook tối đa 4 giây, khi chi phí ước tính của genome còn dưới trần.
3. **B-video trọn:** không dùng trong giai đoạn 1–2, trừ khi chuyên gia duyệt ngân sách riêng cho một thử nghiệm.

Chi phí ước tính của mỗi genome tính trước khi gọi model tạo ảnh/video; vượt trần thì hạ xuống bậc rẻ hơn hoặc nhãn `HUY` ở tầng plan.

---

# 14. Shared Audio Engine

`src/stages/audio_engine.py` dùng chung cho hai pipeline.

## 14.1. TTS adapter

Giữ interface chung:

```python
class TTSBackend(Protocol):
    def synthesize(self, text: str, voice_id: str, style: str | None = None) -> str:
        ...
```

Các backend có thể thử nghiệm từ v3.1:

- VieNeu-TTS.
- ZeroTTS.
- Edge TTS làm fallback nếu điều kiện sử dụng phù hợp.
- Backend khác có chất lượng tiếng Việt tốt hơn trong benchmark sau này.

Không hardcode latency/VRAM/quality claim cho model khi chưa benchmark đúng phiên bản.

## 14.2. Voice reference bank

```text
assets/voices/<persona_id>/
    neutral.wav
    hook.wav
    casual_review.wav
    explain.wav
    surprised.wav
    cta.wav
```

- Reference audio phải có quyền sử dụng.
- Dùng cùng speaker reference cho một series nếu cần identity nhất quán.
- Emotion routing chỉ là lựa chọn phong cách; không để emotion làm thay đổi phát âm claim/số liệu.

## 14.3. Vietnamese text normalization

- Chuẩn hóa số, đơn vị, tên thương hiệu, model và ký hiệu.
- Có dictionary override cho sản phẩm/brand khó đọc.
- Bảo toàn ý nghĩa claim và đơn vị đo.
- Tách thoại thành câu/slot có thời lượng hợp lý.

## 14.4. Silence trim và loudness

- Loại khoảng lặng đầu/cuối quá dài nhưng giữ khoảng nghỉ tự nhiên.
- Có thể dùng `silenceremove` với ngưỡng theo profile giọng.
- Chuẩn hóa loudness theo target cấu hình (ví dụ -14 LUFS, true peak -1.5 dBTP là điểm bắt đầu để thử nghiệm).
- Không cắt hơi thở/ngắt câu quá mức khiến giọng máy.

## 14.5. Forced alignment

- WhisperX hoặc aligner tiếng Việt tương đương.
- Alignment chạy trên audio đã sinh, không dựa hoàn toàn vào timestamp dự đoán.
- Không cam kết sai số 50ms cho mọi từ/giọng; đo trên test set tiếng Việt.
- Từ không nhận diện được, số liệu, tên riêng và câu nói chồng lấn cần fallback hoặc review.

## 14.6. SFX timing

SFX gắn theo `anchor_text` hoặc `anchor_token` đã map trong alignment; không dùng mốc cố định toàn video.

Nếu không tìm được anchor:

1. Đặt SFX ở điểm kết thúc slot nếu hợp lý.
2. Hoặc bỏ SFX.
3. Không chèn sai thời điểm chỉ để đảm bảo có hiệu ứng.

---

# 15. Shared Video Renderer – FFmpeg, ASS và Remotion

## 15.1. Default render profile

- Resolution: `1080x1920`.
- Aspect ratio: `9:16`.
- FPS: `30`.
- Pixel format: `yuv420p`.
- Video codec: H.264 (`libx264`) hoặc encoder phù hợp.
- Audio: AAC, stereo nếu nguồn phù hợp.
- Faststart: bật cho MP4 cần phát trực tuyến.

Không upscale nguồn kém chất lượng một cách mù quáng; lưu nguồn resolution và output transform.

## 15.2. Visual normalization

Được phép dùng để nâng chất lượng trình bày:

- Crop/reframe phù hợp 9:16.
- Chỉnh sáng/tương phản/màu ở mức tự nhiên.
- Normalize FPS/SAR/resolution.
- Stabilization khi cần.
- Chuyển cảnh, zoom nhẹ hoặc pan có chủ đích.

Không dùng các biến đổi như hflip, crop ngẫu nhiên, đổi màu hay xóa metadata với mục tiêu né phát hiện nội dung trùng lặp. Không biến footage tham khảo không có quyền thành asset sản xuất.

## 15.3. Subtitle

**ASS là chế độ mặc định** vì tốc độ và chi phí thấp.

- Dùng safe zone theo preset và kiểm tra trực quan trên video.
- 3–5 từ/nhóm chỉ là gợi ý; ngắt theo cụm nghĩa tiếng Việt.
- Có thể highlight active word hoặc phrase.
- Không che sản phẩm, mặt hoặc chi tiết cần chứng minh.
- Preset font/kích thước/margin phải cấu hình theo template.

**Remotion** là tùy chọn cho overlay phức tạp:

- Comment sticker.
- Spec badge.
- CTA pointer.
- Animated subtitle.

Nếu Remotion lỗi hoặc không cài, quay về ASS/FFmpeg.

## 15.4. Audio mix

Các bus:

- Voice: ưu tiên rõ ràng.
- BGM: ducking theo voice.
- SFX: anchor theo alignment.

Dùng FFmpeg `sidechaincompress`, `amix`, `alimiter` hoặc filter tương đương. Thời gian delay của SFX lấy từ timeline thực tế trong `edit_plan`/`word_timestamps`, không hardcode vị trí cho mọi video.

## 15.5. Output package

```text
data/runs/<genome_id>/
    edit_plan.json
    voice_master.wav
    word_timestamps.json
    subtitles.ass
    render_intermediate.mp4
    final.mp4
    run_manifest.json
    qa_report.json
    logs/
```

---

# 16. QA Gates, Rights Guard, Policy Guard và Fallback

## 16.1. Discovery QA

- Video ID/URL chuẩn hóa được.
- Source/provider và observed time có mặt.
- Metric gốc không bị tự điền.
- Dedup không xóa mất source provenance.
- Relevance class có confidence.
- Mọi video Top Trend có ≥ 2 lần đo; không video `REPOST` nào trong Top Trend.
- Tổng credit ghi nhận khớp số dư nguồn trước/sau run (lệch ≤ 2 credit).
- `run_manifest` và `cost_report` hợp lệ theo schema.

### Evaluation QA

- Mọi `video_eval` có `profile_id`, `profile_version`, `profile_status`.
- Mọi điểm khác `null` có `evidence` (mốc giây + mô tả diễn giải); không chứa nguyên văn lời thoại nguồn.
- Video trượt cổng không có nhãn `MAU_HOC`, `CHUA_PHAN_PHOI` hoặc `DANG`.
- `cqi_advisory = false` chỉ khi hồ sơ ở trạng thái `production`; nhãn `THANG_NGOAI_NOI_DUNG` khi CQI tư vấn phải có `non_content_cause`.
- Phiếu có `cqi_completeness < 0,7` hoặc thuộc T4 = Đặc biệt có `reviewed_by`.
- Trọng số trong hồ sơ nằm trong [0,5; 5]; α theo quy tắc mục 7.7.

## 16.2. Blueprint QA

- Có source video IDs.
- Không chép nguyên văn transcript nguồn.
- Hook/body/CTA được phân tách hợp lý.
- Blueprint mô tả hành động/visual sequence rõ.
- Claim được tách khỏi creative pattern.
- Mọi video nguồn có `eval_label` cho phép theo mục 8.5; `source_eval` và `target_criteria` có đủ.
- Không claim nào trong `claims_excluded` xuất hiện trong phần mô tả body/CTA.

## 16.3. Pre-generation QA

- Product profile tồn tại.
- Claim quan trọng có nguồn.
- Candidate asset đúng pipeline và có rights status hợp lệ.
- Blueprint phù hợp sản phẩm/format.
- Genome không chứa tổ hợp gene không tương thích.

## 16.4. Pre-render QA

Chặn render khi:

- Thiếu file asset hoặc file hỏng.
- Clip ID không tồn tại hoặc không được phép dùng.
- Product claim không có nguồn/đã hết hạn/đang tranh chấp.
- Visual plan không thể hiện được điều lời thoại nói.
- Hai slot trùng lặp không có chủ đích.
- Audio duration vượt khả năng footage mà không có fallback hợp lệ.
- Video duration ngoài range campaign được cấu hình.
- Audio câm/lỗi hoặc peak vượt ngưỡng.
- Policy/rights guard báo `block`.
- Pipeline B không đạt character/product fidelity tối thiểu.
- Nhãn trước đăng ở tầng plan là `HUY` (mục 7.10).
- Chi phí ước tính của genome vượt trần chi phí/video (mục 22.13) sau khi đã hạ bậc.
- Asset hình hoặc tiếng có nguồn là video tham khảo `reference_only`.
- Edit plan tham chiếu file trong `data/reference_cache/`.

## 16.5. Post-render QA

Dùng FFprobe và frame/audio inspection:

- Resolution/FPS/codec đúng.
- Không có black frame ngoài chủ đích.
- Không có audio clipping/câm.
- Subtitle không vượt safe zone.
- Không có scene rỗng/đứng hình bất thường.
- Thoại và visual không mâu thuẫn.
- Product appearance đúng reference.
- Manifest đầy đủ.
- Kiểm tra chống chép với video gốc (mục 17.6) chạy ngay sau render, trước khi vào hàng chờ.

## 16.6. Human approval

Các trường hợp bắt buộc review:

- Claim nhạy cảm hoặc không đủ evidence.
- Asset quyền sử dụng chưa rõ.
- AI character hoặc hình ảnh sản phẩm có dấu hiệu biến dạng.
- Nội dung có thể gây hiểu lầm.
- Policy checker trả `review_required`.
- Mọi video của mặt hàng thực phẩm bảo vệ sức khỏe và mẹ & bé (T4 = Đặc biệt), không tự động hóa khâu phê duyệt.
- Phiếu chấm có `cqi_completeness < 0,7`.
- Video có cờ `g7_review` (nghi vi phạm G-7) từ bộ chấm.

**Duyệt theo mẫu cho các trường hợp còn lại** (thay quy tắc duyệt 100% video hồ sơ `preset` của v3.3):

| Đối tượng | Cách duyệt |
|---|---|
| Blueprint | Duyệt 100% trước khi sinh video |
| Video đầu tiên của mỗi blueprint | Duyệt 100% |
| Các video còn lại của blueprint | Duyệt ngẫu nhiên 10% **[GĐ] G15**; một video bị loại thì duyệt toàn bộ video còn lại của blueprint đó |
| Video của pilot gửi chuyên gia | Chuyên gia xem nội dung mẫu trước khi cấp kênh (48:31) |

Người duyệt ghi `approved_by`; video chưa duyệt khi bắt buộc không vào hàng chờ đăng.

## 16.7. Fallback

| Lỗi | Fallback |
|---|---|
| Discovery provider lỗi | Chuyển provider khác hoặc manual URL import |
| Thiếu metric snapshot | Giữ video với confidence thấp, không tính velocity |
| VLM tagging lỗi | Retry low-resolution/contact sheet hoặc gắn `review_required` |
| ASR lỗi | Dùng backend khác hoặc bỏ transcript nếu không cần |
| TTS primary lỗi | Fallback backend đã benchmark |
| Forced alignment lỗi | Dùng sentence-level timing hoặc bỏ SFX word-level |
| Remotion lỗi | ASS + FFmpeg |
| Clip quá ngắn | Chọn backup clip/đổi slot/chia thoại |
| AI scene lỗi | Retry từng scene, dùng reference asset khác hoặc loại genome |
| Policy claim không xác minh | Sửa lời hoặc block candidate |
| Nguồn D1 lỗi | Thử lại tối đa 2 lần với backoff → nguồn D1 thay thế → chỉ D5, run `degraded` |
| D1 không trả lời thoại | J8a phân tích metadata + ảnh, `confidence ≤ 0,5`; tiêu chí cần lời thoại để `null` |
| Danh mục chưa có hồ sơ đánh giá | Hồ sơ mẫu gần nhất, `profile_status = preset`, bắt buộc người duyệt trước khi đăng |
| Kappa LLM–người < 0,5 ở lần kiểm hằng tháng | Tiêu chí đó chuyển về người chấm đến khi sửa xong prompt |
| Vượt ngân sách credit ngày | Hạ cấp run theo mục 22.12 |

---

# 17. Module 9 – Publishing & Channel Manager

**Mục tiêu:** đưa video đã duyệt lên đúng kênh gắn giỏ, đúng ngành, trong hạn mức, qua đường đăng hợp lệ; ghi lại `video_id` sau đăng để nối với số liệu GMV Max. Đáp ứng Y1, Y5, Y7, Y9 (nhiều shop).

## 17.1. Phạm vi

- Trong phạm vi: quản lý shop, kênh, tài khoản quảng cáo; phân bổ video cho kênh; kiểm tra trùng lặp; hàng chờ và lịch đăng; gói đăng; ghi nhận sau đăng; nhập kết quả.
- Ngoài phạm vi: thao tác giả lập trên app hoặc web TikTok; tạo kênh; chạy và chỉnh quảng cáo GMV Max (giai đoạn 3, mục 26).

## 17.2. Thực thể

| Thực thể | Trường chính | Ghi chú |
|---|---|---|
| `shop` | `shop_id`, tên, chủ sở hữu, danh mục chính, trạng thái | Chủ có nhiều shop (Y9); m, ROI mục tiêu và hiệu chỉnh tính theo shop × danh mục |
| `channel` | `channel_id`, `shop_id` hoặc chủ kênh, handle, ngành chính (`category_id` cấp 1–2), `cart_enabled`, `daily_post_cap`, `post_window` (khung giờ), `posting_route`, trạng thái, cảnh cáo vi phạm | Kênh do chuyên gia cấp; chỉ kênh `cart_enabled = true` nhận video |
| `ad_account` | `ad_account_id`, `shop_id`, quyền đọc báo cáo (D4) | Giai đoạn 1–2 chỉ đọc báo cáo |
| `publish_item` | `publish_id`, `production_run_id`, `channel_id`, `product_id`, trạng thái, `scheduled_at`, `posted_at`, `tiktok_video_id`, `aigc_label`, `posted_by` | Một video đăng trên đúng một kênh |

## 17.3. Quy tắc khớp kênh – sản phẩm

1. Video chỉ được xếp vào kênh có ngành chính trùng ngành (cấp 1, hoặc cấp 2 nếu kênh khai báo cấp 2) của sản phẩm.
2. Kênh không đăng video khác ngành và không đăng video không gắn giỏ (Y7).
3. Một sản phẩm thuộc T4 = Đặc biệt chỉ đăng trên kênh được đánh dấu cho ngành đó.
4. Kênh có cảnh cáo vi phạm chưa xử lý thì dừng nhận video mới.

## 17.4. Đường đăng hợp lệ

| Đường | Khi dùng | Ghi chú |
|---|---|---|
| **P1 – Gói đăng + người đăng (mặc định)** | Mọi giai đoạn | Hệ thống xuất gói đăng; người vận hành đăng trong app TikTok/TikTok Studio, gắn sản phẩm vào giỏ, bật nhãn AI khi cần, rồi nhập `tiktok_video_id` |
| P2 – Công cụ lập lịch bên thứ ba đã được TikTok duyệt | Khi xác minh công cụ gắn được sản phẩm TikTok Shop VN **[GĐ] G19** | Người vận hành kết nối kênh vào công cụ; hệ thống chỉ đẩy gói đăng |
| Không dùng – Tự xây ứng dụng Direct Post API | — | Client chưa qua kiểm duyệt chỉ đăng được ở chế độ riêng tư và tối đa 5 người dùng/24 giờ; hướng dẫn của TikTok yêu cầu ứng dụng phục vụ người dùng rộng rãi, không chấp nhận công cụ chỉ đăng lên tài khoản do nhóm tự quản lý [29] |
| Không dùng – Giả lập thao tác trên app/web | — | Mục 1.4 |

Yêu cầu "sản xuất xong tự đẩy lên kênh" (Y5) được đáp ứng đến bước gói đăng sẵn sàng; thao tác đăng và gắn giỏ do người làm qua P1 cho tới khi P2 được xác minh.

## 17.5. Hàng chờ, hạn mức và lịch đăng

- **Hạn mức mỗi kênh:** `daily_post_cap` mặc định 10 video/ngày, trần cứng 15 video/ngày. Trần này lấy theo giới hạn đăng của Direct Post API (khoảng 15 bài/ngày/tài khoản [29]) và áp cho mọi đường đăng để giảm rủi ro bị coi là spam **[GĐ] G20**.
- **Giãn cách:** không đăng 2 video của cùng một video gốc liên tiếp; khoảng cách tối thiểu giữa 2 bài trên một kênh cấu hình (mặc định 30 phút **[GĐ] G20**).
- **Thứ tự ưu tiên:** sản phẩm theo kế hoạch → blueprint có CQI cao hơn → video đầu tiên của mỗi blueprint trước.
- **Quy mô giai đoạn 2:** 100 video/ngày cần ≥ 10 kênh đúng ngành ở hạn mức mặc định.

## 17.6. Kiểm tra trùng lặp trước khi đăng

Mục đích: đáp ứng yêu cầu "không trùng lặp" (Y2) và cổng G-1. Đây không phải biến đổi để né hệ thống phát hiện; video bị chặn phải được làm lại khác thật sự, không được làm mờ, lật, đổi màu để lọt qua.

| Phép so | Cách đo | Chặn khi |
|---|---|---|
| Video mới với video gốc | Mọi asset có nguồn `reference_only` | Có bất kỳ asset nào (chặn cứng) |
| Video mới với video gốc | Độ giống lời thoại (embedding) giữa lời video mới và `transcript_text` của video gốc | ≥ 0,85 **[GĐ] G20** |
| Video mới với video gốc | Mã băm khung hình (pHash) của video mới so với `frame_phashes_json` của video gốc | Có ≥ 1 khung hình trùng mã băm (khoảng cách Hamming ≤ 4, cấu hình được) **[GĐ] G31** |
| Video mới với video đã đăng của mình (cùng sản phẩm) | Hash ảnh trung bình của khung hình + độ giống lời thoại | Cả hai vượt ngưỡng cấu hình **[GĐ] G20** |
| Trên cùng một kênh | Số video từ cùng một video gốc | > 2 video trong 7 ngày |

Video bị chặn quay lại Evolution để tạo biến thể khác (mutation L2 trở lên), không đổi kênh để lách.

## 17.7. Gói đăng

```json
{
  "publish_id": "",
  "production_run_id": "",
  "channel_id": "",
  "product_id": "",
  "product_url": "",
  "video_file": "final.mp4",
  "caption": "do Writer viết, người đăng sửa được",
  "hashtags": [],
  "aigc_label_required": true,
  "music_source": "commercial_music_library",
  "scheduled_at": "",
  "checklist": ["gắn đúng sản phẩm vào giỏ", "bật nhãn AI nếu aigc_label_required", "kiểm tra caption không có claim ngoài claim_ref"],
  "approved_by": "",
  "status": "queued | posted | failed | withdrawn",
  "tiktok_video_id": null,
  "posted_at": null,
  "posted_by": null
}
```

## 17.8. Sau khi đăng

1. Người đăng nhập `tiktok_video_id`; hệ thống kiểm tra video có trên kênh và có gắn sản phẩm (qua D3 Shop Creative Hub hoặc kiểm tra tay).
2. Nối `tiktok_video_id` ↔ `production_run_id` ↔ `genome_id` ↔ `seed_blueprint_ids` ↔ `source_video_ids`.
3. Nhập số liệu hằng ngày từ D4 (chi tiêu, đơn, GMV, chi phí/đơn, tỷ lệ xem 2s/6s) và D3; gắn nhãn kết quả theo mục 7.10.
4. Video bị nền tảng gỡ hoặc hạn chế: ghi lý do vào kênh và vào `performance_metrics.policy_status`; đưa genome tương ứng vào tập lỗi của QA.

---

# 18. Database Design – SQLite

SQLite phù hợp cho MVP/single-user batch. Khi chạy nhiều worker đồng thời hoặc cần queue distributed, có thể chuyển sang PostgreSQL mà không đổi data contract chính.

## 18.1. Các bảng chính

```sql
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS products (
    product_id          TEXT PRIMARY KEY,
    sku_code            TEXT NOT NULL,
    product_name        TEXT NOT NULL,
    brand               TEXT,
    category_path_json  TEXT,
    source_url          TEXT,
    product_profile_json TEXT NOT NULL,
    constraints_json    TEXT,
    region              TEXT DEFAULT 'VN',
    created_at          DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at          DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS product_claims (
    claim_id            TEXT PRIMARY KEY,
    product_id          TEXT NOT NULL REFERENCES products(product_id),
    claim_type          TEXT NOT NULL,
    claim_value         TEXT NOT NULL,
    source_url          TEXT,
    evidence_path       TEXT,
    verification_status TEXT NOT NULL,
    verified_at         DATETIME,
    expires_at          DATETIME,
    notes               TEXT
);

CREATE TABLE IF NOT EXISTS search_queries (
    query_id            TEXT PRIMARY KEY,
    product_id          TEXT NOT NULL REFERENCES products(product_id),
    query_text          TEXT NOT NULL,
    query_group         TEXT NOT NULL,
    region              TEXT,
    language            TEXT,
    intent              TEXT,
    provider_name       TEXT,
    result_count        INTEGER,
    unique_result_count INTEGER,
    precision_estimate  REAL,
    created_at          DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS discovered_videos (
    video_id             TEXT PRIMARY KEY,
    canonical_url        TEXT NOT NULL,
    provider_name        TEXT,
    creator_id           TEXT,
    creator_name         TEXT,
    follower_count       INTEGER,
    caption              TEXT,
    hashtags_json        TEXT,
    mentioned_products_json TEXT,
    product_ids_json     TEXT,
    category_id          TEXT,
    category_level       INTEGER,
    sound_id             TEXT,
    duration_sec         REAL,
    posted_at            DATETIME,
    region               TEXT,
    language             TEXT,
    source_paths_json    TEXT,
    relevance_class      TEXT,
    relevance_score      REAL,
    trend_score          REAL,               -- thay viral_score của v3.2; giá trị của run gần nhất
    trend_label          TEXT,
    creative_transfer_score REAL,
    data_confidence      REAL,
    eval_label           TEXT,               -- nhãn theo phiên bản hồ sơ mới nhất
    cqi                  REAL,
    profile_version      TEXT,
    access_status        TEXT,
    media_rights_status  TEXT DEFAULT 'reference_only',
    download_status      TEXT DEFAULT 'none'
                         CHECK (download_status IN ('none','fetched','blocked','failed','deleted')),
    media_sha256         TEXT,
    media_fetched_at     DATETIME,
    media_deleted_at     DATETIME,
    transcript_text      TEXT,               -- lời thoại nguyên văn có mốc giây (S1); chỉ cho J3 và mục 17.6
    frame_phashes_json   TEXT,               -- mã băm khung hình; chỉ cho J3 và mục 17.6
    is_ad                INTEGER,
    is_brand_official    INTEGER DEFAULT 0,
    source_updated_at    DATETIME,
    duplicate_cluster_id TEXT,
    is_original          INTEGER DEFAULT 1,
    bao_hoa              INTEGER DEFAULT 0,
    first_seen_at        DATETIME DEFAULT CURRENT_TIMESTAMP,
    last_seen_at         DATETIME
);

CREATE TABLE IF NOT EXISTS video_search_hits (
    search_hit_id        TEXT PRIMARY KEY,
    query_id             TEXT NOT NULL REFERENCES search_queries(query_id),
    video_id             TEXT NOT NULL REFERENCES discovered_videos(video_id),
    provider_rank        INTEGER,
    provider_name        TEXT,
    discovered_at        DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(query_id, video_id)
);

CREATE TABLE IF NOT EXISTS video_metric_snapshots (
    snapshot_id          TEXT PRIMARY KEY,
    video_id             TEXT NOT NULL REFERENCES discovered_videos(video_id),
    observed_at          DATETIME NOT NULL,
    discovery_run_id     TEXT,
    window_days          INTEGER,
    gmv                  REAL,
    orders               INTEGER,
    views                INTEGER,
    likes                INTEGER,
    comments             INTEGER,
    shares               INTEGER,
    saves                INTEGER,
    followers            INTEGER,
    ad_flag              INTEGER,
    ad_gmv               REAL,
    provider_name        TEXT,
    call_type            TEXT,               -- rank | list | detail
    raw_payload_path     TEXT
);

CREATE TABLE IF NOT EXISTS video_analyses (
    analysis_id          TEXT PRIMARY KEY,
    video_id             TEXT NOT NULL REFERENCES discovered_videos(video_id),
    transcript_path      TEXT,
    storyboard_path      TEXT,
    viral_formula_path   TEXT,
    analysis_json        TEXT NOT NULL,
    model_ref            TEXT,
    model_version        TEXT,
    confidence           REAL,
    created_at           DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS creative_blueprints (
    blueprint_id         TEXT PRIMARY KEY,
    product_id           TEXT REFERENCES products(product_id),
    format_family        TEXT NOT NULL,
    recommended_pipeline TEXT,
    source_video_ids_json TEXT NOT NULL,
    category_id         TEXT,
    source_eval_json    TEXT,                -- eval_label, cqi, profile_version của từng video nguồn
    profile_status      TEXT,                -- preset | calibrated | production
    exploration         INTEGER DEFAULT 0,
    paid_reference      INTEGER DEFAULT 0,
    blueprint_mode      TEXT DEFAULT 'synthesized',   -- one_to_one | synthesized
    blueprint_json      TEXT NOT NULL,
    quality_score       REAL,
    actual_performance_score REAL,
    version             INTEGER DEFAULT 1,
    created_at          DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS media_assets (
    asset_id             TEXT PRIMARY KEY,
    product_id           TEXT REFERENCES products(product_id),
    asset_type           TEXT NOT NULL,
    file_path            TEXT,
    source_url           TEXT,
    source_type          TEXT,
    owner                TEXT,
    license_type         TEXT,
    permission_reference TEXT,
    allowed_usage_json   TEXT,
    rights_status        TEXT NOT NULL,      -- owned | licensed | shop_owned | reference_only | permission_pending | restricted
    shop_id              TEXT,
    metadata_json        TEXT,
    created_at           DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS clips (
    clip_id              TEXT PRIMARY KEY,
    asset_id             TEXT NOT NULL REFERENCES media_assets(asset_id),
    product_id           TEXT REFERENCES products(product_id),
    file_path            TEXT NOT NULL,
    start_ms             INTEGER NOT NULL,
    end_ms               INTEGER NOT NULL,
    duration_sec         REAL NOT NULL,
    width                INTEGER,
    height               INTEGER,
    fps                  REAL,
    action_vi            TEXT,
    shot_type            TEXT,
    role_tags_json       TEXT,
    objects_json         TEXT,
    visual_energy        TEXT,
    blur_score           REAL,
    focus_region_json    TEXT,
    has_clear_logo       INTEGER DEFAULT 0,
    has_text_on_screen   INTEGER DEFAULT 0,
    has_human_face       INTEGER DEFAULT 0,
    audio_policy         TEXT DEFAULT 'mute_original',
    tag_confidence       REAL,
    embedding_blob       BLOB,
    usage_count          INTEGER DEFAULT 0,
    last_used_at         DATETIME,
    review_status        TEXT DEFAULT 'pending',
    is_active            INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS characters (
    character_id         TEXT PRIMARY KEY,
    character_name       TEXT NOT NULL,
    character_bible_json TEXT NOT NULL,
    reference_assets_json TEXT NOT NULL,
    voice_profile_json   TEXT,
    identity_version     INTEGER DEFAULT 1,
    rights_status        TEXT NOT NULL,
    created_at           DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS creative_genomes (
    genome_id            TEXT PRIMARY KEY,
    product_id           TEXT NOT NULL REFERENCES products(product_id),
    pipeline_type        TEXT NOT NULL,
    generation           INTEGER NOT NULL,
    genome_hash          TEXT,
    parent_ids_json      TEXT,
    seed_blueprint_ids_json TEXT,
    genes_json           TEXT NOT NULL,
    mutation_history_json TEXT,
    operation            TEXT NOT NULL,
    fitness_pre          REAL,
    fitness_actual       REAL,
    fitness_vector_json  TEXT,
    status               TEXT NOT NULL,
    created_at           DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS evolution_events (
    event_id             TEXT PRIMARY KEY,
    product_id           TEXT NOT NULL REFERENCES products(product_id),
    generation           INTEGER NOT NULL,
    source_genome_ids_json TEXT NOT NULL,
    operation            TEXT NOT NULL,
    parameters_json      TEXT,
    child_genome_id      TEXT REFERENCES creative_genomes(genome_id),
    result_status        TEXT,
    created_at           DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS production_runs (
    run_id               TEXT PRIMARY KEY,
    genome_id            TEXT NOT NULL REFERENCES creative_genomes(genome_id),
    variant_code         TEXT UNIQUE NOT NULL,
    product_id           TEXT NOT NULL REFERENCES products(product_id),
    parent_run_id        TEXT,
    edit_plan_path       TEXT,
    output_mp4_path      TEXT,
    manifest_path        TEXT,
    total_duration_sec   REAL,
    critic_score         REAL,
    cqi                  REAL,
    technical_score      REAL,
    profile_id           TEXT,
    profile_version      TEXT,
    pre_publish_label    TEXT,               -- DANG | SUA | HUY
    repair_rounds        INTEGER DEFAULT 0,
    approved_by          TEXT,
    qa_status            TEXT,
    render_status        TEXT,
    created_at           DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS performance_metrics (
    metric_id            TEXT PRIMARY KEY,
    run_id               TEXT NOT NULL REFERENCES production_runs(run_id),
    observed_at          DATETIME NOT NULL,
    account_id           TEXT,
    posted_at            DATETIME,
    impressions          INTEGER,
    views                INTEGER,
    retention_2s_pct     REAL,
    retention_3s_pct     REAL,
    retention_6s_pct     REAL,
    avg_watch_sec        REAL,
    completion_pct       REAL,
    likes                INTEGER,
    comments             INTEGER,
    shares               INTEGER,
    saves                INTEGER,
    product_clicks       INTEGER,
    ctr_pct              REAL,
    orders               INTEGER,
    conversion_pct       REAL,
    gmv                  REAL,
    commission           REAL,
    policy_status        TEXT,
    data_source          TEXT,
    distribution_type    TEXT,
    paid_spend           REAL,
    tiktok_video_id      TEXT,
    campaign_cpo_avg     REAL,               -- m: tổng chi ÷ tổng đơn của chiến dịch trong cửa sổ
    cost_per_order       REAL,
    roi                  REAL,
    result_label         TEXT,               -- CHUA_DU_DU_LIEU | KHONG_CAN | TOT_CHUYEN_DOI | TOT_CHU_Y | TRUNG_BINH | KEM
    sale_event           INTEGER DEFAULT 0,
    learning_excluded    INTEGER DEFAULT 0,
    metric_context_json  TEXT,
    notes                TEXT
);

CREATE TABLE IF NOT EXISTS experiments (
    experiment_id        TEXT PRIMARY KEY,
    product_id           TEXT NOT NULL REFERENCES products(product_id),
    hypothesis           TEXT NOT NULL,
    variable_under_test  TEXT NOT NULL,
    control_genome_id    TEXT,
    status               TEXT NOT NULL,
    start_at             DATETIME,
    end_at               DATETIME,
    context_json         TEXT
);

-- Bảng bổ sung v3.3: Discovery & Evaluation

CREATE TABLE IF NOT EXISTS eval_profiles (
    profile_id           TEXT NOT NULL,
    version              TEXT NOT NULL,
    category_id          TEXT,
    preset               TEXT NOT NULL,
    status               TEXT NOT NULL,      -- preset | calibrated | production | retired
    axes_json            TEXT NOT NULL,
    alpha                REAL NOT NULL,
    cqi_threshold        REAL NOT NULL,
    gates_json           TEXT NOT NULL,
    criteria_json        TEXT NOT NULL,
    deductions_json      TEXT NOT NULL,
    asl_percentiles_json TEXT,
    calibration_json     TEXT,
    model_ref            TEXT,
    prompt_version       TEXT,
    change_note          TEXT,
    created_at           DATETIME DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (profile_id, version)
);

CREATE TABLE IF NOT EXISTS category_profiles (
    category_id          TEXT PRIMARY KEY,
    category_level       INTEGER NOT NULL,
    nhip                 TEXT NOT NULL,      -- nhanh | vua | cham
    w_days               INTEGER NOT NULL,
    refresh_hours        INTEGER NOT NULL,
    metric_chinh         TEXT NOT NULL,      -- ORD | GMV
    axes_json            TEXT NOT NULL,      -- T1..T4; T5 theo sản phẩm
    ads_json             TEXT,               -- roi_target, cpo_cut_multiplier, cut_bottom_pct, top_n_by_spend, eval_windows_days, khong_can_days
    eval_profile_id      TEXT,
    eval_profile_status  TEXT,
    t_peak_days          REAL,
    event_window         INTEGER DEFAULT 0,
    updated_at           DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS discovery_runs (
    discovery_run_id     TEXT PRIMARY KEY,
    mode                 TEXT NOT NULL,      -- A | B
    status               TEXT NOT NULL,
    started_at           DATETIME,
    ended_at             DATETIME,
    targets_json         TEXT NOT NULL,
    configs_hash         TEXT,
    scoring_version      TEXT,
    eval_profile_versions_json TEXT,
    model_ref            TEXT,
    sources_json         TEXT,
    counts_json          TEXT,
    degraded             INTEGER DEFAULT 0,
    warnings_json        TEXT
);

CREATE TABLE IF NOT EXISTS trend_scores (
    discovery_run_id     TEXT NOT NULL REFERENCES discovery_runs(discovery_run_id),
    video_id             TEXT NOT NULL REFERENCES discovered_videos(video_id),
    cohort_key           TEXT NOT NULL,
    gpm                  REAL,
    vel_g                REAL,
    vel_o                REAL,
    vel_v                REAL,
    acc_g                REAL,
    acc_v                REAL,
    share_cat            REAL,
    eng                  REAL,
    reach                REAL,
    ad_share             REAL,
    s_sales              REAL,
    s_momentum           REAL,
    s_conf               REAL,
    trend_score          REAL,
    trend_pct            REAL,
    score_completeness   REAL,
    n_lan_do             INTEGER,
    trend_label          TEXT,
    list_membership_json TEXT,               -- top_trend | paid_trend | hook | watch | control
    conf_flag            TEXT,
    PRIMARY KEY (discovery_run_id, video_id)
);

CREATE TABLE IF NOT EXISTS video_features (
    video_id             TEXT NOT NULL REFERENCES discovered_videos(video_id),
    schema_version       TEXT NOT NULL,
    sample_role          TEXT NOT NULL,      -- top_trend | paid_trend | hook | control | product_lookup
    features_json        TEXT NOT NULL,
    d1_raw_path          TEXT,
    confidence           REAL,
    model_ref            TEXT,
    created_at           DATETIME DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (video_id, schema_version)
);

CREATE TABLE IF NOT EXISTS video_evals (
    eval_id              TEXT PRIMARY KEY,
    subject_type         TEXT NOT NULL,      -- scraped | own
    video_id             TEXT REFERENCES discovered_videos(video_id),
    genome_id            TEXT REFERENCES creative_genomes(genome_id),
    production_run_id    TEXT REFERENCES production_runs(run_id),
    profile_id           TEXT NOT NULL,
    profile_version      TEXT NOT NULL,
    profile_status       TEXT NOT NULL,
    gates_json           TEXT NOT NULL,
    gates_failed_json    TEXT,
    scores_json          TEXT NOT NULL,
    score_a              REAL,
    score_c              REAL,
    deductions_json      TEXT,
    cqi                  REAL,
    cqi_completeness     REAL,
    cqi_advisory         INTEGER DEFAULT 1,
    non_content_cause    TEXT,
    trend_score          REAL,
    trend_pct            REAL,
    eval_label           TEXT NOT NULL,
    paid_reference       INTEGER DEFAULT 0,
    reviewed_by          TEXT,
    scored_at            DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (profile_id, profile_version) REFERENCES eval_profiles(profile_id, version),
    CHECK ((subject_type = 'scraped' AND video_id IS NOT NULL)
        OR (subject_type = 'own' AND genome_id IS NOT NULL))
);

CREATE TABLE IF NOT EXISTS cost_reports (
    discovery_run_id     TEXT PRIMARY KEY REFERENCES discovery_runs(discovery_run_id),
    period_from          DATETIME,
    period_to            DATETIME,
    fx_json              TEXT,
    plan_json            TEXT,
    credits_json         TEXT NOT NULL,
    llm_json             TEXT,
    usd_total            REAL,
    vnd_total            REAL,
    unit_cost_json       TEXT,
    manual_minutes_json  TEXT,
    budget_json          TEXT
);

CREATE TABLE IF NOT EXISTS shops (
    shop_id              TEXT PRIMARY KEY,
    shop_name            TEXT NOT NULL,
    owner                TEXT,
    main_category_id     TEXT,
    status               TEXT NOT NULL DEFAULT 'active',
    created_at           DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS channels (
    channel_id           TEXT PRIMARY KEY,
    shop_id              TEXT REFERENCES shops(shop_id),
    handle               TEXT NOT NULL,
    main_category_id     TEXT NOT NULL,
    category_level       INTEGER NOT NULL DEFAULT 1,
    cart_enabled         INTEGER NOT NULL DEFAULT 0,
    special_category_ok  INTEGER NOT NULL DEFAULT 0,   -- được đăng ngành T4 = Đặc biệt
    daily_post_cap       INTEGER NOT NULL DEFAULT 10 CHECK (daily_post_cap BETWEEN 1 AND 15),
    min_gap_minutes      INTEGER NOT NULL DEFAULT 30,
    post_window          TEXT,
    posting_route        TEXT NOT NULL DEFAULT 'P1',   -- P1 | P2
    status               TEXT NOT NULL DEFAULT 'active', -- active | paused | warned
    warnings_json        TEXT,
    created_at           DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS ad_accounts (
    ad_account_id        TEXT PRIMARY KEY,
    shop_id              TEXT NOT NULL REFERENCES shops(shop_id),
    report_access        INTEGER NOT NULL DEFAULT 0,
    created_at           DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS publish_items (
    publish_id           TEXT PRIMARY KEY,
    production_run_id    TEXT NOT NULL REFERENCES production_runs(run_id),
    channel_id           TEXT NOT NULL REFERENCES channels(channel_id),
    product_id           TEXT NOT NULL REFERENCES products(product_id),
    status               TEXT NOT NULL,      -- queued | posted | failed | withdrawn | blocked_duplicate
    scheduled_at         DATETIME,
    posted_at            DATETIME,
    tiktok_video_id      TEXT,
    aigc_label_required  INTEGER NOT NULL DEFAULT 0,
    duplicate_check_json TEXT,
    approved_by          TEXT,
    posted_by            TEXT,
    UNIQUE (production_run_id)
);

CREATE TABLE IF NOT EXISTS calibration_runs (
    calibration_id       TEXT PRIMARY KEY,
    category_id          TEXT NOT NULL,
    period               TEXT NOT NULL,      -- yyyymm
    n_own_videos         INTEGER,
    hit_rate_by_label_json TEXT,
    auc_reference        REAL,
    auc_own              REAL,
    kappa_json           TEXT,
    trend_scoring_version_before TEXT,
    trend_scoring_version_after  TEXT,
    profile_version_before TEXT,
    profile_version_after  TEXT,
    source_gap_json      TEXT,               -- lệch GMV D1 so với D3
    created_at           DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS model_calls (
    call_id              TEXT PRIMARY KEY,
    task_id              TEXT NOT NULL,      -- L1..L10, V1..V3, E1, S1 (mục 11.9)
    model_ref            TEXT NOT NULL,      -- <provider>/<model>@<digest>
    prompt_version       TEXT,
    input_hash           TEXT NOT NULL,
    subject_ref          TEXT,               -- video_id | genome_id | run_id
    attempt              INTEGER NOT NULL DEFAULT 1,
    is_fallback          INTEGER NOT NULL DEFAULT 0,
    status               TEXT NOT NULL,      -- ok | repaired | failed | context_overflow | timeout
    tokens_in            INTEGER,
    tokens_out           INTEGER,
    latency_ms           INTEGER,
    cost_usd             REAL DEFAULT 0,
    error                TEXT,
    created_at           DATETIME DEFAULT CURRENT_TIMESTAMP,
    CHECK (status IN ('ok', 'repaired', 'failed', 'context_overflow', 'timeout'))
);

CREATE TABLE IF NOT EXISTS model_qualifications (
    qualification_id     TEXT PRIMARY KEY,
    task_id              TEXT NOT NULL,
    model_key            TEXT NOT NULL,      -- khóa trong configs/models.yaml
    model_ref            TEXT NOT NULL,
    prompt_version       TEXT NOT NULL,
    golden_set           TEXT NOT NULL,      -- tests/golden/<task_id>/
    metrics_json         TEXT NOT NULL,
    passed               INTEGER NOT NULL,
    approved_by          TEXT,
    created_at           DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_queries_product ON search_queries(product_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_videos_relevance ON discovered_videos(relevance_class, relevance_score DESC);
CREATE INDEX IF NOT EXISTS idx_search_hits_query ON video_search_hits(query_id);
CREATE INDEX IF NOT EXISTS idx_search_hits_video ON video_search_hits(video_id);
CREATE INDEX IF NOT EXISTS idx_snapshots_video_time ON video_metric_snapshots(video_id, observed_at DESC);
CREATE INDEX IF NOT EXISTS idx_clips_product_usage ON clips(product_id, is_active, usage_count);
CREATE INDEX IF NOT EXISTS idx_genomes_product_generation ON creative_genomes(product_id, generation);
CREATE INDEX IF NOT EXISTS idx_runs_genome ON production_runs(genome_id);
CREATE INDEX IF NOT EXISTS idx_metrics_run_time ON performance_metrics(run_id, observed_at DESC);
CREATE INDEX IF NOT EXISTS idx_videos_category_trend ON discovered_videos(category_id, trend_score DESC);
CREATE INDEX IF NOT EXISTS idx_trend_scores_video ON trend_scores(video_id);
CREATE INDEX IF NOT EXISTS idx_trend_scores_label ON trend_scores(discovery_run_id, trend_label);
CREATE INDEX IF NOT EXISTS idx_video_evals_video ON video_evals(video_id, profile_version);
CREATE INDEX IF NOT EXISTS idx_video_evals_genome ON video_evals(genome_id);
CREATE INDEX IF NOT EXISTS idx_video_evals_label ON video_evals(profile_id, eval_label);
CREATE INDEX IF NOT EXISTS idx_eval_profiles_category ON eval_profiles(category_id, status);
CREATE INDEX IF NOT EXISTS idx_channels_category ON channels(main_category_id, status);
CREATE INDEX IF NOT EXISTS idx_publish_channel_day ON publish_items(channel_id, scheduled_at);
CREATE INDEX IF NOT EXISTS idx_publish_tiktok_video ON publish_items(tiktok_video_id);
CREATE INDEX IF NOT EXISTS idx_model_calls_task ON model_calls(task_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_model_calls_cache ON model_calls(task_id, model_ref, prompt_version, input_hash);
CREATE INDEX IF NOT EXISTS idx_model_qual_task ON model_qualifications(task_id, model_key, created_at DESC);
```

## 18.2. Schema notes

- SQLite foreign key enforcement phải bật trên mọi connection.
- JSON field dùng cho payload linh hoạt; trường thường filter/sort cần cột riêng.
- Raw provider payload có thể lưu file ngoài DB để tránh database phình quá lớn.
- Không lưu video binary trong SQLite; chỉ lưu đường dẫn và metadata.
- Cần migration version để cập nhật schema an toàn.
- `discovered_videos` không phải `media_assets`; video tham khảo không tự động trở thành footage sản xuất.
- File video tham khảo không lưu trong DB và không giữ lâu: chỉ nằm trong `data/reference_cache/` đến khi phân tích xong (mục 5.3). `transcript_text`, `frame_phashes_json` không được đọc bởi module viết (L5, L6, L7, L9).
- `discovery_runs.discovery_run_id` (run thu thập) khác `production_runs.run_id` (run render).
- `publish_items` nối `production_runs` với video thật trên TikTok qua `tiktok_video_id`; `performance_metrics.tiktok_video_id` dùng để đối chiếu số liệu nhập từ D3/D4.
- m, ROI mục tiêu và hiệu chỉnh tính theo `shops.shop_id` × `category_id`.
- `video_evals` không ghi đè: mỗi lần chấm lại theo phiên bản hồ sơ mới tạo một dòng mới; các cột `trend_score`, `eval_label`, `cqi` của `discovered_videos` chỉ là bản sao của lần chấm mới nhất để lọc nhanh.
- `eval_profiles` giữ mọi phiên bản; phiên bản đang dùng của danh mục đọc từ `category_profiles.eval_profile_id` + phiên bản `status = production` (hoặc `calibrated`/`preset` khi chưa có).
- `model_calls` ghi mọi lần gọi model, kể cả lần sửa và dự phòng; cache kết quả theo `task_id` + `model_ref` + `prompt_version` + `input_hash`. `model_ref` có dạng `<provider>/<model>@<digest>`.
- `model_qualifications` giữ mọi lần kiểm định; trạng thái `qualified` của tác vụ trong `models.yaml` phải trỏ tới một dòng `passed = 1` có `approved_by`.

---

# 19. Data Contracts – Pydantic v2

## 19.1. Shared enums

```python
from typing import Literal, Optional
from pydantic import BaseModel, Field

PipelineType = Literal["real_footage", "ai_character"]
GenomeOperation = Literal[
    "seed", "mutation", "crossover", "refresh", "manual"
]
RightsStatus = Literal[
    "owned", "licensed", "shop_owned", "reference_only", "permission_pending", "restricted"
]
```

## 19.2. Genome contract

```python
class GenomeGenes(BaseModel):
    hook_gene_id: str
    body_gene_id: str
    persona_gene_id: str
    cta_gene_id: str
    visual_gene_id: str
    editing_gene_id: str
    pipeline_specific: dict = Field(default_factory=dict)

class CreativeGenome(BaseModel):
    genome_id: str
    product_id: str
    pipeline_type: PipelineType
    generation: int = Field(ge=0)
    parent_ids: list[str] = Field(default_factory=list)
    seed_blueprint_ids: list[str] = Field(default_factory=list)
    genes: GenomeGenes
    operation: GenomeOperation
    mutation_history: list[dict] = Field(default_factory=list)
```

## 19.3. Edit slot contract

```python
class SFXCue(BaseModel):
    anchor_text: str
    sfx_id: Literal[
        "vine_boom", "whoosh", "pop", "ding", "record_scratch", "none"
    ] = "none"
    volume: float = Field(default=0.4, ge=0.0, le=1.0)

class EditSlot(BaseModel):
    slot_id: int = Field(ge=1, le=20)
    module_block: Literal["HOOK", "BODY", "CTA"]
    role: str
    visual_asset_ids: list[str] = Field(default_factory=list)
    clip_ids: list[str] = Field(default_factory=list)
    speaker_id: Optional[str] = None
    emotion: Optional[str] = None
    voiceover_vi: str = ""
    claim_refs: list[str] = Field(default_factory=list)
    target_duration_sec: Optional[float] = None
    caption_highlight: Optional[str] = None
    sfx: Optional[SFXCue] = None
```

## 19.4. Edit plan contract

```python
class EditPlan(BaseModel):
    genome_id: str
    variant_code: str
    product_id: str
    pipeline_type: PipelineType
    blueprint_ids: list[str] = Field(default_factory=list)
    title_internal: str
    music_mood: str
    slots: list[EditSlot] = Field(min_length=3, max_length=20)
    aigc_status: Literal["none", "partial", "substantial", "unknown"] = "none"
    disclosure_required: bool = False
```

Khi chạy Pipeline A, `clip_ids` phải được khóa vào inventory candidate hợp lệ bằng dynamic enum hoặc validator tương đương. Pipeline B phải kiểm tra `character_id`, reference assets, scene IDs và product reference IDs.

## 19.5. Discovery & Evaluation contracts (v3.3)

```python
from pydantic import model_validator

TrendLabel = Literal[
    "REPOST", "PAID_DRIVEN", "VIRAL_NO_SALE", "RISING", "WINNER", "COOLING", "WATCH", "NONE"
]
EvalLabel = Literal[
    "MAU_HOC", "THANG_NGOAI_NOI_DUNG", "CHUA_PHAN_PHOI", "LOAI", "LOAI_CONG",  # video cào về
    "DANG", "SUA", "HUY",                                                    # video tự làm
]
ResultLabel = Literal["CHUA_DU_DU_LIEU", "KHONG_CAN", "TOT_CHUYEN_DOI", "TOT_CHU_Y", "TRUNG_BINH", "KEM"]
ProfileStatus = Literal["preset", "calibrated", "production", "retired"]
GateResult = Literal["pass", "fail", "unverified"]

class CategoryAxes(BaseModel):
    T1: Literal["thap", "cao"]
    T2: Literal["ly_tinh", "cam_tinh"]
    T3: Literal["nhin_la_biet", "phai_dung"]
    T4: Literal["thuong", "co_dieu_kien", "dac_biet"]
    T5: Optional[Literal["P0-33", "P33-66", "P66-100"]] = None   # theo sản phẩm

class AdsParams(BaseModel):
    roi_target: Optional[float] = None        # chuyên gia nhập theo ngành
    cpo_cut_multiplier: float = Field(default=1.5, gt=1)
    cut_bottom_pct: float = Field(default=20, ge=0, le=50)
    top_n_by_spend: int = Field(default=100, ge=10)
    eval_windows_days: list[int] = Field(default_factory=lambda: [1, 7])
    khong_can_days: int = Field(default=7, ge=1)

class CategoryProfile(BaseModel):
    category_id: str
    category_level: int = Field(ge=1, le=3)
    nhip: Literal["nhanh", "vua", "cham"]
    W_days: int = Field(ge=7, le=30)
    refresh_hours: int = Field(ge=12, le=72)
    metric_chinh: Literal["ORD", "GMV"]
    axes: CategoryAxes
    eval_profile_id: Optional[str] = None
    eval_profile_status: Optional[ProfileStatus] = None
    t_peak_days: Optional[float] = None
    event_window: bool = False
    ads: AdsParams = Field(default_factory=AdsParams)

class CriterionSpec(BaseModel):
    id: str                                   # A-1…C-8 hoặc mã bổ sung (F-1, B-1…)
    group: Literal["A", "C"]
    weight_prior: float = Field(ge=0.5, le=5)
    weight_data: Optional[float] = None
    weight: float = Field(ge=0.5, le=5)
    anchors: Optional[dict[Literal["0", "1", "2"], str]] = None
    origin: Optional[str] = None              # "lõi" | "bước 5, lift 1,6" | căn cứ nghiên cứu

class EvalProfile(BaseModel):
    profile_id: str
    category_id: Optional[str] = None
    preset: str
    version: str
    status: ProfileStatus
    axes: CategoryAxes
    alpha: float = Field(ge=0, le=1)
    cqi_threshold: float = Field(ge=0.5, le=1)
    asl_percentiles: dict[str, Optional[float]] = Field(default_factory=dict)
    gates: list[str]
    gate_refs: dict[str, str] = Field(default_factory=dict)
    criteria: list[CriterionSpec]
    deductions: dict[str, float]
    calibration: dict = Field(default_factory=dict)
    history: list[dict] = Field(default_factory=list)

class CriterionScore(BaseModel):
    score: Optional[Literal[0, 1, 2]] = None  # None = thiếu đầu vào, không chấm 0
    evidence: str                             # mốc giây + mô tả diễn giải
    by: Literal["llm", "human"]

class VideoEval(BaseModel):
    eval_id: str
    subject_type: Literal["scraped", "own"]
    video_id: Optional[str] = None
    genome_id: Optional[str] = None
    production_run_id: Optional[str] = None
    profile_id: str
    profile_version: str
    profile_status: ProfileStatus
    gates: dict[str, GateResult]
    gates_failed: list[str] = Field(default_factory=list)
    scores: dict[str, CriterionScore] = Field(default_factory=dict)
    A: Optional[float] = Field(default=None, ge=0, le=1)
    C: Optional[float] = Field(default=None, ge=0, le=1)
    deductions: dict[str, float] = Field(default_factory=dict)
    cqi: Optional[float] = Field(default=None, ge=0, le=1)
    cqi_completeness: Optional[float] = Field(default=None, ge=0, le=1)
    cqi_advisory: bool = True
    non_content_cause: Optional[Literal["paid", "follower_reach", "sale_event"]] = None
    trend_score: Optional[float] = None
    trend_pct: Optional[float] = None
    result_label: Optional[ResultLabel] = None
    eval_label: EvalLabel
    paid_reference: bool = False
    reviewed_by: Optional[str] = None

    @model_validator(mode="after")
    def check_rules(self):
        if self.subject_type == "scraped" and not self.video_id:
            raise ValueError("video cào về cần video_id")
        if self.subject_type == "own" and not self.genome_id:
            raise ValueError("video tự làm cần genome_id")
        if self.gates_failed and self.eval_label not in ("LOAI_CONG", "HUY"):
            raise ValueError("trượt cổng chỉ nhận LOAI_CONG hoặc HUY")
        scraped = {"MAU_HOC", "THANG_NGOAI_NOI_DUNG", "CHUA_PHAN_PHOI", "LOAI", "LOAI_CONG"}
        if (self.subject_type == "scraped") != (self.eval_label in scraped):
            raise ValueError("eval_label không khớp subject_type")
        if (self.cqi_completeness is not None and self.cqi_completeness < 0.7
                and self.reviewed_by is None):
            raise ValueError("cqi_completeness < 0,7 cần người duyệt")
        if self.profile_status == "production" and self.cqi_advisory:
            raise ValueError("hồ sơ production: CQI có quyền chặn, cqi_advisory phải là False")
        if self.eval_label == "THANG_NGOAI_NOI_DUNG" and self.cqi_advisory and not self.non_content_cause:
            raise ValueError("CQI tư vấn: THANG_NGOAI_NOI_DUNG cần nguyên nhân ngoài nội dung")
        return self

class Channel(BaseModel):
    channel_id: str
    shop_id: Optional[str] = None
    handle: str
    main_category_id: str
    category_level: int = Field(default=1, ge=1, le=2)
    cart_enabled: bool
    special_category_ok: bool = False
    daily_post_cap: int = Field(default=10, ge=1, le=15)
    min_gap_minutes: int = Field(default=30, ge=0)
    posting_route: Literal["P1", "P2"] = "P1"
    status: Literal["active", "paused", "warned"] = "active"

class PublishItem(BaseModel):
    publish_id: str
    production_run_id: str
    channel_id: str
    product_id: str
    product_url: str
    caption: str
    hashtags: list[str] = Field(default_factory=list)
    aigc_label_required: bool
    music_source: Literal["commercial_music_library", "original", "none"]
    status: Literal["queued", "posted", "failed", "withdrawn", "blocked_duplicate"] = "queued"
    approved_by: Optional[str] = None
    tiktok_video_id: Optional[str] = None
    posted_by: Optional[str] = None

    @model_validator(mode="after")
    def posted_needs_id(self):
        if self.status == "posted" and not (self.tiktok_video_id and self.posted_by):
            raise ValueError("đã đăng phải có tiktok_video_id và posted_by")
        return self
```

Hợp đồng `video_features` (J8a) theo schema JSON ở mục 7.3; `run_manifest` và `cost_report` theo mục 5.10 và 22.11.

## 19.6. Model Gateway contracts (v3.5)

```python
from typing import Any, Literal, Optional
from pydantic import BaseModel, Field, model_validator

TaskId = Literal["L1", "L2", "L3", "L4", "L5", "L6", "L7", "L8", "L9", "L10",
                 "V1", "V2", "V3", "E1", "S1"]
VISION_TASKS = {"L2", "L8", "V1", "V2", "V3"}
EMBED_TASKS = {"E1"}
ASR_TASKS = {"S1"}

class ModelCapabilities(BaseModel):
    vision: bool = False
    json_schema: bool = False
    max_ctx: int = Field(default=8192, ge=512)
    batch: bool = False
    cache: bool = False
    embed: bool = False
    asr: bool = False

class ModelSpec(BaseModel):
    provider: str
    model: Optional[str] = None          # None = ô API chưa gán
    digest: Optional[str] = None
    capabilities: ModelCapabilities = Field(default_factory=ModelCapabilities)
    price_usd_per_mtok: dict[str, float] = Field(default_factory=lambda: {"in": 0.0, "out": 0.0})

class TaskConfig(BaseModel):
    model: str
    fallback: list[str] = Field(default_factory=list)
    prompt: Optional[str] = None
    temperature: float = Field(default=0.0, ge=0, le=2)
    max_tokens: int = Field(default=1024, ge=1)
    num_ctx: Optional[int] = Field(default=None, ge=512)
    think: bool = False
    timeout_s: int = Field(default=120, ge=1)
    retries: int = Field(default=2, ge=0, le=5)
    mode: Literal["sync", "batch"] = "sync"
    status: Literal["trial", "qualified"] = "trial"

class ModelsConfig(BaseModel):
    version: int
    providers: dict[str, dict[str, Any]]
    models: dict[str, ModelSpec]
    tasks: dict[TaskId, TaskConfig]
    runtime: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def check_refs(self):
        for task_id, task in self.tasks.items():
            for key in [task.model, *task.fallback]:
                if key not in self.models:
                    raise ValueError(f"{task_id}: model '{key}' chưa khai trong models")
                spec = self.models[key]
                if spec.provider not in self.providers:
                    raise ValueError(f"{key}: provider '{spec.provider}' chưa khai")
                if spec.model is None:
                    raise ValueError(f"{task_id}: model '{key}' chưa điền tên model")
                caps = spec.capabilities
                if task_id in VISION_TASKS and not caps.vision:
                    raise ValueError(f"{task_id} cần vision, '{key}' không có")
                if task_id in EMBED_TASKS and not caps.embed:
                    raise ValueError(f"{task_id} cần embedding, '{key}' không có")
                if task_id in ASR_TASKS and not caps.asr:
                    raise ValueError(f"{task_id} cần ASR, '{key}' không có")
                if task.num_ctx and task.num_ctx > caps.max_ctx:
                    raise ValueError(f"{task_id}: num_ctx vượt max_ctx của '{key}'")
        return self

class ModelResult(BaseModel):
    task_id: TaskId
    output: Any
    model_ref: str                       # <provider>/<model>@<digest>
    prompt_version: Optional[str] = None
    tokens_in: Optional[int] = None
    tokens_out: Optional[int] = None
    latency_ms: int = Field(ge=0)
    cost_usd: float = Field(default=0.0, ge=0)
    attempts: int = Field(default=1, ge=1)
    fallback_used: bool = False
    status: Literal["ok", "repaired", "failed", "context_overflow", "timeout"]
```

Ô API chưa gán (`model: null`) được phép nằm trong `models`, nhưng không tác vụ nào được trỏ tới cho đến khi điền tên model.

---

# 20. Repository Layout đề xuất

```text
tiktok_video_factory/
├── configs/
│   ├── settings.yaml
│   ├── discovery_sources.yaml       # D1–D7, năng lực, credit_cost, reference_fetcher, terms_reviewed_at
│   ├── ranking_weights.yaml         # relevance + creative transfer
│   ├── trend_scoring.yaml           # trọng số TrendScore, có phiên bản (J6, J10)
│   ├── budget.yaml                  # ngân sách credit, dự phòng, ngưỡng cảnh báo
│   ├── production_cost.yaml         # đơn giá TTS, ảnh/video AI, trần chi phí/video (mục 22.13)
│   ├── channels.yaml                # shop, kênh, hạn mức, đường đăng
│   ├── category_profiles/           # hồ sơ danh mục (J1)
│   ├── eval_presets/                # 7 hồ sơ mẫu (mục 7.8)
│   ├── models.yaml                  # provider, model, tác vụ L1–S1, trạng thái kiểm định (mục 11.9)
│   ├── policy_rules.yaml
│   ├── mutation_profiles.yaml
│   ├── subtitle_styles.yaml
│   ├── personas/
│   └── characters/
├── assets/
│   ├── raw_footage/<product_id>/
│   ├── clips/<product_id>/
│   ├── voices/<persona_id>/
│   ├── characters/<character_id>/
│   ├── product_refs/<product_id>/
│   ├── music/<mood>/
│   └── sfx/
├── data/
│   ├── factory.db
│   ├── discovery/                   # cấu trúc ở mục 5.10
│   ├── references/<product_id>/
│   ├── reference_cache/<video_id>/  # file tải tạm (D7), xóa ngay sau phân tích; không commit
│   ├── blueprints/<product_id>/
│   ├── populations/<product_id>/
│   ├── runs/<genome_id>/
│   └── model_qualification/<task_id>/<model_key>/
├── prompts/                         # prompts/<task_id>/v<n>.md cho mọi tác vụ model (mục 11.9)
├── src/
│   ├── core/
│   │   ├── db.py
│   │   ├── schemas.py
│   │   ├── config.py
│   │   ├── logging.py
│   │   └── job_state.py
│   ├── discovery/
│   │   ├── product_profiler.py
│   │   ├── query_planner.py
│   │   ├── provider_base.py
│   │   ├── providers/
│   │   ├── collector.py
│   │   ├── normalizer.py
│   │   ├── deduplicator.py
│   │   ├── relevance_ranker.py
│   │   ├── run_manager.py           # J0: run, manifest, ngân sách
│   │   ├── category_profiler.py     # J1
│   │   ├── manual_import.py         # J2E
│   │   ├── reference_fetcher.py     # D7: tải, kiểm tốc độ, xóa (mục 5.3)
│   │   ├── carriers.py              # J2D
│   │   ├── metrics.py               # J5: snapshot, chỉ số
│   │   ├── hard_filter.py           # J4
│   │   ├── trend_scorer.py          # J6: cohort, TrendScore (thay viral_ranker.py)
│   │   ├── trend_labeler.py         # J7: nhãn, danh sách, mẫu đối chứng
│   │   └── cost_report.py           # báo cáo chi phí run/tháng
│   ├── evaluation/
│   │   ├── feature_extractor.py     # J8a
│   │   ├── gates.py                 # cổng chung + cổng ngành
│   │   ├── scorer.py                # J8b: A, C, CQI_cat
│   │   ├── labeler.py               # eval_label, result_label
│   │   ├── profile_builder.py       # quy trình 8 bước
│   │   ├── agreement.py             # kappa người–người, LLM–người
│   │   ├── calibration.py           # J10: trộn trọng số, AUC, phát hành phiên bản
│   │   └── category_insight.py      # J9
│   ├── analysis/
│   │   ├── viral_analyzer.py
│   │   ├── audio_analyzer.py
│   │   ├── visual_analyzer.py
│   │   ├── comment_analyzer.py
│   │   └── blueprint_builder.py
│   ├── publishing/
│   │   ├── channel_registry.py      # shop, kênh, tài khoản quảng cáo
│   │   ├── channel_matcher.py       # khớp kênh – sản phẩm (mục 17.3)
│   │   ├── duplicate_check.py       # kiểm tra trùng lặp trước khi đăng (mục 17.6)
│   │   ├── publish_queue.py         # hàng chờ, hạn mức, lịch đăng
│   │   ├── publish_package.py       # gói đăng P1/P2
│   │   └── results_import.py        # nhập D3/D4, nối tiktok_video_id
│   ├── assets/
│   │   ├── pool_indexer.py
│   │   ├── clip_retriever.py
│   │   ├── rights_guard.py
│   │   └── character_manager.py
│   ├── evolution/
│   │   ├── genome.py
│   │   ├── population.py
│   │   ├── seed_generator.py
│   │   ├── mutation.py
│   │   ├── crossover.py
│   │   ├── fitness.py
│   │   ├── selection.py
│   │   └── generation_manager.py
│   ├── production/
│   │   ├── llm_director.py
│   │   ├── writer.py
│   │   ├── critic.py
│   │   ├── policy_guard.py
│   │   ├── pipeline_a.py
│   │   ├── pipeline_b.py
│   │   ├── audio_engine.py
│   │   ├── subtitle_gen.py
│   │   └── video_renderer.py
│   ├── qa/
│   │   ├── preflight.py
│   │   ├── post_render.py
│   │   └── product_fidelity.py
│   ├── models/                      # Model Gateway (mục 11.9–11.10, 19.6)
│   │   ├── gateway.py
│   │   ├── config.py                # nạp và kiểm models.yaml
│   │   ├── prompts.py
│   │   ├── repair.py                # kiểm schema, gửi lại kèm lỗi
│   │   ├── usage_log.py             # model_calls, cache
│   │   ├── qualify.py               # cổng kiểm định
│   │   └── providers/
│   │       ├── ollama.py
│   │       ├── openai_compatible.py
│   │       ├── anthropic.py
│   │       ├── gemini.py
│   │       ├── local_embedding.py
│   │       ├── local_asr.py
│   │       └── fake.py
│   ├── adapters/
│   │   ├── tts_backend.py
│   │   └── media_generation_backend.py
│   └── orchestrator.py
├── tests/
│   ├── fixtures/                    # D1 FastMoss, D2 storyboard, D3 GMV Max, model_responses/
│   ├── golden/<task_id>/            # bộ dữ liệu chuẩn của cổng kiểm định (mục 11.10)
│   ├── test_model_gateway.py
│   ├── test_model_qualify.py
│   ├── test_discovery.py
│   ├── test_reference_fetcher.py
│   ├── test_ranking.py
│   ├── test_trend_scoring.py
│   ├── test_budget.py
│   ├── test_eval_gates.py
│   ├── test_eval_scorer.py
│   ├── test_eval_labels.py
│   ├── test_calibration.py
│   ├── test_publishing.py
│   ├── test_cost_gate.py
│   ├── test_pilot_pipeline.py
│   ├── test_genome.py
│   ├── test_mutation.py
│   ├── test_crossover.py
│   ├── test_policy_guard.py
│   ├── test_pipeline_a.py
│   └── test_renderer.py
├── remotion_overlay/             # Optional
└── pyproject.toml
```

---

# 21. CLI và vận hành end-to-end

Các lệnh sau là giao diện mục tiêu; có thể điều chỉnh tên khi code nhưng không thay đổi ý nghĩa workflow.

```bash
# 0. Pilot – một lệnh: link sản phẩm → top 10 video → blueprint 1:1 → N video → QA → hàng chờ đăng
python -m src.orchestrator pipeline run --product-url "PRODUCT_URL" --shop SHOP01 --channel CH01 --n 10 --pipeline auto

# 0b. Pilot cho cả shop: 10 sản phẩm bán chạy nhất do chuyên gia chọn
python -m src.orchestrator pipeline run --product-list pilot_products.csv --shop SHOP01 --channel CH01 --n 10

# 1. Tạo/cập nhật product profile + hồ sơ danh mục (J1)
python -m src.orchestrator product import --url "PRODUCT_URL" --sku CX08

# 2a. Chế độ A: tra cứu video top trend của một sản phẩm (J0–J9 rút gọn); lần đo 2 tự lên lịch sau 24h
python -m src.orchestrator trend run --mode A --product CX08

# 2b. Chế độ B: giám sát danh mục theo lịch của hồ sơ danh mục
python -m src.orchestrator trend run --mode B --category <category_id>

# 2c. Nhập URL tay (J2E) và nhạc/hashtag đang lên từ Creative Center (J2D)
python -m src.orchestrator trend import-urls --file manual_urls.csv
python -m src.orchestrator trend carriers import --category <category_id> --file trend_carriers.csv

# 3. Xem danh sách Top Trend / Hook / Theo dõi kèm trend_label và eval_label
python -m src.orchestrator trend shortlist --category <category_id>

# 4. Dựng bộ đánh giá cho mặt hàng (quy trình 8 bước, mục 7.9)
python -m src.orchestrator eval profile init --category <category_id> --preset lam_dep   # bước 1–3
python -m src.orchestrator eval sample build --category <category_id>                    # bước 4
python -m src.orchestrator eval criteria propose --category <category_id>                # bước 5
python -m src.orchestrator eval agreement --category <category_id> --n 30                # bước 6
python -m src.orchestrator eval profile validate --category <category_id>                # bước 7

# 5. Chấm lại video cào về khi hồ sơ lên phiên bản mới (0 credit, dùng cache)
python -m src.orchestrator eval rescore --category <category_id> --profile-version 1.1.0

# 6. Index footage thật cho Pipeline A
python -m src.orchestrator assets index --product CX08 --pipeline real_footage

# 7. Đăng ký/kiểm tra Character Bible cho Pipeline B
python -m src.orchestrator character validate --character CHAR01

# 8. Tạo blueprint từ video MAU_HOC
python -m src.orchestrator blueprint build --product CX08

# 9. Sinh initial population zero-shot
python -m src.orchestrator evolve seed --product CX08 --n 40 --pipeline real_footage

# 10. Chạy mutation/crossover và tạo candidate
python -m src.orchestrator evolve next-generation --product CX08 --population 40

# 11. Chấm trước đăng (DANG/SUA/HUY), lọc candidate và render subset
python -m src.orchestrator eval score --genome CX08-G001-V001
python -m src.orchestrator production render --product CX08 --top 12

# 12. Cập nhật performance metrics từ GMV Max / Shop Creative Hub
python -m src.orchestrator metrics update --variant CX08-G001-V001 --views 12000 --ret3s 0.58
python -m src.orchestrator metrics import-gmvmax --from 2026-12-01 --to 2026-12-31

# 13. Hiệu chỉnh J10 (trọng số TrendScore + phiên bản eval_profile)
python -m src.orchestrator eval calibrate --category <category_id>

# 14. Tạo thế hệ tiếp theo dựa trên dữ liệu đã cập nhật
python -m src.orchestrator evolve next-generation --product CX08 --use-actual-fitness

# 15. Báo cáo chi phí tháng
python -m src.orchestrator cost report --month 2026-12

# 16. Kênh và đăng bài
python -m src.orchestrator channel add --shop SHOP01 --handle "@kenh" --category <category_id> --cart-enabled
python -m src.orchestrator publish queue --channel CH01 --date 2026-12-11
python -m src.orchestrator publish export --channel CH01 --date 2026-12-11          # xuất gói đăng P1
python -m src.orchestrator publish confirm --publish-id PUB001 --tiktok-video-id 7xxxx --by "ten_nguoi_dang"

# 17. Báo cáo pilot
python -m src.orchestrator pilot report --shop SHOP01

# 18. Model: liệt kê, kiểm môi trường, thử, đo, kiểm định, duyệt (mục 11.9, 11.10)
python -m src.orchestrator models list
python -m src.orchestrator models check                       # Ollama chạy chưa, model đã kéo chưa, khóa API có chưa
python -m src.orchestrator models test --task L2 --input tests/fixtures/fastmoss/<file>.json
python -m src.orchestrator models benchmark --task L2 --n 10   # thời gian, token, lần sửa
python -m src.orchestrator models qualify --task L2 --model local_text
python -m src.orchestrator models approve --task L2 --model local_text --by "ten_nguoi_duyet"

# 19. Kiểm nguồn D1 (dùng trong 3 ngày thử FastMoss): lưu phản hồi thô, ghi credit trước/sau từng tool
python -m src.orchestrator source probe --provider fastmoss_mcp --product-id <product_id> --videos 3 --out tests/fixtures/fastmoss/

# 20. Video tham khảo (D7, mục 5.3): tải, phân tích, xóa
python -m src.orchestrator reference fetch --product CX08 --top 10 --live   # không có --live: chỉ in danh sách URL sẽ tải
python -m src.orchestrator reference analyze --product CX08          # S1 → V3 → L2 cho cả lô, xóa file sau khi ghi kết quả
python -m src.orchestrator reference purge                           # xóa mọi file còn sót trong data/reference_cache/
python -m src.orchestrator storyboard draft --video-id <id> --notes notes.txt   # dự phòng: L2 điền storyboard từ mô tả (hoặc --audio file.m4a)
```

`--pipeline auto`: chọn Pipeline A khi sản phẩm có footage hoặc hàng mẫu đã quay (`owned`/`shop_owned`); không có thì Pipeline B bậc B-ảnh (mục 13.6).

## 21.1. Run manifest

Mỗi run phải lưu:

- Product/profile version.
- Genome ID, generation, parent IDs.
- Blueprint IDs và nguồn tham khảo.
- Asset IDs/clip IDs/character ID.
- Model IDs/version, prompt version, provider version.
- TTS backend/voice ID.
- FFmpeg version và render config.
- Policy config version.
- `eval_profile` (id, phiên bản, trạng thái), `CQI_cat`, điểm kỹ thuật, nhãn trước đăng và số vòng sửa.
- Cost/time từng stage nếu đo được.
- QA report và trạng thái human approval.

---

# 22. Low-Cost Production & Compute Strategy

## 22.1. Chiến lược nhiều tầng

**Tầng 1 – rất rẻ:** metadata filter, dedup, rule-based ranking, tag lookup.

**Tầng 2 – rẻ/trung bình:** LLM zero-shot sinh nhiều query, blueprint hoặc genome candidate theo batch; không gọi từng variant một cách riêng lẻ khi có thể batching.

**Tầng 3 – có chọn lọc:** VLM/ASR deep analysis chỉ cho shortlist; không phân tích nặng toàn bộ candidate pool.

**Tầng 4 – render:** chỉ render các candidate đạt pre-render QA; tái sử dụng voice, footage, ảnh và scene nếu gene không thay đổi phần đó.

## 22.2. Tái sử dụng và cache

Cache key phải bao gồm input hash và model/config version.

Có thể cache:

- Product profile.
- Search query results theo thời gian TTL.
- Video metadata.
- Transcript và storyboard.
- Đầu ra thô của nguồn D1, `video_features` (J8a) theo `schema_version`, `video_eval` theo `profile_version`, snapshot số liệu.
- VLM tags của clip.
- TTS audio theo text + voice + model version.
- AI character reference assets.
- Subtitle khi audio timeline không đổi.
- Render intermediate nếu gene liên quan không đổi.

Khi gene thay đổi, chỉ invalidate các artifact phụ thuộc gene đó. Ví dụ đổi CTA text không nhất thiết phải tạo lại toàn bộ footage hoặc character scenes.

## 22.3. Batch và concurrency

- LLM: batch generate nhiều candidates nếu backend hỗ trợ.
- VLM: xử lý contact sheet/batch có giới hạn.
- TTS: batch câu hoặc slot, nhưng giữ voice consistency.
- FFmpeg: giới hạn worker theo CPU/RAM/disk throughput.
- AI video generation: concurrency theo quota/provider cost.

## 22.4. Hardware profiles

### Profile Lite – Local GPU 12–16GB / Colab T4 class

- Một model VLM nhỏ/quantized ở từng stage.
- Một LLM quantized hoặc remote inference adapter.
- ASR/TTS CPU hoặc model nhỏ.
- FFmpeg CPU.
- Discovery và Evolution không cần GPU mạnh.

### Profile Quality – L4 class hoặc GPU cao hơn

- VLM cho storyboard/tagging.
- LLM lớn hơn cho Director/Writer/Critic.
- ASR/TTS chọn theo benchmark.
- Không giả định nhiều model lớn có thể nằm đồng thời trong VRAM.

### Profile Laptop-6GB (máy hiện có, mặc định của v3.5)

Máy: i5-12450HX, RTX 4050 Laptop 6 GB VRAM, RAM 16 GB, SSD 477 GB; Windows + WSL2.

- Model chữ và ảnh: `qwen3.5:4b` qua Ollama; mỗi lúc một model; `max_concurrency = 1` (mục 11.9).
- Embedding và ASR chạy sau khi giải phóng VRAM của model chữ, hoặc chạy trên CPU.
- FFmpeg render bằng CPU khi GPU đang chạy model; chỉ dùng NVENC khi không có lô model.
- Lô model chạy ban đêm được; năng suất 100 video/ngày phụ thuộc **[GĐ] G24**.
- Ollama cài trên Windows; code trong WSL2 gọi `http://localhost:11434` khi WSL bật `networkingMode=mirrored`. Ghi lựa chọn vào `docs/decisions.md`.

Tên model từ v3.1 như Qwen2.5-VL, Qwen3, Gemma, WhisperX, VieNeu-TTS và ZeroTTS có thể làm candidate trong adapter layer, nhưng phải pin model revision và benchmark VRAM/quality/latency thực tế. MoE active parameters không bằng tổng bộ nhớ weights phải lưu; cần tính cả weights, quantization overhead, KV cache và context.

## 22.5. Sample budget configuration

```yaml
batch:
  discovery:
    max_unique_videos: 400
    deep_analysis_top_k: 10
  evolution:
    population_size: 80
    mutation_candidates: 48
    crossover_candidates: 16
    exploratory_candidates: 16
    max_lineage_share: 0.35
  production:
    max_full_renders: 16
    max_retry_per_stage: 2
    stop_on_budget_exceeded: true
  cost_limits:
    max_discovery_cost: null
    max_inference_cost: null
    max_render_cost: null
```

`null` nghĩa là chưa đặt budget cụ thể; khi vận hành có chi phí API/GPU cần nhập giới hạn thực tế. Các giá trị số là cấu hình khởi điểm để test, không phải yêu cầu hệ thống phải luôn đạt.

## 22.6. Colab và persistence

- Colab chỉ là compute worker, không phải nơi lưu database/asset duy nhất.
- SQLite và media artifacts cần đồng bộ về persistent storage.
- Mỗi job có checkpoint để tiếp tục sau runtime disconnect.
- Không coi T4/L4 hoặc thời lượng runtime là tài nguyên luôn được bảo đảm.

## 22.7. Quy tắc hiệu quả của Discovery và Evaluation

1. **Lần đo lấy từ trang bảng xếp hạng/danh sách trước**, gọi chi tiết video sau.
2. **Không làm mới nhanh hơn chu kỳ cập nhật của nguồn.**
3. **Không phân tích lại** video đã có đặc trưng; cache J8a theo `video_id` + `schema_version`.
4. **Không gọi lại D1 khi hồ sơ đánh giá đổi phiên bản**; chấm lại từ `video_features` và dữ liệu thô D1 đã lưu (0 credit, chỉ token).
5. **Không gọi chi tiết** cho video `REPOST`, `COOLING` quá 2 kỳ, và `WATCH` quá 3 ngày.
6. **Dùng chung dữ liệu giữa danh mục và sản phẩm:** video đã lấy ở J2B không gọi lại ở J2A trong cùng run.
7. **J2C chỉ chạy khi thiếu ứng viên**; kết quả rỗng không tốn credit.
8. **Kỳ W chạy thưa hơn kỳ 1 ngày và 7 ngày** vì thay đổi chậm hơn.
9. **J8a và J8b chạy trong một lần gọi LLM**; LLM chạy theo lô (Batch API) khi không cần kết quả ngay, giá giảm 50%.
10. **Creative transfer và Blueprint chỉ chạy cho video `MAU_HOC`.**

## 22.8. Đơn giá tham chiếu

| Hạng mục | Đơn giá | Nguồn, ngày đọc |
|---|---|---|
| FastMoss MCP Basic | 16 USD/tháng khi trả năm (192 USD/năm); ≈ 19 USD khi trả tháng; 500 credit; không mua thêm được; 40 lệnh/phút | [13], 10/12/2026 |
| FastMoss MCP Pro | 49 USD/tháng khi trả năm; ≈ 59 USD khi trả tháng; 1.800 credit; 60 lệnh/phút | [13] |
| FastMoss MCP Max | 109 USD/tháng khi trả năm; ≈ 129 USD khi trả tháng; 5.000 credit; 80–100 lệnh/phút | [13] |
| Bản dùng thử FastMoss | 3 ngày, miễn phí: 3 đợt × 100 credit, mỗi đợt dùng trong 24 giờ, phần thừa không cộng dồn; 40 lệnh/phút; 1 API key (đo 10/12/2026, G27) | [35], [45] |
| Gói nạp thêm (Pro/Max, không hết hạn) | 300 credit/12 USD; 800/29; 2.000/69; 5.000/159 | [13] |
| Giá credit theo lệnh | 0: tra danh mục, tra tài liệu, mẫu link, số dư; 1: tìm kiếm, bảng xếp hạng sản phẩm và shop, danh sách, chi tiết cơ bản; 2: xu hướng, hồ sơ creator, phân tích nội dung và LIVE, quảng cáo; 3: xếp hạng creator, phân tích danh mục, tổng quan sản phẩm | [13] |
| Credit đo được (10/12/2026) | ≈ 1 credit/lệnh có dữ liệu với `product_rank_top_selling`, `product_detail_info`, `product_video_list`, `video_detail_analysis`, `video_search`; `video_script_info` rỗng không trừ; số dư cập nhật trễ khoảng 1 lệnh **[GĐ] G3** | [45] |
| Credit tháng | Reset đầu kỳ, không cộng dồn; kết quả rỗng không tính | [13] |
| REST API FastMoss | Chỉ gói Enterprise; từ 0,01 USD/lệnh | [13][14] |
| Kalodata (dự phòng) | Gói giao diện 45,99–129,99 USD/tháng (giá Mỹ qua App Store); API báo giá riêng | [15] |
| Claude Haiku 5.5 | 0,10 USD/1M token vào; 0,50 USD/1M token ra (prompt ≤ 100K); Batch giảm 50% | [16] |
| Claude Haiku 5.5 – prompt caching | Ghi cache 5 phút 0,125 USD/1M; đọc cache 0,01 USD/1M; cộng dồn với Batch | [42] |
| Model local (Ollama, sentence-transformers, faster-whisper) | 0 USD; tốn điện và thời gian máy, đo bằng `models benchmark` | — |
| Nguồn chính thức TikTok (D2–D4) | 0 | — |
| Tải video tham khảo (D7) | 0; dung lượng ổ đĩa tạm thời, xóa sau phân tích | — |
| Tỷ giá | 26.280 VND/USD (Vietcombank bán ra 06/12/2026) | [17] |
| Phí giao dịch thẻ quốc tế | 3% **[GĐ] G6** | Biểu phí ngân hàng phát hành thẻ |

**Quy đổi một credit** (đã gồm 3% phí thẻ, hệ số 27.068 VND/USD):

| Gói | USD/credit trả năm | VND/credit trả năm | USD/credit trả tháng | VND/credit trả tháng |
|---|---|---|---|---|
| Basic | 0,0320 | ≈ 866 | 0,0380 | ≈ 1.029 |
| Pro | 0,0272 | ≈ 737 | 0,0328 | ≈ 887 |
| Max | 0,0218 | ≈ 590 | 0,0258 | ≈ 698 |
| Gói nạp | 0,0318–0,0400 | ≈ 861–1.083 | như trả năm | như trả năm |

- Mục 22.9–22.10 tính theo giá trả năm; pilot dùng bản thử hoặc giá trả tháng (mục 22.14).
- Ngưỡng đổi gói theo credit cần mỗi tháng: ≤ 500 Basic; 501–1.800 Pro; trên 1.800 Pro + gói nạp; từ ≈ 3.400 (trả năm) hoặc ≈ 3.800 (trả tháng) chuyển Max.

## 22.9. Mô hình tính credit và token

Tham số: `page_size = 10` **[GĐ] G2**, `N_RANK = 50` → 5 lệnh/bảng xếp hạng; theo dõi 40 video/danh mục, 40% rơi khỏi các trang đã lấy **[GĐ] G8**; mẫu đối chứng 10 video/danh mục/tuần.

**Chế độ B – credit / danh mục / ngày**

| Thành phần | Nhanh | Vừa | Chậm |
|---|---|---|---|
| Bảng xếp hạng video (J2B) | 15,00 | 11,67 | 4,17 |
| Bảng xếp hạng sản phẩm (J2B) | 2,00 | 2,00 | 1,00 |
| Video của sản phẩm top (J2A) | 5,00 | 5,00 | 2,50 |
| Chi tiết video theo dõi (J5) | 24,00 | 16,00 | 8,00 |
| Phân tích nội dung danh sách (J8a, tải và phân tích trên máy) | 0 | 0 | 0 |
| Mẫu đối chứng (J8a, tải và phân tích trên máy) | 0 | 0 | 0 |
| **Tổng / ngày** | **46,00** | **34,67** | **15,67** |
| **Tổng / tháng (30 ngày)** | **1.380** | **1.040** | **470** |
| Quy đổi theo đơn giá Max | ≈ 814.000đ | ≈ 614.000đ | ≈ 277.000đ |

Công thức chi tiết video theo dõi: `tracked × miss_rate × lần_làm_mới/ngày` = 40 × 0,4 × (1,5 | 1,0 | 0,5).

**Chế độ A – credit / sản phẩm**

| Thành phần | Credit |
|---|---|
| Giải mã link → product_id | 1,0 |
| Video của sản phẩm, lần đo 1 (20 video) | 2,0 |
| Video của sản phẩm, lần đo 2 sau 24h | 2,0 |
| Mở rộng sản phẩm tương đương (xác suất 40% × 3 credit) | 1,2 |
| Phân tích nội dung (tải và phân tích trên máy, D7) | 0 |
| **Tổng** | **6,2** |

Quy đổi: ≈ 3.700đ/sản phẩm (gói Max), ≈ 5.400đ/sản phẩm (gói Basic).

Từ v3.6 J8a không tốn credit; mục 22.10 còn tính theo mô hình v3.5, nên các số ở đó là cận trên.

**LLM**

- 1 video (J8a + J8b chung một lần gọi): ≈ 6.500 token vào + 1.900 token ra **[GĐ] G12** = 0,0016 USD ≈ 43đ.
- Chấm lại 1 video khi hồ sơ đổi phiên bản: ≈ 43đ, 0 credit.
- 1 danh mục/tuần (J9): 30.000 vào + 3.000 ra = 0,0045 USD ≈ 122đ.
- Các số trên chỉ áp dụng khi tác vụ được gán `api_claude_haiku`; model local qua Model Gateway tính 0đ (mục 11.9).
- J8a trên file (S1, V3, L2) chạy local 0đ; thời gian máy tính vào G24.

## 22.10. Ước tính 3 kịch bản (30 ngày) và đòn bẩy

Bảng dưới giữ mô hình credit v3.5, khi J8a còn dùng phân tích nội dung của D1. Từ v3.6 J8a không tốn credit (mục 22.9), nên credit, gói và tiền ở đây là cận trên; tính lại sau pilot.

| Hạng mục | Tiết kiệm | Chuẩn | Mở rộng |
|---|---|---|---|
| Danh mục giám sát (nhanh/vừa/chậm) | 0 | 1/1/1 | 4/4/2 |
| Sản phẩm tra cứu / tháng | 40 (top 3) | 40 (top 5) | 150 (top 5) |
| Credit chế độ B (gồm mẫu đối chứng) | 0 | 3.687 | 13.517 |
| Credit chế độ A | 440 | 568 | 2.130 |
| **Credit tổng** | **440** | **4.255** | **15.647** |
| Gói rẻ nhất phủ đủ | Basic | Max | Max + 2 gói nạp 5.000 + 1 gói nạp 800 |
| Tiền gói + nạp (USD) | 16 | 109 | 456 |
| Video phân tích sâu (gồm mẫu đối chứng) | 96 | 559 | 2.049 |
| LLM (USD, gồm chấm lại kiểm ổn định) | 0,15 | 1,05 | 3,79 |
| **Tổng USD** | **16,15** | **110,05** | **459,79** |
| **Tổng VND (gồm 3% phí thẻ)** | **≈ 437.000** | **≈ 2.979.000** | **≈ 12.446.000** |
| Video top trend xác nhận (ước tính) | ≤ 400 | ≈ 529 | ≈ 1.930 |
| **VND / video xác nhận** | **≈ 1.093** | **≈ 5.631** | **≈ 6.449** |
| VND / `MAU_HOC` | Đo sau 2 tuần chạy | Đo sau 2 tuần chạy | Đo sau 2 tuần chạy |
| Giờ công thủ công / tháng | ≈ 3,3 | ≈ 12,8 | ≈ 44,0 |
| Giờ công thêm tháng đầu (dựng hồ sơ) | 0 | ≈ 12 | ≈ 40 |

- Giả định dòng "video xác nhận": mỗi danh mục 20 video Top Trend/tuần, thay mới 50%/tuần; mỗi sản phẩm tra cứu tối đa 10 video.
- Giả định giờ công: 15 phút/danh mục/tuần cho J2D + 15 phút/danh mục/tuần duyệt danh sách + 5 phút/sản phẩm tra cứu + 1 giờ/danh mục/tháng kiểm đồng thuận LLM–người; dựng hồ sơ 4 giờ/danh mục một lần **[GĐ] G12**.
- Bảng tính theo giá trả năm; khi dùng model local, dòng LLM bằng 0.
- Kịch bản Tiết kiệm không giám sát danh mục nên không có mẫu đối chứng và không dựng được hồ sơ `calibrated`; mọi kết quả chấm ở trạng thái `preset`.
- Kịch bản Mở rộng: giảm mẫu đối chứng còn 5 video/tuần → 15.219 credit, Max + 2 gói nạp 5.000 + 1 gói nạp 300, ≈ 11.976.000đ.

**Phân bổ credit kịch bản Chuẩn:**

| Thành phần | Credit | Tỷ trọng |
|---|---|---|
| Chi tiết video theo dõi | 1.440 | 33,8% |
| Bảng xếp hạng video | 925 | 21,7% |
| Chế độ A | 568 | 13,3% |
| Phân tích nội dung (B) | 540 | 12,7% |
| Video của sản phẩm top | 375 | 8,8% |
| Mẫu đối chứng | 257 | 6,0% |
| Bảng xếp hạng sản phẩm | 150 | 3,5% |

**Đòn bẩy tiết kiệm (kịch bản Chuẩn):**

| Đòn bẩy | Credit/tháng | Gói rẻ nhất | USD/tháng |
|---|---|---|---|
| Cấu hình gốc | 4.255 | Max | 109 |
| Theo dõi 25 video/danh mục thay 40 | 3.715 | Max | 109 |
| + làm mới danh mục nhanh 1 lần/ngày | 3.565 | Max | 109 |
| + chế độ A chỉ phân tích top 3 | 3.437 | Max | 109 |
| Theo dõi 20 video + 2 đòn bẩy trên | 3.257 | Pro + 2×800 | 107 |
| + mẫu đối chứng 5 video/tuần | 3.128 | Pro + 2×300 + 1×800 | 102 |

Kết luận vận hành:

- Kịch bản Chuẩn giữ gói Max; dư ≈ 745 credit cho tra cứu phát sinh, chênh lệch so với phương án rẻ nhất chỉ 2–7 USD/tháng.
- Khi credit tháng vượt ≈ 10.000, xin báo giá REST Enterprise; ở mức sàn 0,01 USD/lệnh, 15.647 lệnh ≈ 156 USD so với 456 USD theo gói MCP.
- Gói nạp không hết hạn nên tháng dư credit gói chính không chuyển sang tháng sau; tháng thiếu ưu tiên gói nạp 2.000 hoặc 5.000.

## 22.11. Mẫu báo cáo chi phí

`cost_report_<run_id>.json`:

```json
{
  "run_id": "", "mode": "A|B", "period": {"from": "", "to": ""},
  "fx": {"usd_vnd": 26280, "card_fee_pct": 3.0, "source_date": "2026-12-06"},
  "plan": {"name": "Max", "credits_included": 5000, "topup_balance": 0},
  "credits": {
    "by_stage": {"J1": 0, "J2A": 0, "J2B": 0, "J2C": 0, "J2E": 0, "J5": 0, "J8a_lists": 0, "J8a_control": 0},
    "by_call_type": {"rank": 0, "list": 0, "detail": 0, "search": 0, "content_analysis": 0},
    "zero_result_calls": 0, "cache_hits": 0, "total": 0
  },
  "models": {"by_task": {"L2": {"model_ref": "", "calls": 0, "repaired": 0, "failed": 0,
                                  "tokens_in": 0, "tokens_out": 0, "latency_s": 0, "usd": 0}},
             "local_seconds": 0, "batch": false, "usd": 0},
  "evaluation": {"evaluated": 0, "mau_hoc": 0, "loai_cong": 0, "rescored": 0,
                 "profile_versions": {}},
  "cost": {"usd_credits": 0, "usd_llm": 0, "usd_total": 0, "vnd_total": 0},
  "unit_cost": {
    "vnd_per_product_lookup": null,
    "vnd_per_category_day": null,
    "vnd_per_confirmed_trend_video": null,
    "vnd_per_video_insight": null,
    "vnd_per_mau_hoc": null
  },
  "manual_minutes": {"J2D": 0, "review": 0, "J2E": 0, "human_scoring": 0, "profile_build": 0},
  "budget": {"daily_budget_credits": 0, "used_today": 0, "remaining_month": 0, "alerts": []}
}
```

Quy đổi chi phí credit trong báo cáo: `usd_credits = credits_dùng × (giá gói / credit gói)`; credit lấy từ gói nạp tính theo đơn giá gói nạp đã mua.

`monthly/<yyyymm>/cost_report.md`:

```text
# Báo cáo chi phí tháng <mm/yyyy>
## 1. Tổng quan: credit dùng / credit có; USD; VND; so với tháng trước
## 2. Theo chế độ: A (số sản phẩm, VND/sản phẩm) — B (số danh mục, VND/danh mục/ngày)
## 3. Theo chặng: bảng credit J1–J8a và tỷ trọng; token J8, J8b chấm lại, J9
## 4. Hiệu quả: video top trend xác nhận; VND/video xác nhận; MAU_HOC; VND/MAU_HOC; tỷ lệ cache; tỷ lệ lệnh rỗng
## 5. Bộ đánh giá: số video chấm, số lần chấm lại, phiên bản hồ sơ, kappa, giờ người chấm
## 6. Sau hiệu chỉnh J10 (nếu có): tỷ lệ trúng theo eval_label; VND trên mỗi video tham khảo dẫn tới video trúng
## 7. Giờ công thủ công
## 8. Cảnh báo ngân sách và đề xuất đổi gói
```

## 22.12. Quy tắc ngân sách và cảnh báo

- `ngan_sach_ngay = (credit gói còn lại + credit nạp còn lại − dự phòng 10%) / số ngày còn lại trong kỳ`.
- Run ước tính vượt 110% ngân sách ngày → hạ cấp theo thứ tự:
  1. Bỏ J8a cho danh sách Hook.
  2. Giảm mẫu đối chứng 10 → 5 video/tuần (không áp dụng khi danh mục đang ở giai đoạn dựng hồ sơ `preset`).
  3. Bỏ bảng xếp hạng kỳ W trong ngày đó.
  4. Giảm `N_RANK` 50 → 30.
  5. Giảm số video theo dõi 40 → 25.
  6. Chỉ chạy chế độ A.
- Dự phòng 10% chỉ dùng cho chế độ A.
- Cảnh báo khi: dùng > 80% credit trước ngày 20 của kỳ; tỷ lệ lệnh lỗi > 5%; tỷ lệ cache J8a < 10% sau tháng đầu; VND/video xác nhận hoặc VND/`MAU_HOC` tăng > 30% so với tháng trước.

## 22.13. Chi phí sản xuất trên mỗi video và trần chi phí

Mục tiêu theo Y4: ≤ 5.000đ/video toàn phần ở trạng thái ổn định. Hệ số quy đổi 27.068 VND/USD (mục 22.8).

**Đơn giá tham chiếu (đọc 10/12/2026):**

| Hạng mục | Đơn giá | Nguồn |
|---|---|---|
| TTS FPT.AI | 100.000 ký tự miễn phí/tháng; gói 2.000.000đ cho 10.000.000 ký tự; gói 5.000.000đ cho 27.000.000 ký tự | [33] |
| TTS Google Chirp 3: HD | 1 triệu ký tự miễn phí/tháng; sau đó 30 USD / 1 triệu ký tự; phải bật thanh toán | [34] |
| Ảnh AI Gemini 3.1 Flash Image | Không có mức miễn phí. Ảnh 1K: 0,067 USD gọi thường, 0,034 USD qua Batch; ảnh 0,5K: 0,045 / 0,022 USD | [41] |
| Video AI Kling 3.0 Omni | 0,084 USD/giây (0,6 unit) và 0,112 USD/giây (0,8 unit), không tiếng | [30] |
| Video AI Seedance 2.0 Mini 480p | ≈ 0,036 USD/giây (đầu vào chữ/ảnh) | [31] |
| LLM, VLM, embedding, ASR | Model local: 0đ. Khi gán API: Claude Haiku 5.5 theo mục 22.8 | [16] |
| Render FFmpeg | Máy sẵn có: không tính; thuê máy: đo ở benchmark | — |

**Tham số ước tính** **[GĐ] G22:** video 25 giây; lời thoại ≈ 450 ký tự; LLM cho Writer + Director + Critic + chấm video tự làm ≈ 16.500 token vào, 3.900 token ra; hệ số làm lại khi tạo ảnh/video AI 1,3; mỗi phân tích sản phẩm (≈ 6 credit từ v3.6; 23 credit theo mô hình v3.5) dùng cho 10 video; 100 video/ngày ≈ 3.000 video/tháng.

**Ước tính chi phí/video (model local):**

| Thành phần | Pipeline A | B-ảnh (2–3 ảnh mới, Batch 1K) | B-video ngắn (hook 4 giây) |
|---|---|---|---|
| Phần chia Discovery | 440–1.610đ | 440–1.610đ | 440–1.610đ |
| LLM, VLM | 0đ (gán API: ≈ 100đ) | 0đ (gán API: ≈ 100đ) | 0đ (gán API: ≈ 100đ) |
| TTS | 0–95đ | 0–95đ | 0–95đ |
| Ảnh/video AI | 0 | ≈ 2.390–3.590đ | ≈ 5.070đ (Seedance Mini 480p) – 11.820đ (Kling 720p) |
| **Tổng** | **≈ 440–1.705đ** | **≈ 2.830–5.295đ** | **≈ 5.510–13.525đ** |

- Từ v3.6 phần chia Discovery giảm vì J8a không tốn credit; các số ở bảng là cận trên, tính lại sau pilot **[GĐ] G22**.
- Phần chia Discovery: thấp khi 10 sản phẩm được phân tích lại mỗi tuần (≈ 986 credit/tháng, gói Pro, 3.000 video/tháng); cao khi mỗi ngày 10 sản phẩm mới (≈ 6.900 credit/tháng, gói Max + gói nạp 2.000).
- TTS Chirp 3: HD: 0đ đến ≈ 2.200 video/tháng (450 ký tự/video nằm trong 1 triệu ký tự miễn phí); ở 3.000 video/tháng bình quân ≈ 95đ/video. FPT.AI theo gói ≈ 90đ/video, phải trả trước.
- Ảnh AI bắt buộc gọi qua Batch, độ phân giải 1K. Gọi thường ≈ 1.810đ/ảnh làm riêng phần ảnh của B-ảnh lên ≈ 4.715–7.075đ, vượt trần.
- Video AI sinh trọn 15 giây (Kling 720p) ≈ 44.300đ/video riêng phần video: không dùng trong giai đoạn 1–2.
- Chưa gồm giờ công người duyệt, người đăng và người điền storyboard; chưa gồm tiền điện và khấu hao máy chạy model local.

**Trần chi phí trước khi render:**

1. Mỗi genome có `est_cost_vnd` tính từ `configs/production_cost.yaml` trước khi gọi TTS và model tạo ảnh/video.
2. `est_cost_vnd` > 5.000đ → hạ bậc: giảm ảnh mới (dùng lại thư viện ảnh của sản phẩm) → bỏ video AI ở hook → chuyển Pipeline A nếu có footage.
3. Vẫn vượt trần → `HUY` ở tầng plan, ghi lý do `cost_cap`.
4. Báo cáo tháng ghi chi phí thực tế/video theo pipeline và so với ước tính; lệch > 30% thì cập nhật đơn giá.

## 22.14. Chi phí pilot 100 video

| Hạng mục | Pipeline A | Pipeline B (B-ảnh, 3 ảnh/video) |
|---|---|---|
| Discovery: chọn sản phẩm ≈ 10 credit + 10 sản phẩm × ≈ 3 credit ≈ 40 credit | 0đ trong bản dùng thử FastMoss (300 credit, G27); hết bản thử thì Basic trả tháng 19 USD ≈ 514.000đ (500 credit) | Như cột bên |
| Tải và phân tích 100 video tham khảo (D7) | 0đ; thời gian máy tính vào G24 | Như cột bên |
| LLM, VLM (model local) | 0đ (gán API Claude Haiku 5.5 cho cả 100 video: ≈ 10.000đ) | Như cột bên |
| TTS Chirp 3: HD (≈ 45.000 ký tự) | 0đ (trong 1 triệu ký tự miễn phí) | 0đ |
| Ảnh AI × 100 video (Batch 1K, hệ số làm lại 1,3) | 0 | ≈ 359.000đ |
| **Tổng tiền dịch vụ** | **0–514.000đ (0–5.140đ/video)** | **≈ 359.000–873.000đ (≈ 3.590–8.730đ/video)** |
| Giờ công | Storyboard chỉ khi không tải được ≈ 2–5 phút/video; duyệt mẫu; đăng ≈ 3 phút/video **[GĐ] G17, G22** | Như cột bên |
| Thời gian máy | Lô model local đo ở bước P0 **[GĐ] G24** | Như cột bên |

- Pilot không dùng chế độ B, không cần gói Max.
- Khi phải mua Basic, chi phí/video của pilot cao hơn trạng thái ổn định vì phí gói chia cho 100 video.
- Ngân sách chạy quảng cáo thử do chuyên gia chi, không tính vào chi phí sản xuất.

---

# 23. Roadmap triển khai và Definition of Done

Roadmap chia ba giai đoạn theo yêu cầu "làm từng cái một, không triển khai song song" của chuyên gia. Giai đoạn 1 là pilot 100 video; giai đoạn 2 chỉ bắt đầu khi pilot đạt điều kiện ở mục 2.6; giai đoạn 3 đặc tả sau (mục 26).

## 23.1. Giai đoạn 1 – Pilot 100 video (làm ngay)

**Vai trò:**

| Vai trò | Việc |
|---|---|
| Chuyên gia | Chọn shop và 10 sản phẩm bán chạy; cấp kênh đã gắn giỏ; nhập ROI mục tiêu của ngành; xem nội dung mẫu; chạy GMV Max thử; xác nhận kết quả |
| Người vận hành | Mô tả video để L2 điền storyboard khi không tải được; đăng video và gắn giỏ (P1); nhập `tiktok_video_id` |
| Người duyệt | Duyệt blueprint, video đầu tiên của mỗi blueprint và mẫu 10% (mục 16.6) |
| Hệ thống | Mọi bước còn lại |

**Quy trình:**

| Bước | Việc | Mục |
|---|---|---|
| P0 | Chuẩn bị: (1) cài Ollama, kéo `qwen3.5:4b`, Vietnamese_Embedding, PhoWhisper; chạy `models check`, `models benchmark` (G24); (2) 3 ngày dùng thử FastMoss (đợt 1 chạy 10/12/2026: G1, G2, G18, G27, G28 đạt; G4, G9, G10 không đạt, chuyển sang D7): lấy dữ liệu D1 của 10 sản phẩm; (3) `reference fetch` 10 video, đo tỷ lệ lỗi (G29); S1 trên 10 video, người kiểm bản ghi (G30); (4) `models qualify` cho L2, L5, L7, L8, L10, V2, V3, S1 | 11.9, 11.10, 27 |
| P1 | Nhập shop, kênh (`cart_enabled`, ngành chính), tài khoản quảng cáo, ROI mục tiêu | 17.2, 4.6 |
| P2 | Với mỗi sản phẩm: J0, J1, J2A biến thể pilot (top 10 theo GMV, video đăng trong 90 ngày, 1 lần đo), J3, J4, D7 tải video, J8a dựng storyboard từ file rồi xóa file, J8b với hồ sơ mẫu (`preset`, CQI tư vấn) | 5.4, 7.3, 7.4 |
| P3 | Gắn nhãn: video top 10 qua cổng và không có nguyên nhân ngoài nội dung → `MAU_HOC` | 7.10 |
| P4 | Blueprint `one_to_one` cho từng video `MAU_HOC`; duyệt blueprint | 8.2, 8.5, 16.6 |
| P5 | `--pipeline auto` chọn A hoặc B-ảnh; tính chi phí ước tính; sinh 1 video/blueprint. Sản phẩm có < 10 video `MAU_HOC`: sinh thêm biến thể mutation L1–L2 từ blueprint có CQI cao nhất cho đủ 10 | 10.5, 13.6, 22.13 |
| P6 | QA kỹ thuật, cổng G-1…G-7 và cổng ngành, điểm kỹ thuật, duyệt mẫu; chuyên gia xem mẫu | 11.7, 16 |
| P7 | Kiểm tra trùng lặp; xếp hàng chờ ≤ 10 video/kênh/ngày. 100 video trên 1 kênh cần ≥ 10 ngày; chia nhiều kênh cùng ngành để rút ngắn | 17.5, 17.6 |
| P8 | Đăng theo P1; nhập `tiktok_video_id` | 17.4, 17.8 |
| P9 | Chuyên gia chạy GMV Max thử; nhập D3/D4 hằng ngày; gắn nhãn kết quả | 7.10, 17.8 |
| P10 | Khi video cuối đủ `khong_can_days`: báo cáo pilot, J10 lần đầu | 2.6, 7.11 |
| P11 | Đạt điều kiện ở mục 2.6 → giai đoạn 2. Không đạt → phân tích theo nhãn, theo video gốc, theo pipeline; sửa blueprint hoặc pipeline; chạy lại với nhóm sản phẩm khác | 2.6 |

**Thành phần cần xây cho pilot:**

- Nền tảng: `db.py`, `schemas.py`, `product_profiler.py`, `provider_base.py` + adapter FastMoss, `manual_import.py`, `reference_fetcher.py` (D7), `rights_guard.py`.
- Model: `src/models/` gồm `gateway.py`, `config.py`, `prompts.py`, `repair.py`, `usage_log.py`, `qualify.py`; provider `ollama`, `local_embedding`, `local_asr`, `fake`; `anthropic`, `gemini`, `openai_compatible` dựng sẵn để gán khóa.
- Discovery: `run_manager.py`, `category_profiler.py`, `collector.py` (J2A), `deduplicator.py`, `hard_filter.py`, `metrics.py` (1 lần đo), `cost_report.py`.
- Evaluation: `audio_analyzer.py` (Pass 2, S1), `visual_analyzer.py` (Pass 3, V3, pHash), `feature_extractor.py` (J8a + storyboard), `gates.py` (G-1…G-7, cổng ngành), `scorer.py` (CQI tư vấn), `labeler.py`.
- Blueprint: `blueprint_builder.py` chế độ `one_to_one`.
- Sản xuất: `writer.py`, `critic.py` (điểm kỹ thuật), `audio_engine.py`, `subtitle_gen.py`, `video_renderer.py`; `pipeline_a.py` hoặc `pipeline_b.py` bậc B-ảnh; `mutation.py` chỉ L1–L2.
- Publishing: `channel_registry.py`, `channel_matcher.py`, `duplicate_check.py` (gồm chống chép với video gốc), `publish_queue.py`, `publish_package.py`, `results_import.py`.

**Không làm trong pilot:** chế độ B, J2B, J2C, J2D, TrendScore theo nhóm so sánh danh mục, quy trình 8 bước, kiểm kappa, Evolution nhiều thế hệ, crossover, Remotion, video AI trọn thời lượng.

**DoD pilot:**

- Có giả định G1–G4, G9, G10, G17, G18, G24, G25, G27, G29, G30 đã xác minh hoặc có phương án thay thế ghi rõ.
- Các tác vụ model dùng trong pilot đã chạy `models qualify`; tác vụ chưa đạt có model dự phòng hoặc người làm thay, ghi trong `docs/decisions.md`.
- 10 sản phẩm × 10 video đã đăng; mỗi video truy được về video gốc, blueprint, genome và kênh.
- 0 asset có nguồn `reference_only` trong video đã đăng; 0 video trượt cổng được đăng.
- `data/reference_cache/` rỗng sau mỗi lô; mọi video tham khảo đã tải có `media_deleted_at`.
- 0 video đã đăng vượt ngưỡng chống chép với video gốc (mục 17.6).
- Không vượt hạn mức đăng của kênh.
- Chi phí thực tế lệch ≤ 30% so với ước tính ở mục 22.14.
- Báo cáo pilot đủ các KPI ở mục 2.6.

## 23.2. Giai đoạn 2 – Mở rộng sau pilot

Các sprint dưới đây giữ nội dung của v3.3; phần đã xây trong pilot không làm lại. Thứ tự ưu tiên: chế độ B và hồ sơ đánh giá cho các mặt hàng đã có dữ liệu pilot → Evolution nhiều thế hệ → 100 video/ngày trên nhiều kênh → đường đăng P2 nếu G19 được xác minh.

### Sprint 0 – Foundation & Product Data

**Trọng tâm:** database, product profile, product claims, provider interface, job state, asset rights.

**Files:** `db.py`, `schemas.py`, `product_profiler.py`, `provider_base.py`, `rights_guard.py`.

**DoD:**

- Import được một sản phẩm.
- Lưu product profile và claims.
- Provider interface có mock provider.
- Manual URL import hoạt động.
- Database có migration/version.
- Đã xác minh giả định G1–G4, G7 trước khi bật nguồn D1 thật; `terms_reviewed_at` đã điền.

### Sprint 1 – Trend Discovery & Ranking MVP (J0–J7)

**Trọng tâm:** run + ngân sách, hồ sơ danh mục, thu thập theo sản phẩm/danh mục, dedup + cụm reup, snapshot, chỉ số doanh số, TrendScore, nhãn và danh sách, báo cáo chi phí.

**Files:** `run_manager.py`, `category_profiler.py`, `collector.py`, `normalizer.py`, `deduplicator.py`, `hard_filter.py`, `metrics.py`, `trend_scorer.py`, `trend_labeler.py`, `relevance_ranker.py`, `query_planner.py`, `cost_report.py`.

**DoD:**

- Chế độ A chạy được cho một sản phẩm: kết quả sơ bộ sau lần đo 1, kết quả xác nhận sau lần đo 2.
- Chế độ B chạy được cho một danh mục theo hồ sơ nhịp.
- Snapshot không ghi đè; số liệu thiếu để `null`.
- Phân loại A/B/C/D/X; hiển thị riêng relevance, TrendScore và lý do chọn.
- Không video `REPOST` nào trong Top Trend.
- `cost_report` khớp số dư nguồn (lệch ≤ 2 credit); hạ cấp run khi vượt ngân sách.
- Có bộ `precision@20` được đánh giá thủ công.

### Sprint 2 – Video Evaluation & Creative Blueprint (J8a, J8b, J9, Module 3)

**Trọng tâm:** trích đặc trưng, cổng, chấm CQI theo hồ sơ mặt hàng, quy trình 8 bước cho mặt hàng đầu tiên, insight danh mục, blueprint từ `MAU_HOC`.

**Files:** `feature_extractor.py`, `gates.py`, `scorer.py`, `labeler.py`, `profile_builder.py`, `agreement.py`, `category_insight.py`, `blueprint_builder.py`; `audio_analyzer.py`, `visual_analyzer.py` cho media có quyền.

**DoD:**

- 7 hồ sơ mẫu nạp được; một mặt hàng đi hết bước 1–7 với mẫu chuẩn ≥ 40 video.
- Kappa người–người và LLM–người ≥ 0,6 trên 30 video; AUC CQI trên mẫu chuẩn ≥ 0,65.
- Mọi điểm có `evidence`; tiêu chí thiếu đầu vào để `null`; phiếu chấm có `profile_version`.
- Video trượt cổng không bao giờ nhận `MAU_HOC`.
- Chấm lại theo phiên bản hồ sơ mới không tốn credit.
- Blueprint chỉ từ nguồn hợp lệ theo mục 8.5; có `source_eval`, `target_criteria`; không lấy nguyên văn câu thoại nguồn.

### Sprint 3 – Footage Pool & Pipeline A MVP

**Trọng tâm:** ingest footage có quyền, clip segmentation, VLM tag, clip retrieval, voiceover, FFmpeg renderer.

**Files:** `pool_indexer.py`, `clip_retriever.py`, `pipeline_a.py`, `audio_engine.py`, `video_renderer.py`.

**DoD:**

- Nạp 10–20 footage.
- Tạo clip inventory có role tags.
- Chọn visual sequence và viết voiceover khớp cảnh.
- Tạo video dọc hoàn chỉnh có subtitle và BGM.
- Có manifest và post-render QA.

### Sprint 4 – Genome & Evolution Engine

**Trọng tâm:** seed population, mutation, crossover, fitness pre-publish, diversity, lineage.

**Files:** `genome.py`, `population.py`, `seed_generator.py`, `mutation.py`, `crossover.py`, `fitness.py`, `selection.py`.

**DoD:**

- Tạo được population từ blueprint.
- Sinh được controlled mutation và exploratory mutation.
- Crossover chỉ giữa genome tương thích.
- Mọi child có parent IDs và event history.
- Có kiểm tra duplicate genome/near-duplicate plan.
- Pre-publish fitness dùng `CQI_cat` theo hồ sơ mặt hàng + điểm kỹ thuật; nhãn `DANG/SUA/HUY` có vòng sửa tối đa 2.
- Render được một subset candidate đã qua preflight.

### Sprint 5 – Performance Feedback & Evolution Loop

**Trọng tâm:** cập nhật metrics từ GMV Max/Shop Creative Hub, nhãn kết quả, experiment context, actual fitness, J10 và next generation.

**Files:** `performance_metrics`, `experiments`, `generation_manager.py`, `calibration.py`, `orchestrator.py`.

**DoD:**

- Nhập metric theo run/variant, gồm chi tiêu, chi phí/đơn, tỷ lệ xem 2s/6s.
- Lưu snapshot, không ghi đè lịch sử.
- Gắn nhãn kết quả `CHUA_DU_DU_LIEU`, `KHONG_CAN` … `KEM` với m là chi phí/đơn bình quân của chiến dịch, `S_min = 3 × m`, hai luật cắt 1,5m và 20% tệ nhất trong top N theo chi tiêu; phân biệt winner attention và winner conversion.
- J10 chạy khi có ≥ 30 video tự làm có nguồn gốc ghi rõ: xuất `calibration_<yyyymm>.json`, phiên bản mới của `trend_scoring.yaml` và `eval_profile` khi đạt điều kiện phát hành.
- Báo cáo tỷ lệ trúng theo `eval_label` của video tham khảo so với nhóm đối chứng.
- Chọn parent cho thế hệ tiếp theo theo policy.
- Có exploration quota và diversity check.

### Sprint 6 – Pipeline B: Consistent AI Character

**Trọng tâm:** Character Bible, reference assets, AI scene generation adapter, consistency/product fidelity QA.

**Files:** `character_manager.py`, `pipeline_b.py`, `media_generation_backend.py`, `product_fidelity.py`.

**DoD:**

- Một character ID giữ được nhận diện qua một batch test.
- Scene assets truy vết được prompt/model/reference.
- Product fidelity được kiểm tra.
- Voice/character consistency được QA.
- Có AIGC disclosure status.

### Sprint 7 – Optimization & Optional Advanced Features

- Remotion overlay.
- Embedding retrieval khi kho lớn.
- Adaptive mutation rate.
- Multi-objective/Pareto selection.
- Bandit-based allocation cho candidate test.
- QLoRA/DPO nếu dữ liệu đủ chất lượng.

**Không bắt đầu Sprint 7 trước khi các sprint trước có benchmark.**

## 23.3. Giai đoạn 3 – Các module vận hành

Booking KOC, tự tối ưu GMV Max, chăm sóc khách hàng, vận hành gian hàng: đặc tả sau (mục 26). Chỉ bắt đầu khi giai đoạn 2 đã chạy ổn định.

---

# 24. Test plan và Acceptance Criteria tổng thể

| ID | Kiểm thử | Kết quả cần đạt |
|---|---|---|
| DISC-01 | Product query expansion | Có nhóm exact/category/feature/pain/use-case/format; J2C chỉ chạy khi < 50 ứng viên sau J4 |
| DISC-02 | Manual URL import | Chuẩn hóa URL và tạo video record |
| DISC-03 | Dedup | Không tạo record trùng platform video ID trong cùng corpus |
| DISC-04 | Snapshot metrics | Lưu nhiều thời điểm, không ghi đè |
| RANK-01 | Missing metrics | Một snapshot: chỉ tính tốc độ trung bình, `conf_flag = single_snapshot`, chỉ nhãn `WATCH` |
| RANK-02 | Relevance class | Phân biệt direct/equivalent/category/format/irrelevant theo đường thu thập |
| TREND-01 | Xác nhận trend | Không video nào vào Top Trend khi chưa có ≥ 2 lần đo cách nhau ≥ 12 giờ |
| TREND-02 | Rò rỉ reup | Cụm reup chỉ giữ bản gốc; 0 video `REPOST` trong Top Trend |
| TREND-03 | Nhóm so sánh | Nhóm < 30 video tự hạ cấp (bỏ price_band → cấp 2); Top Ads ở nhóm riêng |
| TREND-04 | Ngân sách | Run ước tính vượt 110% ngân sách ngày được hạ cấp đúng thứ tự mục 22.12 |
| TREND-05 | Đối soát chi phí | Credit ghi nhận khớp số dư nguồn trước/sau run, lệch ≤ 2 |
| TREND-06 | Dữ liệu thiếu | Trường thiếu để `null`; `score_completeness` phản ánh đúng; không nội suy |
| EVAL-01 | Cổng không bù bằng điểm | Video trượt bất kỳ cổng nào nhận `LOAI_CONG`/`HUY` dù CQI = 1 |
| EVAL-02 | Thiếu đầu vào | Tiêu chí thiếu đầu vào là `null`, không phải 0; `cqi_completeness < 0,7` buộc người duyệt |
| EVAL-03 | Áp trục | Trọng số sau khi nhân hệ số nằm trong [0,5; 5]; α lấy giá trị nhỏ nhất; mức trục ghi vào hồ sơ |
| EVAL-04 | Nhãn video cào về | Bốn tổ hợp TrendScore top 20% × CQI ≥ ngưỡng cho đúng 4 nhãn ở mục 7.10 |
| EVAL-05 | Nhãn trước đăng | Vùng [ngưỡng − 0,10; ngưỡng) cho `SUA`; quá 2 vòng `SUA` thành `HUY` |
| EVAL-06 | Chấm lại theo phiên bản | Đổi phiên bản hồ sơ → phiếu mới, phiếu cũ giữ nguyên, 0 lệnh gọi D1 |
| EVAL-07 | Ngành đặc biệt | Video TPBVSK và mẹ & bé không thể sang trạng thái đăng khi chưa có người duyệt |
| EVAL-08 | Cổng ngành | Thiếu câu khuyến cáo bắt buộc của TPBVSK → trượt cổng; sản phẩm thuộc danh mục cấm quảng cáo bị loại ở J4 |
| EVAL-09 | Evidence | Mọi điểm khác `null` có mốc giây + mô tả; không chứa nguyên văn lời thoại nguồn quá giới hạn cấu hình |
| CALIB-01 | Trộn trọng số | Với n0 = 50: n = 0 cho trọng số mặc định; n = 50 cho trung bình hai trọng số |
| CALIB-02 | Kiểm soát nhiễu | `CHUA_DU_DU_LIEU`, `PAID_DRIVEN`, video ngày sale lớn không vào tập học |
| CALIB-03 | Phát hành phiên bản | Phiên bản mới chỉ thay khi AUC không thấp hơn và kappa LLM–người không giảm trên 30 video chấm song song |
| EVAL-10 | CQI tư vấn | Hồ sơ `preset`/`calibrated`: video top 10 qua cổng, không có nguyên nhân ngoài nội dung, CQI dưới ngưỡng vẫn nhận `MAU_HOC` với `cqi_advisory = true` |
| EVAL-11 | Cổng G-7 | Video vi phạm một mục "Không được" bị chặn ở cả video cào về và video tự làm; video chỉ có nhân vật xinh, trang phục mức mặc ra phố, tạo dáng thời trang thì qua cổng; trường hợp nghi ngờ có cờ `g7_review` |
| LABEL-01 | m bình quân | m tính bằng tổng chi ÷ tổng đơn của chiến dịch trong cửa sổ 7 ngày, không phải trung vị |
| LABEL-02 | `KHONG_CAN` | Video chạy đủ `khong_can_days` mà chi tiêu < `S_min` nhận `KHONG_CAN`, không còn `CHUA_DU_DU_LIEU` |
| LABEL-03 | Hai luật cắt | Trong top N theo chi tiêu: chi phí/đơn > 1,5m hoặc thuộc 20% cao nhất → `KEM`; ngoài top N không nhận `KEM` |
| PILOT-01 | Một lệnh | `pipeline run` với một link sản phẩm cho ra ≤ 10 video ở hàng chờ đăng, mỗi video có blueprint `one_to_one` và nguồn gốc |
| PILOT-02 | Không dùng asset gốc | Video có bất kỳ asset nguồn `reference_only` bị chặn ở pre-render QA |
| PILOT-03 | Storyboard thiếu nguồn | Nguồn không có mốc thời gian → tác vụ storyboard chuyển cho người vận hành, blueprint chờ đến khi có storyboard |
| COST-01 | Trần chi phí | Genome có chi phí ước tính > 5.000đ được hạ bậc; vẫn vượt thì `HUY` với lý do `cost_cap` |
| PUB-01 | Khớp kênh | Video không được xếp vào kênh khác ngành hoặc kênh `cart_enabled = false` |
| PUB-02 | Hạn mức | Không quá `daily_post_cap` (≤ 15) video/kênh/ngày; khoảng cách tối thiểu giữa 2 bài được giữ |
| PUB-03 | Trùng lặp | Video vượt ngưỡng giống video gốc hoặc giống video đã đăng bị `blocked_duplicate` và quay lại Evolution |
| PUB-04 | Ghi nhận sau đăng | `publish_item` trạng thái `posted` phải có `tiktok_video_id` và `posted_by`; số liệu D3/D4 nối đúng video |
| APPR-01 | Duyệt theo mẫu | Blueprint và video đầu tiên của mỗi blueprint luôn có `approved_by`; video ngành đặc biệt 100% có `approved_by` |
| ANAL-01 | Blueprint | Có hook/body/visual/pacing/CTA/transfer notes; nguồn hợp lệ theo mục 8.5; có `source_eval`, `target_criteria` |
| ASSET-01 | Rights guard | Chặn asset reference-only khỏi production pool |
| GEN-01 | Seed population | Sinh đúng số candidate hợp lệ theo yêu cầu hoặc báo thiếu |
| GEN-02 | Mutation | Ghi lại locus thay đổi và parent genome |
| GEN-03 | Crossover | Chặn tổ hợp gene không tương thích |
| GEN-04 | Diversity | Population không bị một blueprint/lineage chiếm toàn bộ ngoài cấu hình |
| LLM-01 | Constrained JSON | Schema hợp lệ hoặc fail có log/retry |
| LLM-02 | Claim grounding | Claim không có nguồn bị block/review |
| MODEL-01 | Đổi model qua cấu hình | Đổi `tasks.<mã>.model` trong `models.yaml` không cần sửa code; chạy được với provider `fake` |
| MODEL-02 | Sửa JSON và dự phòng | Phản hồi sai schema → gửi lại tối đa `retries` lần → model dự phòng → `review_required`; mỗi lần gọi có một dòng `model_calls` |
| MODEL-03 | Test không có mạng | Toàn bộ test chạy với provider `fake`, 0 kết nối mạng |
| MODEL-04 | Giới hạn ngữ cảnh | Prompt vượt `num_ctx − max_tokens` sau khi rút gọn bị chặn với `context_overflow`, không gọi model |
| MODEL-05 | Trạng thái kiểm định | Lệnh `--live` từ chối tác vụ `trial` khi không có `--allow-trial`; đổi model, `digest` hoặc `prompt_version` đưa tác vụ về `trial` |
| MODEL-06 | Năng lực model | Nạp cấu hình lỗi khi tác vụ có ảnh trỏ tới model không có `vision`, hoặc `num_ctx` vượt `max_ctx` |
| MODEL-07 | Khóa API | Code không đọc biến `ANTHROPIC_API_KEY`; khóa của pipeline chỉ đọc từ biến tiền tố `SVF_` |
| SRC-01 | Probe nguồn D1 | `source probe` lưu phản hồi thô từng tool và ghi credit trước/sau; lệnh rỗng ghi 0 credit |
| REF-01 | Phạm vi tải | Không có `--live` thì không kết nối mạng; `reference fetch` chỉ tải URL có trong `discovered_videos`; không gửi cookie, không dùng proxy; giãn cách ≥ `min_interval_sec`; dừng khi đạt `max_videos_per_day` |
| REF-02 | Bị chặn | Phản hồi 403/429 hoặc trang xác minh → dừng lô, `download_status = blocked`, video chuyển sang storyboard người vận hành; không thử cách khác |
| REF-03 | Xóa sau phân tích | Sau `reference analyze`, thư mục của video trong `data/reference_cache/` không còn; có `media_deleted_at`; `transcript_text`, `frame_phashes_json` được giữ |
| REF-04 | Không vào production | Edit plan tham chiếu file trong `data/reference_cache/` hoặc asset nguồn `reference_only` bị chặn ở pre-render QA |
| REF-05 | Chống chép | Video mới có độ giống lời với video gốc ≥ 0,85, hoặc có khung hình trùng mã băm với video gốc, bị chặn trước hàng chờ |
| REF-06 | Lời gốc không vào bước viết | Prompt của L5, L6, L7, L9 không chứa `transcript_text` (kiểm bằng provider `fake` ghi lại prompt) |
| DISC-05 | Đơn vị giá | Giá chuẩn hóa ra đồng khớp `price_display` với fixture của 5 tool FastMoss |
| DISC-06 | Hàng quà tặng | Fixture bảng xếp hạng ngày 10/12/2026: đúng 8 sản phẩm bị đánh dấu `nghi_qua_tang` |
| DISC-07 | Kỳ và cập nhật | J2A pilot gọi `time_range_days = 90`; hai snapshot cùng `source_updated_at` không tạo tốc độ tăng |
| PIPE-A-01 | Visual-first script | Lời thoại khớp visual sequence |
| PIPE-B-01 | Character consistency | Character identity nhất quán trong test batch |
| PIPE-B-02 | Product fidelity | Không biến dạng thuộc tính sản phẩm quan trọng |
| AUDIO-01 | Vietnamese TTS | Phát âm tên sản phẩm/số liệu qua bộ test |
| AUDIO-02 | Alignment | Timestamp được kiểm tra, lỗi alignment có fallback |
| RENDER-01 | Output format | FFprobe xác nhận codec/resolution/fps/audio |
| QA-01 | Black frame/audio silence | Phát hiện lỗi trước khi đánh dấu complete |
| FEEDBACK-01 | Metrics update | Metric gắn đúng run/genome và observed time; nhãn kết quả đúng ngưỡng `S_min`, m, 1,5m |
| EVOLVE-01 | Next generation | Dùng actual fitness khi đủ dữ liệu, giữ exploration quota |

---

# 25. Quy tắc quyết định quan trọng

1. **Tìm video là một module chính, không phải bước nhập liệu phụ.** Discovery phải có thu thập theo sản phẩm và danh mục, snapshot, relevance và ranking; query expansion chỉ dùng khi thiếu ứng viên.
2. **Không chọn chỉ vì nhiều view.** Video phải được xét relevance với sản phẩm, doanh số của chính video, chất lượng nội dung và creative transferability.
3. **Video top trend được đo bằng doanh số và tốc độ tăng, xác nhận qua ≥ 2 lần đo.** View và tương tác chỉ là thước đo phụ; nếu không có số liệu doanh số, chỉ được kết luận về attention/engagement.
4. **Zero-shot là cách khởi tạo candidate; Evolution là cách quản lý và chọn lọc candidate.** Không nhầm hai khái niệm.
5. **Giữ Modular Matrix H/B/P/C và mở rộng thành Genome H/B/P/C/V/E cùng gene riêng từng pipeline.**
6. **Không render toàn bộ mutation.** Phải có staged filtering và budget.
7. **Pipeline A và B dùng chung Discovery/Evolution nhưng có production compiler riêng.**
8. **Pipeline A chọn hình trước rồi viết thoại theo hình.**
9. **Pipeline B khóa Character Identity và kiểm soát Product Fidelity.**
10. **Claim phải có nguồn; asset phải có quyền.** Không có bằng chứng thì không được biến thành lời khẳng định.
11. **Mutation phải thay đổi ý tưởng/biến thể sáng tạo hợp lệ, không phải biến đổi kỹ thuật nhằm né hệ thống phát hiện nội dung trùng lặp.**
12. **Actual performance chỉ được dùng khi hiểu bối cảnh đăng tải và đủ dữ liệu.**
13. **Không fine-tune model trước khi có dataset thắng/thua đủ sạch và có nhãn đáng tin cậy.**
14. **Mọi output phải có lineage và manifest.**
15. **Chỉ học từ video `MAU_HOC`.** Top Trend có CQI dưới ngưỡng không được dùng làm khuôn kịch bản.
16. **Cổng không bù bằng điểm.** Trượt một cổng thì không xếp hạng, không làm mẫu học, không đăng.
17. **Mọi điểm số so trong cùng mặt hàng.** Mỗi mặt hàng có hồ sơ đánh giá riêng, có phiên bản và trạng thái.
18. **Kết quả thật thắng điểm dự đoán.** Khi CQI và nhãn kết quả mâu thuẫn, nhãn kết quả quyết định và video vào tập hiệu chỉnh ưu tiên.
19. **Bộ đánh giá phải chứng minh được giá trị:** kappa ≥ 0,6, AUC ≥ 0,65 trên mẫu chuẩn và ≥ 0,6 trên video tự làm; không đạt thì quay lại bước 5.
20. **Thực phẩm bảo vệ sức khỏe và mẹ & bé luôn qua người duyệt trước khi đăng.**
21. **Không tự viết bot tìm kiếm hay duyệt TikTok, không xoay IP, không vượt CAPTCHA, không đăng nhập để tải.** Chỉ dùng nguồn D1–D7; D7 chỉ tải URL đã biết, theo giới hạn ở mục 5.3.
22. **Pilot trước, mở rộng sau, không triển khai song song.**
23. **CQI chỉ có quyền loại video khi hồ sơ ở trạng thái `production`.** Trước đó học theo video đã bán được, CQI là tư vấn.
24. **Không dùng hình, tiếng, footage, nguyên văn lời của video gốc.** Video tham khảo chỉ tải để phân tích và xóa ngay sau đó; học cấu trúc qua storyboard và kịch bản diễn giải; video mới giống video gốc bị chặn (mục 17.6).
25. **Đo như chuyên gia đo:** m là chi phí/đơn bình quân của chiến dịch; cắt theo 1,5m hoặc 20% tệ nhất trong top N chi tiêu; không được phân bổ chi tiêu sau N ngày là tín hiệu âm.
26. **Trần chi phí 5.000đ/video được kiểm trước khi render.**
27. **Đăng đúng kênh, đúng ngành, trong hạn mức, qua đường đăng hợp lệ.**
28. **Mọi lệnh gọi model đi qua Model Gateway; đổi model bằng cấu hình, không sửa code.**
29. **Model chỉ chạy thật khi đã qua cổng kiểm định của đúng tác vụ.** Chưa qua thì dùng model dự phòng hoặc người làm thay.
30. **Lời thoại nguyên văn của video gốc không vào bước viết.** `transcript_text` chỉ dùng cho gom cụm reup và kiểm tra chống chép.

---

# 26. Giai đoạn 3 – Các module vận hành (đặc tả sau)

Mục giữ chỗ. Nội dung sẽ viết ở phiên bản sau, theo yêu cầu Y9 (mục 1.5): booking KOC, tự tối ưu GMV Max, chăm sóc khách hàng, vận hành gian hàng.

Dữ liệu sẵn có trong v3.4 để nối vào giai đoạn 3: `shops`, `channels`, `ad_accounts`, `performance_metrics`, `category_profiles.ads_json` (ROI mục tiêu, luật cắt, top N, cửa sổ đánh giá).

---

# 27. Giả định phải xác minh trước khi vận hành

| Mã | Giả định | Cách xác minh | Phần bị ảnh hưởng nếu sai |
|---|---|---|---|
| G1 | Gói MCP của FastMoss có dữ liệu VN — **đạt** (10/12/2026) | Hỏi FastMoss hoặc chạy thử 1 lệnh bảng xếp hạng vùng VN | Nguồn D1 (mục 5.1) |
| G2 | `page_size` = 10 — **đạt**: tối đa 10 bản ghi/trang, 500 trang | Gọi thử, đọc số bản ghi tối đa/trang | Mô hình credit (mục 22.9) |
| G3 | Lệnh có dữ liệu ≈ 1 credit (đo 10/12/2026 theo tổng: 14 lệnh, 9 credit); còn đo riêng danh sách rỗng, `video_data_trends`, `product_sales_trend` | Đối chiếu số dư trước/sau 1 lệnh | Mô hình credit |
| G4 | Phân tích nội dung của D1 trả về lời thoại/kịch bản — **không đạt** (rỗng với 6/6 video thử); thay bằng D7 + S1 | Gọi thử trên 3 video | J8a; tiêu chí cần lời thoại |
| G5 | Chu kỳ cập nhật số liệu của nguồn ≤ 24h; ngày 10/12/2026 một video thử có số liệu 16 ngày chưa cập nhật | Đo bằng quy tắc ở J5 trong 7 ngày đầu | `refresh_hours` |
| G6 | Phí giao dịch thẻ quốc tế 3% | Biểu phí của ngân hàng phát hành thẻ | Quy đổi VND |
| G7 | Điều khoản TikTok áp dụng cho VN có điều cấm thu thập tự động tương tự bản Mỹ; D7 chấp nhận rủi ro này cho pilot (D-013) | Đọc bản điều khoản VN hiện hành trước giai đoạn 2 | Danh sách nguồn được dùng; D7 |
| G8 | Hệ số "40% rơi khỏi trang đã lấy", "40% sản phẩm cần mở rộng", "20% cache" | Đo trong 2 tuần đầu, cập nhật mục 22.9 | Mô hình credit |
| G9 | Lời thoại của D1 có mốc thời gian — **không đạt**; thay bằng S1 trên file D7 | Gọi thử trên 3 video | `evidence` theo giây; A-1, A-3, C-6 |
| G10 | D1 cung cấp đủ khung hình để VLM chấm A-5, A-6, C-2 — **không đạt** (chỉ có ảnh bìa); thay bằng Pass 3 trên file D7 | Gọi thử trên 3 video | `cqi_completeness` |
| G11 | Báo cáo GMV Max có tỷ lệ xem 2s/6s theo từng video | Kiểm tra Ads Manager / API for Business | Nhãn `TOT_CHU_Y`, `winner_balanced` |
| G12 | Token J8a + J8b ≈ 6.500 vào / 1.900 ra mỗi video; người chấm ≈ 3–4 phút/video | Đo trên 30 video đầu | Chi phí LLM, giờ công |
| G13 | 20% video tự làm thuộc nhóm đối chứng của J10 | Quyết định của nhóm vận hành | Độ tin của phép so `MAU_HOC` với đối chứng |
| G14 | Ngưỡng điểm kỹ thuật 7/10 cho nhãn `DANG` | Đo trên 30 video tự làm đầu | Tỷ lệ `SUA` |
| G15 | Giá trị khởi điểm của bộ đánh giá: mẫu chuẩn 60; kappa 0,6; AUC 0,65 và 0,6; ngưỡng CQI khởi điểm; α và hệ số 5 trục; n0 = 50; `S_min = 3m`; top 30%; `cqi_completeness` 0,7; mẫu đối chứng 10/tuần | Điều chỉnh khi có dữ liệu từ ≥ 3 mặt hàng | Nhãn và trọng số |
| G16 | Tóm tắt pháp lý ở mục 7.8 khớp toàn văn hiện hành | Đối chiếu toàn văn luật, nghị định; tư vấn pháp lý | Cổng ngành |
| G17 | Người vận hành mô tả video để L2 điền storyboard ≈ 2–5 phút/video khi không tải được; đăng và gắn giỏ ≈ 3 phút/video | Đo trên 20 video đầu của pilot | Giờ công pilot, năng suất |
| G18 | Nguồn D1 sắp được video của một sản phẩm theo GMV — **đạt**; kỳ lọc theo ngày đăng, chỉ 7/14/28/90 ngày, pilot dùng 90 | Gọi thử trên 1 sản phẩm | Biến thể pilot (mục 5.4) |
| G19 | Có công cụ lập lịch bên thứ ba được TikTok duyệt gắn được sản phẩm TikTok Shop VN khi đăng | Thử trên 1 kênh | Đường đăng P2 (mục 17.4) |
| G20 | Hạn mức 10 video/kênh/ngày, khoảng cách 30 phút, ngưỡng trùng lặp (lời ≥ 0,85; hash khung hình) đủ an toàn | Theo dõi cảnh cáo và phân phối của kênh trong pilot | Mục 17.5, 17.6 |
| G21 | `khong_can_days` = 7; ngưỡng p(reach) ≤ 0,2 cho nguyên nhân ngoài nội dung | Đối chiếu với nhận định của chuyên gia trên dữ liệu pilot | Nhãn `KHONG_CAN`, `THANG_NGOAI_NOI_DUNG` |
| G22 | Tham số chi phí sản xuất: video 25 giây, ≈ 450 ký tự lời, ≈ 16.500/3.900 token LLM, hệ số làm lại 1,3, 2–3 ảnh mới/video B-ảnh, 1 phân tích sản phẩm cho 10 video | Đo trên 100 video pilot | Mục 22.13, 22.14 |
| G23 | Báo cáo GMV Max xuất được chi tiêu, đơn, GMV theo từng video và theo chiến dịch | Xuất thử báo cáo 1 chiến dịch | Nhãn kết quả, m, ROI |
| G24 | `qwen3.5:4b` chạy xong các tác vụ L và V của 100 video trong ≤ 4 giờ/ngày trên RTX 4050 6 GB; `qwen3.5:9b` dùng được khi cần | `models benchmark` trên 10 video | Năng suất 100 video/ngày; lịch chạy ban đêm |
| G25 | `qwen3.5:4b` qua cổng kiểm định cho L2, L5, L7, L8, L10, V2 | `models qualify` trên fixtures D2, D11 | Tác vụ không đạt gán API (≈ 100đ/video) hoặc người làm |
| G26 | Ngưỡng của cổng kiểm định ở mục 11.10 | Xem lại sau 100 video pilot | Chất lượng đầu ra model |
| G27 | Bản dùng thử FastMoss 3 ngày đủ credit và mở đủ tool cho Discovery của 10 sản phẩm pilot — credit **đạt** (300 credit, 3 đợt × 100/24 giờ; pilot ≈ 40 credit); các tool đã gọi không báo cần gói cao hơn | `fastmoss whoami` ngày đầu | Chi phí pilot (mục 22.14) |
| G28 | FastMoss có tool xếp hạng video theo danh mục cho J2B — không có tool riêng; **thay bằng** `video_search` lọc danh mục, sắp `units_sold` | Đã thử 10/12/2026 | Chế độ B (mục 22.9) |
| G29 | `yt-dlp` tải được video TikTok VN theo URL, không đăng nhập, tỷ lệ lỗi ≤ 10% ở giãn cách 15 giây | `reference fetch` 10 video ở bước P0 | J8a dựng từ file; giờ công storyboard |
| G30 | PhoWhisper (S1) nhận đúng lời tiếng Việt khi có nhạc nền, đủ để dựng storyboard và kiểm chống chép | Người kiểm 10 bản ghi ở bước P0; `models qualify --task S1` | Storyboard; A-1, A-3, C-6; mục 17.6 |
| G31 | Ngưỡng mã băm khung hình (Hamming ≤ 4) bắt được khung hình lấy từ video gốc mà không chặn nhầm cảnh tự quay của cùng sản phẩm | Thử trên các video pilot đầu | Mục 17.6 |

---

# 28. Nguồn tham khảo và ghi chú tuân thủ

Các trang chính sách có thể thay đổi. Trước khi triển khai thực tế và định kỳ sau đó, cần kiểm tra lại chính sách áp dụng cho quốc gia, loại tài khoản, ngành hàng và loại nội dung đang sử dụng.

1. TikTok Shop Vietnam – [Nội dung do AI tạo ra (AIGC)](https://seller-vn.tiktok.com/university/essay?default_language=vi-VN&knowledge_id=6832782790018833), cập nhật hiển thị ngày 09/12/2026. Hướng dẫn nhấn mạnh nội dung AI phải tuân thủ chính sách, thể hiện đúng sản phẩm, không tạo kết quả giả hoặc câu chuyện giả để gây áp lực mua hàng.
2. TikTok Shop – [TikTok Shop Content Policy](https://seller-vn.tiktok.com/university/essay?knowledge_id=6837773789480706). Yêu cầu nội dung quảng bá chính xác, hữu ích và có thể xác minh; nội dung AIGC phải tuân thủ quy định về AIGC và nhãn phù hợp.
3. TikTok For Business – [About Creative Center](https://ads.tiktok.com/help/article/about-the-creative-tips-finder). Creative Center cung cấp tài nguyên sáng tạo, trend, ví dụ quảng cáo và Top Ads; Top Ads là tập quảng cáo hiệu suất cao, không đại diện toàn bộ video organic.
4. TikTok – [Terms of Service](https://t.tiktok.com/legal/page/us/terms-of-service/en). Điều khoản có thể khác nhau theo khu vực; cần kiểm tra đúng bản điều khoản áp dụng và không thiết kế hệ thống để vượt cơ chế kiểm soát truy cập.

**Bổ sung v3.3 – nền tảng, dữ liệu và chi phí**

5. TikTok – [Introduction to the TikTok recommendation system](https://www.tiktok.com/transparency/recommendation-system/).
6. TikTok Newsroom – [How TikTok recommends videos #ForYou](https://newsroom.tiktok.com/en-us/how-tiktok-recommends-videos-for-you/).
7. TikTok Community Guidelines – [Integrity and Authenticity](https://www.tiktok.com/community-guidelines/en/integrity-authenticity/).
8. TikTok for Developers – [Research Tools](https://developers.tiktok.com/products/research-api).
9. TikTok for Developers – [Commercial Content API](https://developers.tiktok.com/products/commercial-content-api).
10. TikTok Ads Help – [Top Products](https://ads.tiktok.com/help/article/how-to-use-top-products), [Top Ads](https://ads.tiktok.com/help/article/top-ads), [Shop Creative Hub](https://ads.tiktok.com/help/article/about-shop-creative-hub).
11. TikTok for Business – [GMV Max](https://ads.tiktok.com/business/en-US/blog/gmv-max-automate-shop-roi).
12. TikTok Ads Help – [About Product GMV Max](https://ads.tiktok.com/help/article/about-product-gmv-max).
13. FastMoss – [MCP pricing](https://developers.fastmoss.com/mcp/pricing.html), đọc 08/12/2026.
14. FastMoss – [API overview](https://developer.fastmoss.com/api/overview.html).
15. Kalodata – [Pricing 2026 (tổng hợp bên thứ ba)](https://creatify.ai/blog/kalodata-pricing-plans-and-what-you-ll-actually-pay-in-2026), [Knowledge Base](https://www.kalodata.com/knowledge.html).
16. Anthropic – [Claude pricing](https://platform.claude.com/docs/en/about-claude/pricing).
17. [Tỷ giá Vietcombank 06/12/2026](https://webgia.com/ty-gia/vietcombank/06-12-2026.html).
18. GHN – [Chính sách TikTok Shop (tổng hợp)](https://ghn.vn/blogs/tip-ban-hang/chinh-sach-tiktok-shop).

**Bổ sung v3.3 – pháp lý và chính sách nội dung**

19. [Luật Quảng cáo số 16/2012/QH13](https://thuvienphapluat.vn/van-ban/EN/Thuong-mai/No-16-2012-QH13-On-advertising/142879/tieng-anh.aspx): danh mục sản phẩm cấm quảng cáo (Điều 7).
20. [Nghị định 342/2025/NĐ-CP – thông tin bắt buộc trong quảng cáo thực phẩm](https://lsvn.vn/thong-tin-bat-buoc-doi-voi-noi-dung-quang-cao-thuc-pham-a167947.html).
21. [Cục An toàn thực phẩm – cảnh báo giả mạo bác sĩ bán thực phẩm chức năng](https://lsvn.vn/canh-bao-gia-mao-bac-sy-luong-y-tu-van-benh-ban-thuc-pham-chuc-nang-1684797554-a130708.html).
22. Luật sửa đổi, bổ sung Luật Quảng cáo 75/2025/QH15 (hiệu lực 01/01/2026): trách nhiệm của người có ảnh hưởng; chỉ quảng cáo khi đã dùng hoặc hiểu rõ sản phẩm.
23. BigSeller – [13 lỗi vi phạm chính sách nội dung TikTok Shop](https://www.bigseller.com/blog/articleDetails/4090/13-loi-vi-pham-chinh-sach-noi-dung.htm). Nguồn thứ cấp; đối chiếu với Trung tâm Chính sách TikTok Shop khi vận hành.

**Tài liệu nội bộ được hợp nhất**

24. [Tổng hợp nghiên cứu: yếu tố video ngắn và chất lượng video TikTok Việt Nam](https://claude.ai/artifact/GvY4ZMYDnVFBav7pUHEXN2): nghiên cứu A1–A13, B1–B12, ma trận F1–F15.
25. [Đặc tả bộ đánh giá video tốt theo từng mặt hàng](https://claude.ai/artifact/C3dZ1WQ9P8Gypz7og9aUX3) (10/12/2026).
26. Đặc tả hành trình lấy video top trend theo mặt hàng v1.0, file `dac-ta-hanh-trinh-video-top-trend-v1.md` (09/12/2026).
27. Bản ghi buổi thảo luận với chuyên gia (55 phút): yêu cầu Y1–Y10 ở mục 1.5.

**Bổ sung v3.4 – chính sách đăng bài, nội dung và chi phí sản xuất**

28. TikTok Ads – [Adult content policy](https://ads.tiktok.com/help/article/tiktok-ads-policy-adult-content): cấm nội dung gợi dục trong quảng cáo.
29. TikTok for Developers – [Content Sharing Guidelines](https://developers.tiktok.com/docs/en/content-sharing-guidelines): hạn mức và điều kiện của Direct Post API.
30. [Kling AI video generation API pricing](https://www.developersdigest.tech/models/video-generation/kling) (dẫn bảng giá kling.ai, đọc 18/10/2026).
31. [Seedance 2.0 pricing, itemized](https://dev.to/lee_315dd1e13420e63e2b813/video-generation-pricing-fully-itemized-what-a-second-of-seedance-20-actually-costs-370i); [BytePlus – Seedance 2.0 pricing](https://www.byteplus.com/en/topic/578667).
32. [Gemini 2.5 Flash Image (Nano Banana) pricing](https://pricepertoken.com/image/model/google-gemini-2-5-flash-image).
33. [FPT.AI Speech – TTS Pricing](https://docs.fpt.ai/docs/en/speech/documentation/tts-pricing).
34. [Google Cloud Text-to-Speech pricing](https://cloud.google.com/text-to-speech/pricing).

**Bổ sung v3.5 – model local và nguồn dữ liệu**

35. FastMoss – [CLI overview](https://developer.fastmoss.com/cli/overview.html), [Install the FastMoss CLI](https://developer.fastmoss.com/docs/cli/install.html): gói `@fastmoss/cli`, bản dùng thử 3 ngày, danh mục tool.
36. FastMoss – [Product Video List](https://developer.fastmoss.com/api/docs/product/v1/video.html), [Video Search](https://developer.fastmoss.com/docs/video/v1/search.html): trường trả về của REST API.
37. Ollama – [Structured outputs](https://docs.ollama.com/capabilities/structured-outputs).
38. Ollama – [qwen3.5](https://ollama.com/library/qwen3.5:4b); [Best Ollama models for 6GB VRAM](https://localaimaster.com/vram/best-ollama-models-6gb-vram).
39. AITeamVN – [Vietnamese_Embedding](https://huggingface.co/AITeamVN/Vietnamese_Embedding).
40. VinAI – [PhoWhisper](https://huggingface.co/vinai/PhoWhisper-large); bản CTranslate2 cho faster-whisper: [kiendt/PhoWhisper-large-ct2](https://huggingface.co/kiendt/PhoWhisper-large-ct2).
41. Google – [Gemini API pricing](https://ai.google.dev/pricing).
42. Anthropic – [Prompt caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching).
43. Claude Help Center – [Manage API key environment variables in Claude Code](https://support.claude.com/en/articles/12304248-manage-api-key-environment-variables-in-claude-code).

**Bổ sung v3.6 – video tham khảo và kết quả thử nguồn**

44. ConductAtlas – trích điều khoản TikTok (bản Mỹ): [cấm trích xuất bằng công cụ tự động](https://conductatlas.com/platform/tiktok/tiktok-terms-of-service/prohibition-on-scraping-and-data-extraction/), [cấm dùng nội dung của người khác cho mục đích thương mại khi chưa được phép](https://conductatlas.com/platform/tiktok/tiktok-terms-of-service/prohibition-on-unauthorized-commercial-use-of-content/), đọc 10/12/2026.
45. Kết quả thử FastMoss ngày 1: `scripts/fastmoss_trial/out/2026-12-10/report.md` (10/12/2026).
46. FastMoss – [MCP setup](https://developers.fastmoss.com/docs/mcp/setup.html): máy chủ `https://mcp.fastmoss.com/mcp`, đăng nhập OAuth.

Đơn giá ở [13]–[17], [30]–[34] và [41]–[42] thay đổi thường xuyên; đọc lại trước khi chốt ngân sách tháng. Từ v3.5, giá ảnh AI lấy theo [41] thay cho [32].

**Ghi chú:** tài liệu này là đặc tả kỹ thuật sản phẩm, không thay thế tư vấn pháp lý hoặc việc kiểm tra chính sách mới nhất. Provider Discovery, quyền lưu trữ video tham khảo, quyền sử dụng footage/voice/character, yêu cầu disclosure và các cổng pháp lý theo ngành phải được xác nhận trước khi vận hành. Việc tải video tham khảo (D7) là rủi ro nhóm đã chấp nhận (D-013), không phải kết luận pháp lý.

---

# 29. Kết luận thiết kế

v3.4 giữ bản chất của v3.1–v3.3 là một nhà máy sản xuất video số lượng lớn, chi phí thấp, có kho tài sản, modular editing, TTS, FFmpeg và cơ chế tiến hóa. Điểm thay đổi là hệ thống được sắp theo đúng thứ tự chuyên gia cần: chứng minh quy trình video bằng pilot 100 video trước, rồi mới mở rộng.

v3.5 thêm Model Gateway: mọi tác vụ model chạy local trên máy hiện có; tác vụ nào cần chất lượng cao hơn thì gán API trong `configs/models.yaml` sau khi qua cổng kiểm định.

v3.6 tải video tham khảo về để phân tích trên máy, xóa ngay sau khi phân tích, và chặn video mới giống video gốc; Discovery cập nhật theo kết quả thử FastMoss.

**Product link → top 10 video đã bán được → storyboard + kịch bản diễn giải → blueprint 1:1 → video mới (≤ 5.000đ) → QA + cổng + duyệt mẫu → kênh gắn giỏ đúng ngành → GMV Max → nhãn kết quả (chi phí/đơn so với bình quân chiến dịch, `KHONG_CAN`) → hiệu chỉnh → mở rộng.**

Lợi thế của hệ thống nằm ở việc học từ video đã bán được, tái tạo phong cách mà không dùng lại nội dung của người khác, sản xuất nhiều biến thể với chi phí kiểm soát được, để GMV Max chọn lọc và dùng kết quả bán thật hiệu chỉnh cả cách chọn mẫu lẫn cách tạo biến thể.

Pipeline A và Pipeline B dùng chung Discovery, Evaluation, Evolution và Publishing. Bộ đánh giá theo mặt hàng chỉ có quyền loại video khi đã được kiểm định trên dữ liệu của chính mặt hàng đó.
