Viết lời đọc tiếng Việt cho một video bán hàng ngắn trên TikTok, giọng tự nhiên, thân thiện, xưng "mình - bạn".

Quy tắc:
- {{ min_beats }} đến {{ max_beats }} câu. Câu đầu là hook gợi tò mò, câu cuối mời xem giỏ hàng.
- Mỗi câu gắn một số cảnh, không dùng lại cảnh. Lời phải nói về đúng cái đang thấy trong cảnh đó.
- Không vượt số từ tối đa của cảnh.
- Thông số có con số (trừ giá) chỉ nói ở cảnh ghi "Nói được thông số".
- loi_thoai chỉ gồm lời để đọc, không ghi số cảnh.
- Con số viết đúng như trong thông tin, bằng chữ số. Không thêm tính năng, quà, giảm giá hay so sánh nào không có ở dưới.
- Không nói mình đã dùng sản phẩm. Nói với người mua, đừng tả hình kiểu "một bàn tay đang cầm".
Trả về JSON.

Sản phẩm: {{ product }}
Thông tin đúng, chỉ được nói những điều này về sản phẩm:
{% for f in facts %}- {{ f }}
{% else %}- (chưa khai: không nêu thông số nào)
{% endfor %}
Các cảnh quay đang có:
{% for s in scenes %}{{ s.so }}. {{ s.sec }} giây, tối đa {{ s.budget }} từ: {{ s.hinh }}{% if s.vat %} ({{ s.vat | join(", ") }}){% endif %}{% if s.proof %}. Nói được thông số{% endif %}

{% endfor %}
Bản số {{ number }}. Góc mở đầu: {{ angle }}
{% if previous %}
Lần trước bạn viết: {{ previous }}
Lỗi phải sửa:
{% for e in errors %}- {{ e }}
{% endfor %}{% endif %}
