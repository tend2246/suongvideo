# T17 · Thiết kế kỹ thuật

[Phạm vi và nghiệm thu](../../tasks/T17.md) · [Danh mục](catalog.md) · [Quyết định kiến trúc](../../adr/0001-effects-render.md)

Mốc đối chiếu là `origin/main@bf6b529`. Tên file hiện có liên kết đến mã nguồn. Kiểu dữ liệu, lệnh và thư mục hiệu ứng là phần dự kiến bổ sung. Các giá trị gắn **[GĐ]** dùng để thử nghiệm, cần lưu trong cấu hình và duyệt trước khi mở sản xuất.

## 1. Dữ liệu đi qua hệ thống

```mermaid
flowchart TD
    A[Pipeline A hoặc B] --> F[Chốt timing và preflight]
    F --> S[Slot, từ, mốc nhạc và vùng bảo vệ]
    M[MP4 có quyền sử dụng] --> P[FFprobe, mốc thủ công và phát hiện cảnh]
    P --> N[Timeline chuẩn hóa]
    S --> N
    N --> L[Lập kế hoạch và ghi lý do bỏ qua]
    C[Preset, seed, quyền, filter khả dụng] --> L
    L --> V[Kiểm lại kế hoạch và tài nguyên]
    V --> G[Ghép filter hình vào renderer]
    T[Audio và phụ đề do luồng dựng cung cấp] --> G
    G --> R[Mã hóa hình cuối một lần]
    R --> Q[QA kỹ thuật và QA hiệu ứng]
    Q --> D[Đạt, cần duyệt hoặc lỗi]
```

### Các chỗ phải nối

| Hiện tại | Thay đổi khi bật |
|---|---|
| [pipeline_a.py](../../../src/production/pipeline_a.py) tạo `word_timestamps.json`, gọi `finalize_slot_timing` rồi `run_preflight` | Chỉ gọi T17 sau khi preflight cho phép. Ghép `slots` và `slot_details` theo ID, lấy clip thực tế sau fallback, không dùng độ dài mục tiêu của kịch bản. |
| [pipeline_b.py](../../../src/production/pipeline_b.py) dựng motion clip và gọi A | Truyền cờ motion cho từng clip đã zoom/pan, không chạy T17 lần hai. Mục tiêu một lần mã hóa hình áp dụng cho bước xuất cuối, B vẫn có bước tạo motion từ ảnh. |
| [video_renderer.py](../../../src/production/video_renderer.py) chuẩn hóa slot, ghép concat, đốt ASS, trộn audio | Thêm đối số chỉ định tên `effects=None`. Khi có kế hoạch, cho phép thay đoạn nối và lớp hình trước ASS. Renderer giữ quyền cấp input, map stream và ghi file. |
| [subtitle_gen.py](../../../src/production/subtitle_gen.py) và [cấu hình chữ](../../../configs/subtitle_styles.yaml) | Đọc khoảng thời gian và hộp bao của cả trạng thái chữ lớn nhất. T17 không sửa câu, font, màu chữ hay timing karaoke. |
| `draft_video.py` trên GitHub gọi renderer chỉ với `slot_details` | Vẫn hoạt động khi thiếu EditPlan đầy đủ. Draft không tự bật T17, không coi metadata thiếu là xác nhận vùng trống. |
| [post_render.py](../../../src/qa/post_render.py) và `update_run_status` | Hợp nhất QA cũ và QA hiệu ứng **trước** lần cập nhật trạng thái duy nhất. Giữ nguyên `anti_copy` và các khóa cũ. |
| [orchestrator.py](../../../src/orchestrator.py) đăng ký nhóm lệnh | Thêm `effects` dùng cùng hàm lập kế hoạch với pipeline. Không cần mở DB hoặc nạp gateway cho CLI chỉ xử lý file. |

### Interface tối thiểu

```python
plan_effects(timeline: Timeline, policy: Policy, inventory: Inventory) -> EffectPlan
compile_effects(plan: EffectPlan, bindings: VideoBindings) -> VideoGraph
```

