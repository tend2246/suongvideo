# ĐẶC TẢ HÀNH TRÌNH LẤY VIDEO TOP TREND THEO MẶT HÀNG

| Thuộc tính | Giá trị |
|---|---|
| Phiên bản | v1.0 |
| Ngày lập | 09/12/2026 |
| Thị trường | TikTok Shop Việt Nam |
| Vị trí trong hệ thống | Thay thế chi tiết Module 1 (Discovery) và Module 2 (Ranking) của bản v3.2 |
| Trạng thái | Đặc tả để triển khai; các mục gắn **[GĐ]** là giả định phải xác minh trước khi chạy thật |

---

## 0. Tóm tắt

1. Hành trình gồm 11 chặng (J0–J10). Hai chế độ chạy: **A – tra cứu theo sản phẩm** (đưa link SP, nhận top video) và **B – giám sát danh mục** (theo dõi liên tục một mặt hàng).
2. Thước đo chính là **doanh số của video** (GMV, đơn, GPM) và **tốc độ tăng**; view là thước đo phụ.
3. Dữ liệu lấy qua API có giấy phép, công cụ chính thức của TikTok và nhập tay. Không tự viết bot cào TikTok.
4. Mỗi video top trend đi kèm **insight cấp video** (hook, format, thời điểm lộ sản phẩm, CTA, claim…) và mỗi danh mục có **insight cấp danh mục** (vòng đời trend, mức bão hòa, đặc trưng của nhóm thắng so với mặt bằng).
5. Chi phí ước tính theo đơn giá công khai tại 08–09/12/2026:

| Kịch bản | Quy mô | Chi phí/tháng | Chi phí / video top trend xác nhận |
|---|---|---|---|
| Tiết kiệm | 40 SP tra cứu/tháng | ≈ 435.000đ | ≈ 1.090đ |
| Chuẩn | 3 danh mục giám sát + 40 SP | ≈ 2.961.000đ | ≈ 5.600đ |
| Mở rộng | 10 danh mục + 150 SP | ≈ 11.596.000đ | ≈ 6.010đ |

---

## 1. Phạm vi, nguyên tắc, định nghĩa

### 1.1. Trong phạm vi
- Tìm, xếp hạng, xác nhận video top trend cho một sản phẩm hoặc một mặt hàng trên TikTok Shop VN.
- Sinh insight cấp video và cấp danh mục.
- Ghi nhận và báo cáo chi phí của từng lần chạy.

### 1.2. Ngoài phạm vi
- Tải, sao chép hay tái sử dụng footage của video tham khảo.
- Sản xuất video, đăng bài, chạy quảng cáo.
- Bot tự viết truy cập web/app TikTok; xoay IP; vượt CAPTCHA.

### 1.3. Nguyên tắc rút ra từ thuật toán và chính sách

| # | Căn cứ | Quy tắc áp dụng trong hành trình |
|---|---|---|
| N1 | For You xếp hạng theo điểm dự đoán tương tác của **từng người dùng** [S1] | Không có bảng xếp hạng chung; trend đo bằng số liệu cộng dồn (doanh số, view, tốc độ tăng) |
| N2 | Tín hiệu nội dung gồm thời điểm đăng, vùng, ngôn ngữ, nhạc, độ dài, hashtag [S1] | Lọc vùng VN, tiếng Việt; dùng nhạc và hashtag làm vật mang trend |
| N3 | Số follower và thành tích quá khứ không phải yếu tố trực tiếp [S2] | Không lọc theo follower; chuẩn hóa view theo follower để tìm video thắng nhờ nội dung |
| N4 | Chỉ video qua kiểm duyệt và đủ điều kiện mới vào nhóm đề xuất; nội dung sao chép không có thay đổi sáng tạo không được lên For You [S1][S3] | Gom cụm bản reup, chỉ giữ bản gốc |
| N5 | Hệ thống thay các video quá giống nhau, như dùng chung nhạc, để đa dạng hóa [S1] | Đo mức bão hòa của từng cụm nội dung |
| N6 | GMV Max dùng mọi video (tự nhiên, quảng cáo, affiliate) và đẩy cả traffic tự nhiên cho video affiliate [S8][S9] | Tách riêng nhóm video bán nhờ quảng cáo |
| N7 | Điều khoản TikTok cấm trích xuất dữ liệu bằng công cụ tự động khi chưa được chấp thuận [S4]; Research API chỉ cho nghiên cứu phi thương mại [S5]; Commercial Content API chỉ có dữ liệu EU [S6] | Chỉ dùng nguồn ở mục 4 |

### 1.4. Định nghĩa
- **Video top trend của một mặt hàng:** video gắn sản phẩm thuộc mặt hàng đó, đăng tại VN, nằm trong cửa sổ W ngày, có điểm doanh số và tốc độ tăng ở nhóm đầu nhóm so sánh, được xác nhận qua **≥ 2 lần đo** cách nhau ≥ 12 giờ, và là **bản gốc**.
- **Ba cấp dữ liệu:** Mặt hàng (danh mục 3 cấp) → Sản phẩm (product_id) → Video (video_id).
- **Lần đo (snapshot):** một bản ghi số liệu của video tại một thời điểm `observed_at`; không bao giờ ghi đè.

---

## 2. Hai chế độ vận hành

| | Chế độ A – Tra cứu theo sản phẩm | Chế độ B – Giám sát danh mục |
|---|---|---|
| Kích hoạt | Người dùng đưa link hoặc product_id | Lịch chạy theo hồ sơ nhịp của danh mục |
| Câu hỏi trả lời | "10 video bán tốt nhất của sản phẩm này là gì, đang lên hay đang tắt?" | "Mặt hàng này đang có video nào lên, kiểu nội dung nào đang thắng?" |
| Chặng chạy | J0 → J1 → J2A → J3 → J4 → J5 → J6 → J7 → J8 → J9 (rút gọn) | J0 → J10 đầy đủ, lặp theo chu kỳ |
| Kết quả lần đầu | Danh sách sơ bộ sau 1 lần đo, độ tin thấp | Danh sách đầy đủ |
| Kết quả xác nhận | Sau lần đo thứ 2 (≈ 24 giờ) | Mỗi chu kỳ |
| Chi phí | ≈ 11–14 credit / sản phẩm | ≈ 530–1.680 credit / danh mục / tháng |

---

## 3. Bản đồ hành trình

