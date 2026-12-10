# Prompt của Model Gateway (đặc tả mục 11.9)

- Mỗi tác vụ một thư mục: `prompts/<task_id>/v<n>.md` (L1–L10, V1–V3). E1, S1 không có prompt.
- Định dạng Jinja2. Đầu file là khối cố định: vai trò, quy tắc, hồ sơ đánh giá hoặc schema. Biến thay đổi (`{{ transcript }}`, `{{ frames }}`…) đặt ở cuối để tận dụng cache.
- `prompt_version` = tên file. Sửa nội dung thì tạo `v<n+1>.md`, không sửa file đã dùng; tác vụ chuyển về `trial` và phải kiểm định lại.
- Mỗi prompt ghi rõ: mục đặc tả nguồn, schema Pydantic đầu ra, quy tắc không chép nguyên văn (với L2, L5, L7), quy tắc `null` khi thiếu đầu vào (với L2, L8, V3).
- Prompt viết bằng tiếng Việt cho nội dung tiếng Việt; tên trường JSON giữ nguyên như đặc tả.
- Claude Code tạo prompt v1 của từng tác vụ trong task dùng tác vụ đó (T4: L2; T6: L5; T7: V1, S1; T8: V2; T9: L6, L7, L8, L9, L10).
