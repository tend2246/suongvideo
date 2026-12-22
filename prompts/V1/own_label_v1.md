Ảnh gồm 4 khung hình của một đoạn quay thô, thứ tự thời gian từ trái sang phải, trên xuống dưới.
Mô tả đúng những gì nhìn thấy, không đoán công dụng hay thông số.
- action_vi: một câu ngắn tiếng Việt: ai hoặc cái gì, đang làm gì, và phần nào của sản phẩm hướng vào máy quay
  (mặt trước, mặt sau, cạnh, cổng sạc, nắp mở, bên trong...).
- role_tags: 1 đến 3 vai trò hợp nhất, chọn trong danh sách:
{% for name, meaning in roles.items() %}  {{ name }}: {{ meaning }}
{% endfor %}- shot_type: can (cận), trung, toan (toàn), pov (góc nhìn người dùng), man_hinh (quay màn hình).
- objects: vật chính nhìn thấy, có màu nếu rõ.
- product_visible: có thấy sản phẩm không.
- has_human_face: có thấy mặt người không (tay không tính).
- has_text_overlay: có phụ đề hoặc chữ được chèn thêm lên hình không (chữ in trên sản phẩm không tính).
Trả về JSON.

Sản phẩm: {{ product }}.{% if hint %} Người gửi ghi chú: {{ hint }}.{% endif %}

Máy quay: {{ camera }}. Dài {{ duration }} giây.
