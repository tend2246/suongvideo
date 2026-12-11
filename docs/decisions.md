# Nhật ký quyết định và câu hỏi mở

Claude Code đọc file này ở mọi phiên. Ghi quyết định mới theo mẫu ở cuối file. Không xóa dòng cũ; quyết định bị thay thì ghi "Thay bởi D-xxx".

## Quyết định đã chốt

| Mã | Ngày | Quyết định | Căn cứ |
|---|---|---|---|
| D-001 | 10/12/2026 | Không tự viết bot cào TikTok, không xoay IP, không vượt CAPTCHA. Chỉ dùng nguồn D1–D6 (danh sách nguồn: thay bởi D-013) | Đặc tả 5.1, quy tắc 21 |
| D-002 | 10/12/2026 | Asset nguồn `reference_only` không bao giờ vào production pool; không tải và không dùng lại hình, tiếng, footage, nguyên văn lời của video gốc (vế "không tải": thay bởi D-013) | 5.8, 9.3, quy tắc 24 |
| D-003 | 10/12/2026 | Pilot 10 sản phẩm × 10 video; mỗi video `MAU_HOC` cho một blueprint `one_to_one` | 23.1, 8.5 |
| D-004 | 10/12/2026 | Nhân vật Pipeline B: nữ xinh đẹp, cuốn hút, sexy vừa phải; mốc "vừa phải" là ảnh thời trang mặc ra phố; danh sách được phép / không được theo cổng G-7 | 7.5, 9.4 |
| D-005 | 10/12/2026 | `--pipeline auto`: có footage hoặc hàng mẫu đã quay → Pipeline A; không có → B-ảnh. B-video ngắn chỉ cho hook ≤ 4 giây; B-video trọn không dùng ở giai đoạn 1–2 | 13.6, 21 |
| D-006 | 10/12/2026 | Đăng qua P1: hệ thống xuất gói đăng, người đăng thao tác trong app và gắn giỏ | 17.4 |
| D-007 | 10/12/2026 | Mọi model gọi qua Model Gateway; mặc định local: `qwen3.5:4b` (chữ + ảnh), `AITeamVN/Vietnamese_Embedding`, PhoWhisper; API gán theo tác vụ sau khi qua kiểm định | 11.9, 11.10 |
| D-008 | 10/12/2026 | Khóa API của pipeline dùng tiền tố `SVF_`; không dùng biến `ANTHROPIC_API_KEY` | 11.9, test MODEL-07 |
| D-009 | 10/12/2026 | FastMoss: dùng bản thử 3 ngày để xác minh G1–G4, G9, G10, G18, G27, G28 và lấy dữ liệu D1 của 10 sản phẩm; thiếu credit thì mua Basic trả tháng (chạy qua connector FastMoss trong claude.ai; kết quả đợt 1: D-015) | 22.8, 22.14 |
| D-010 | 10/12/2026 | Ollama chạy trên Windows; code chạy trong WSL2 và gọi `http://localhost:11434` với `networkingMode=mirrored` | 22.4 |
| D-011 | 10/12/2026 | Ảnh AI của Pipeline B gọi qua Batch, độ phân giải 1K | 22.13 |
| D-012 | 10/12/2026 | Trần chi phí 5.000đ/video kiểm trước khi render; vượt thì hạ bậc, vẫn vượt thì `HUY` lý do `cost_cap` | 22.13 |
| D-013 | 10/12/2026 | Tải video tham khảo theo URL đã có từ D1/D5 về máy để phân tích (nguồn D7): không đăng nhập, không proxy, giãn cách 15 giây, tối đa 200 video/ngày, bị chặn thì dừng. Dũng quyết định, chấp nhận rủi ro điều khoản TikTok cho pilot; xem lại trước giai đoạn 2 | 5.3, quy tắc 21, G7 |
| D-014 | 10/12/2026 | Xóa file video tham khảo ngay sau khi phân tích. Lưu nội bộ lời thoại nguyên văn và mã băm khung hình chỉ để chống chép, không đưa vào bước viết lời. Chặn video mới khi độ giống lời với video gốc ≥ 0,85 hoặc có khung hình trùng mã băm | 5.3, 17.6, quy tắc 30 |
| D-015 | 10/12/2026 | Kết quả thử FastMoss đợt 1: G1, G2, G18 đạt; credit của G27 đạt; G4, G9, G10 không đạt nên lời thoại và khung hình lấy từ D7; G28 thay bằng `video_search`; J2A pilot dùng kỳ 90 ngày | `scripts/fastmoss_trial/out/2026-12-10/report.md`; 5.4, 27 |
| D-016 | 10/12/2026 | `ad_share` tính từ `is_ad` của từng video trong `product_video_list`; không gọi `product_overview` cho pilot (trả lời Q-002) | 5.2, 5.4 |
| D-017 | 10/12/2026 | Kỳ của `product_video_list` lọc theo ngày đăng video, chỉ nhận 7/14/28/90 ngày; `window_gmv` là GMV cộng dồn của video (trả lời Q-003) | 5.9 |
| D-018 | 10/12/2026 | Pilot dùng nhóm sò lạnh – quạt tản nhiệt điện thoại (Dũng chọn). Đã kiểm 14 sản phẩm, 7 sản phẩm đạt luật ≥ 10 video/90 ngày nên pilot chạy 7 sản phẩm thay vì 10; 100 video tham khảo (40 của sản phẩm K50/K51/K52, 10 của mỗi sản phẩm còn lại). Hồ sơ danh mục `configs/category_profiles/990728.yaml` | `data/input/PILOT_SOLANH.md`; 5.4 |
| D-019 | 10/12/2026 | Pilot gắn giỏ 1 sản phẩm: K50/K51/K52 của IMENSO&XOOXI (`1737346155651237176`). Giữ 100 video tham khảo trộn từ 7 sản phẩm cùng danh mục 990728; mỗi video cho 1 blueprint 1:1 áp vào sản phẩm này, thông số và claim lấy từ dữ liệu của chính sản phẩm (D5). Trả lời Q-009 | `data/input/PILOT_SOLANH.md`; 8.2, 23.1 |
| D-020 | 10/12/2026 | Giai đoạn này là thử nghiệm, chưa đăng video. Giữ nguyên quy trình đặc tả v3.6, không thêm chế độ riêng cho thử nghiệm (Dũng, trả lời một phần Q-010) | Q-010 |
| D-021 | 11/12/2026 | Pilot: luật tuổi của J4 dùng W = 90 ngày (bằng kỳ J2A `pilot_period_days`); `W_days = 14` của hồ sơ 990728 giữ cho chế độ B sau pilot (Dũng) | 5.4, 6.3 |
| D-022 | 11/12/2026 | Pilot: video tham khảo của 6 sản phẩm khác K50/K51/K52 gán `equivalent_match`, `is_equivalent = true` (sản phẩm tương đương do người dùng chọn theo D-018, D-019, dù khác danh mục cấp 3); video của chính K50/K51/K52 là `direct_match` (Dũng) | 6.2, 5.9 J2A bước 3 |
| D-023 | 11/12/2026 | Giữ `ad_gmv = gmv` khi `is_ad = true`, `0` khi `false`, `null` khi thiếu (S-004); điểm V3 khi nhiều contact sheet lấy mức cao nhất, confidence thấp nhất (S-008 b) (Dũng) | 5.6, D-016, 8.1 |
| D-024 | 11/12/2026 | `trend_label` xét theo thứ tự mục 6.6: REPOST → PAID_DRIVEN → … ; video 1 lần đo không nhận RISING/WINNER/COOLING; WATCH chỉ khi có TrendScore top 20% (J6), chưa có thì `NONE`. Danh sách chế độ A pilot là danh sách sơ bộ theo sản phẩm (`xac_nhan = false`), không tính vào Top Trend (TREND-01) (Dũng) | 6.4, 6.6, 6.7, RANK-01 |
| D-025 | 11/12/2026 | T4 dùng storyboard giả trong test (ghi rõ là dữ liệu giả, không đặt vào tests/fixtures/storyboard/); phần "so với D2" và `models qualify --task L2` chuyển sang việc chạy thật. D2: Dũng xem 5 video K50/K51/K52 (7691614911352343815, 7703587829573635334, 7705148121260756244, 7703522023783386388, 7695370379975593237), ghi mô tả vào docs/d2_notes/<video_id>.txt; Claude chuyển thành JSON theo templates/storyboard_template.json (chỉ trường có trong mô tả, thiếu → null); Dũng duyệt; khi mở với SVF_ALLOW_PROTECTED=1 thì chép bản đã duyệt vào tests/fixtures/storyboard/ và tests/golden/L2/ (Dũng chốt; Dũng là affiliate, không có Creative Center/Shop Creative Hub) | 7.3, T4 |
| D-026 | 11/12/2026 | J4: thiếu vùng, ngôn ngữ, cờ slideshow/LIVE thì giữ video, ghi cảnh báo, không đoán; J8a và cổng G kiểm lại (Dũng chốt; trả lời S-014) | 6.3 |
| D-027 | 11/12/2026 | `relevance.irrelevant_below: null`; chốt ngưỡng trước chế độ B (Dũng chốt; trả lời S-010) | 6.2, 6.9 |
| D-028 | 11/12/2026 | Dữ liệu D1: dùng số món bán (`vel_U`) khi `metric_chinh = ORD`; `orders = null` (Dũng chốt; trả lời Q-001) | 5.6, 6.4 |
| D-029 | 11/12/2026 | TTS dựng theo cấu hình, mặc định Google Chirp 3: HD; giọng chọn sau khi nghe thử (Dũng chốt; trả lời một phần Q-004) | 22.13, T7 |
| D-030 | 11/12/2026 | Mã 7 hồ sơ mẫu: `thoi_trang`, `lam_dep`, `dien_tu`, `nha_cua`, `thuc_pham`, `tpbvsk`, `me_be` (Dũng chốt; trả lời Q-005) | 7.x, T5 |
| D-031 | 11/12/2026 | Chưa có kênh đăng và ROI mục tiêu; giai đoạn này chưa đăng (D-020). Để trống; T10 dựng đủ chức năng và test bằng kênh giả (Dũng chốt; trả lời Q-006) | 17, T10 |
| D-032 | 11/12/2026 | Video tài khoản shop/thương hiệu: vẫn nằm trong top 10 nhưng ưu tiên video creator khi làm blueprint (b); không dùng video dưới 10 giây làm blueprint (c) (Dũng chốt; trả lời Q-008) | 5.4, 8.5 |
| D-033 | 11/12/2026 | Chưa có hình sản phẩm K52: build tiếp, phần sinh video thật để chờ (Dũng chốt; trả lời một phần Q-010) | Q-010 |
| D-034 | 11/12/2026 | Phản hồi fake cho chạy thử pilot (T12) đặt ở tests/dry_run/model_responses/, có commit để CI chạy; mỗi file ghi rõ là dữ liệu giả; không đặt vào tests/fixtures/ (Dũng chốt) | T1b, T12 |
| D-035 | 11/12/2026 | `terms_reviewed_at`, `balance_path`, golden S1 và V3: để đến lúc chạy thật (Dũng chốt) | 5.1, G27, G30 |
| D-036 | 11/12/2026 | Chống chép (anti_copy, EVAL-09) và source_guard (REF-06): ngưỡng 8 âm tiết liên tiếp; trước khi so, thay cụm được phép bằng một ký hiệu ở cả văn bản nguồn lẫn văn bản cần kiểm; cụm được phép = tên sản phẩm, tên danh mục trong DB + `anti_copy.allow_phrases` trong configs/evaluation.yaml (ban đầu: "quạt tản nhiệt điện thoại", "tản nhiệt điện thoại", "sò lạnh", "chơi game"). Lý do: ngưỡng 6 quá chặt, tên sản phẩm đã 7 âm tiết nên xóa oan mô tả, chặn oan prompt L5–L9 (Dũng chốt; trả lời S-015) | 7.3, 5.8, 11.9; EVAL-09, REF-06 |
| D-037 | 11/12/2026 | Pilot: video `PAID_DRIVEN` trong top 10 GMV của sản phẩm coi là thuộc nhóm so sánh quảng cáo → nhận `MAU_HOC`, `cqi_advisory = true`, `paid_reference = true`; không tính là nguyên nhân ngoài nội dung (Dũng chốt) | 7.10, 6.5 cohort theo loại phân phối, D-003, D-019 |
| D-038 | 11/12/2026 | Pilot: chưa tính p(reach) (G21); nguyên nhân ngoài nội dung số 2 không xét, ghi cảnh báo trong phiếu chấm; chốt công thức trước chế độ B (Dũng chốt) | 7.10, G21 |
| D-039 | 11/12/2026 | S-021: claim của video nguồn mà sản phẩm không có `claim_type` cùng loại đã `verified` trong `product_claims` coi là chưa xác minh ở G-3 (vào `claims_excluded`); `review_status` của blueprint lưu trong `blueprint_json` (Dũng chốt) | 8.2, 16.6, S-021 |
| D-040 | 11/12/2026 | D2 đã duyệt: 5 storyboard (`docs/d2_notes/<video_id>.json`) chép vào `tests/fixtures/storyboard/` và `tests/golden/L2/<video_id>/expected.json`; cảnh chỉ có một mốc giây để `den_giay = null`; `input.json` của golden L2 (lời thoại S1, cảnh V3) làm khi chạy thật (Dũng chốt, thực hiện D-025) | 7.3, 11.10, T4 |
| D-041 | 11/12/2026 | T7: tách cảnh footage Pipeline A bằng bộ lọc scene của ffmpeg (dùng lại `FfmpegMediaTools`, ngưỡng trong config), không thêm PySceneDetect/opencv (Dũng chốt; ghi S-022) | 9.1 bước 2 |
| D-042 | 11/12/2026 | T7: font phụ đề ASS mặc định Be Vietnam Pro (OFL), file do Dũng đặt vào `assets/fonts/`; thiếu file thì render thật dừng và báo (Dũng chốt) | 15.3, D9 |
| D-043 | 11/12/2026 | T7: khóa TTS Google Chirp 3: HD là `SVF_GOOGLE_TTS_API_KEY`; adapter gọi REST, không dùng SDK; chỉ gọi khi có `--live` và qua cost guard; giọng (`voice_id`) để null đến khi Dũng nghe thử (Q-004) (Dũng chốt) | 14.1, 22.13, C3 |
| D-044 | 11/12/2026 | S-020: video tự làm có cổng chưa kiểm chứng (`unverified`) coi là trượt cổng → `HUY`; giữ cách tính chặt hơn đặc tả (Dũng chốt) | 7.4 bước 2, 7.10 |
| D-045 | 11/12/2026 | **Dũng duyệt 11/12/2026 cho pilot, chỉnh lại khi có dữ liệu thật** (chưa vào config) cho S-023, pilot K50/K51/K52: `quality.default`: `blur_reject_below` 20, `blur_review_below` 60 (phương sai Laplacian trên ảnh xám thu nhỏ cạnh dài ≤ 512 px; 60 là mốc thường dùng, đo lại trên footage thật), `brightness_min` 40, `brightness_max` 235 (thang 0–255, loại cảnh quá tối/cháy), `black_ratio_reject_above` 0,2 (quá 20% khung mẫu là đen thì loại); `campaign.duration_sec` min 15, max 60 (video tham khảo pilot dài 23–61 giây, đủ chỗ cho hook, chứng minh, CTA mà không dài hơn mốc tham khảo). Đây là số khởi điểm, chưa đo trên footage thật; chỉnh sau lần `assets index --live` đầu | 9.1 bước 3, 16.4, S-023 |
| D-046 | 11/12/2026 | T8: ảnh AI của Pipeline B lưu `rights_status = owned`, `source_type = ai_generated`; `metadata_json` ghi model, prompt_version, seed, `reference_asset_ids` (ảnh sản phẩm và ảnh nhân vật); chỉ hợp lệ khi mọi ảnh tham chiếu sản phẩm có quyền production (Dũng chốt; S-025) | 9.3, 13.1, 18.1 |
| D-047 | 11/12/2026 | T8: kiểm nhất quán nhân vật hai lớp: (1) tất định: cả lô cùng `character_id`, `identity_version`, ảnh tham chiếu, prompt prefix; gene `B_WARDROBE`, `B_POSE`, `B_MOTION` chỉ chọn trong tập đã duyệt; (2) V2 nhận ảnh tham chiếu nhân vật và trả `character_match`; `khac` hoặc `khong_chac` → ảnh vào `review` (Dũng chốt) | 13.2, 9.4, PIPE-B-01 |
| D-048 | 11/12/2026 | T8: ảnh tham chiếu nhân vật và file bible YAML do Dũng cung cấp; `character register` nạp, `character approve --by` ghi `approved_by`; T8 không tạo ảnh nhân vật. Khóa ảnh: `SVF_GEMINI_API_KEY`, adapter REST bằng urllib, chỉ gọi Batch 1K khi có `--live` và qua cost guard (Dũng chốt) | 9.4, 22.13, D-043 |
| D-049 | 11/12/2026 | S-026: chặn xuất bản khi thiếu nhãn AI thuộc T10; `disclosure_required` luôn `true` cho video ảnh AI (B-ảnh) (Dũng chốt) | 13.5, G-4 |
| D-050 | 11/12/2026 | **Dũng duyệt 11/12/2026 cho pilot, chỉnh lại khi có dữ liệu thật** (T9): duyệt ngẫu nhiên 10% dùng băm tất định `sha256(variant_code)` so với `random_sample_pct` của configs/team.yaml (kết quả lặp lại được); một video bị người duyệt loại thì mọi video còn lại của blueprint đó bắt buộc duyệt; ghi kết quả duyệt vào cột mới `production_runs.review_status` (migration 0003) | 16.6, G15 |
| D-051 | 11/12/2026 | **Dũng duyệt 11/12/2026 cho pilot, chỉnh lại khi có dữ liệu thật** (T9): `est_cost_vnd` của genome Pipeline A = TTS + LLM nếu gán API; Pipeline B dùng `apply_cost_cap` (T8); vượt trần sau khi hạ bậc thì `HUY` lý do `cost_cap` ở tầng plan, trước khi render; cost guard của model API đọc `monthly.model_api_usd` trong configs/budget.yaml và tổng `model_calls.cost_usd` của tháng | 22.13, 22.12 |
| D-052 | 11/12/2026 | **Dũng duyệt 11/12/2026 cho pilot, chỉnh lại khi có dữ liệu thật** (T9): điểm kỹ thuật = 0,55 × visual–audio alignment + 0,45 × naturalness & pacing (0–10); `tech_ok_min = 7` (G14) và các ngưỡng bộ chấm L7, L8, L10 đặt ở configs/evaluation.yaml | 11.7, 11.10, G14 |
| D-053 | 11/12/2026 | S-027: đồng ý nới quy tắc `cqi_completeness` < 0,7 cần `reviewed_by` chỉ cho phiếu video cào về; phiếu video tự làm ghi kèm lý do bắt buộc duyệt và không vào hàng chờ khi chưa duyệt (Dũng chốt) | 19.5, 16.6, S-027 |
| D-054 | 11/12/2026 | S-028: hồ sơ đủ G-1…G-7 giữ `HUY` cho tới khi T10 và rights guard cấp phán quyết G-1, G-2, G-4 và cổng ngành; áp cho pilot, Dũng nhắc lại khi tới T12 (an toàn là trên hết) | 7.4, 11.6, D-044, S-028 |
| D-055 | 11/12/2026 | Q-004: giọng TTS để sau; hỏi Dũng khi chạy `production make --live` đầu tiên (trả lời một phần, tiếp D-029) | Q-004 |

