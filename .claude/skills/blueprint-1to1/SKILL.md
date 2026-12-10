---
name: blueprint-1to1
description: Dựng Creative Blueprint chế độ one_to_one từ storyboard và kịch bản diễn giải của một video MAU_HOC. Dùng khi code src/analysis/blueprint_builder.py, tác vụ L5, hoặc kiểm blueprint trước khi sinh video.
---

# Blueprint one_to_one (đặc tả mục 8.2, 8.5, 16.2)

## Quy tắc nguồn (mục 8.5)

1. Pilot: mỗi video top 10 của sản phẩm có nhãn `MAU_HOC` cho đúng một blueprint `one_to_one`.
2. `MAU_HOC` có `cqi_advisory = true` dùng như `MAU_HOC` thường; thứ tự trong cùng hạng theo CQI.
3. Không dùng `THANG_NGOAI_NOI_DUNG`, `LOAI`, `LOAI_CONG` làm nguồn.
4. `MAU_HOC` có `paid_reference = true` vẫn dùng; blueprint ghi lại cờ này.
5. Blueprint từ hồ sơ `preset` ghi `profile_status = preset`.
6. Blueprint chờ khi storyboard của video nguồn chưa có (không tải được và người vận hành chưa duyệt `storyboard draft`).

## Giữ, thay, không bao giờ dùng (mục 8.2)

| | Nội dung |
|---|---|
| Giữ từ storyboard J8a | Trình tự cảnh, nhịp cắt, kiểu hook, vị trí lộ sản phẩm, kiểu chữ trên màn hình, kiểu CTA, mood nhạc |
| Phải thay | Lời thoại viết lại với hook mạnh hơn; giọng mới; nhân vật/người cầm sản phẩm; bối cảnh; nhạc từ Thư viện Âm nhạc Thương mại; mọi hình ảnh |
| Không bao giờ dùng | Hình, tiếng, footage, nguyên văn lời và chữ của video gốc |

## Trường bắt buộc (schema mục 8.2)

`blueprint_id`, `product_id`, `blueprint_mode = "one_to_one"`, `source_video_ids` (đúng 1), `reference_usage = "analysis_only"`, `hook`, `body`, `voiceover`, `pacing`, `cta`, `transfer_notes`, `do_not_copy`, `source_eval` (nhãn, CQI, phiên bản hồ sơ, `paid_reference`, `strong_criteria`), `target_criteria` (mọi tiêu chí trọng số ≥ 3 kèm cách đạt mức 2), `claims_excluded` (claim `unverified` ở G-3), `confidence`.

## Các bước

1. Đọc `video_features` (storyboard, `kich_ban_dien_giai`) và phiếu chấm của video nguồn.
2. Gọi tác vụ L5 qua Model Gateway với schema blueprint; phần sinh chữ chỉ ở mức cấu trúc và ý.
3. Kiểm chép nguyên văn bằng code, không qua prompt: so từng câu trong blueprint với lời thoại gốc đã lưu (`discovered_videos.transcript_text`, từ S1) bằng embedding (tác vụ E1) và so trùng chuỗi; câu giống ≥ ngưỡng cấu hình → sửa lại. Không đưa `transcript_text` vào prompt của L5 (REF-06).
4. Ghi `claims_excluded` từ G-3; Writer không được dùng các claim này.
5. Blueprint vào hàng duyệt 100% trước khi sinh video (mục 16.6).

## Kiểm tra

ANAL-01, PILOT-01.
