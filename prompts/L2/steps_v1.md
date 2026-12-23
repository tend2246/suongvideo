Dưới đây là lời của một video bán hàng, đã chia đoạn theo thời gian. Với mỗi đoạn, chọn đúng một mã cho biết người bán đang làm việc gì ở đoạn đó.

Các mã:
- mo_dau: câu gây chú ý ở ngay đầu video
{% for s in steps %}- {{ s.ma }}: {{ s.viec }}
{% endfor %}- keu_goi: mời mua, bảo bấm giỏ hàng, vào live, nhắn shop

Các đoạn:
{% for d in doan %}{{ d.so }}. ({{ d.giay }} giây) {{ d.text }}
{% endfor %}
Cách chọn:
- Lời do máy nghe lại nên có chữ sai; dựa vào ý của cả đoạn.
- Đọc giá, khuyến mãi, quà tặng là gia_uu_dai. Kể tên món hoặc mẫu hàng đang bán là gioi_thieu.
- Khen êm, nhẹ, pin lâu, chống ồn, kết nối nhanh là loi_ich. Chỉ vào màu, chất liệu, nút, chữ in là chi_tiet. Đang bấm, cắm, đeo, cất là cach_dung.
- bang_chung chỉ dùng khi người bán đang cho xem hoặc cho nghe kết quả ngay lúc nói.
- Đoạn bị cắt giữa câu thì đọc cả đoạn trước và đoạn sau rồi mới chọn.
- Chỉ chọn van_de, tinh_huong, bang_chung, go_ban_khoan khi đoạn đó thật sự nói ý đó; đừng cố dùng đủ các mã.
- Nhiều đoạn liền nhau có thể cùng một mã.

Trả về JSON `doan`: đủ {{ doan | length }} phần tử theo thứ tự, mỗi phần tử gồm `so` và `buoc`.
