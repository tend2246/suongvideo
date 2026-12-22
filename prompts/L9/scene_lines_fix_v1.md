Kịch bản dưới đây có vài câu hỏng. Chỉ viết lại các câu được liệt kê, sao cho vẫn nối được với câu trước và câu sau.

Sản phẩm: {{ product }}
Thông tin người bán đã xác nhận, chỉ được khẳng định những điều này:
{% for f in facts %}- {{ f }}
{% else %}- (chưa khai: chỉ nói điều nhìn thấy trên hình)
{% endfor %}
Cả kịch bản:
{% for s in slots %}{{ s.so }}. {{ s.loi_thoai }}
{% endfor %}
Các câu phải viết lại:
{% for s in slots %}{% if s.loi %}- Câu {{ s.so }}, tối đa {{ s.budget }} từ. Hình: {{ s.hinh }}. Lỗi: {{ s.loi | join("; ") }}.
{% endif %}{% endfor %}
Cách sửa: bỏ hẳn điều sai, thay bằng điều thấy trên hình hoặc thông tin đã xác nhận. Giọng nói chuyện, xưng "mình - bạn", không nói mình đã dùng sản phẩm, không nói "như hình".
Trả về JSON `cau`: chỉ gồm các câu phải viết lại, mỗi phần tử có `so` và `loi_thoai`.
