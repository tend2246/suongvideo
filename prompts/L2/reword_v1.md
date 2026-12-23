Các câu dưới đây tả lại ý của một video bán hàng nhưng còn chép gần nguyên lời người nói.
Viết lại từng câu thành một câu tả ý, như ghi chú của người biên tập: nói đoạn đó làm việc gì, không nhắc lại câu chữ.

Quy tắc:
- Dưới 15 từ mỗi câu, dùng từ khác hẳn, không giữ cụm nào dài từ {{ max_verbatim_words }} từ trở lên.
- Không thêm ý mới, không thêm con số.

Ví dụ: "ai hay ngủ quên thì cái đồng hồ này kêu to lắm luôn nha" → "gợi chuyện hay ngủ quên rồi nói tới tiếng chuông".

Các câu:
{% for c in cau %}{{ loop.index }}. {{ c }}
{% endfor %}
Trả về JSON `cau`: đủ {{ cau | length }} phần tử gồm `so` và `y` (câu đã viết lại).