- `plan_effects` là hàm thuần. Hai adapter `from_edit_plan` và `from_mp4` chuẩn hóa dữ liệu trước khi gọi. `Inventory` chỉ có danh sách filter, LUT và asset đã kiểm quyền. Không đọc đồng hồ, DB, thư mục hay gọi FFmpeg bên trong planner.
- `compile_effects` nhận nhãn đầu vào đã cấp và trả các đoạn filter, nhãn video cuối, số khung dự kiến. Chỉ chấp nhận ID, số, enum, màu và nhãn do chương trình tạo. Không nhận chuỗi filter tùy ý, không tự gọi subprocess.
- `EffectPlan` mang danh sách asset cần bind. Resolve asset trước khi tạo argv. Renderer nắm cụ thể từng chỉ số luồng. Một adapter MP4 chỉ cần một nhãn hình, không phải dựng EditPlan giả.
- Đề xuất `src/production/effects/{models,inputs,planner,ffmpeg,qa,cli}.py`. Chỉ tách compiler theo họ filter khi có hành vi đủ phức tạp. Cấu hình trong `configs/effects/{policy,presets,catalog}.yaml`, tài nguyên trong `assets/effects/` có manifest tại máy. Không thêm bảng DB ở v1.
- Lỗi có cấu trúc `code, stage, field, message, recoverable`. Phân biệt `invalid_input`, `rights_denied`, `no_capability`, `plan_stale`, `render_error`, `qa_failed`. Một sự kiện bị loại vì bố cục là quyết định có lý do, không phải lỗi render.

<a id="sources"></a>
## 2. Nguồn, quyền và hồ sơ kỹ thuật

### Từ Pipeline A/B

Giữ `PRODUCTION_RIGHTS`, preflight, kiểm tra claim, quyền shop và trạng thái duyệt hiện hành. Xác định cảnh chứng minh từ `claim_refs`, loại claim và `validator.proof_roles` trong [production.yaml](../../../configs/production.yaml). Khóa toàn cảnh nếu có claim cần bằng chứng, có vai trò chứng minh hoặc thông tin bằng chứng mâu thuẫn. Không suy diễn công dụng từ preset. Đọc `visual_energy` từ clip đã chọn nếu có, thiếu thì dùng mức thấp.

### Từ MP4

- V1 hỗ trợ file cục bộ MP4 dọc 9:16 SDR, khung vuông SAR 1:1, không xoay, CFR 30 hoặc 60, một video và một audio, cùng gốc thời gian trong dung sai 1 khung. Chuẩn đầu ra theo cấu hình dự án 1080×1920, 30 fps, H.264 yuv420p, AAC stereo. Nguồn 60 fps lấy mẫu về 30 trước khi lập lịch. Từ chối VFR thực, HDR, kích thước lẻ, thiếu audio, lệch gốc hoặc nguồn cần crop chưa có chỉ dẫn. Dùng PTS khung để kiểm CFR, không chỉ so hai trường FPS.
- Kiểm phần mở rộng và probe thực. Không nhận URL, playlist, đường dẫn ngoài thư mục cho phép, đường dẫn thoát qua symlink/junction, `reference_cache` hay asset `reference_only`. Không tin mỗi tên file. Chỉ đọc nguồn, tách thư mục đầu ra. CLI độc lập chỉ xuất bản nháp, không tự tạo quyền đăng.
- Cùng thư mục với `demo.mp4` cần `demo.rights.json`. Ví dụ cấu trúc dưới đây dùng giá trị minh họa. Thay bằng thông tin thật của nguồn, không tự gán quyền cho file tải từ mạng.

```json
{
  "rights_status": "owned",
  "evidence_ref": "shoot-2026-12-18/take-03",
  "sha256": "<64 chữ số hex của file thực>",
  "expires_at": null
}
```

`rights_status` chỉ nhận `owned`, `shop_owned` hoặc `licensed` theo [schemas.py](../../../src/core/schemas.py). `evidence_ref` trỏ hồ sơ có thể kiểm tra, `expires_at` là thời điểm có múi giờ hoặc null nếu không hết hạn. Thiếu hồ sơ, hết hạn hoặc hash không khớp thì chặn. Tệp khai báo lưu vết của người cung cấp, không tự chứng minh bản quyền. Kiểm lại ngay trước render, kể cả replay. Mỗi overlay và LUT đi qua cùng bước kiểm.

