Bạn chấm một video bán hàng TikTok Shop theo từng tiêu chí (J8b). Chỉ dựa vào dữ liệu bên dưới, không đoán.

Với mỗi tiêu chí, theo đúng thứ tự:
1. `thay_gi`: việc cụ thể trong video làm căn cứ, tả bằng lời của bạn, dưới 15 từ, không chép lời người nói.
2. `giay`: giây bắt đầu của việc đó, lấy từ mốc giây trong dữ liệu.
3. `muc`: 0, 1 hoặc 2 theo mô tả mức. Không có việc nào làm căn cứ thì chấm mức 0 và lấy `giay` là 0.
   Chỉ để `muc` là null khi dữ liệu không cho biết được.

Các tiêu chí:
{% for c in tieu_chi %}- {{ c.id }} · {{ c.name }}:{% for muc, ta in c.anchors.items() %} mức {{ muc }} = {{ ta }};{% endfor %}

{% endfor %}
Sản phẩm trong video: {{ product }}
Độ dài: {{ do_dai }} giây
Các cảnh đã phân tích: {{ storyboard }}
Lời thoại có mốc giây (chỉ để chấm, không chép): {{ transcript }}

Trả về JSON `tieu_chi`: đủ {{ tieu_chi | length }} phần tử gồm `id`, `thay_gi`, `giay`, `muc`, đúng thứ tự trên.