```
J0  Khởi tạo run + kiểm ngân sách
 │
J1  Chuẩn hóa mặt hàng + hồ sơ nhịp
 │
J2  Thu thập ứng viên ──┬─ J2A theo sản phẩm (ưu tiên 1)
 │                      ├─ J2B theo bảng xếp hạng danh mục
 │                      ├─ J2C theo từ khóa (có điều kiện)
 │                      └─ J2D theo nhạc/hashtag đang lên (thủ công)
J3  Chuẩn hóa ID + khử trùng + gom cụm reup
 │
J4  Lọc cứng
 │
J5  Lần đo + tính chỉ số
 │
J6  Chuẩn hóa theo nhóm so sánh + chấm điểm
 │
J7  Gắn nhãn + lập danh sách đầu ra
 │
J8  Phân tích sâu nội dung (insight cấp video)
 │
J9  Tổng hợp insight danh mục + báo cáo + báo cáo chi phí
 │
J10 Vòng hiệu chỉnh bằng số liệu GMV Max của chính mình
```

---

## 4. Nguồn dữ liệu

### 4.1. Nguồn được dùng

| Mã | Nguồn | Dữ liệu lấy được | Truy cập | Chi phí tiền mặt |
|---|---|---|---|---|
| D1 | API dữ liệu TikTok Shop bên thứ ba (mặc định: FastMoss qua MCP/CLI; thay thế: Kalodata, EchoTik, Tabcut) | Bảng xếp hạng video/sản phẩm theo danh mục, vùng, kỳ; video của từng sản phẩm; chi tiết video; GMV, đơn ước tính; view; tương tác; phân tích nội dung | API key | Theo credit (mục 9) |
| D2 | TikTok Creative Center | Top Products theo vùng/danh mục/kỳ; Top Ads (CTR percentile, phân tích từng giây); hashtag, nhạc, creator đang lên | Người thao tác, desktop, đăng nhập | 0 |
| D3 | Seller Center: Shop Creative Hub, Partner API Analytics | GMV, đơn theo video gắn link SP của shop; hiệu suất SP | OAuth seller | 0 |
| D4 | Ads Manager / API for Business (báo cáo GMV Max) | ROI, chi phí/đơn theo từng video quảng cáo | OAuth advertiser | 0 |
| D5 | Nhập URL tay | Video thấy trên For You, tab Shop, tab video ở trang SP | Người dùng | 0 |
| D6 | LLM (mặc định: Claude Haiku 5.5) | Trích insight từ lời thoại, metadata, ảnh khung hình | API key | Theo token (mục 9) |

### 4.2. Khai báo năng lực nguồn
Mỗi nguồn khai báo trong `configs/sources.yaml`:

```yaml
fastmoss_mcp:
  enabled: true
  region_supported: [VN]          # [GĐ] xác minh VN có trong gói MCP
  page_size_max: 10               # [GĐ] theo ví dụ trong tài liệu; đo lại
  update_interval_hours: 24       # [GĐ] đo bằng J5 (mục 5.6)
  capabilities:
    video_rank_by_category: true
    product_rank_by_category: true
    product_video_list: true
    video_detail: true
    content_analysis: true        # 2 credit/lần
    keyword_search: true
    trending_music_hashtag: false # lấy thủ công từ D2
  credit_cost: {rank: 1, list: 1, detail: 1, search: 1, content_analysis: 2, category_analysis: 3}
  rate_limit_per_min: 60
  zero_result_free: true
  terms_reviewed_at: null         # bắt buộc điền trước khi bật
```

### 4.3. Nguồn không dùng
- Bot tự viết cào tiktok.com hoặc app.
- Research API, Commercial Content API (không đủ điều kiện sử dụng).
- Dịch vụ cào không công bố điều khoản thu thập dữ liệu.

---

## 5. Đặc tả từng chặng

Mỗi chặng ghi theo khung: **Mục tiêu / Đầu vào / Xử lý / Đầu ra / Chi phí / Insight sinh ra / Lỗi & fallback**.

### J0. Khởi tạo run và kiểm ngân sách
- **Mục tiêu:** tạo `run_id`, khóa cấu hình, chặn run khi vượt ngân sách.
- **Đầu vào:** chế độ (A/B), danh sách product_id hoặc category_id, `configs/*.yaml`, số dư credit (gọi công cụ kiểm số dư của nguồn, 0 credit).
- **Xử lý:**
  1. Ước tính credit của run bằng công thức mục 9.2.
  2. So với ngân sách ngày (mục 9.7). Vượt thì hạ cấp run theo thứ tự ở 9.7.
  3. Ghi `run_manifest.json` trạng thái `running`.
- **Đầu ra:** `run_manifest.json`.
- **Chi phí:** 0 credit.
- **Lỗi & fallback:** số dư không đọc được → dùng số dư lần trước trừ phần đã ghi nhận; ghi cảnh báo.

### J1. Chuẩn hóa mặt hàng và hồ sơ nhịp
- **Mục tiêu:** gắn SKU/sản phẩm vào danh mục của nguồn và chọn tham số theo mặt hàng.
- **Đầu vào:** link SP hoặc product_id; tên, giá, thuộc tính từ trang SP; cây danh mục của nguồn (0 credit).
- **Xử lý:**
  1. Giải mã link → product_id (1 credit nếu cần gọi chi tiết SP).
  2. Ánh xạ category_id cấp 1–3.
  3. Tính `price_band` = phân vị giá của SP trong danh mục: `P0-33 | P33-66 | P66-100`.
  4. Đọc hoặc tạo hồ sơ nhịp:

```yaml
category_profile:
  category_id: "..."
  nhip: nhanh | vua | cham
  W_days: 7 | 14 | 30
  refresh_hours: 12 | 24 | 48
  metric_chinh: ORD | GMV
  claim_risk: cao | thuong
  t_peak_days: null          # cập nhật ở J9 khi đủ dữ liệu
  event_window: false        # true nếu W chứa ngày sale lớn
```

  Giá trị khởi điểm:

| Nhịp | Áp dụng | W | Refresh | Chỉ số chính |
|---|---|---|---|---|
| Nhanh | price_band P0–33; thời trang, phụ kiện, đồ ăn vặt, đồ chơi trend | 7 | 12h | ORD, tốc độ tăng đơn |
| Vừa | Mặc định | 14 | 24h | GMV, GPM |
| Chậm | price_band P66–100 trong điện tử, gia dụng lớn, nội thất | 30 | 48h | GMV, GPM, share_cat |

  Hiệu chỉnh khi danh mục có ≥ 20 trend đã xác nhận:
  ```
  W       = clamp(2 × t_peak_days, 7, 30)
  refresh = clamp(W × 24h / 14, 12h, 72h)
  refresh = max(refresh, update_interval_hours của nguồn)
  ```
  `claim_risk = cao` cho làm đẹp, sức khỏe, thực phẩm chức năng, mẹ & bé.
