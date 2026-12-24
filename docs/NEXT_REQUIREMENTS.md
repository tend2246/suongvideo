# Next Requirements — Hệ Kho Đa Phương Tiện Có Nhãn & Tự Động Hóa Sản Xuất (T13–T16)

> Tài liệu yêu cầu kỹ thuật tiếp theo cho **Smart Video Factory (`suongvideo`)**, nối tiếp phần phân tích xu hướng, `E1` RAG, sinh 10 kịch bản tiến hóa và 5-gate Verifier.
>
> **Mục tiêu cốt lõi:** **Tag-First Zero-Human Production** — mọi nguyên liệu đầu vào (**Video Clips, Nhạc nền BGM, Hiệu ứng SFX, Giọng mẫu Voice**) đều mang nhãn chuẩn và quyền hợp lệ trong SQLite, giúp pipeline từ kịch bản → lồng tiếng tự nhiên → tự ghép clip/nhạc/SFX → subtitle động chạy **tối thiểu can thiệp con người**.

---

## 1. Bối cảnh hiện tại trong codebase

Hệ thống đã có sẵn phần khung dữ liệu và render cơ bản:
- **Schema đầu ra dựng video** (`src/core/schemas.py`):
  - `EditPlan`: đã có trường `music_mood: str`.
  - `EditSlot`: đã có `role`, `speaker_id`, `emotion`, `caption_highlight`, và `sfx: SFXCue | None`.
  - `SFXCue`: đã định nghĩa sẵn enum `sfx_id: Literal["vine_boom", "whoosh", "pop", "ding", "record_scratch", "none"]` và `volume`.
- **Kho clip hình ảnh** (`src/core/sql/0001_initial.sql`, `src/assets/pool_indexer.py`, `src/assets/clip_retriever.py`):
  - Bảng `media_assets` & `clips` đã lưu `role_tags_json` (`ROLE_TAXONOMY`), `visual_energy`, `action_vi`, `shot_type`, `embedding_blob`, `usage_count`, cùng bộ lọc `PRODUCTION_RIGHTS` (chặn `reference_only` và `data/reference_cache/`).
- **Render & Audio** (`src/production/audio_engine.py`, `src/production/subtitle_gen.py`, `src/production/video_renderer.py`, `configs/production.yaml`):
  - `audio_engine`: chuẩn hóa `-14.0 LUFS`, cắt lặng đầu/cuối.
  - `video_renderer.render_video`: crop 9:16 `1080x1920`, `30fps`, `mute_original`, tự ép nhỏ nhạc nền khi có lời (`sidechaincompress`, `bgm_volume: 0.18`), burn-in phụ đề `.ass`.

**Khoảng trống cần hoàn thiện để tự động hoàn toàn:**
1. **Nhạc nền (`music_path`)** trong `pipeline_a.py` / `video_renderer.py` vẫn phải truyền tay từng file; chưa có kho BGM có nhãn `mood`/`energy`/`bpm`/`drop_sec` và auto-matcher.
2. **Hiệu ứng (`SFXCue`)** đã có trong `EditSlot` nhưng chưa có kho file SFX và logic mix đúng timestamp câu/từ khóa khi render.
3. **Nạp source clip (`assets index`)** hiện nhập từng file kèm file JSON quyền lẻ; cần lệnh batch theo cấu trúc thư mục đặt tên theo `ROLE_TAXONOMY` + tự gắn `E1` embedding cho `action_vi`.
4. **Giọng đọc (`TTSBackend` trong `src/adapters/tts_backend.py`)** cần backend tiếng Việt tự nhiên/voice cloning open-source (`VieNeu-TTS` hoặc `F5-TTS-Vietnamese`) thay cho giọng đọc cứng, kèm kho giọng mẫu có nhãn `speaker_id` + `emotion`.
5. **Subtitle & chuyển cảnh:** nâng cấp phụ đề tĩnh `.ass` lên subtitle động kiểu TikTok (`pycaps` hoặc ASS animation) và thêm `xfade`/`zoompan` theo `visual_energy`.

---

## 2. Kiến trúc 4 Kho Nguyên Liệu Có Nhãn

Quy ước **tên thư mục = nhãn gốc** để người vận hành chỉ cần thả file một lần vào đúng thư mục (không nhập form thủ công):

```text
data/library/
├── clips/<product_id>/<role_tag>/*.mp4      # role_tag thuộc ROLE_TAXONOMY (hook_visual, unboxing, demo_action, proof_visual, cta_product...)
├── bgm/<mood>/*.{mp3,wav,m4a}               # mood: energetic | chill | dramatic | upbeat | emotional
├── sfx/<sfx_id>/*.{wav,mp3}                 # sfx_id: vine_boom | whoosh | pop | ding | record_scratch
└── voices/<speaker_id>/                     # giọng mẫu sạch 5-10s + metadata (emotion, pace, transcript mẫu)
    ├── sample.wav
    └── voice.yaml
```

