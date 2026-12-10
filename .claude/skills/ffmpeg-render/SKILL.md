---
name: ffmpeg-render
description: Render video bằng FFmpeg và kiểm file sau render - profile 1080x1920 30fps H.264/AAC, khớp clip theo thời lượng lời, mix audio, ASS, post-render QA bằng ffprobe. Dùng khi code video_renderer, pipeline_a, pipeline_b phần dựng, hoặc qa/post_render.
---

# Render và QA sau render (đặc tả mục 12.4, 15, 16.4, 16.5)

## Profile mặc định (mục 15.1)

`1080x1920`, 9:16, 30 fps, `yuv420p`, H.264 (`libx264`), AAC, `-movflags +faststart`. Không upscale mù nguồn kém; lưu độ phân giải gốc và phép biến đổi.

## Quy tắc

1. Biến đổi hình chỉ để trình bày (crop 9:16, chỉnh sáng/màu tự nhiên, ổn định, zoom/pan có chủ đích). Không lật, crop ngẫu nhiên, đổi màu hay xóa metadata để né phát hiện trùng lặp (mục 15.2).
2. Khớp clip theo thời lượng lời thật sau TTS (mục 12.4); thiếu hình thì dùng fallback hợp lệ, không kéo giãn bất thường.
3. Mix: voice ưu tiên; BGM ducking theo voice (`sidechaincompress`); SFX theo mốc alignment, không hardcode (mục 15.4).
4. Laptop-6GB: render bằng CPU khi GPU đang chạy lô model; chỉ dùng NVENC khi không có lô model (mục 22.4). Khi đặt chất lượng bằng CRF, dùng `-preset veryfast` trừ khi cần chất lượng cao nhất.
5. Gói đầu ra theo mục 15.5: `edit_plan.json`, `voice_master.wav`, `word_timestamps.json`, `subtitles.ass`, `final.mp4`, `run_manifest.json`, `qa_report.json`, `logs/`. Xóa file trung gian sau khi QA đạt; giữ `final.mp4` và manifest.
6. Pre-render QA (mục 16.4) chạy trước mọi lần render; một điều kiện chặn là không render.

## Post-render QA (mục 16.5)

- `ffprobe`: độ phân giải, fps, codec video và audio đúng profile.
- Khung đen ngoài chủ đích: `blackdetect`.
- Câm hoặc clipping: `silencedetect`, `volumedetect`/`ebur128`.
- Phụ đề trong vùng an toàn; không có cảnh rỗng hoặc đứng hình bất thường (`freezedetect`).
- Manifest đủ trường. Lỗi → `qa_report.json` ghi lý do, video không vào hàng chờ đăng.

## Kiểm tra

RENDER-01, QA-01, PIPE-A-01.
