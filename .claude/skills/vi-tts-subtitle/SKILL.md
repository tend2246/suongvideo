---
name: vi-tts-subtitle
description: Sinh lời đọc tiếng Việt và phụ đề - chuẩn hóa số, đơn vị, thương hiệu; ngân sách âm tiết; adapter TTS FPT.AI hoặc Google Chirp 3 HD; cache audio; forced alignment; phụ đề ASS. Dùng khi code audio_engine, subtitle_gen, tts_backend.
---

# Lời đọc và phụ đề tiếng Việt (đặc tả mục 11.5, 14, 15.3, 22.13)

## Quy tắc

1. TTS qua `TTSBackend.synthesize(text, voice_id, style)` (mục 14.1); nhà cung cấp và giọng lấy từ `configs/personas/` và câu trả lời Q-004 trong `docs/decisions.md`.
2. Cache audio theo khóa `text + voice_id + model_version` (mục 22.2). Làm lại video mà không đổi lời thì không gọi TTS lại. Câu mở đầu và CTA dùng chung chỉ tổng hợp một lần.
3. Chuẩn hóa trước khi gửi TTS (mục 14.3): số, đơn vị, ký hiệu, tên thương hiệu và model; có từ điển đọc riêng cho sản phẩm khó đọc; giữ nguyên ý nghĩa claim và đơn vị.
4. Ngân sách lời theo âm tiết, không theo số từ (mục 11.5): khởi điểm 3,5–5,2 âm tiết/giây tùy giọng; thời lượng audio sau TTS là căn cứ cuối cùng.
5. Loudness khởi điểm −14 LUFS, true peak −1,5 dBTP; cắt lặng đầu/cuối nhưng giữ nghỉ tự nhiên (mục 14.4).
6. Forced alignment chạy trên audio đã sinh (tác vụ S1 qua Model Gateway, PhoWhisper); từ không nhận được, số liệu, tên riêng → fallback hoặc người xem lại (mục 14.5).
7. Phụ đề ASS mặc định (mục 15.3): font tiếng Việt có giấy phép trong `assets/fonts/`; ngắt theo cụm nghĩa; vùng an toàn theo preset; không che sản phẩm, mặt, chi tiết cần chứng minh.
8. Chi phí TTS: Chirp 3: HD miễn phí 1 triệu ký tự/tháng, sau đó 30 USD/1 triệu ký tự; ghi số ký tự từng video vào báo cáo chi phí.
9. Test không gọi TTS thật: dùng file wav mẫu trong fixtures và giả lập backend.

## Kiểm tra

AUDIO-01, AUDIO-02.