- **Đầu ra:** `category_profile.json`, `product_context.json`.
- **Chi phí:** 0–1 credit.
- **Lỗi & fallback:** không ánh xạ được cấp 3 → dùng cấp 2, ghi `category_level=2`.

### J2. Thu thập ứng viên

**J2A – Theo sản phẩm (ưu tiên 1, chạy ở cả A và B)**
- **Đầu vào:** product_id; với chế độ B là top 5 SP theo tăng trưởng đơn của danh mục.
- **Xử lý:**
  1. Lấy danh sách video gắn SP, sắp theo GMV kỳ W: chế độ A lấy 20 video đầu (2 trang); chế độ B lấy 10 video đầu (1 trang/SP).
  2. Nếu < 10 video có doanh số > 0: lấy bảng xếp hạng SP của danh mục (1 credit), chọn tối đa 2 SP tương đương, lấy video của chúng (1 credit/SP).
  3. **SP tương đương:** cùng danh mục cấp 3; giá trong [0,7; 1,4] × giá SP gốc; Jaccard thuộc tính ≥ 0,5 hoặc cosine embedding tên ≥ 0,8.
- **Đầu ra:** `candidates_A.jsonl` (gắn `source_path=product`, `is_equivalent`).
- **Chi phí:** 2 credit + 3 credit khi mở rộng.

**J2B – Theo bảng xếp hạng danh mục (chế độ B)**
- **Xử lý:**
  1. Bảng xếp hạng video của danh mục, vùng VN, sắp theo GMV, `N_RANK = 50` video mỗi kỳ.
  2. Kỳ lấy theo nhịp:
     - Nhanh: kỳ 1 ngày (2 lần/ngày) + kỳ 7 ngày (1 lần/ngày).
     - Vừa: kỳ 1 ngày + kỳ 7 ngày (1 lần/ngày) + kỳ W (3 ngày/lần).
     - Chậm: kỳ 7 ngày (2 ngày/lần) + kỳ W (3 ngày/lần).
  3. Bảng xếp hạng SP của danh mục, 20 SP đầu (2 trang), dùng làm đầu vào J2A.
  4. Danh mục cấp 3 có < 30 video → lấy ở cấp 2.
- **Đầu ra:** `candidates_B.jsonl`.
- **Chi phí:** xem bảng 9.2.

**J2C – Theo từ khóa (có điều kiện)**
- **Điều kiện chạy:** J2A + J2B cho < 50 ứng viên sau J4.
- **Xử lý:** bộ từ khóa = tên loại SP + thuộc tính + vấn đề khách gặp + tình huống dùng; tối đa 5 từ khóa × 1 trang. Kết quả rỗng không tốn credit.
- **Chi phí:** ≤ 5 credit.

**J2D – Theo nhạc/hashtag đang lên (thủ công, 1 lần/tuần/danh mục)**
- **Xử lý:** người vận hành mở Creative Center, vùng VN, lấy nhạc/hashtag đang lên; nhập vào `trend_carriers.csv`. Hệ thống giữ những mục xuất hiện trong ≥ 3 video của J2A/J2B.
- **Chi phí:** 0 credit, ≈ 15 phút/danh mục/tuần.

**J2E – Nhập URL tay (bất kỳ lúc nào)**
- **Xử lý:** dán URL vào `manual_urls.csv`; hệ thống gọi chi tiết video (1 credit/URL).

- **Lỗi & fallback của J2:** nguồn D1 lỗi → thử lại tối đa 2 lần với backoff → chuyển nguồn D1 thay thế nếu bật → còn lỗi thì run chỉ dùng D5 và đánh dấu `degraded`.

### J3. Chuẩn hóa, khử trùng, gom cụm reup
- **Đầu vào:** tất cả `candidates_*.jsonl`.
- **Xử lý:**
  1. Chuẩn hóa `video_id` từ URL; gộp bản ghi trùng ID, giữ danh sách `source_paths`.
  2. Đánh dấu video đã thấy trong các run trước (`first_seen_at`).
  3. Gom cụm reup khi cùng SP (hoặc cùng danh mục cấp 3) và thỏa ≥ 2 điều kiện:
     - Khoảng cách hash ảnh trung bình của ảnh bìa/khung hình ≤ ngưỡng cấu hình.
     - Độ giống lời thoại ≥ 0,8 (khi có lời thoại từ nguồn).
     - Cùng nhạc và |chênh độ dài| ≤ 1 giây.
  4. Bản đăng sớm nhất trong cụm là `is_original=true`; còn lại `label=REPOST`.
  5. Cụm có ≥ 5 bản trong 7 ngày → `bao_hoa=true`.
- **Đầu ra:** `videos_dedup.jsonl`, `clusters.json`.
- **Chi phí:** 0 credit (dùng dữ liệu đã có).
- **Insight sinh ra:** số cụm bão hòa; tỷ lệ reup trong danh mục.

### J4. Lọc cứng
- **Giữ video thỏa đủ:**
  - Vùng VN; tiếng Việt hoặc không lời.
  - Có gắn SP.
  - Tuổi ≤ W.
  - Không phải slideshow ảnh, không phải đoạn cắt livestream.
  - SP không thuộc nhóm cấm/hạn chế.
  - Có số liệu doanh số hoặc có ≥ 2 lần đo view.
- **Đầu ra:** `videos_filtered.jsonl` + `filter_log.json` (lý do loại từng video).
- **Chi phí:** 0 credit.

### J5. Lần đo và chỉ số
- **Đầu vào:** video sau J4; danh sách video đang theo dõi từ run trước.
- **Xử lý:**
  1. **Ưu tiên lấy lần đo từ trang bảng xếp hạng/danh sách vừa gọi ở J2** (không tốn thêm credit).
  2. Chỉ gọi chi tiết video cho video đang theo dõi mà không có mặt trong các trang đã lấy.
  3. Không gọi lại một video nếu lần đo gần nhất mới hơn `update_interval_hours` của nguồn.
  4. Ghi bản ghi lần đo mới, không ghi đè.
  5. Tính chỉ số (Δt tính bằng ngày):

