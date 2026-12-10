# Dữ liệu mẫu thật (fixtures)

Claude Code chỉ đọc thư mục này (hook `protect_files` chặn sửa). Bạn tự đặt file vào; muốn Claude ghi thì chạy Claude Code với `SVF_ALLOW_PROTECTED=1`.

| Thư mục | Mã | Nội dung | Lấy ở đâu | Chặn task |
|---|---|---|---|---|
| `fastmoss/` | D1 | Phản hồi thô của FastMoss: `2026-12-10/` (đợt 1: bảng xếp hạng VN, chi tiết sản phẩm, danh sách video 28 ngày, danh sách rỗng, lời thoại rỗng, chi tiết video, `video_search`); thêm dữ liệu 10 sản phẩm pilot ở đợt 2 | `scripts/fastmoss_trial/` và connector FastMoss trong 3 ngày thử | T2, T3 |
| `storyboard/` | D2 | 3–5 storyboard điền tay theo `templates/storyboard_template.json`, cho video đã có phản hồi D1; dùng làm chuẩn so với storyboard dựng từ file | Người vận hành xem video trên TikTok | T4, T6 |
| `gmvmax/` | D3 | 1 file báo cáo GMV Max xuất thật của 1 chiến dịch, giữ nguyên tên cột (có thể che số) | Ads Manager | T11 |
| `creative_hub/` | D4 | 1 file xuất Shop Creative Hub | Seller Center | T11 |
| `golden_videos/` | D11 | 20 video do chuyên gia gắn nhãn (10 đăng được, 10 không đạt, gồm vài ca sát ranh giới G-7): file CSV `video_ref, nhan, ly_do`; video tự làm thì kèm file | Chuyên gia | T5, T8 |
| `model_responses/<task_id>/` | — | Phản hồi mẫu cho provider `fake` của Model Gateway | Claude Code tạo ở task T1b (mở khóa tạm) | T1b |

Không đặt khóa API, mật khẩu, thông tin cá nhân của người mua vào fixtures.