> [!IMPORTANT]
> **Quy tắc bất biến (`CLAUDE.md`):**
> - Tài nguyên thuộc `data/reference_cache/` hoặc có `rights_status = reference_only` **tuyệt đối không** được đưa vào bất kỳ kho nào trong `data/library/` hoặc `media_assets` sản xuất.
> - Mọi ngưỡng, bảng ánh xạ mood/energy, tham số render đọc từ `configs/`, không hardcode trong Python.
> - Test unit/integration (`pytest`) phải chạy offline hoàn toàn bằng `FakeTTSBackend` / fake gateway / file audio tổng hợp ngắn (`ffmpeg` hoặc WAV stub), **không** gọi API trả phí và **không** đòi hỏi GPU thật.

---

**Thiết kế tiếp nối** — [T17 · Hiệu ứng hình ảnh bằng FFmpeg](tasks/T17.md) nhận MP4 hoặc dữ liệu dựng của A/B. T16 giữ âm thanh, chữ và điểm nối đã chọn. T17 bổ sung hiệu ứng hình, biến thể và kiểm tra an toàn trước khi duyệt.

## 3. Chi tiết 4 Yêu cầu tiếp theo (T13 → T16)

### T13 — Kho Nhạc Nền & SFX Có Nhãn + Auto-Matcher (`docs/tasks/T13.md`)

1. **Database Migration (`src/core/sql/0005_audio_library.sql`, nối sau `0004_publishing.sql`):**
   - Tạo bảng `audio_assets`:
     - `audio_id TEXT PRIMARY KEY`
     - `asset_id TEXT NOT NULL REFERENCES media_assets(asset_id)`
     - `kind TEXT NOT NULL CHECK (kind IN ('bgm', 'sfx'))`
     - `file_path TEXT NOT NULL`
     - `duration_sec REAL NOT NULL`
     - `mood_tags_json TEXT` (cho `bgm`, ví dụ `["energetic", "upbeat"]`)
     - `sfx_id TEXT` (cho `sfx`, khớp `SFXCue.sfx_id`)
     - `energy TEXT CHECK (energy IN ('high', 'medium', 'low'))`
     - `bpm REAL` (nullable nếu không đo được)
     - `drop_sec REAL` (mốc cao trào vào beat cho BGM, nullable)
     - `mean_volume_db REAL`
     - `usage_count INTEGER DEFAULT 0`
     - `last_used_at DATETIME`
     - `review_status TEXT DEFAULT 'approved'`
     - `is_active INTEGER DEFAULT 1`
2. **Audio Indexer (`src/assets/audio_indexer.py`):**
   - Quét `data/library/bgm/<mood>/` và `data/library/sfx/<sfx_id>/` với `RightsInfo` bắt buộc (`owned`, `licensed`, `shop_owned`).
   - Từ chối ngay file nằm trong `reference_cache` hoặc thiếu quyền hợp lệ (`RightsError`).
   - Đo `duration_sec` bằng `ffprobe` (không nội suy nếu file hỏng); cho phép đọc thông số mở rộng (`bpm`, `drop_sec`, `energy`) từ sidecar `<track>.yaml` hoặc `<track>.json` nếu có.
   - CLI mới: `python -m src.orchestrator assets index-audio --dir data/library/bgm --kind bgm --rights-file ... [--live]` (mặc định dry-run).
3. **Audio Retriever (`src/assets/audio_retriever.py`):**
   - `retrieve_bgm(conn, mood: str, *, energy: str | None = None, min_duration_sec: float | None = None, exclude_audio_ids: set[str] | None = None) -> dict | None`:
     - Chỉ lấy `is_active = 1`, `review_status = 'approved'`, `rights_status IN PRODUCTION_RIGHTS`.
     - Ưu tiên khớp `mood`, sau đó ưu tiên `energy` (nếu truyền), và sắp xếp `usage_count ASC, last_used_at ASC` để xoay vòng tự nhiên giữa nhiều biến thể.
   - `retrieve_sfx(conn, sfx_id: str) -> dict | None`:
     - Lấy file SFX đang active theo `sfx_id`, xoay vòng theo `usage_count ASC`.
   - `mark_audio_used(conn, audio_id: str)` cập nhật `usage_count` và `last_used_at` sau khi render thành công.

---

### T14 — Batch Import Clip theo Thư mục + Semantic Clip Matching (`docs/tasks/T14.md`)

