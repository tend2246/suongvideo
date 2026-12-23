# Nghiên cứu và lý do chọn

Mỗi mục: vấn đề gặp phải → người khác đã giải thế nào → Xưởng Dựng làm gì.

Cách đọc nguồn: phần lớn bài chỉ đọc tóm tắt và trích đoạn, không đọc trọn. Chưa tra hạng Q1/Q2 của từng tạp chí trên Scopus hay SJR, nên bảng dưới chỉ ghi loại nơi công bố, không ghi hạng.

## 1. Video AI dựng xong thì người dùng sửa ở mức nào?

| Bài | Nơi công bố | Trả lời gì |
|---|---|---|
| [Write-A-Video](https://faculty.runi.ac.il/arik/site/includes/papers/WriteAVideo.pdf), Wang và cộng sự, 2019 | Tạp chí: ACM Transactions on Graphics 38(6), bài 177 | Ghép cảnh từ kịch bản chữ, mỗi đoạn chữ ứng với cảnh quay. Người không chuyên làm được video vừa ý ([tóm tắt](https://www.eurekalert.org/news-releases/721643)) |
| [Computational Video Editing for Dialogue-Driven Scenes](https://graphics.stanford.edu/papers/roughcut), Leake và cộng sự, 2017 | Tạp chí: ACM Transactions on Graphics, [DOI](https://doi.org/10.1145/3072959.3073653) | Chia kịch bản theo từng câu thoại, căn cảnh quay theo câu, rồi dựng lại trong vài giây |
| [What editors want](https://arxiv.org/abs/2109.07809), Soe, 2021 | Bản thảo arXiv, khảo sát 13 biên tập viên | Nhu cầu của người dựng đối với công cụ AI |
| VideoOrigami, [DOI](https://doi.org/10.1145/3706598.3713401); [VideoDiff](https://arxiv.org/abs/2502.10190) | Hội nghị CHI 2025 | Hỗ trợ người dựng làm việc với nhiều thành phần và nhiều phiên bản do AI tạo |

**Áp dụng**: đơn vị sửa là *cảnh = một câu kịch bản*. Hình, giọng, phụ đề và nhãn là các lớp riêng nhưng gắn theo cảnh, nên dời hay xóa một cảnh không làm lệch phần còn lại. Mỗi lần xuất là một bản riêng để so và quay lại.

Không tìm thấy bài tổng quan nào trên tạp chí về việc người và AI cùng dựng video ngắn bán hàng. Hướng này hiện chủ yếu nằm ở hội nghị và arXiv.

## 2. Nhãn AI ảnh hưởng người xem ra sao?

| Bài | Nơi công bố | Trả lời gì |
|---|---|---|
| [Human-made vs. AI-generated](https://www.frontiersin.org/journals/psychology/articles/10.3389/fpsyg.2026.1840483/full), Lim và cộng sự, 2026 | Frontiers in Psychology 17, thí nghiệm n = 618 về video dọc ngắn | Cùng một video, gắn nhãn AI thì người xem cho là tốn ít công hơn (3,48 so với 4,19 khi không nhãn) |
| [Beyond the label itself](https://www.frontiersin.org/journals/computer-science/articles/10.3389/fcomp.2026.1860932/full), Yang và cộng sự, 2026 | Frontiers in Computer Science 8, n = 276, ảnh sản phẩm trên trang bán hàng | Với hàng thiên về công dụng (sạc dự phòng), nhãn AI trên *ảnh sản phẩm* làm giảm cảm giác chân thật. Nhãn cũng có tác động thuận trực tiếp lên ý định mua, nên tổng ảnh hưởng nhỏ |
| [Nghiên cứu nhãn AI trên ảnh quảng cáo](https://journals.sagepub.com/doi/10.1177/21582440261417793), 2026 | SAGE Open | Nhãn AI có thể lợi hoặc hại tùy bối cảnh |

**Áp dụng**: giữ nhãn AI vì đó là yêu cầu minh bạch. Hàng của kênh là phụ kiện điện tử, đúng nhóm thiên về công dụng, nên giữ cách của Plan B: người do AI tạo, còn *ảnh sản phẩm chụp thật*, và nhãn nói rõ điều đó. Đây là suy luận từ hai bài trên, chưa đo trên kênh.

## 3. Trình sửa kiểu CapCut: dùng lại hay tự viết?

Dùng lại. Các repo đã xem ngày 22–23/12/2026:

| Repo | Giấy phép | Kết luận |
|---|---|---|
| [OpenReel Video](https://github.com/Augani/openreel-video) | MIT | **Chọn.** Có tiếng Việt, nhiều lớp, phụ đề, hiệu ứng, xuất MP4 ngay trên trình duyệt, và có định dạng gói dự án nạp được từ ngoài |
| [OpenCut](https://github.com/OpenCut-app/OpenCut) | MIT | Đông người dùng nhất, để dành làm phương án hai |
| FreeCut, omniclip | MIT | Mới xem giấy phép, chưa chạy thử. OpenReel đã đủ nên không xét tiếp |
| pyJianYingDraft, VectCutAPI | Apache-2.0 | Ghi thẳng bản nháp CapCut. Phụ thuộc định dạng riêng của CapCut, dễ hỏng khi app cập nhật |

Xưởng cố định một commit của OpenReel và vá lúc build (`editor/va.py`). Đoạn gốc thay đổi thì bản vá dừng lại báo lỗi chứ không vá sai chỗ.

Ba lỗi phát hiện khi chạy thử và cách sửa:

| Lỗi | Nguyên nhân | Sửa |
|---|---|---|
| Dời hoặc xóa cảnh nhưng giọng, phụ đề ở lại | OpenReel chỉ coi hình và tiếng là một cặp khi cùng một file | Nối theo số cảnh, trong `editor/va.py` và `editor/xuong/phu_de.ts` |
| Xóa cảnh rồi khép lại thì tiếng trễ hơn hình khoảng 0,25 giây | Giọng Plan B ngắn hơn cảnh do có khoảng lặng, mỗi lớp khép theo độ dài riêng | Đệm im lặng cho giọng dài bằng cảnh ngay lúc xuất từ Colab |
| Bản xuất có đuôi đen khi nhạc dài hơn hình | Video dài theo lớp dài nhất | Nút **Cắt nhạc theo hình**, và Xưởng dò màn hình đen ở mỗi bản xuất |

## 4. Đăng lên TikTok

Chỉ dùng [Content Posting API](https://developers.tiktok.com/doc/content-posting-api-get-started) chính thức. Không giả lập app hay đăng nhập bằng cookie, vì dễ mất tài khoản và trái quy tắc của repo gốc.

- Ứng dụng chưa qua duyệt chỉ đăng được ở chế độ riêng tư. TikTok [nêu rõ](https://developers.tiktok.com/doc/content-sharing-guidelines) không nhận công cụ chỉ để đăng lên tài khoản của chính mình hay nhóm mình.
- Vì vậy mặc định là gửi vào hộp thư nháp (`video.upload`), tối đa 5 bản chờ trong 24 giờ.
- API không có trường gắn giỏ hàng, và bản nháp không nhận mô tả kèm theo. Hai việc này làm trong app TikTok.

**Chưa kiểm chứng với TikTok thật**: toàn bộ phần này mới chạy với máy chủ giả lập. Địa chỉ đổi mã lấy token (`/v2/oauth/token/`) và thu hồi (`/v2/oauth/revoke/`) viết theo hiểu biết sẵn có vì trang tài liệu chặn truy cập tự động. Cỡ khúc tải lên 5–64 MB lấy từ nguồn bên thứ ba.
