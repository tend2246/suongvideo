---
name: compliance-gates
description: Cổng tuân thủ G-1…G-7, cổng ngành của 7 nhóm hàng, quyền tài sản và claim. Dùng khi code hoặc chấm bất kỳ cổng nào, Policy Guard, rights guard, pre-render QA, hoặc khi xử lý nhân vật Pipeline B.
---

# Cổng tuân thủ (đặc tả mục 5.8, 7.5, 7.8, 9.3, 9.4, 11.6, 16.4, 16.6)

## Quy tắc chung

1. Cổng không bù bằng điểm. Trượt một cổng: video cào về nhận `LOAI_CONG`, video tự làm nhận `HUY`; ghi `gates_failed`; dừng chấm.
2. Cổng luôn có quyền chặn, ở mọi trạng thái hồ sơ (`preset`, `calibrated`, `production`).
3. Mỗi cổng ánh xạ một guard (bảng mục 7.5, 11.6). Từ khóa cấm chỉ là một lớp; luôn có kiểm theo ngữ nghĩa (tác vụ L10, V2 qua Model Gateway).

## Bảy cổng chung (mục 7.5)

| Mã | Cổng | Guard |
|---|---|---|
| G-1 | Không phải reup, nội dung nguyên bản | `PlatformGuard`; J3 |
| G-2 | Sản phẩm trong video khớp sản phẩm gắn giỏ | `VisualTruthGuard` |
| G-3 | Claim định lượng hoặc tuyệt đối có `claim_ref` đã xác minh | `ClaimGuard` |
| G-4 | Nội dung AI trông như thật có nhãn AI | `AIGCDisclosureGuard` |
| G-5 | Không tự xưng đã dùng khi không có trải nghiệm thật | `ContentGuard` |
| G-6 | Không thao túng giá, quà tặng may rủi | `ContentGuard` |
| G-7 | Mức hấp dẫn vừa phải | `ContentGuard` |

**G-3 với video cào về:** claim đối chiếu được với listing → xét đạt/trượt; không đối chiếu được → `unverified`, không trượt cổng, claim đó vào `claims_excluded` của blueprint, R-2 áp dụng nếu là claim định tính không có hình chứng minh (mục 7.4).

## G-7 (mục 7.5)

Được phép: nhân vật nữ trưởng thành, xinh đẹp; trang phục thời trang thông dụng, ôm dáng, mức mặc ra phố; biểu cảm tự tin, nhìn camera, tạo dáng người mẫu thời trang; giọng ngọt, thân thiện.

Không được (một mục là trượt):
- Khung hình hoặc chuyển động máy tập trung vào ngực, mông, đùi.
- Tư thế, cử chỉ khêu gợi; động tác mang tính tình dục.
- Đồ lót, đồ bơi hoặc hở da quá mức, trừ khi sản phẩm thuộc đúng ngành đó.
- Lời, chữ, nhạc, hashtag có ẩn ý tình dục.
- Nhân vật trông chưa đủ 18 tuổi.

Nghi ngờ → cờ `g7_review`, chuyển người duyệt. Áp dụng cho video cào về và video tự làm, người thật và nhân vật AI. Tác vụ V2 chưa `qualified` → mọi ảnh Pipeline B có `g7_review`.

## Cổng ngành (mục 7.8)

Đọc khối "Cổng riêng" của nhóm hàng trong mục 7.8 trước khi code. T4 = Đặc biệt (thực phẩm bảo vệ sức khỏe, dinh dưỡng trẻ em) luôn qua người duyệt, không tự động phê duyệt. Sản phẩm thuộc danh mục cấm quảng cáo bị loại ở J4 và không được tạo genome.

## Quyền tài sản (mục 5.8, 9.3)

- Chỉ `owned`, `licensed`, `shop_owned` vào production pool. `shop_owned` phải có `shop_id` và người xác nhận.
- `reference_only` không bao giờ vào production pool, kể cả khi file đã được tải về để phân tích (D7, mục 5.3) hoặc người vận hành đã xem để điền storyboard.
- Pre-render QA chặn mọi asset hình hoặc tiếng có nguồn `reference_only` và mọi edit plan tham chiếu file trong `data/reference_cache/` (mục 16.4, REF-04).

## Chống chép với video gốc (mục 17.6, D-014)

- Chạy sau render, trước hàng chờ. Chặn khi độ giống lời với `transcript_text` của video gốc ≥ 0,85, hoặc có khung hình trùng mã băm với `frame_phashes_json` của video gốc (Hamming ≤ 4) (REF-05).
- Video bị chặn quay lại Evolution để làm khác thật sự; không biến đổi kỹ thuật (làm mờ, lật, đổi màu) để lọt qua.
- Chi tiết bộ tải và phân tích: skill `reference-media`.

## Người duyệt bắt buộc (mục 16.6)

Claim nhạy cảm hoặc thiếu bằng chứng; quyền chưa rõ; nhân vật AI hoặc sản phẩm biến dạng; nội dung có thể gây hiểu lầm; guard trả `review_required`; mọi video T4 = Đặc biệt; `cqi_completeness < 0,7`; cờ `g7_review`.

## Kiểm tra

EVAL-01, EVAL-07, EVAL-08, EVAL-11, PILOT-02, ASSET-01, LLM-02, REF-04, REF-05.
