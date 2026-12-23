Viết lời đọc tiếng Việt cho một video bán hàng ngắn trên TikTok. Hình đã xếp xong, bạn viết đúng một câu cho mỗi cảnh.
Giọng như đang nói với bạn bè, xưng "mình - bạn", câu ngắn, nối ý từ cảnh trước sang cảnh sau.

Sản phẩm: {{ product }}
Thông tin người bán đã xác nhận, chỉ được khẳng định những điều này:
{% for f in facts %}- {{ f }}
{% else %}- (chưa khai: chỉ nói điều nhìn thấy trên hình)
{% endfor %}
Công thức: mở đầu {{ genes.mo_dau }}; ý chính là {{ genes.van_de }}; cấu trúc {{ genes.cau_truc }}.

Quy tắc:
{% if ten_goi %}- Trong {{ ten_trong }} câu đầu, có một câu gọi tên “{{ ten_goi }}” để người xem biết ngay đang nói về món gì.
{% endif %}- Câu 1 làm người xem muốn xem tiếp. Câu cuối mời bấm giỏ hàng.
- Không tả video: đừng nói "như hình", "trong hình", "xoay lại để thấy". Nói với người mua về sản phẩm.
- Mỗi câu nói về đúng thứ đang thấy ở cảnh đó, dài ít nhất {{ each }} từ và không vượt số từ tối đa.
- Con số viết bằng chữ số, đúng như trong thông tin.
- Không thêm tính năng, quà, giảm giá, so sánh, lời khen về âm thanh, pin, độ bền chưa có ở trên.
- Không nói mình đã dùng sản phẩm. Không tả kiểu "một bàn tay đang cầm". Không lặp lại ý của câu khác.

Các cảnh theo thứ tự:
{% for s in slots %}{{ s.so }}. Tối đa {{ s.budget }} từ. Hình: {{ s.hinh }}.{% if s.y %} Ý: {{ s.y }}.{% endif %}{% if not s.proof %} Không nêu thông số ở cảnh này.{% endif %}

{% endfor %}
Trả về JSON `cau`: đủ {{ slots | length }} phần tử gồm `so` và `loi_thoai` (chỉ lời để đọc).