```
GPM        = 1000 × GMV_W / VIEW_W
vel_G      = ΔGMV / Δt
vel_O      = ΔORD / Δt
vel_V      = ΔVIEW / Δt
acc_G      = vel_G(k) / max(ε, vel_G(k−1))
acc_V      = vel_V(k) / max(ε, vel_V(k−1))
share_cat  = GMV_W(video) / GMV_W(danh mục)
eng        = (shares + comments + saves) / VIEW_W
reach      = VIEW_W / max(followers, 1000)
ad_share   = GMV quảng cáo / GMV_W     (unknown nếu nguồn không có)
```
  - Chỉ có 1 lần đo: `vel_G ≈ GMV_W / tuổi_ngày`, `conf_flag = single_snapshot`.
  - `event_window = true`: thay GMV_W bằng share_cat trong mọi so sánh.
- **Đo chu kỳ cập nhật của nguồn:** nếu 2 lần đo liên tiếp của ≥ 80% video giống hệt nhau thì `update_interval_hours ×= 2` (tối đa 48).
- **Đầu ra:** `snapshots.jsonl`, `metrics.jsonl`.
- **Chi phí:** 1 credit/video cần gọi chi tiết.
- **Lỗi & fallback:** số liệu thiếu để `null`, không nội suy.

### J6. Chuẩn hóa theo nhóm so sánh và chấm điểm
- **Nhóm so sánh:** danh mục cấp 3 × price_band × nhóm tuổi (0–3 / 4–7 / 8–W ngày) × loại phân phối (tự nhiên / nhờ quảng cáo) × nguồn dữ liệu. Nhóm < 30 video → bỏ price_band → lên cấp 2.
- **Xử lý:** đổi mọi chỉ số sang bách phân vị `p(·)` trong nhóm.

```
S_sales    = 0.40·p(vel_O nếu metric_chinh=ORD, ngược lại vel_G)
           + 0.30·p(share_cat) + 0.30·p(GPM)
S_momentum = 0.50·p(vel_V) + 0.30·p(acc_V) + 0.20·p(eng)
S_conf     = completeness × min(1, n_lan_do/3) × (0.8 nếu bao_hoa, ngược lại 1)
TrendScore = S_conf × (0.65·S_sales + 0.35·S_momentum)
```
  `completeness` = tỷ lệ trường có dữ liệu. Thiếu một chỉ số thì chia lại trọng số trên các chỉ số còn lại và ghi `score_completeness`.
- **Đầu ra:** `scored.jsonl`.
- **Chi phí:** 0 credit.

### J7. Gắn nhãn và lập danh sách
- **Nhãn** (ưu tiên từ trên xuống):

| Nhãn | Điều kiện |
|---|---|
| `REPOST` | Từ J3 |
| `PAID_DRIVEN` | ad_flag = true hoặc ad_share ≥ 0,5 |
| `VIRAL_NO_SALE` | p(vel_V) ≥ 0,9 và p(GPM) ≤ 0,3 |
| `RISING` | Tuổi ≤ W/2, p(vel_G) ≥ 0,8, acc_G ≥ 1,0 ở 2 lần đo gần nhất |
| `WINNER` | p(GMV_W) ≥ 0,9 và 0,7 ≤ acc_G < 1,0 |
| `COOLING` | acc_G < 0,7 hai lần đo liên tiếp |
| `WATCH` | 1 lần đo, TrendScore thuộc top 20% nhóm |

- **Danh sách đầu ra mỗi danh mục:**
  - **Top Trend, K = 20:** `RISING ∪ WINNER`, sắp theo TrendScore; tối đa 2/creator, 3/SP, 2/cụm nội dung; ≥ 40% `RISING` nếu đủ.
  - **Trend nhờ quảng cáo, K = 10:** `PAID_DRIVEN` có S_sales cao + Top Ads của danh mục (D2).
  - **Hook, K = 10:** `VIRAL_NO_SALE`.
  - **Theo dõi:** `WATCH`, giữ tối đa 3 ngày.
- **Chế độ A:** danh sách theo SP, K = 10, lần 1 trả kết quả sơ bộ sắp theo `0.6·p(GMV_W) + 0.4·p(GPM)`, gắn `xac_nhan=false`; lần đo thứ 2 sau 24h mới gắn nhãn.
- **Cụm nội dung:** gom theo nhạc + nhóm độ dài (≤15s, 16–30s, 31–60s, > 60s) + embedding lời thoại + nhãn format từ J8.
- **Đầu ra:** `shortlist_<category_id>.json`, `shortlist_product_<product_id>.json`.
- **Chi phí:** 0 credit.

### J8. Phân tích sâu nội dung (insight cấp video)
- **Phạm vi:** chỉ video **mới vào** danh sách Top Trend, Trend nhờ quảng cáo, Hook; không phân tích lại video đã có `video_insight` (cache theo video_id).
- **Đầu vào:**
  - Kết quả phân tích nội dung của nguồn D1 (lời thoại/kịch bản, 2 credit/video) [GĐ: xác minh trả về lời thoại].
  - Metadata video, ảnh bìa và ảnh khung hình do nguồn cung cấp.
  - Tài liệu media chỉ dùng khi nguồn cho phép xuất và quyền sử dụng phù hợp; mặc định không tải.
- **Xử lý:** gọi LLM với schema cố định, xuất JSON:

```json
{
  "video_id": "",
  "hook_type": "cau_hoi|neu_van_de|ket_qua_truoc|so_sanh|phan_ung|gia_khuyen_mai|mo_hop|thu_test|tinh_huong_pov|khac",
  "hook_dien_giai": "diễn giải ý mở đầu, không chép nguyên văn",
  "lo_san_pham_giay": 0.0,
  "format": "review_noi|demo_dung_thu|try_on|mo_hop|so_sanh|truoc_sau|ke_chuyen|tra_loi_binh_luan|showcase_khong_loi|khac",
  "kieu_loi": "voiceover|noi_truoc_camera|khong_loi|chi_chu_tren_man_hinh",
  "do_dai_giay": 0,
  "so_canh": 0,
  "asl_giay": 0.0,
  "cta_type": "mem|truc_tiep|khuyen_mai|khong_co",
  "cta_giay": 0.0,
  "nhac_gia": false,
  "nhac_khuyen_mai": false,
  "chu_tren_man_hinh": false,
  "claims": [{"tom_luoc": "", "claim_type": "thong_so|cong_dung|ket_qua|gia|bao_hanh|khac"}],
  "video_ai": null,
  "confidence": 0.0
}
```
- **Đầu ra:** `video_insight.jsonl`.
- **Chi phí:** 2 credit/video (D1) + ≈ 4.000 token vào, 700 token ra (D6).
- **Lỗi & fallback:** nguồn không trả lời thoại → chỉ phân tích metadata + ảnh, `confidence ≤ 0,5`.