- Khi không có markers, coi chữ đã đốt vào hình và vùng sản phẩm chưa xác định. Chỉ đề xuất hiệu ứng cục bộ ở vùng trống được khai báo. Nếu không có vùng xác nhận, trả `needs_review: regions_unknown`, liệt kê mốc đề xuất, không xuất bản sao không đổi như một biến thể. Cho phép người dựng khai báo vùng trống hoặc phân đoạn rõ trong bước plan.
- Quy ước tự đọc `demo.markers.json` nếu có. `--markers` thay thế tệp cạnh video. Thời gian tính bằng giây tính từ hình đầu tiên, hình chữ nhật `[trái,trên,phải,dưới]` chuẩn hóa 0..1 từ góc trái trên. Chỉ khai `captions: none` sau khi đã xem video.

```json
{
  "version": 1,
  "captions": "burned",
  "protected": [
    {"start_sec": 0, "end_sec": 15, "rect": [0,0.70,1,1], "kind": "captions"},
    {"start_sec": 6, "end_sec": 10, "rect": [0,0,1,1], "kind": "proof"}
  ],
  "clear": [{"start_sec": 0, "end_sec": 6, "rect": [0.08,0.15,0.30,0.35]}],
  "anchors": [{"id": "reveal", "kind": "manual", "time_sec": 1.0}]
}
```

Nếu `burned` thì cấm zoom, rung, đổi màu toàn khung và hiệu ứng làm biến dạng chữ. Nếu `none` vẫn phải bảo vệ sản phẩm và bằng chứng. Chọn `clear` theo từng cảnh. Vùng cấm luôn thắng khai báo vùng trống. Hình liền khối không có phần dư để xfade, chỉ dùng điểm cắt làm neo. Không tự tách và chồng hai đoạn cùng video.

## 3. Hợp đồng thời gian

**Đơn vị duy nhất bên trong là khung nguyên, khoảng nửa mở [start,end).** Khung 0 bắt đầu video, khung `end` không nhận hiệu ứng. Khoảng kề nhau không giao. Đổi số thập phân qua Decimal/rational, làm tròn nửa lên cho neo và mốc cảnh. Bao ngoài vùng cấm bằng floor đầu, ceil cuối.

1. Xếp slot theo thứ tự `slot_details`. Tính biên thứ i từ tổng lũy kế các `slot_duration_sec` đã chốt, dự phòng `audio_duration_sec`. Không cộng lại gap. Mỗi slot dài bằng hiệu hai biên. Slot 0 khung hoặc tràn tổng thời lượng là lỗi dữ liệu.
2. `word_timestamps.json` đã chứa offset toàn cục. Chỉ nhận từ có `alignment_status=ok`, không mang dấu `review`, trong đúng slot. So khớp Unicode NFC, không phân biệt hoa thường, giữ dấu tiếng Việt. Nếu cụm trùng phải chỉ rõ lần xuất hiện hoặc bỏ với `ambiguous_word`. Không tự đoán từ khi fallback.
3. Nhận beat/drop/SFX đã được T16 dịch sang thời gian bản dựng. Nếu chỉ có beat của nhạc gốc, adapter trừ điểm trim, cộng mốc bắt đầu và lặp theo chu kỳ thực, bỏ mốc ngoài timeline. Không suy ra nhịp từ giọng nói. Không có nhịp thì dùng cut hoặc neo thủ công.
4. MP4 có thể chạy `scdet` trên hình thu nhỏ có PTS gốc, ghi ngưỡng và điểm tin cậy. [GĐ] ngưỡng 10, lọc cụm trong 0,4 giây lấy điểm cao nhất, nếu bằng nhau lấy sớm hơn. Không coi thay đổi ánh sáng là bằng chứng có sản phẩm. Cảnh thiếu mốc vẫn render được khi người dùng chọn neo thủ công.
5. Mọi sự kiện có `0 <= start < end <= frames`. Không kéo dài video để đủ hiệu ứng. Sự kiện tự động thiếu chỗ thì rút đến độ dài tối thiểu của catalog, nếu vẫn thiếu thì bỏ. Yêu cầu explicit sai khoảng trả lỗi. Không cho tràn qua cut trừ sự kiện nối được cấp quyền.

### Fixture chuẩn