## Câu hỏi mở (trả lời trước task được ghi ở cột cuối)

| Mã | Câu hỏi | Ai trả lời | Chặn task |
|---|---|---|---|
| Q-001 | FastMoss trả số món bán (`units_sold`/`sold_count`), không trả số đơn (đã thấy trong dữ liệu thử 10/12). Khi `metric_chinh = ORD`, tính `vel_O` từ số món bán hay giữ `orders = null`? Đề xuất: dùng số món bán (`vel_U`), `orders = null` cho dữ liệu D1. Đã trả lời: D-028 | Bạn | T3 |
| Q-002 | `ad_share` lấy từ trường nào: `product_video_list` có tách quảng cáo/tự nhiên không, hay phải gọi `product_overview` (3 credit)? Đã trả lời: D-016 | Kết quả 3 ngày thử | T3 |
| Q-003 | G18: GMV trong `product_video_list` tính theo kỳ nào? Tham số ngày lọc theo ngày đăng video hay kỳ bán? Đã trả lời: D-017 | Kết quả 3 ngày thử | T3 |
| Q-004 | TTS pilot: Google Chirp 3: HD hay FPT.AI? Giọng nào?. Trả lời một phần: D-029 (giọng chọn sau khi nghe thử) | Bạn, sau khi nghe thử | T7 |
| Q-005 | Mã của 7 hồ sơ mẫu. Đề xuất: `thoi_trang`, `lam_dep`, `dien_tu`, `nha_cua`, `thuc_pham`, `tpbvsk`, `me_be`. Đã trả lời: D-030 | Bạn | T5 |
| Q-006 | Shop pilot, 10 sản phẩm, kênh, ROI mục tiêu của ngành. Sản phẩm đã có (D-018); còn thiếu kênh đăng, ROI mục tiêu. Đã trả lời: D-031 (để trống, kênh giả ở T10) | Chuyên gia | T3, T10 |
| Q-007 | `qwen3.5:4b` có qua kiểm định L2, L5, L7, L8, L10, V2, V3 không; PhoWhisper có qua S1 không (G30); tác vụ nào phải gán API | Kết quả `models qualify` | T2b, T4, T9 |
| Q-008 | Video của tài khoản shop hoặc thương hiệu (`is_brand_official`) có làm blueprint 1:1 không: (a) giữ nguyên top 10 theo GMV; (b) vẫn nằm trong top 10 nhưng ưu tiên video creator khi làm blueprint; (c) không dùng video dưới 10 giây làm blueprint. Đề xuất (b) và (c). Sản phẩm thử 10/12: > 96% GMV top 10 từ tài khoản thương hiệu. Đã trả lời: D-032 | Chuyên gia | T3, T6 |
| Q-009 | Gắn giỏ sản phẩm nào: cả 100 video cho 1 sản phẩm hay chia cho 7 sản phẩm? Đã trả lời: D-019 | Bạn | T3, T10 |
| Q-010 | Ảnh và footage của K52 để sinh video thành phẩm: mua hàng mẫu tự chụp, quay (`owned`) hay shop bán đồng ý bằng văn bản (`shop_owned`)? Hiện `has_footage = no`, `shop_owned = no` nên Pipeline A và B chưa có hình sản phẩm hợp lệ. Không chặn việc build; chặn bước sinh video thật. Trả lời một phần: D-033 (sinh video thật chờ hình sản phẩm) | Bạn | T7, T8 (chạy thật), T12 |

## Mẫu ghi quyết định

| D-xxx | dd/mm/yyyy | Quyết định một câu | Mục đặc tả hoặc nguồn |
