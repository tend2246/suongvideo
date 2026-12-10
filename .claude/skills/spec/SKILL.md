---
name: spec
description: Bản đồ đặc tả Smart Video Factory v3.6 và cách tra đúng mục. Dùng ở đầu mọi task code, và mỗi khi cần tên trường, nhãn, enum, công thức, ngưỡng, mã test mục 24 hoặc mã giả định G1–G31.
---

# Đặc tả v3.6 – cách tra

File: `docs/spec/tiktok_smart_video_factory_v3_6.md`. Mục lục kèm số dòng: `sections.md` cùng thư mục. Đọc một mục bằng Read với offset và limit theo bảng đó.

## Quy tắc

1. Không code theo trí nhớ. Đọc cả mục liên quan trước khi viết.
2. Tên trường, nhãn, enum giữ đúng như đặc tả, kể cả tiếng Việt không dấu: `hook_dien_giai`, `lo_san_pham_giay`, `kich_ban_dien_giai`, `MAU_HOC`, `KHONG_CAN`.
3. Ngưỡng, trọng số, đơn giá nằm trong `configs/`. Đặc tả là nguồn giá trị mặc định của config.
4. Mục gắn **[GĐ]** là giả định (mục 27). Giá trị nằm trong config, comment ghi mã G.
5. Đặc tả mơ hồ hoặc hai mục mâu thuẫn: dừng, hỏi người dùng, ghi vào `docs/decisions.md`.
6. Đặc tả đổi: chạy `python .claude/skills/spec/build_sections.py` để cập nhật `sections.md`.

## Module → mục đặc tả → thư mục code

| Module | Mục | Code (mục 20) | Test (mục 24) |
|---|---|---|---|
| Discovery J0–J5 | 4.6, 5.1–5.10 | `src/discovery/` | DISC-*, RANK-*, TREND-04…06, SRC-01 |
| Video tham khảo D7 | 5.3, 8.1 Pass 2–3, 17.6 | `src/discovery/reference_fetcher.py`, `src/analysis/audio_analyzer.py`, `visual_analyzer.py` | REF-01…06 |
| Xếp hạng J6–J7 | 6 | `src/discovery/trend_scorer.py`, `trend_labeler.py` | TREND-01…03 |
| Đánh giá J8a–J10 | 7 | `src/evaluation/` | EVAL-*, CALIB-*, LABEL-* |
| Blueprint | 8 | `src/analysis/blueprint_builder.py` | ANAL-01 |
| Asset, nhân vật | 9 | `src/assets/` | ASSET-01 |
| Genome, Evolution | 10 | `src/evolution/` | GEN-*, EVOLVE-01 |
| Writer, Critic, Guard | 11.1–11.8 | `src/production/` | LLM-01, LLM-02 |
| Model Gateway | 11.9, 11.10, 19.6 | `src/models/` | MODEL-01…07 |
| Pipeline A, B | 12, 13 | `src/production/pipeline_a.py`, `pipeline_b.py` | PIPE-A-01, PIPE-B-* |
| Audio, render | 14, 15 | `src/production/` | AUDIO-*, RENDER-01 |
| QA, duyệt | 16 | `src/qa/` | QA-01, APPR-01 |
| Đăng bài | 17 | `src/publishing/` | PUB-* |
| DB, hợp đồng | 18, 19 | `src/core/db.py`, `schemas.py` | — |
| CLI | 21 | `src/orchestrator.py` | PILOT-01 |
| Chi phí | 22 | `src/discovery/cost_report.py`, cost guard | COST-01, TREND-04 |
| Pilot | 23.1, 2.6 | `src/orchestrator.py` | PILOT-01…03 |

## Tra nhanh (chi tiết luôn đọc lại ở mục gốc)

- **`trend_label` (6.6):** `REPOST`, `PAID_DRIVEN`, `VIRAL_NO_SALE`, `RISING`, `WINNER`, `COOLING`, `WATCH`.
- **Nhãn video cào về (7.10):** `MAU_HOC`, `THANG_NGOAI_NOI_DUNG`, `CHUA_PHAN_PHOI`, `LOAI`, `LOAI_CONG`.
- **Nhãn trước đăng (7.10):** `DANG`, `SUA`, `HUY`.
- **Nhãn sau đăng (7.10):** `CHUA_DU_DU_LIEU`, `KHONG_CAN`, `TOT_CHUYEN_DOI`, `TOT_CHU_Y`, `TRUNG_BINH`, `KEM`.
- **Trạng thái hồ sơ đánh giá:** `preset`, `calibrated`, `production`. CQI chỉ có quyền loại video ở `production` (7.1 nguyên tắc 8).
- **`rights_status` (5.8):** `reference_only`, `licensed`, `owned`, `shop_owned`, `permission_pending`, `restricted`. Chỉ `owned`, `licensed`, `shop_owned` vào production pool.
- **`download_status` (5.3, 18.1):** `none`, `fetched`, `blocked`, `failed`, `deleted`. File xóa ngay sau phân tích; `transcript_text`, `frame_phashes_json` chỉ cho J3 và 17.6.
- **`storyboard_source` (7.3):** `media`, `operator`, `mixed`.
- **Công thức (7.2):** `CQI_cat = max(0, α·A_cat + (1 − α)·C_cat − Σ r_k)`; tiêu chí `null` không tính; `cqi_completeness < 0,7` buộc người duyệt.
- **TrendScore (6.5):** `S_conf × (0.65·S_sales + 0.35·S_momentum)`.
- **Kết quả GMV Max (7.10):** m = tổng chi ÷ tổng đơn của chiến dịch; `S_min = 3 × m`; `KEM` khi trong top N chi tiêu và chi phí/đơn > 1,5m hoặc thuộc 20% cao nhất.
- **Tác vụ model (11.9):** L1–L10, V1–V3, E1, S1.
- **Trần chi phí (22.13):** 5.000đ/video, kiểm trước khi render.

## Kiểm tra

Mọi mã test của task (mục 24) pass; subagent `spec-checker` không báo lệch.