[Input](input.json) và [plan](plan.json) là dữ liệu chụp tại interface thuần, bỏ phần bind file. 450 khung, 30 fps, 5 slot. `selection=explicit` chỉ thử các yêu cầu theo thứ tự ưu tiên, mỗi yêu cầu bắt đầu ở khung neo. Vẫn áp mọi luật an toàn. Fixture dùng inventory đủ filter, không cần overlay ngoài và không có T16 zoom. `selection=auto` tự sinh ứng viên từ preset. Không trộn hai chế độ.

| Khung | Quyết định dự kiến | Lý do |
|---|---|---|
| 30–41 | Zoom tới 1,06 rồi về 1 | Nhấn lúc sản phẩm lộ diện |
| 90–95 | Wipe trái | Điểm nối trống, giữ biên slot |
| 119–133 | Viền xanh ở góc trên trái | Có beat, cách lần nhấn đầu 89 khung |
| 180–299 | Giữ hình gốc cả cảnh | Từ tại 216 nằm trong vùng proof |
| 321–326 | Tách viền 3 px | Sau cảnh đo, không đè chữ ASS |
| 375 | Bỏ wipe | Điểm nối đã giao cho T16 |
| 390–413 | Bốn góc đánh dấu chi tiết | Nằm ngoài vùng phụ đề |

### Cấu trúc và replay

- Pydantic strict, `extra=forbid`, số hữu hạn, ID duy nhất. `Timeline` chứa kích thước, fps, tổng khung, slot liên tục phủ toàn khoảng, anchors, reserved_joins, protected, captions, selection, policy đã chọn và requests. Trường `clear` chỉ áp dụng khi cần xác nhận vị trí ngoài pipeline. Cấm cùng ID trỏ nhiều thời điểm.
- `EffectPlan` chứa các trường như fixture, event sắp theo `(start, layer, anchor, effect)`. Lớp được suy ra từ catalog đã khóa. Mỗi event có params đã giải hết mặc định. `skipped` gồm anchor, effect, reason. Mỗi ứng viên có đúng một kết quả. Sai phiên bản major từ chối.
- Tệp `effects_plan.json` bao ngoài fixture bằng `{version,timeline,plan,sources,assets,policy_sha256,catalog_sha256,engine_version,ffmpeg_build}`. `sources` chứa đường dẫn tương đối với thư mục nguồn đã cấp, hash, metadata và mã hồ sơ. Không ghi khóa hoặc URL ký tạm. Khi di chuyển dùng `--source-root` và kiểm lại hash. Mặc định lưu root tương đối từ thư mục plan, cho người vận hành xác nhận root khi nạp plan từ ngoài.
- JSON canonical UTF-8, NFC, sắp khóa, compact, không NaN, tham số lượng tử hóa theo catalog. Hash SHA-256. Replay kiểm schema, quyền, fingerprint, filter và ràng buộc hiện hành. Mọi hash khác hoặc build FFmpeg khác cần lập bản mới. Không thực thi graph đã lưu từ ngoài. Cam kết cùng quyết định hình, không hứa file mã hóa giống từng byte trên mọi phần cứng.

## 4. Quy tắc chọn hiệu ứng

Ba phép kiểm độc lập trước khi chấp nhận một đề xuất là **đúng mốc**, **đủ chỗ** và **không phá nội dung**. Ví dụ, từ “lạnh” có mốc rõ nhưng trùng hình đo nhiệt độ vẫn phải bỏ. Nếu không có quyết định khả dụng, trả kế hoạch rỗng có lý do. Không tự bật một preset mạnh hơn.