1. **Batch Folder Clip Importer (`src/assets/batch_importer.py` + `src/assets/cli.py`):**
   - Lệnh `assets import-dir --dir data/library/clips/<product_id> --product-id <id> --rights-file <path> [--live] [--allow-trial]`.
   - Đọc subfolder cấp 1 làm nhãn bắt buộc `folder_role`; kiểm tra `folder_role in ROLE_TAXONOMY` (từ chối folder lạ hoặc báo lỗi rõ tên role hợp lệ).
   - Với mỗi file video hợp lệ (bỏ qua nếu đã register cùng hash/đường dẫn), tự gọi `register_asset` + `index_asset`, gộp `folder_role` vào `role_tags_json` của từng clip được cắt ra để đảm bảo không bị thiếu nhãn gốc dù `V1` gắn nhãn phụ khác.
2. **Embedding `E1` cho kho Clip (`clip_retriever.py`):**
   - Khi `index_asset` ghi `action_vi`, nếu cấu hình bật `E1` qua `ModelGateway`, sinh `embedding_blob` lưu vào bảng `clips`.
   - Bổ sung tham số tùy chọn `query_text: str | None = None` vào `retrieve_clips(...)`: ngoài lọc theo `role` và `PRODUCTION_RIGHTS`, nếu có `embedding_blob` và `query_text`, cộng điểm cosine similarity để chọn đúng clip minh họa sát nội dung câu thoại nhất (vẫn giữ chống trùng slot trong cùng video và xoay vòng `usage_count`).

---

### T15 — Vietnamese Voice Cloning Backend (`VieNeu-TTS` / `F5-TTS-Vietnamese`) + Kho Giọng (`docs/tasks/T15.md`)

1. **Cấu hình Kho Giọng (`configs/voices.yaml`):**
   - Danh sách `voice_personas`: mỗi persona gồm `speaker_id`, `provider` (`vieneu` | `f5_tts_vi` | `google_chirp`), `emotion_tags` (ví dụ `["hype", "urgent"]`, `["calm", "review"]`), `pace` (`fast` | `normal` | `calm`), `ref_audio_path`, `ref_text`, `syllables_per_sec` (đo thực tế để nối vào `configs/production.yaml`).
2. **Voice Cloning Adapter (`src/adapters/tts_backend.py` & provider mới):**
   - Triển khai adapter tuân thủ protocol `TTSBackend`:
     - `VieNeuTTSBackend` (`pnnbao97/VieNeu-TTS` — ưu tiên mặc định cho Colab L4 vì nhẹ, hỗ trợ xen lẫn Việt–Anh, 48 kHz).
     - `F5TTSVietnameseBackend` (`nguyenthienhy/F5-TTS-Vietnamese` — tùy chọn cho kịch bản kể chuyện/cần ngắt nghỉ `<<<sil#ms>>>`).
   - Hỗ trợ gọi qua **HTTP local/Colab service** hoặc **Python library lazy-import** (không làm gãy import khi chạy máy local không có GPU).
   - Mọi tổng hợp giọng vẫn đi qua `CachedTTS` (khóa cache gồm `text|speaker_id|style|model_version`).
3. **Auto Persona Picker:**
   - Hàm `resolve_voice_persona(plan_or_slot, voices_cfg)` chọn `speaker_id` khớp `EditSlot.speaker_id` (nếu chỉ định) hoặc tự khớp `emotion` / `music_mood` khi người dùng không chọn tay.

---

### T16 — Auto-Edit Engine: Mix BGM + SFX Timestamp + Transition + Subtitle Động (`docs/tasks/T16.md`)

1. **Auto BGM & Drop Alignment (`src/production/pipeline_a.py`, `src/production/video_renderer.py`):**
   - Khi gọi dựng video mà `music_path` là `None`: tự động gọi `retrieve_bgm(conn, plan.music_mood)` để bốc nhạc hợp mood.
   - Nếu bản nhạc có `drop_sec` và slot `HOOK` kết thúc tại `t_hook_end`, hỗ trợ tính offset cắt/bắt đầu nhạc (tùy chọn bật trong `configs/production.yaml`) để nhịp cao trào rơi đúng pha chuyển sang `BODY`.
2. **SFX Timeline Mixer (`src/production/audio_engine.py`, `src/production/video_renderer.py`):**
   - Đọc `slot.sfx` (`SFXCue`) trên từng `EditSlot`, tìm mốc thời gian câu/cụm `anchor_text` (từ timing slot audio hoặc ASR alignment), gọi `retrieve_sfx(conn, cue.sfx_id)` và mix bằng FFmpeg `adelay` + `volume` + `amix` trước bước `alimiter`.
3. **Visual Rhythm & Transitions (`configs/production.yaml`, `src/production/video_renderer.py`):**
   - Đọc cấu hình chuyển cảnh theo `visual_energy` (`high`: nhịp cắt nhanh + `xfade` 0.15s / zoom nhẹ `zoompan`; `low`: fade mượt). Mặc định giữ được mode `concat` an toàn để không phá test cũ.
