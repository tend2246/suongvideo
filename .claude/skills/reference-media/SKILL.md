---
name: reference-media
description: Bộ tải và phân tích video tham khảo (nguồn D7) gồm reference_fetcher, Pass 2 (S1), Pass 3 (V3, pHash), storyboard từ file, xóa file sau phân tích, chống chép với video gốc. Dùng khi code hoặc sửa reference fetch/analyze/purge, storyboard draft, J8a trên file, hoặc kiểm tra chống chép.
---

# Video tham khảo – nguồn D7 (đặc tả mục 5.3, 5.8, 7.3, 8.1, 11.9, 16.4, 17.6; D-013, D-014)

## Bộ tải `src/discovery/reference_fetcher.py`

1. Đầu vào duy nhất: `video_id` có trong `discovered_videos` và được chọn cho J8a. Không nhận URL tự do, không tìm kiếm, không duyệt trang TikTok, không lấy bình luận hay hồ sơ người dùng.
2. Tải bằng thư viện `yt_dlp`; đây là file duy nhất được import `yt_dlp` hoặc truy cập tên miền TikTok.
3. Cấu hình đọc từ khối `reference_fetcher` của `configs/discovery_sources.yaml`: `min_interval_sec` (15), `max_videos_per_day` (200), `login: false`, `cookies: false`, `proxy: null`.
4. Không có `--live` thì không kết nối mạng: chỉ in danh sách `video_id` và URL sẽ tải.
5. Bị chặn (HTTP 403/429, trang xác minh, CAPTCHA) → dừng cả lô, ghi `download_status = blocked`, đưa video sang hàng chờ storyboard của người vận hành. Không thử user agent khác, không đổi IP, không thử lại bằng cách khác (REF-02).
6. Lưu ở `data/reference_cache/<video_id>/`; ghi `media_sha256`, `media_fetched_at`, `download_status = fetched`.

## Phân tích `reference analyze`

Thứ tự trên máy 6 GB VRAM (mục 11.9): S1 cho cả lô → V3 cho cả lô → L2 cho cả lô → xóa file.

1. Pass 2: trích audio bằng FFmpeg; S1 (PhoWhisper qua Model Gateway) → lời thoại có mốc giây → `transcript_text`.
2. Pass 3: tách cảnh (PySceneDetect), lấy khung hình đại diện; ghép contact sheet ≤ 6 ảnh/lệnh, cạnh dài ≤ 1024 px; V3 chấm A-5, A-6, C-2 và mô tả cảnh; tính pHash từng khung hình → `frame_phashes_json`.
3. L2 dựng storyboard và `video_features` theo schema mục 7.3, `storyboard_source = media`; mọi trường mô tả là diễn giải.
4. Ghi xong → xóa ngay thư mục `data/reference_cache/<video_id>/` (video, audio, khung hình); ghi `media_deleted_at`, `download_status = deleted` (REF-03). `reference purge` xóa mọi thứ còn sót, chạy cuối mỗi lô.

## Đường dự phòng `storyboard draft`

Không tải được: người vận hành gõ hoặc nói phần mô tả (`--notes` hoặc `--audio`; bản nói qua S1); L2 điền mẫu `templates/storyboard_template.json`; chỉ điền trường có căn cứ trong phần mô tả, thiếu thì `null`; `storyboard_source = operator`; người vận hành duyệt.

## Ranh giới dữ liệu

- `transcript_text`, `frame_phashes_json` chỉ dùng cho J3 (gom cụm reup) và kiểm tra chống chép. Không đưa vào prompt của L5, L6, L7, L9 (REF-06): module tạo prompt của các tác vụ này không được truy vấn hai cột đó.
- File trong `data/reference_cache/` không vào `media_assets`, `clips`, edit plan; pre-render QA chặn nếu có tham chiếu (REF-04).
- `media_rights_status` luôn là `reference_only`.

## Chống chép (mục 17.6, `src/publishing/duplicate_check.py`)

Chạy sau render, trước hàng chờ. Chặn khi một trong hai:

- Độ giống lời (embedding E1) giữa lời video mới và `transcript_text` của video gốc ≥ 0,85.
- Có ≥ 1 khung hình của video mới trùng mã băm với `frame_phashes_json` của video gốc (Hamming ≤ 4, cấu hình được, G31).

Video bị chặn quay lại Evolution (mutation L2 trở lên); không làm mờ, lật, đổi màu để lọt qua (REF-05).

## Test

Downloader giả (không mạng) cho REF-01…REF-03; fixture lời thoại và pHash giả cho REF-05; provider `fake` ghi lại prompt cho REF-06.

## Kiểm tra

REF-01, REF-02, REF-03, REF-04, REF-05, REF-06.