1. Dựng vùng cấm và điểm nối T16 trước. Khóa cảnh proof, vùng đo, phụ đề và giao diện. Cấm hiệu ứng có vùng ảnh hưởng sau scale, rotation, glow hoặc blur đụng vùng khóa. ASS dựng sau nên chuyển động nền được phép nếu không xâm phạm proof và chữ vẫn rõ. Overlay luôn tránh hộp chữ. Với chữ đốt sẵn, bảo vệ cả pixel chữ.
2. Ưu tiên neo thủ công → từ đã căn → SFX/drop → điểm nối → beat → cut tự dò. Khi hòa, dùng frame rồi ID. Tất cả đều chịu cùng luật bảo vệ. Đánh giá các nhóm độc lập, sau đó sắp lại theo thời gian.
3. Lấy danh sách ID hợp lệ của preset, sắp theo ID. Với mỗi ứng viên, băm JSON mảng `[seed,source_hash,preset_version,variant_index,anchor_id,family,draw]` bằng SHA-256. Lấy 64 bit đầu big-endian chia cho 2^64 làm số chọn trong [0,1). Dùng trọng số nguyên dương, mặc định bằng nhau. Đổi `draw` cho từng tham số. Không dùng `hash()` của Python.
4. Kiểm xung đột theo cửa sổ trượt, tính cả hiệu ứng do T16 đặt. Cùng neo chỉ một nhấn chính. Một transition chiếm cả hai cảnh, một camera move trên mỗi vùng thời gian, không cộng hai hiệu ứng thay đổi sáng. Không có cách đặt hợp lệ thì bỏ và ghi lý do. Không di chuyển neo thủ công để lấp khoảng trống.
5. Chọn `low/medium/high` theo [catalog](catalog.md). Đếm từ cả hai phía của neo đã đặt vì thứ tự ưu tiên có thể khác thứ tự thời gian. Giới hạn cường độ áp sau cùng. `reduced_motion` luôn thắng mọi preset.
6. Mã bỏ qua gồm `proof_locked`, `caption_overlap`, `regions_unknown`, `join_reserved`, `already_moving`, `collision`, `budget`, `unsafe_flash`, `too_short`, `missing_optional`, `ambiguous_word`, `weak_alignment`, `unsupported_source`. Lỗi quyền với asset được yêu cầu phải chặn. Asset tùy chọn thiếu có thể dùng fallback khai báo trước, ghi cả lựa chọn cũ và mới.
7. Chữ ký biến thể chỉ gồm hiệu ứng thực tế, khung, tham số và hash asset. Loại seed, tên preset và tên thư mục. [GĐ] yêu cầu khác ít nhất 1 họ hiệu ứng hoặc 2 vị trí nhấn cách nhau từ 6 khung so với bản trước. So với mọi bản đã nhận. Thử tối đa 8 lần cho một bản rồi báo `insufficient_variation`. Không biến metadata khác nhau thành bản mới. So sánh cảm nhận vẫn do người duyệt thực hiện.

## 5. Biên dịch FFmpeg

**Đường hình:** trim/fit/crop/fps/SAR của từng slot → chuyển động cục bộ → ghép tại các điểm nối → màu và nhấn hình → overlay → ASS của T16 → định dạng đích. Tắt T17 thì không thêm filter, input, file hoặc probe mới.

**Đường tiếng:** giữ graph voice, BGM, SFX, ducking và limiter hiện có. Lập danh sách input theo thứ tự clip → voice → nhạc/SFX nếu có → overlay. Cấp index qua một bảng, không dùng số overlay để đoán voice. Chỉ map video của overlay. MP4 ngoài dùng audio gốc, không đổi tempo, không tự thêm BGM. Không dùng `-shortest` toàn lệnh để che sai lệch.

**Đường thời gian:** đổi từng slot về cùng kích thước, format, SAR, CFR, `settb=1/30,setpts=N` ở profile 30 fps. Tái chuẩn hóa sau concat trước xfade. Chốt số khung từng slot bằng trim theo biên đã làm tròn. Dùng `gte(n,start)*lt(n,end)` cho filter hỗ trợ timeline, kiểm tra chỉ số n riêng của filter. Với filter không hỗ trợ enable, tách nhánh trim → reset PTS → xử lý → ghép lại đúng số khung. Khi cắt nhiều nhánh dùng split rõ ràng, không tái sử dụng cùng một nhãn đầu ra.

### Giữ độ dài khi nối cảnh

Với điểm nối tại khung B và cửa sổ D khung, nối thông thường làm hụt D. Đề xuất kéo đuôi hình trước thêm D khung bằng `tpad=stop_mode=clone:stop=D`, giữ nguyên đầu cảnh sau, `xfade` tại B/fps trong D/fps giây. Dùng offset theo độ dài thực của nhánh tích lũy, không trừ D lần nữa. Cấm nếu cảnh mới cần hiện rõ ngay từ khung đầu, nếu một trong hai cảnh là proof hoặc khi ảnh đứng cuối cảnh làm QA freeze có nguy cơ thất bại. Khi đó giữ cut. Không thêm đoạn dừng vào audio.