4. **Dynamic TikTok Subtitles (`src/production/subtitle_gen.py` + tùy chọn `pycaps`):**
   - Nâng cấp `build_ass` hỗ trợ chế độ `dynamic_pop` (ASS `\t` scale/highlight từng cụm từ theo `configs/subtitle_styles.yaml`), hoặc chạy qua adapter **`francozanardi/pycaps`** khi bật cờ trong config (`subtitle_renderer: ass | pycaps`).
   - Toàn bộ đầu ra `final.mp4` vẫn phải vượt qua QA hậu kiểm `post_render` (`black`, `silence`, `clipping`, `freeze`).
   - *(Mở rộng tùy chọn nhánh Windows)*: module `src/production/capcut_exporter.py` dùng `GuanYixuan/pyJianYingDraft` xuất bản nháp `draft_content.json` từ `EditPlan` + file đã cắt để mở trên CapCut desktop khi cần.

---

## 4. Kế hoạch Test Nghiệm Thu trước khi Code (TDD Checklist)

Mọi PR thực hiện T13–T16 **phải viết test fail trước**, đảm bảo `pytest -q`, `ruff check .`, `ruff format --check .`, `mypy src` xanh 100%, và **không cần GPU hay Internet** lúc chạy CI:

| Mã Test dự kiến | Phạm vi kiểm thử (dùng fake/stub & WAV/MP4 tổng hợp) |
| :--- | :--- |
| **`LIB-AUD-01`** | Migration `0005` tạo bảng `audio_assets` đúng FK/CHECK; từ chối nạp file từ `data/reference_cache/` hoặc thiếu `PRODUCTION_RIGHTS`. |
| **`LIB-AUD-02`** | `audio_indexer` đọc thư mục `bgm/<mood>/` và `sfx/<sfx_id>/`, đo được `duration_sec` từ WAV test, đọc đúng sidecar `bpm`/`drop_sec`. |
| **`LIB-AUD-03`** | `retrieve_bgm` khớp đúng `mood`, xoay vòng `usage_count` qua nhiều lần gọi để không lặp 1 bài; `retrieve_sfx` trả đúng file theo `SFXCue.sfx_id`. |
| **`LIB-CLIP-01`** | `batch_importer` nạp thư mục `clips/<sku>/<role_tag>/`, gán chắc `folder_role` vào `role_tags_json`; chặn tên folder không nằm trong `ROLE_TAXONOMY`. |
| **`LIB-CLIP-02`** | `retrieve_clips` ưu tiên cosine similarity khi có `embedding_blob` và `query_text`, vẫn lọc `PRODUCTION_RIGHTS` và `review_status`. |
| **`TTS-VI-01`** | `VieNeuTTSBackend` / `F5TTSVietnameseBackend` gọi qua fake local server hoặc stub loader; `CachedTTS` cache đúng theo `speaker_id` + `text`; không làm lỗi import khi thiếu package GPU. |
| **`TTS-VI-02`** | `resolve_voice_persona` chọn đúng `speaker_id` theo `emotion`/`mood` trong `configs/voices.yaml`. |
| **`EDIT-AUTO-01`** | `pipeline_a` khi không truyền `music_path` tự gọi `retrieve_bgm` theo `EditPlan.music_mood` và đánh dấu `usage_count`. |
| **`EDIT-AUTO-02`** | Mix `SFXCue` vào đúng timestamp (`adelay`) trong `filter_complex` FFmpeg; `post_render` kiểm tra không bị clipping/câm. |
| **`EDIT-AUTO-03`** | `subtitle_gen` preset `dynamic_pop` sinh đúng thẻ ASS `\t`/highlight mà không rỗng/lệch timestamp; fallback về `ass` nếu `pycaps` chưa cài. |

---

## 5. Tài liệu tham chiếu cho người thiết kế & triển khai

- Quy ước kiến trúc & bất biến: [CLAUDE.md](../CLAUDE.md)
- Tài liệu đặc tả gốc (không sửa): [tiktok_smart_video_factory_v3_6.md](spec/tiktok_smart_video_factory_v3_6.md)
- Danh sách task chi tiết: [docs/tasks/README.md](tasks/README.md), [T13](tasks/T13.md), [T14](tasks/T14.md), [T15](tasks/T15.md), [T16](tasks/T16.md)
- Repo open-source tham khảo đã rà soát:
  - `pnnbao97/VieNeu-TTS` (Vietnamese TTS + instant voice cloning 3–8s, 48 kHz, VI–EN code-switching)
  - `nguyenthienhy/F5-TTS-Vietnamese` (Zero-shot Vietnamese flow-matching voice cloning, `<<<sil#ms>>>`)
  - `francozanardi/pycaps` (HTML/CSS + Playwright + FFmpeg dynamic word-by-word captions)
  - `GuanYixuan/pyJianYingDraft` (Optional CapCut/Jianying `draft_content.json` exporter)
