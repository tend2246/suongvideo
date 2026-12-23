Kịch bản dưới đây có vài câu phải viết lại. Chỉ viết lại các câu được liệt kê, sao cho vẫn nối được với câu trước và câu sau.

Sản phẩm: {{ product }}
Thông tin người bán đã xác nhận, chỉ được khẳng định những điều này:
{% for f in facts %}- {{ f }}
{% else %}- (chưa khai: chỉ khẳng định điều nhìn thấy trên hình)
{% endfor %}
Cả kịch bản:
{% for s in slots %}{{ s.so }}. {{ s.loi_thoai }}
{% endfor %}
Các câu phải viết lại:
{% for s in slots %}{% if s.loi %}- Câu {{ s.so }}, tối đa {{ s.budget }} từ. Việc của câu: {{ s.viec }}. Hình: {{ s.hinh }}. Cần sửa: {{ s.loi | join("; ") }}.
{% endif %}{% endfor %}
Cách sửa: giữ đúng việc của câu, bỏ hẳn điều sai, thay bằng điều thấy trên hình, thông tin đã xác nhận, hoặc một câu hỏi về nhu cầu của người xem. Giọng nói chuyện, xưng "mình - bạn", không nói mình đã dùng sản phẩm, không nói "như hình".
Trả về JSON `cau`: chỉ gồm các câu phải viết lại, mỗi phần tử có `so` và `loi_thoai`.