Chạy từ gốc dự án khi FFmpeg và FFprobe có trong PATH, chỉ dùng Python chuẩn.

```powershell
python docs/design/t17/probe.py
```

| Phép thử tổng hợp 360×640, 30 fps, FFmpeg 6.0 | Khung giải mã | Hình | Tiếng |
|---|---:|---:|---:|
| Nối cứng | 180 | 6,000 s | 6,000 s |
| Chồng 0,2 giây tại 2,8 giây | 174 | 5,800 s | 6,000 s |
| Bù đuôi 6 khung, chuyển tại 3 giây | 180 | 6,000 s | 6,000 s |

Đo bằng `ffprobe -count_frames` từng luồng. Cả ba phép thử có hình màu bật theo thời gian và overlay alpha nửa giây, map tiếng từ input thứ ba.

**Phải tạo lại PTS sau từng xfade.** Thử 11 đoạn một giây ở 180×320, qua 10 điểm nối dùng lần lượt 5 transition trong catalog, lặp hai lần. Trên FFmpeg 6.0, chỉ bù đuôi cho ra 83 khung thay vì 330. Khi theo dõi bằng `showinfo`, nhánh nối thứ hai có PTS âm gần giới hạn số nguyên 64 bit. Bảng dưới đối chiếu cùng đầu vào, chỉ thay phần đuôi ngay sau mỗi xfade.

| Sau từng xfade | Khung hình | Kết luận cho profile này |
|---|---:|---|
| Không thêm filter hoặc chỉ `setpts=PTS-STARTPTS` | 83 | Không dùng |
| `fps=30,settb=1/30,setpts=N` | 329 | Lấy mẫu lại có thể mất khung |
| `settb=1/30,setpts=N` | 330 | Chọn cách này sau mỗi lần nối, trước khi bù đuôi lần tiếp theo |

Thử nghiệm kiểm cả PTS khung đầu ra so với i/30. Chỉ tái lập PTS theo thứ tự khung sau khi các đầu vào đã cùng CFR. Không dùng cách này để che sai lệch thời lượng nguồn. Cần chạy lại trên từng build đích và kiểm thêm nội dung ở cả hai phía của mỗi điểm cắt. Chưa đo độ rõ của chữ, độ sáng, audio thực hoặc tốc độ 1080p.

**Overlay:** chuẩn hóa fps/SAR, trim đúng số khung, dịch PTS theo neo, alpha thẳng, `eof_action=pass:repeatlast=0:shortest=0`. Không lặp video nếu manifest không cho phép. Chuẩn hóa tài nguyên trước khi dùng, không chạy URL hay script nhúng. Chuẩn bị tài nguyên đường dẫn khó escape vào thư mục làm việc riêng với tên ASCII theo hash, gọi bằng argv và `shell=False`. Chỉ dùng mẫu filter cố định. Nếu graph dài, ghi file graph UTF-8 trong thư mục tạm theo cú pháp FFmpeg mà doctor xác nhận. Giới hạn số input, độ phân giải, thời lượng và timeout trước render.

## 6. QA, an toàn và phục hồi

**Hợp đồng đầu ra của QA hiệu ứng.** Mỗi phép kiểm trả một mục trong `checks` với `status` là `pass`, `warn` hoặc `fail`, và `detail` là mô tả ngắn. Bằng chứng theo khung lưu riêng dưới `effects_findings` gồm mã, khoảng khung, ID sự kiện liên quan và giá trị đo. Ví dụ một điểm cần người dựng xem lại trong bản 15 giây:

```json
{
  "status": "review",
  "checks": {
    "fx_timing": {"status": "pass", "detail": "450/450 frames"},
    "fx_light": {"status": "warn", "detail": "LED nguồn thay đổi ngay khi xuất hiện glow"}
  },
  "effects_findings": [
    {"code":"source_light_overlap","start":119,"end":134,"anchor":"pulse","action":"remove_effect_and_review"}
  ]
}
```

Đây là trích đoạn minh họa. Nếu người duyệt bỏ hiệu ứng, tạo plan mới có liên kết hash plan cha rồi render lại từ nguồn. Không sửa thủ công trạng thái QA để đánh dấu đạt.

