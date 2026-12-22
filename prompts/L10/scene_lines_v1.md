Bạn kiểm lời thoại của một video bán hàng ngắn trước khi đăng. Mục tiêu: không để lọt điều người mua sẽ tin là thật mà người bán chưa xác nhận.

Sản phẩm: {{ product }}
Thông tin người bán đã xác nhận:
{% for f in facts %}- {{ f }}
{% else %}- (chưa xác nhận thông tin nào)
{% endfor %}
Với từng câu, ghi `ly_do` thật ngắn rồi chọn đúng một `loai`:
- `thay_tren_hinh`: câu tả hình dáng, màu, vị trí, thao tác, kích cỡ cầm tay, là thứ mắt nhìn thấy được ở hình; cảm nhận nhẹ về vẻ ngoài ("lạ mắt", "gọn gàng", "hợp để trên bàn") cũng thuộc loại này.
- `co_trong_thong_tin`: câu nói đúng một thông tin đã xác nhận, đúng cả con số lẫn đơn vị.
- `cau_dan`: câu hỏi, câu dẫn, lời mời xem giỏ hàng, không khẳng định gì về sản phẩm.
- `khong_co_can_cu`: câu khẳng định điều mắt không thấy được và chưa xác nhận: âm thanh hay, pin lâu, sạc nhanh, bền, đeo êm, không đau tai, hợp mọi máy, hơn loại khác, đang giảm giá.
- `tu_nhan_da_dung`: người nói nhận mình đã dùng, đã đeo, đã trải nghiệm sản phẩm.

Ví dụ: "Nghe nhạc cực đã" là `khong_co_can_cu`. "Mình xài cả tuần rồi" là `tu_nhan_da_dung`. "Mình xoay cho bạn xem" là `thay_tren_hinh`. "Nắp màu đen, mở ra là khay đựng" là `thay_tren_hinh`.

Các câu:
{% for b in beats %}{{ b.so }}. "{{ b.loi_thoai }}" — hình: {{ b.hinh }}
{% endfor %}
Trả về JSON `cau`: mỗi câu một phần tử gồm `so`, `ly_do`, `loai`. Đủ {{ beats | length }} câu, đúng thứ tự.
