# Plan A: viết kịch bản theo blueprint, các chỗ vướng và nghiên cứu đã dùng

Ngày 23/12/2026. Quyết định đi kèm: D-084. Đặc tả liên quan: 7.3, 8.2, 8.5, 11.4, 16.6, 17.6.

**Cách đọc nguồn:** phần lớn chỉ đọc tóm tắt và trích đoạn, riêng bài ACL 2024 đọc một phần toàn văn. Hạng tạp chí lấy từ SCImago qua kết quả tìm kiếm, không phải từ JCR. Hội nghị (ACL, EMNLP) không có hạng Q.

## Chỗ vướng và cách giải

| Vướng ở đâu | Nghiên cứu nói gì | Đã làm trong code |
|---|---|---|
| Lời chỉ tả vỏ hộp: máy nhìn hình rồi tả, không có dàn ý | *Synchronized Video Storytelling* ([ACL 2024](https://aclanthology.org/2024.acl-long.513)): gán vai cho từng cảnh từ một bộ nhãn cố định; bỏ dàn ý thì điểm CIDEr giảm từ 33,3 xuống 26,2. *DOC* ([ACL 2023](https://aclanthology.org/2023.acl-long.190)): dàn ý chi tiết làm truyện mạch lạc hơn 22,5 điểm phần trăm và sát dàn ý hơn 28,2 | Từng đoạn lời của video mẫu được gán một bước trong danh sách đóng `configs/blueprint_steps.yaml`, code ghép thành dàn ý; mỗi câu của kịch bản mới có một "việc của câu" |
| Nên nói về vẻ ngoài hay về cách dùng? | Cheng, Shao và Zhang 2022 ([Frontiers in Psychology](https://www.frontiersin.org/articles/10.3389/fpsyg.2022.812579/full), Q2): video cho thấy cách dùng tốt hơn video khoe vẻ ngoài, khi sản phẩm được đánh giá cao | Bước nói về người mua và cách dùng được ưu tiên khi phải thay bước; thiếu cảnh thì báo cần quay thêm gì |
| Có nên nhắc điều người mua ngại? | Eisend 2006 (*International Journal of Research in Marketing*, Q1, [DOI](https://doi.org/10.1016/j.ijresmar.2005.11.001)), phân tích gộp: quảng cáo nói cả hai mặt làm người đọc tin hơn. Đọc qua nguồn thứ hai | Bước "gỡ băn khoăn" lấy từ `objection_targets` |
| Bước mở đầu quan trọng tới đâu? | Yang, Zhang và Zhang 2025 (*Marketing Science* 44(2), Q1, [liên kết](https://ideas.repec.org/a/inm/ormksc/v44y2025i2p247-267.html)): trong video influencer, chỗ hút mắt trùng chỗ có sản phẩm thì bán tốt hơn | Bước mở đầu lấy cảnh bắt mắt nhất; các kịch bản không mở bằng cùng một cảnh |
| Model trả phiếu phân tích rỗng cho cả 57 video | Tài liệu [OpenAI](https://developers.openai.com/api/docs/guides/structured-outputs.md) và [Azure](https://learn.microsoft.com/en-my/Azure/foundry/openai/how-to/structured-outputs): khai mọi trường là bắt buộc, trường thiếu dữ liệu thì cho phép null. *Let Me Speak Freely?* ([EMNLP 2024 Industry](https://aclanthology.org/2024.emnlp-industry.91)): định dạng quá chặt làm model suy luận kém | Mọi trường thành bắt buộc trong schema gửi cho model, vẫn cho null; tách phần chấm điểm thành lượt hỏi riêng |
| Model chép lời video nguồn vào dàn ý | *BloomScrub* ([EMNLP 2025](https://aclanthology.org/2025.emnlp-main.1784)): dò đoạn trùng rồi cho viết lại, lặp vài vòng, vẫn trùng thì bỏ | `rewrite_copied`: dò, viết lại tối đa 2 vòng, còn trùng thì xóa |
| Model viết dài hơn cảnh: chạy thử thật, 7/8 câu vượt số từ | Retkowski và Waibel 2025 ([Findings of NAACL](https://aclanthology.org/2025.findings-naacl.34)): model khó giữ đúng độ dài khi chỉ được dặn trong câu lệnh; chỉnh mục tiêu theo sai số và cho sửa lại đều giúp, tùy độ dài. Bài đo trên đoạn tóm tắt, không đo câu ngắn hay tiếng Việt | Mỗi câu có khoảng từ riêng theo độ dài cảnh của nó, ghi ngay đầu câu (trước đó mọi câu bị đòi cùng một mức, có câu bị đòi 9 từ trong cảnh vừa 8 từ). Mức giao thấp hơn mức chặn thật |
| Sửa vài vòng thì lời nhạt đi, quay về tả hộp | Kamoi và cộng sự 2024 ([TACL 12](https://aclanthology.org/2024.tacl-1.78)): chưa thấy nghiên cứu nào cho thấy model tự sửa được chỉ nhờ tự nhận xét, trừ vài loại việc hợp; có phản hồi đáng tin từ bên ngoài thì sửa tốt | Lỗi nào code kiểm được thì để code kiểm hoặc sửa: đổi giá viết bằng chữ về chữ số, bắt câu lặp ý, bắt thao tác không có trên hình. Câu chỉ bị dài thì dặn giữ nguyên ý |

## Chưa tìm được câu trả lời
- Không thấy bài Q1/Q2 nào đo bằng dữ liệu bán hàng thật rằng **thứ tự ý** nào trong lời video TikTok bán tốt hơn. Vì vậy thứ tự bước lấy từ video bán tốt trong bộ học, là giả thuyết cần đo lại sau khi đăng.
- Không thấy bài nào nói phải làm gì khi **thiếu cảnh** cho một bước. Cách đang dùng (lấy cảnh gần nhất, báo cần quay thêm) là lựa chọn của dự án.
- Các nghiên cứu trên làm với tiếng Anh hoặc tiếng Trung, sản phẩm và nền tảng khác, nên chỉ là gợi ý.