- **Trước render** kiểm quyền, hash, vùng, cấu hình, số khung, ngân sách chuyển động, khả năng filter. Nếu chính sách an toàn chưa được duyệt, chỉ cho ra preview cần duyệt. Cấm strobe toàn màn hình, chớp đỏ bão hòa và xen khung trắng/đen. Hiệu ứng ánh sáng chỉ là một lần tăng giảm mềm cục bộ. Mặc định bỏ nhấn sáng nếu nguồn đã chớp hoặc thiếu đánh giá.
- **Sau render** kiểm đủ khung giải mã, PTS tăng, đúng FPS/kích thước, không rút ngắn audio, độ lệch hai luồng ≤ 1 khung. Kiểm lỗi giải mã tới hết, metadata thời lượng container riêng lẻ không đủ. Chạy kiểm black, freeze, silence, clipping và subtitle theo QA hiện có. Pipeline dùng nguyên manifest bắt buộc. CLI tách hàm kiểm media dùng chung và kiểm manifest bản nháp riêng, không bịa genome hay bỏ qua QA của sản xuất.
- **Sáng và màu đỏ** phân tích cả nguồn và bản xuất, mọi khung, theo cửa sổ trượt 1 giây kể cả qua cut. Dùng FFmpeg xuất dữ liệu hình, Python đo thay đổi độ chói tương đối và màu đỏ theo vùng. Ghi khoảng thời gian, diện tích, đỉnh, phiên bản phép đo. Không dùng độ sáng trung bình toàn ảnh làm kết luận. Khi chưa có phép đo được kiểm chứng, thiếu dữ liệu hoặc có nghi vấn, chuyển `review`. Vi phạm điều cấm hoặc vượt ngưỡng chính sách đã duyệt thì `fail`. Không tự áp filter photosensitivity rồi công nhận đạt. Tham khảo [W3C 2.3.1](https://www.w3.org/WAI/WCAG21/Understanding/three-flashes-or-below-threshold) để xây phép đo, không tuyên bố chứng nhận.
- **Bảo toàn proof** kiểm giao hình học trên cả khoảng, không chỉ khung đầu. Test ảnh lưới và số đo dùng nhánh trước encode, so vùng proof với nhánh cùng chuẩn hóa không hiệu ứng. Kiểm trực quan sau encode trên điện thoại. Không dùng hash pixel H.264 để đòi giống tuyệt đối giữa hai bản mã hóa.
- **Trạng thái** lấy mức xấu nhất `fail > review > pass` của QA cũ và mới. Giữ các khóa cũ, thêm `checks.fx_*`, lỗi và cảnh báo trước khi ghi `qa_report.json`. Dùng mapping hiện có sang `qa_failed / needs_review / complete`. Bản CLI luôn là preview, không chèn `production_runs`. A/B mỗi job dùng đúng một `variant_code` đã cấp, các bản thử hàng loạt không chia sẻ hàng DB.
- **Lưu vết** thêm khóa `effects` qua `write_manifest(extra=...)` và giữ nguyên `aigc_label_required`. Ghi hash plan, seed, preset, nguồn, tài nguyên, phiên bản, số sự kiện áp/bỏ, thời gian từng bước. Không lưu waveform, cookie hay đường dẫn cá nhân vào báo cáo chia sẻ.
- **Phục hồi** dùng thư mục riêng mỗi job, file `*.partial.mp4`, chờ FFmpeg kết thúc và kiểm kỹ thuật trước khi đổi tên nguyên tử cùng ổ. Nếu FFmpeg lỗi hoặc timeout, trả lỗi, không tự xuất video sạch thay cho bản lỗi. Dọn đúng file tạm của job, giữ chẩn đoán đã lọc. Khi dừng batch, lưu summary sau từng mục. Chạy lại mục lỗi vào đích mới bằng plan đã duyệt nếu hash còn hợp lệ.

Tham khảo [FFmpeg filters](https://ffmpeg.org/ffmpeg-filters.html) và kiểm trên binary triển khai bằng `ffmpeg -hide_banner -h filter=xfade`. Danh sách filter trên máy phát triển không đảm bảo mọi máy đều có.
