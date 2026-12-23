Viết lời đọc tiếng Việt cho một video bán hàng ngắn trên TikTok theo dàn ý đã duyệt. Hình đã xếp xong, bạn viết đúng một câu cho mỗi cảnh.
Giọng như đang nói với bạn bè, xưng "mình - bạn", câu ngắn, mỗi câu nối ý từ câu trước để cả bài thành một mạch.

Sản phẩm: {{ product }}
Thông tin người bán đã xác nhận, chỉ được khẳng định những điều này:
{% for f in facts %}- {{ f }}
{% else %}- (chưa khai: chỉ khẳng định điều nhìn thấy trên hình)
{% endfor %}
Lời hay là lời đạt các tiêu chí sau:
{% for c in criteria %}- {{ c.ten }}: {{ c.cach }}
{% endfor %}{% if objections %}Người mua loại hàng này hay ngại: {{ objections | join("; ") }}.
{% endif %}
Quy tắc:
{% if ten_goi %}- Trong {{ ten_trong }} câu đầu, có một câu gọi tên “{{ ten_goi }}” để người xem biết ngay đang nói về món gì.
{% endif %}- Mỗi câu làm đúng việc ghi ở "Việc của câu". Hình là thứ người xem đang thấy lúc nghe câu đó: lời không được nói ngược với hình, nhưng không cần kể lại hình. Chỉ câu có việc nói về chi tiết, cách dùng hoặc bằng chứng mới nói về thứ trong hình.
- Nói về người mua trước, về món hàng sau: họ gặp chuyện gì, cần gì, được gì.
- Con số viết bằng chữ số, đúng như trong thông tin.
- Không thêm tính năng, quà, giảm giá, so sánh, lời khen về âm thanh, pin, độ bền chưa có ở trên. Muốn nhắc điều chưa chắc thì đặt thành câu hỏi về nhu cầu của người xem, không khẳng định sản phẩm làm được.
- Không nói mình đã dùng sản phẩm. Không nói "như hình", "trong hình", "thông tin xác nhận". Giá thì nói thẳng giá, không nói "chỉ còn". Không lặp lại ý của câu khác.
- Số từ của mỗi câu nằm trong khoảng ghi ngay đầu câu đó. Cảnh ngắn thì câu ngắn, nói một ý là đủ.

Các câu theo thứ tự:
{% for s in slots %}{{ s.so }}. ({{ s.it_nhat }} đến {{ s.budget }} từ) Việc của câu: {{ s.viec }}.{% if s.y_goc %} Hướng của dàn ý: {{ s.y_goc }}.{% endif %}{% if s.y %} Ý gợi: {{ s.y }}.{% endif %} Hình: {{ s.hinh }}.{% if not s.proof %} Không nêu thông số ở câu này.{% endif %}

{% endfor %}
Trả về JSON `cau`: đủ {{ slots | length }} phần tử gồm `so` và `loi_thoai` (chỉ lời để đọc).