### J9. Tổng hợp insight danh mục và báo cáo
- **Đầu vào:** `scored.jsonl`, `shortlist_*.json`, `video_insight.jsonl`, lịch sử các run.
- **Xử lý:** tính các insight ở mục 6; LLM viết phần nhận định từ số liệu đã tính (LLM không tự tạo số); cập nhật `t_peak_days` vào hồ sơ nhịp.
- **Đầu ra:** `category_insight_<category_id>.json`, `insight_report_<category_id>.md`, `cost_report_<run_id>.json` và `cost_report_<run_id>.md`; cập nhật `run_manifest.json` trạng thái `succeeded`.
- **Chi phí:** ≈ 30.000 token vào, 3.000 token ra / danh mục / tuần.

### J10. Vòng hiệu chỉnh bằng số liệu thật
- **Điều kiện chạy:** có ≥ 30 video tự sản xuất có nguồn gốc ghi rõ từ video tham khảo nào, và đã chạy GMV Max.
- **Đầu vào:** báo cáo GMV Max theo từng video (D4), Shop Creative Hub (D3).
- **Xử lý:**
  1. Video tự làm là "trúng" khi chi phí/đơn ≤ trung vị chi phí/đơn của shop, với chi tiêu tối thiểu cấu hình.
  2. Tính tỷ lệ trúng theo nhãn của video tham khảo, theo nhóm so sánh, theo format.
  3. So với nhóm đối chứng (video lấy ngẫu nhiên trong top GMV).
  4. Điểm thành phần có AUC tách trúng/trượt cao nhất được tăng trọng số, mỗi lần ≤ 0,1.
  5. So GMV của D1 với D3 cho SP của shop; lệch > 30% thì giảm `S_conf` của nguồn đó trong danh mục đó.
- **Đầu ra:** `calibration_<yyyymm>.json`, cập nhật `configs/scoring.yaml`.
- **Chi phí:** 0 credit.

---

## 6. Insight

### 6.1. Insight cấp video
Các trường ở J8. Dùng trực tiếp cho khâu viết kịch bản: kiểu hook, thời điểm lộ sản phẩm, format, kiểu lời, nhịp cắt (ASL), CTA, claim cần kiểm chứng.

### 6.2. Insight cấp danh mục

| Mã | Insight | Cách tính |
|---|---|---|
| I1 | Trạng thái mặt hàng | Phân bố nhãn RISING / WINNER / COOLING; tổng GMV video kỳ W so với kỳ trước |
| I2 | Vòng đời trend | `t_peak_days` = trung vị số ngày từ lúc đăng đến lúc vel_G đạt đỉnh |
| I3 | Vùng giá thắng | price_band có trung vị GPM cao nhất trong nhóm Top Trend |
| I4 | Mức phụ thuộc quảng cáo | Tỷ lệ PAID_DRIVEN trong top 50 GMV |
| I5 | Cỡ creator thắng | Tỷ lệ Top Trend thuộc creator < 10.000 follower |
| I6 | Độ dài thắng | Trung vị độ dài Top Trend so với trung vị nhóm so sánh |
| I7 | Giờ đăng | Phân bố giờ đăng (giờ VN) của Top Trend |
| I8 | Mức bão hòa | Số cụm `bao_hoa`; tỷ lệ REPOST |
| I9 | Vật mang trend | Nhạc/hashtag có mặt trong ≥ 3 video Top Trend |
| I10 | Đặc trưng nội dung thắng | Lift theo 6.3 |
| I11 | Hook hút nhưng không bán | Kiểu hook phổ biến trong danh sách Hook nhưng hiếm trong Top Trend |

### 6.3. Lift của đặc trưng nội dung
```
lift(f) = P(f | Top Trend) / P(f | nhóm so sánh)
```
- f là một giá trị của trường J8 (một hook_type, một format, `lo_san_pham_giay ≤ 2`, `nhac_gia = true`...).
- Chỉ báo cáo khi số video Top Trend có f ≥ 5 và (lift ≥ 1,3 hoặc lift ≤ 0,7).
- Ghi kèm cỡ mẫu; dưới 30 video Top Trend thì gắn `mau_nho`.

### 6.4. Mẫu `insight_report_<category_id>.md`
```
# Insight mặt hàng <tên> — <kỳ W> — run <run_id>
## 1. Trạng thái (I1, I2)
## 2. Top Trend (bảng: hạng, video, SP, nhãn, TrendScore, GMV_W, GPM, vel_G, n_lan_do)
## 3. Đặc trưng thắng (I3, I5, I6, I7, I10)
## 4. Rủi ro (I4, I8, claim_risk, claim trong video top)
## 5. Vật mang trend (I9) và hook hút không bán (I11)
## 6. Độ tin dữ liệu (completeness, nguồn, cỡ mẫu)
```

---

## 7. Hợp đồng dữ liệu

### 7.1. `video_record`
```json
{
  "video_id": "", "canonical_url": "", "source": "fastmoss_mcp",
  "product_ids": [], "category_id": "", "category_level": 3,
  "creator_id": "", "followers": null, "posted_at": "", "duration_sec": null,
  "region": "VN", "language": "vi", "sound_id": null, "hashtags": [],
  "source_paths": ["product|category|keyword|carrier|manual"],
  "cluster_id": null, "is_original": true, "bao_hoa": false,
  "first_seen_at": "", "rights": "reference_only"
}
```

### 7.2. `snapshot`
```json
{
  "video_id": "", "observed_at": "", "window_days": 7,
  "gmv": null, "orders": null, "views": null,
  "likes": null, "comments": null, "shares": null, "saves": null,
  "followers": null, "ad_flag": null, "ad_gmv": null,
  "source": "", "call_type": "rank|list|detail", "raw_ref": ""
}
```

### 7.3. `scored`
```json
{
  "video_id": "", "run_id": "", "cohort_key": "",
  "gpm": null, "vel_G": null, "vel_O": null, "vel_V": null,
  "acc_G": null, "acc_V": null, "share_cat": null, "eng": null, "reach": null, "ad_share": null,
  "S_sales": 0, "S_momentum": 0, "S_conf": 0, "TrendScore": 0,
  "score_completeness": 0, "n_lan_do": 1, "label": "", "conf_flag": null
}
```

