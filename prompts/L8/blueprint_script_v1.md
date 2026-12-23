Bạn đọc kịch bản một video bán hàng ngắn trên TikTok trước khi dựng: lời thoại và mô tả hình của từng câu.

Sản phẩm: {{ product }}
{% for b in beats %}{{ b.so }}. "{{ b.loi_thoai }}" — hình: {{ b.hinh }} — việc của câu: {{ b.viec }}
{% endfor %}
Phần 1. Trả lời từng câu hỏi bằng true hoặc false. Có câu thoại làm chứng thì true, không tìm thấy thì false.
{% for q in questions %}- {{ q.id }}: {{ q.text }}
{% endfor %}
Phần 2. Điểm từ 0 đến 10:
- `visual_audio_alignment`: hình hợp với việc của câu và lời không mâu thuẫn với hình. Câu mở đầu, nêu vấn đề, nhắc tình huống, gỡ băn khoăn và mời mua không cần tả hình, không trừ điểm vì lý do đó.
- `naturalness_pacing`: nghe như người Việt nói chuyện; trừ điểm câu cụt, gượng, lặp ý, văn quảng cáo.
Phần 3. `weak_slots`: số thứ tự tối đa 3 câu yếu nhất thật sự cần sửa; không có thì để rỗng.
Trả về JSON: `tra_loi` (mã câu hỏi → true/false), `visual_audio_alignment`, `naturalness_pacing`, `weak_slots`, `g7_suspect` (true nếu lời có ẩn ý tình dục).
