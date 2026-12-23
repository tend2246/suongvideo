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
{% for s in slots %}{% if s.loi %}- Câu {{ s.so }}, viết {{ s.it_nhat }} đến {{ s.budget }} từ. Việc của câu: {{ s.viec }}. Hình: {{ s.hinh }}. {% if s.chi_dai %}Câu này chỉ bị dài: giữ nguyên ý, bỏ bớt chữ.{% else %}Cần sửa: {{ s.loi | join("; ") }}.{% endif %}

{% endif %}{% endfor %}
Cách sửa: chỉ sửa chỗ bị nêu, phần còn đúng của câu cũ thì giữ. Giữ đúng việc của câu, bỏ hẳn điều sai, thay bằng thông tin đã xác nhận, một câu hỏi về nhu cầu của người xem, hoặc điều thấy trên hình. Con số viết bằng chữ số. Giọng nói chuyện, xưng "mình - bạn", không nói mình đã dùng sản phẩm, không nói "như hình".
Trả về JSON `cau`: chỉ gồm các câu phải viết lại, mỗi phần tử có `so` và `loi_thoai`.