### 7.4. `run_manifest`
```json
{
  "run_id": "", "mode": "A|B", "started_at": "", "ended_at": "", "status": "",
  "targets": {"product_ids": [], "category_ids": []},
  "configs_hash": "", "scoring_version": "", "llm_model": "claude-haiku-5-5",
  "sources": [{"name": "", "status": "", "calls": 0, "credits": 0, "errors": 0}],
  "counts": {"candidates": 0, "after_dedup": 0, "after_filter": 0, "repost": 0,
             "top_trend": 0, "watch": 0, "deep_analyzed": 0},
  "degraded": false, "warnings": []
}
```

### 7.5. Cấu trúc thư mục
```
data/trend/
├── profiles/<category_id>.json
├── runs/<run_id>/
│   ├── run_manifest.json
│   ├── candidates_*.jsonl
│   ├── videos_dedup.jsonl
│   ├── filter_log.json
│   ├── snapshots.jsonl
│   ├── scored.jsonl
│   ├── shortlist_*.json
│   ├── video_insight.jsonl
│   ├── category_insight_*.json
│   ├── insight_report_*.md
│   ├── cost_report_<run_id>.json
│   └── cost_report_<run_id>.md
├── cache/
│   ├── video_insight/<video_id>.json
│   └── snapshots/<video_id>.jsonl
└── monthly/<yyyymm>/cost_report.md
```

---

## 8. Quy tắc hiệu quả (áp dụng xuyên suốt)

1. **Lần đo lấy từ trang bảng xếp hạng/danh sách trước**, gọi chi tiết video sau.
2. **Không làm mới nhanh hơn chu kỳ cập nhật của nguồn.**
3. **Không phân tích lại** video đã có insight; khóa cache theo video_id + phiên bản schema.
4. **Không gọi chi tiết** cho video `REPOST`, `COOLING` quá 2 kỳ, và `WATCH` quá 3 ngày.
5. **Dùng chung dữ liệu giữa danh mục và sản phẩm:** video đã lấy ở J2B không gọi lại ở J2A trong cùng run.
6. **J2C chỉ chạy khi thiếu ứng viên**; kết quả rỗng không tốn credit.
7. **Kỳ W chạy thưa hơn kỳ 1 ngày và 7 ngày** vì thay đổi chậm hơn.
8. **LLM chạy theo lô (Batch API)** khi không cần kết quả ngay; giá giảm 50%.

---

## 9. Báo cáo chi phí

### 9.1. Đơn giá tham chiếu

| Hạng mục | Đơn giá | Nguồn, ngày đọc |
|---|---|---|
| FastMoss MCP Basic | 16 USD/tháng (trả năm), 500 credit, không mua thêm được | [S10], 08/12/2026 |
| FastMoss MCP Pro | 49 USD/tháng (trả năm), 1.800 credit | [S10] |
| FastMoss MCP Max | 109 USD/tháng (trả năm), 5.000 credit | [S10] |
| Gói nạp thêm (Pro/Max, không hết hạn) | 300 credit/12 USD; 800/29; 2.000/69; 5.000/159 | [S10] |
| Giá credit theo lệnh | 0: tra danh mục, số dư; 1: tìm kiếm, bảng xếp hạng, danh sách, chi tiết cơ bản; 2: xu hướng, phân tích nội dung; 3: phân tích danh mục | [S10] |
| Credit tháng | Reset đầu kỳ, không cộng dồn; kết quả rỗng không tính | [S10] |
| REST API FastMoss | Chỉ gói Enterprise; từ 0,01 USD/lệnh | [S10][S11] |
| Kalodata (dự phòng) | Gói giao diện 45,99–129,99 USD/tháng (giá Mỹ qua App Store); API báo giá riêng | [S12] |
| Claude Haiku 5.5 | 0,10 USD/1M token vào; 0,50 USD/1M token ra (prompt ≤ 100K); Batch giảm 50% | [S13] |
| Nguồn chính thức TikTok (D2–D4) | 0 | — |
| Tỷ giá | 26.280 VND/USD (Vietcombank bán ra 06/12/2026) | [S14] |
| Phí giao dịch thẻ quốc tế | 3% **[GĐ]** | Kiểm tra với ngân hàng phát hành thẻ |

**Quy đổi một credit** (đã gồm 3% phí thẻ, hệ số 27.068 VND/USD):

| Gói | USD/credit | VND/credit |
|---|---|---|
| Basic | 0,0320 | ≈ 866 |
| Pro | 0,0272 | ≈ 737 |
| Max | 0,0218 | ≈ 590 |
| Gói nạp | 0,0318–0,0400 | ≈ 861–1.083 |

### 9.2. Mô hình tính credit

Tham số: `page_size = 10` **[GĐ]**, `N_RANK = 50` → 5 lệnh/bảng xếp hạng; theo dõi 40 video/danh mục, 40% rơi khỏi các trang đã lấy.

**Chế độ B – credit / danh mục / ngày**

| Thành phần | Nhanh | Vừa | Chậm |
|---|---|---|---|
| Bảng xếp hạng video (J2B) | 15,00 | 11,67 | 4,17 |
| Bảng xếp hạng sản phẩm (J2B) | 2,00 | 2,00 | 1,00 |
| Video của SP top (J2A) | 5,00 | 5,00 | 2,50 |
| Chi tiết video theo dõi (J5) | 24,00 | 16,00 | 8,00 |
| Phân tích nội dung (J8) | 10,00 | 6,00 | 2,00 |
| **Tổng / ngày** | **56,00** | **40,67** | **17,67** |
| **Tổng / tháng (30 ngày)** | **1.680** | **1.220** | **530** |
| Quy đổi theo đơn giá Max | ≈ 991.000đ | ≈ 720.000đ | ≈ 313.000đ |

Công thức chi tiết video theo dõi: `tracked × miss_rate × lần_làm_mới/ngày` = 40 × 0,4 × (1,5 | 1,0 | 0,5).

**Chế độ A – credit / sản phẩm**

| Thành phần | Credit |
|---|---|
| Giải mã link → product_id | 1,0 |
| Video của SP, lần đo 1 (20 video) | 2,0 |
| Video của SP, lần đo 2 sau 24h | 2,0 |
| Mở rộng SP tương đương (xác suất 40% × 3 credit) | 1,2 |
| Phân tích nội dung top 5 (× 2 credit, trừ 20% đã có cache) | 8,0 |
| **Tổng** | **14,2** |
| Biến thể chỉ phân tích top 3 | 11,0 |

