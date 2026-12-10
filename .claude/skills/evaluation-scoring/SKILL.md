---
name: evaluation-scoring
description: J8a trích đặc trưng có storyboard, J8b chấm theo hồ sơ đánh giá, công thức CQI, và bảng nhãn mục 7.10 (video cào về, trước đăng, sau đăng). Dùng khi code src/evaluation/, Critic phần CQI, hoặc bất kỳ chỗ nào gắn eval_label hay nhãn kết quả.
---

# Đánh giá video (đặc tả mục 7.1–7.4, 7.6–7.8, 7.10, 7.13)

## J8a – trích đặc trưng (mục 7.3)

- Chạy qua tác vụ L2 của Model Gateway; J8a và J8b chung một lần gọi, đầu ra tách hai khối để cache riêng.
- Phạm vi pilot: cả 10 video của sản phẩm.
- Đầu vào: lời thoại có mốc giây từ S1 và mô tả cảnh từ V3, chạy trên file tải về (D7, mục 5.3; skill `reference-media`); metadata và ảnh bìa từ D1; `product_context.json`. FastMoss không trả lời thoại hay khung hình (G4, G9, G10).
- Đầu ra theo schema JSON mục 7.3: `hook_type`, `hook_dien_giai`, `lo_san_pham_giay`, `format`, `kieu_loi`, `so_canh`, `asl_giay`, `cta_type`, `claims`, `storyboard[]`, `kich_ban_dien_giai[]`, `storyboard_source`, `transcript_has_timestamps`, `keyframe_count`, `confidence`…
- Mặc định `storyboard_source = media`. Không tải được (`download_status = blocked | failed`) → `storyboard_source = operator`: người vận hành gõ hoặc nói phần mô tả, lệnh `storyboard draft` để L2 điền `templates/storyboard_template.json`, chỉ điền trường có căn cứ, người vận hành duyệt; blueprint chờ đến khi có storyboard (PILOT-03).
- Không tải được và chưa có storyboard → chỉ phân tích metadata và ảnh bìa, `confidence ≤ 0,5`.
- Mọi trường mô tả là diễn giải; không chép nguyên văn lời thoại hoặc chữ trên màn hình (EVAL-09).
- Cache theo `video_id` + `schema_version`; không phân tích lại.

## J8b – chấm (mục 7.4)

1. Nạp `eval_profile` của danh mục; chưa có thì hồ sơ mẫu, `profile_status = preset`.
2. Xét cổng chung và cổng ngành (skill `compliance-gates`). Trượt → `LOAI_CONG` hoặc `HUY`, dừng.
3. Chấm từng tiêu chí 0/1/2 kèm `evidence` (mốc giây + mô tả diễn giải) và `by` = `llm` | `human`.
4. Tiêu chí thiếu đầu vào để `null`, không chấm 0 (danh sách ca `null` ở mục 7.4 bước 4).
5. Điểm trừ R-1…R-4 (R-4 lấy từ `bao_hoa` của J3).
6. Tính điểm (mục 7.2):

```text
A_cat = Σ_{i∈A} w_i·s_i / (2·Σ_{i∈A} w_i)
C_cat = Σ_{i∈C} w_i·s_i / (2·Σ_{i∈C} w_i)
CQI_cat = max(0, α·A_cat + (1 − α)·C_cat − Σ r_k)
cqi_completeness = Σ w_i (tiêu chí có điểm) / Σ w_i (mọi tiêu chí)
```

   Tổng chỉ chạy trên tiêu chí khác `null`. Trọng số sau khi nhân hệ số 5 trục nằm trong [0,5; 5]; α lấy nhỏ nhất trong các trục có quy định, mặc định 0,4 (mục 7.7).
7. Gắn nhãn theo mục 7.10.

Người chấm bắt buộc khi: `cqi_completeness < 0,7`; T4 = Đặc biệt; video trong mẫu kiểm đồng thuận; tiêu chí đã chuyển về người do kappa không đạt.

## Nhãn (mục 7.10) – luôn đọc lại bảng gốc trước khi code

**Video cào về, hồ sơ `preset`/`calibrated` (toàn bộ pilot):** trượt cổng → `LOAI_CONG`; thuộc top 10 theo GMV của sản phẩm (biến thể pilot) hoặc top 20% (chế độ B) và không có nguyên nhân ngoài nội dung → `MAU_HOC` với `cqi_advisory = true`; như trên nhưng có nguyên nhân ngoài nội dung → `THANG_NGOAI_NOI_DUNG`; dưới top 20% và CQI ≥ ngưỡng → `CHUA_PHAN_PHOI`; còn lại `LOAI`.

**Nguyên nhân ngoài nội dung** (một là đủ): `PAID_DRIVEN` hoặc `ad_share ≥ 0,5` khi video không thuộc nhóm so sánh quảng cáo; p(reach) ≤ 0,2; `event_window = true` và chỉ thắng trong ngày sale.

**Video cào về, hồ sơ `production`:** bảng 2×2 TrendScore top 20% × CQI ≥ ngưỡng → `MAU_HOC`, `THANG_NGOAI_NOI_DUNG`, `CHUA_PHAN_PHOI`, `LOAI`; trượt cổng `LOAI_CONG`.

**Trước đăng, hồ sơ `preset`/`calibrated`:** `DANG` = qua mọi cổng + điểm kỹ thuật đạt + chi phí ước tính ≤ trần; `SUA` = qua cổng nhưng điểm kỹ thuật chưa đạt, tối đa 2 vòng; `HUY` = trượt cổng hoặc vẫn `SUA` sau 2 vòng.

**Trước đăng, hồ sơ `production`:** thêm điều kiện CQI; `SUA` khi CQI trong [ngưỡng − 0,10; ngưỡng) hoặc tiêu chí trọng số ≥ 3 bị 0 điểm.

**Sau đăng (GMV Max):** skill `gmvmax-import`.

## Kiểm tra

EVAL-02, EVAL-03, EVAL-04, EVAL-05, EVAL-06, EVAL-09, EVAL-10, PILOT-03, LABEL-01, LABEL-02, LABEL-03.