Quy đổi: ≈ 8.400đ/SP (gói Max), ≈ 9.500đ/SP (gói Basic, bản top 3).

**LLM**
- 1 video (J8): 4.000 token vào + 700 token ra = 0,00075 USD ≈ 20đ.
- 1 danh mục/tuần (J9): 30.000 vào + 3.000 ra = 0,0045 USD ≈ 122đ.

### 9.3. Ước tính 3 kịch bản (30 ngày)

| Hạng mục | Tiết kiệm | Chuẩn | Mở rộng |
|---|---|---|---|
| Danh mục giám sát (nhanh/vừa/chậm) | 0 | 1/1/1 | 4/4/2 |
| SP tra cứu / tháng | 40 (top 3) | 40 (top 5) | 150 (top 5) |
| Credit chế độ B | 0 | 3.430 | 12.660 |
| Credit chế độ A | 440 | 568 | 2.130 |
| **Credit tổng** | **440** | **3.998** | **14.790** |
| Gói rẻ nhất phủ đủ | Basic | Max | Max + 2 gói nạp 5.000 |
| Tiền gói + nạp (USD) | 16 | 109 | 109 + 318 |
| Video phân tích sâu | 96 | 430 | 1.620 |
| LLM (USD) | 0,07 | 0,38 | 1,41 |
| **Tổng USD** | **16,07** | **109,38** | **428,41** |
| **Tổng VND (gồm 3% phí thẻ)** | **≈ 435.000** | **≈ 2.961.000** | **≈ 11.596.000** |
| Video top trend xác nhận (ước tính) | ≤ 400 | ≈ 529 | ≈ 1.930 |
| **VND / video xác nhận** | **≈ 1.090** | **≈ 5.600** | **≈ 6.010** |
| Giờ công thủ công | ≈ 3,3 | ≈ 9,8 | ≈ 34,0 |

Giả định của dòng "video xác nhận": mỗi danh mục 20 video Top Trend/tuần, thay mới 50%/tuần; mỗi SP tra cứu tối đa 10 video.
Giả định giờ công: 15 phút/danh mục/tuần cho J2D + 15 phút/danh mục/tuần duyệt danh sách + 5 phút/SP tra cứu.

**Phân bổ credit kịch bản Chuẩn:**

| Thành phần | Credit | Tỷ trọng |
|---|---|---|
| Chi tiết video theo dõi | 1.440 | 36% |
| Bảng xếp hạng video | 925 | 23% |
| Chế độ A | 568 | 14% |
| Phân tích nội dung (B) | 540 | 14% |
| Video của SP top | 375 | 9% |
| Bảng xếp hạng SP | 150 | 4% |

### 9.4. Đòn bẩy tiết kiệm (áp dụng cho kịch bản Chuẩn)

| Đòn bẩy | Credit/tháng | Gói rẻ nhất | USD/tháng |
|---|---|---|---|
| Cấu hình gốc | 3.998 | Max | 109 |
| Theo dõi 25 video/danh mục thay 40 | 3.458 | Max | 109 |
| + làm mới danh mục nhanh 1 lần/ngày | 3.308 | Pro + 2×800 | 107 |
| + chế độ A chỉ phân tích top 3 | 3.180 | Pro + 2×300 + 1×800 | 102 |
| Theo dõi 20 video + 2 đòn bẩy trên | 3.000 | Pro + 4×300 | 97 |

Kết luận vận hành:
- Kịch bản Chuẩn giữ gói Max vì dư ≈ 1.000 credit cho tra cứu phát sinh, chênh lệch chỉ 2–12 USD/tháng.
- Khi credit tháng vượt ≈ 10.000, xin báo giá REST Enterprise; ở mức sàn 0,01 USD/lệnh, 14.790 lệnh ≈ 148 USD so với 427 USD theo gói MCP.
- Gói nạp không hết hạn nên tháng dư credit gói chính không chuyển sang tháng sau; tháng thiếu ưu tiên gói nạp 2.000 hoặc 5.000.

### 9.5. Mẫu `cost_report_<run_id>.json`
```json
{
  "run_id": "", "mode": "A|B", "period": {"from": "", "to": ""},
  "fx": {"usd_vnd": 26280, "card_fee_pct": 3.0, "source_date": "2026-12-06"},
  "plan": {"name": "Max", "credits_included": 5000, "topup_balance": 0},
  "credits": {
    "by_stage": {"J1": 0, "J2A": 0, "J2B": 0, "J2C": 0, "J2E": 0, "J5": 0, "J8": 0},
    "by_call_type": {"rank": 0, "list": 0, "detail": 0, "search": 0, "content_analysis": 0},
    "zero_result_calls": 0, "cache_hits": 0, "total": 0
  },
  "llm": {"model": "claude-haiku-5-5", "tokens_in": 0, "tokens_out": 0, "batch": true, "usd": 0},
  "cost": {"usd_credits": 0, "usd_llm": 0, "usd_total": 0, "vnd_total": 0},
  "unit_cost": {
    "vnd_per_product_lookup": null,
    "vnd_per_category_day": null,
    "vnd_per_confirmed_trend_video": null,
    "vnd_per_video_insight": null
  },
  "manual_minutes": {"J2D": 0, "review": 0, "J2E": 0},
  "budget": {"daily_budget_credits": 0, "used_today": 0, "remaining_month": 0, "alerts": []}
}
```
Quy đổi chi phí credit trong báo cáo: `usd_credits = credits_dùng × (giá gói / credit gói)`; credit lấy từ gói nạp tính theo đơn giá gói nạp đã mua.

### 9.6. Mẫu `monthly/<yyyymm>/cost_report.md`
```
# Báo cáo chi phí tháng <mm/yyyy>
## 1. Tổng quan: credit dùng / credit có; USD; VND; so với tháng trước
## 2. Theo chế độ: A (số SP, VND/SP) — B (số danh mục, VND/danh mục/ngày)
## 3. Theo chặng: bảng credit J1–J8 và tỷ trọng
## 4. Hiệu quả: video top trend xác nhận; VND/video xác nhận; tỷ lệ cache; tỷ lệ lệnh rỗng
## 5. Sau hiệu chỉnh J10 (nếu có): tỷ lệ trúng; VND trên mỗi video tham khảo dẫn tới video trúng
## 6. Giờ công thủ công
## 7. Cảnh báo ngân sách và đề xuất đổi gói
```

### 9.7. Quy tắc ngân sách và cảnh báo
- `ngan_sach_ngay = (credit gói còn lại + credit nạp còn lại − dự phòng 10%) / số ngày còn lại trong kỳ`.
- Run ước tính vượt 110% ngân sách ngày → hạ cấp theo thứ tự:
  1. Bỏ J8 cho danh sách Hook.
  2. Bỏ bảng xếp hạng kỳ W trong ngày đó.
  3. Giảm `N_RANK` 50 → 30.
  4. Giảm số video theo dõi 40 → 25.
  5. Chỉ chạy chế độ A.
- Dự phòng 10% chỉ dùng cho chế độ A.
- Cảnh báo khi: dùng > 80% credit trước ngày 20 của kỳ; tỷ lệ lệnh lỗi > 5%; tỷ lệ cache J8 < 10% sau tháng đầu; VND/video xác nhận tăng > 30% so với tháng trước.

---

## 10. QA và KPI của hành trình

| KPI | Định nghĩa | Ngưỡng |
|---|---|---|
| precision@20 | Tỷ lệ video Top Trend được người duyệt xác nhận đúng mặt hàng và đúng là đang bán tốt (mẫu 20/danh mục/tháng) | ≥ 0,7 |
| Rò rỉ reup | Số video REPOST lọt vào Top Trend | 0 |
| Độ đầy đủ | Trung bình `score_completeness` của Top Trend | ≥ 0,8 |
| Độ tươi | Trung vị tuổi lần đo mới nhất của Top Trend | ≤ refresh_hours |
| Tỷ lệ xác nhận | Tỷ lệ video trong Top Trend có ≥ 2 lần đo | 100% |
| Chi phí đơn vị | VND / video top trend xác nhận | Theo dõi xu hướng, cảnh báo ở 9.7 |
| Tỷ lệ trúng (sau J10) | Video tự làm trúng / tổng video tự làm có nguồn gốc ghi rõ | Cao hơn nhóm đối chứng |

**Kiểm tra trước khi đánh dấu run `succeeded`:**
- Mọi video trong danh sách đầu ra có `video_id`, `observed_at`, `source`.
- Không có số liệu tự điền.
- Tổng credit ghi nhận khớp số dư nguồn trước/sau run (lệch ≤ 2 credit).
- `cost_report` và `run_manifest` tồn tại và hợp lệ theo schema.

---

## 11. Tuân thủ
- Chỉ lấy dữ liệu qua nguồn ở mục 4.1; tôn trọng giới hạn tần suất; bị giới hạn thì chờ và thử lại, không tăng số lệnh.
- Mọi video tham khảo mang `rights = reference_only`: lưu URL, số liệu, kết quả phân tích; không tải media khi quyền chưa rõ.
- Insight diễn giải ý, không chép nguyên văn lời thoại nguồn.
- TikTok Shop VN cấm đăng lại video của người khác mà không có chỉnh sửa sáng tạo mới [S15]; danh sách đầu ra phục vụ học cấu trúc, không phục vụ đăng lại.
- Trường `claims` ở J8 chuyển sang khâu kiểm chứng claim trước khi dùng cho kịch bản.

---

## 12. Giả định phải xác minh trước khi chạy thật

| Mã | Giả định | Cách xác minh |
|---|---|---|
| G1 | Gói MCP của FastMoss có dữ liệu VN | Hỏi FastMoss hoặc chạy thử 1 lệnh bảng xếp hạng vùng VN |
| G2 | `page_size` = 10 | Gọi thử, đọc số bản ghi tối đa/trang |
| G3 | Danh sách video của SP, bảng xếp hạng video là lệnh 1 credit | Đối chiếu số dư trước/sau 1 lệnh |
| G4 | Phân tích nội dung trả về lời thoại/kịch bản | Gọi thử trên 3 video |
| G5 | Chu kỳ cập nhật số liệu của nguồn ≤ 24h | Đo bằng quy tắc ở J5 trong 7 ngày đầu |
| G6 | Phí giao dịch thẻ quốc tế 3% | Biểu phí của ngân hàng phát hành thẻ |
| G7 | Điều khoản TikTok áp dụng cho VN có điều cấm thu thập tự động tương tự bản Mỹ | Đọc bản điều khoản VN hiện hành |
| G8 | Hệ số "40% rơi khỏi trang đã lấy", "40% SP cần mở rộng", "20% cache" | Đo trong 2 tuần đầu, cập nhật mục 9 |

---

## 13. Nguồn tham khảo

- [S1] TikTok – Introduction to the TikTok recommendation system: https://www.tiktok.com/transparency/recommendation-system/
- [S2] TikTok Newsroom – How TikTok recommends videos #ForYou: https://newsroom.tiktok.com/en-us/how-tiktok-recommends-videos-for-you/
- [S3] TikTok Community Guidelines – Integrity and Authenticity: https://www.tiktok.com/community-guidelines/en/integrity-authenticity/
- [S4] TikTok Terms of Service (US), điều khoản cấm thu thập tự động: https://www.tiktok.com/legal/page/us/terms-of-service/en
- [S5] TikTok for Developers – Research Tools: https://developers.tiktok.com/products/research-api
- [S6] TikTok for Developers – Commercial Content API: https://developers.tiktok.com/products/commercial-content-api
- [S7] TikTok Ads Help – Top Products, Top Ads, Shop Creative Hub: https://ads.tiktok.com/help/article/how-to-use-top-products · https://ads.tiktok.com/help/article/top-ads · https://ads.tiktok.com/help/article/about-shop-creative-hub
- [S8] TikTok for Business – GMV Max: https://ads.tiktok.com/business/en-US/blog/gmv-max-automate-shop-roi
- [S9] TikTok Ads Help – About Product GMV Max: https://ads.tiktok.com/help/article/about-product-gmv-max
- [S10] FastMoss – MCP pricing: https://developers.fastmoss.com/mcp/pricing.html
- [S11] FastMoss – API overview: https://developer.fastmoss.com/api/overview.html
- [S12] Kalodata pricing 2026 (tổng hợp bên thứ ba): https://creatify.ai/blog/kalodata-pricing-plans-and-what-you-ll-actually-pay-in-2026 · Kalodata Knowledge Base: https://www.kalodata.com/knowledge.html
- [S13] Anthropic – Claude pricing: https://platform.claude.com/docs/en/about-claude/pricing
- [S14] Tỷ giá Vietcombank 06/12/2026: https://webgia.com/ty-gia/vietcombank/06-12-2026.html
- [S15] Chính sách TikTok Shop (tổng hợp của GHN): https://ghn.vn/blogs/tip-ban-hang/chinh-sach-tiktok-shop
