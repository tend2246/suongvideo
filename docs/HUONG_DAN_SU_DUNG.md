# Smart Video Factory v3.6: hướng dẫn sử dụng

Tài liệu mô tả repo ở trạng thái sau PR #18 (T12 đã merge). Nguồn: `--help` thật của từng lệnh, code trong `src/`, `configs/`, `docs/progress.md`, `docs/decisions.md`.
Quy ước: "khô/giả" là chạy không mạng, provider `fake`, downloader giả, TTS giả. "Chưa xác minh" là chưa chạy hoặc chưa đọc ra từ code.
Toàn bộ lệnh chạy bằng `uv run python -m src.orchestrator <nhóm> <lệnh> ...` (viết tắt `orch` trong tài liệu).

---

## 1. Tổng quan

**Phần mềm làm gì.** Lấy video đang bán tốt của một sản phẩm gắn giỏ TikTok Shop làm mẫu học, chấm điểm và gắn nhãn, dựng blueprint một-một, viết lời, dựng video mới, kiểm tra chất lượng và tuân thủ, rồi đưa vào hàng chờ đăng. Giai đoạn hiện tại là pilot (D-003, D-019, D-020): một sản phẩm gắn giỏ K50/K51/K52 (`1737346155651237176`), 100 video tham khảo trộn từ 7 sản phẩm cùng danh mục 990728, chưa đăng video.

| | Nội dung |
|---|---|
| Đầu vào | `data/input/pilot_products.csv`, `pilot_products_fastmoss.csv`, `pilot_videos_fastmoss.csv`; storyboard đã duyệt (`docs/d2_notes/`, `tests/fixtures/storyboard/`); footage hoặc ảnh sản phẩm có quyền; claim có nguồn của sản phẩm |
| Đầu ra | Báo cáo xu hướng, nhãn video tham khảo, blueprint, edit plan, `final.mp4`, phiếu chấm, hàng chờ đăng, gói đăng P1, báo cáo pilot và chi phí |
| Chỗ lưu | `data/factory.db` (SQLite, migration 0001–0004), `data/runs/`, `data/storyboards/`, `data/pilot_runs/` |

**Quy tắc an toàn cứng** (CLAUDE.md, D-001, D-002, D-013, D-014, D-049):

| Quy tắc | Cách thực thi trong repo |
|---|---|
| Không bot cào hay duyệt TikTok, không đăng nhập, không xoay IP, không vượt CAPTCHA | Cấu hình `reference_fetcher`: `login: false`, `cookies: false`, `proxy: null`; chặn thì dừng cả lô |
| Video tham khảo chỉ tải qua `src/discovery/reference_fetcher.py`: URL đã có trong `discovered_videos`, giãn cách 15 giây, tối đa 200 video/ngày | `configs/discovery_sources.yaml` mục `reference_fetcher`; hook `block_tiktok_download.py` chặn Claude tải ngoài lệnh |
| Asset `reference_only` không vào production pool; file trong `data/reference_cache/` không vào edit plan | `src/qa/rights_guard.py`, `check_duplicates` (lý do `reference_only_asset`), báo cáo pilot đếm `reference_only_assets_in_pool_used` |
| File tham khảo bị xóa ngay sau phân tích | `reference analyze` xóa file; `reference purge` dọn file sót; báo cáo pilot ghi `data/reference_cache/` rỗng |
| `transcript_text` và `frame_phashes_json` của video gốc chỉ dùng cho J3 và chống chép | Model Gateway chặn lời gốc và mã băm trong prompt L5–L9 (REF-06); ngưỡng chép 8 âm tiết liên tiếp (D-036) |
| Chống chép khi đăng | `publish enqueue`: độ giống lời ≥ 0,85 (E1) hoặc trùng mã băm khung hình thì chặn (D-014, D-057) |
| Nhãn AI | `disclosure_required` luôn `true` với video ảnh AI (D-049); `publish mark-posted` nhận `--aigc-label-applied` |
| Khóa chỉ trong `.env`, tiền tố `SVF_`; không dùng `ANTHROPIC_API_KEY` | `src/models/secrets.py`; hook `protect_files.py`, `secret_scan.py` |
| Mọi lệnh gọi LLM, VLM, embedding, ASR qua `src/models/gateway.py` | Không import SDK model ở nơi khác |
| API trả phí mặc định không chạy; chỉ khi có `--live` và qua cost guard | Xem mục 9 |
| Số liệu thiếu để `null`, không nội suy | Chung cho mọi module |

---

## 2. Sơ đồ luồng từ đầu đến cuối

```
Sản phẩm → Tìm video mẫu → Phân tích → Chấm điểm + nhãn → Blueprint
        → Kịch bản (Writer, Critic) → Dựng (Pipeline A | B) → QA → Duyệt → Hàng chờ đăng
```

| # | Bước | Module (file chính) | Đầu vào | Đầu ra | Bảng DB |
|---|---|---|---|---|---|
| 1 | Sản phẩm | `src/discovery/product_store.py`, `src/pilot/cli.py` (`product import`) | URL hoặc `product_id`, `data/input/pilot_products*.csv` | Bản ghi sản phẩm, hồ sơ danh mục | `products`, `product_claims`, `category_profiles` |
| 2 | Tìm video mẫu (J0–J5, chế độ A pilot) | `src/discovery/{run_manager,collector,hard_filter,deduplicator,metrics,trend_labeler,relevance_ranker}.py`; lệnh `trend run --pilot` | `pilot_videos_fastmoss.csv` (không mạng) | Thư mục lần chạy: `candidates_A.jsonl`, `metrics.jsonl`, `shortlist_product_<id>.json`, `cost_report_*.json` | `discovery_runs`, `discovered_videos`, `video_metric_snapshots`, `trend_scores`, `cost_reports` |
| 3 | Tải và phân tích video tham khảo | `src/discovery/reference_fetcher.py`, `src/analysis/{reference_analyzer,media_tools}.py`; lệnh `reference fetch/analyze/purge` | URL trong `discovered_videos` | Lời thoại S1, mô tả cảnh V3, mã băm khung hình; xóa file sau phân tích | `video_analyses`, `discovered_videos` (`transcript_text`, `frame_phashes_json`) |
| 4 | Trích đặc trưng (J8a) | `src/evaluation/{feature_extractor,storyboard_draft,anti_copy}.py`; lệnh `storyboard draft/approve`; prompt `prompts/L2/v1.md` | Phân tích ở bước 3 hoặc ghi chú của người vận hành | Storyboard JSON (`data/storyboards/`), khối `eval` | `video_features` |
| 5 | Chấm điểm và nhãn (J8b) | `src/evaluation/{profile,scoring,gates,labels,j8b}.py`; `src/pilot/grading.py`; `configs/eval_presets/*` | Đặc trưng, hồ sơ đánh giá (preset) | CQI, nhãn mục 7.10 (video tham khảo `MAU_HOC`; video tự làm `DANG`/`SUA`/`HUY`) | `eval_profiles`, `video_evals` |
| 6 | Blueprint một-một | `src/analysis/{blueprint_builder,blueprint_schema,blueprint_cli}.py`; prompt L5; lệnh `blueprint build/approve` | Video `MAU_HOC` đã có storyboard, claim sản phẩm | Blueprint (`blueprint_json`, `review_status`), chờ duyệt 100% | `creative_blueprints` |
| 7 | Kịch bản | `src/production/{director,writer,validator,guards,critic,repair}.py`; prompt L6 (Director), L7 (Writer), L8 (Critic), L9 (sửa slot), L10 (Guard ngữ nghĩa) | Blueprint đã duyệt, thư viện clip, claim | Genome, lời từng slot, nhãn `DANG`/`SUA`/`HUY` | `creative_genomes`, `production_runs`, `model_calls` |
| 8a | Dựng Pipeline A (footage thật) | `src/production/{pipeline_a,audio_engine,alignment,subtitle_gen,video_renderer}.py`, `src/adapters/tts_backend.py`, `src/assets/*` | Plan JSON, clip có quyền production | `edit_plan.json`, `voice_master.wav`, `word_timestamps.json`, `subtitles.ass`, `final.mp4`, `qa_report.json`, `run_manifest.json` | `media_assets`, `clips`, `production_runs` |
| 8b | Dựng Pipeline B bậc B-ảnh (nhân vật AI) | `src/production/{pipeline_b,character,cost_b,motion_clip,product_reference}.py`, `src/adapters/image_backend.py` | Bible nhân vật, ảnh sản phẩm có quyền, shot list | Ảnh AI và video | `characters`, `media_assets`, `production_runs` |
| 9 | QA | `src/qa/{preflight,post_render,rights_guard}.py` | Plan và file đã dựng | Chặn trước render (`preflight`), báo cáo sau render | `production_runs.render_status` |
| 10 | Duyệt | `src/production/{approval,review_cli}.py`; lệnh `approval status/approve/reject` | Video `DANG` | `review_status`, `approved_by` | `production_runs.review_status` (migration 0003) |
| 11 | Hàng chờ đăng | `src/publishing/{channels,matching,duplicate,queue,package,posting}.py`; lệnh `publish ...` | Video đã duyệt, kênh | `publish_items`, gói đăng P1 (JSON và `final.mp4`) | `shops`, `channels`, `publish_items` |

Lệnh gộp: `pipeline run` (`src/pilot/{runner,env,dry_run,grading,own_gates,report}.py`) chạy các bước 2–11 theo chuỗi: `trend_run_pilot` → `reference_fetch` → `reference_analyze` → `eval_label` → `blueprint_build` → `blueprint_approval` → `make_video` → `enqueue`.

---

## 3. Trạng thái từng khối (T0–T12)

Chi tiết và ghi chú đầy đủ ở `docs/progress.md`. "Cần chạy thật" nghĩa là phần còn lại phụ thuộc dữ liệu, khóa hoặc model thật.

| Task | Khối | Chạy được ngay (khô/giả) | Cần chạy thật mới dùng được | Chưa làm |
|---|---|---|---|---|
| T0 | Khung repo, CI, hook | Toàn bộ | | |
| T1 | SQLite, Pydantic, migration | Toàn bộ (30 bảng + bảng bổ sung migration 0002–0004) | | |
| T1b | Model Gateway, provider local | `models list/test/benchmark` với provider `fake` | `models check` (Ollama), `models qualify`, `models approve` | Mode `batch` (báo lỗi nếu khai); tự thu nhỏ ảnh 1024 px |
| T2 | Adapter FastMoss, credit, cache | Adapter, cache, đối soát credit (test với fixture) | `source probe --live` | Điền `terms_reviewed_at`, `balance_path` (D-035) |
| T2b | Tải và phân tích video tham khảo | `reference fetch/analyze` không `--live` (chỉ in kế hoạch), test với downloader giả | `reference fetch --live`, `reference analyze --live` | Golden S1, V3 |
| T3 | J0–J5, J2A pilot | `trend run --pilot` (đọc CSV, không mạng) | `trend run --live` (chưa nối) | `share_cat`, `price_band` null; chế độ B, J2B–J2D |
| T4 | J8a storyboard | `storyboard draft/approve`, trích đặc trưng với provider fake | `models qualify --task L2`, so với D2 | `input.json` golden L2 |
| T5 | Cổng G-1…G-7, J8b, nhãn 7.10 | Toàn bộ phần tất định | Lớp ngữ nghĩa G-7, L10, V2 | EVAL-08 vế J4 của mẹ và bé |
| T6 | Blueprint 1:1 | `blueprint build` (mặc định chỉ in kế hoạch), fake | `blueprint build --live`, `models qualify --task L5` | Golden L5, file `creative_blueprint.json` (8.4) |
| T7 | Pipeline A | `production render` với TTS giả, footage tổng hợp | TTS Chirp 3: HD thật, `assets index --live`, footage K52 | Giọng (Q-004), khóa TTS thật |
| T8 | Pipeline B bậc B-ảnh | `pipeline-b plan`; test với backend giả | `pipeline-b run --live --yes-cost` (Gemini Batch) | Golden V2, nhân vật, ảnh K52 (Q-010) |
| T9 | Writer, Critic, nhãn, duyệt | `production plan/make` với `--fake-responses`, `eval score`, `approval *` | `models qualify` cho L6–L10; `production make --live` | Golden L7, L8, L10; Director chưa chọn scene, pose, wardrobe cho B |
| T10 | Publishing | `publish *` với kênh giả, E1 giả (`--fake-responses`) | Kênh thật, E1 thật | `configs/channels.yaml` còn rỗng (D-031) |
| T11 | Nhập GMV Max, Creative Hub | | | Chờ file D3, D4 thật và ROI (Q-006) |
| T12 | `pipeline run`, báo cáo pilot | `pipeline run --dry-run`, `pilot report`, `cost report`, `product import`, `channel add` | `pipeline run --live --yes` (chưa chạy thử) | Mutation L1–L2 bù đủ 10 video; `GradeContext` chưa đọc `ad_share`, R-4; Pipeline B chưa nối vào `pipeline run` (S-033) |

Nhóm lệnh `evolve` và `metrics` mới là chỗ giữ tên, trả mã thoát 2 (chưa làm).

---

## 4. Phần A: chạy được ngay hôm nay

### 4.0. Cài môi trường

Đã có trong repo: `CAI_DAT.bat` (Windows), `scripts/setup_wsl.sh`, `scripts/check_env.py`. Code chạy trong WSL2 Ubuntu; Ollama chạy trên Windows (D-010).

1. Cài công cụ nền (lần đầu): bấm đúp `CAI_DAT.bat` trên Windows. File này cài Git, Node, Python, Ollama, kéo `qwen3.5:4b`, cài WSL2, chép repo vào `~/svf`, chạy `scripts/setup_wsl.sh` (FFmpeg, SQLite, uv, model embedding và PhoWhisper). Kết quả chạy `CAI_DAT.bat` trên máy bạn: chưa xác minh.
2. Bật `networkingMode=mirrored` trong `.wslconfig` để WSL gọi `http://localhost:11434`.
3. Trong WSL, tại `~/svf`:
   ```bash
   uv sync                      # cài thư viện (hoặc pip install -e .[dev])
   ffmpeg -version              # phải có; test và render dựa vào ffmpeg
   python3 scripts/check_env.py # bảng ĐẠT / CHÚ Ý / THIẾU, chỉ báo có/không với khóa SVF_*
   uv run python -m src.orchestrator --help
   ```
4. Với chạy khô không cần Ollama đang chạy. Kiểm Ollama và model khi cần chạy thật: `orch models check`.
5. Font phụ đề: file `assets/fonts/BeVietnamPro-Bold.ttf` đã có trong working tree (D-042). Render thật với font này: chưa xác minh trong tài liệu này (chạy khô dùng pipeline render ffmpeg, đã pass test).
6. Kiểm repo: `uv run pytest -q` (khoảng 13–16 phút, 1402 test, phần lớn là ffmpeg render), `uv run ruff check .`, `uv run mypy src`.

### 4.1. Hướng dẫn từng bước: `pipeline run --dry-run`

Mục đích: chạy cả chuỗi từ sản phẩm tới hàng chờ trên dữ liệu giả, không mạng, không chạm `data/factory.db` (D-058).

Lệnh (đã chạy thử khi viết tài liệu này, thoát mã 0, 2 video vào hàng chờ, khoảng 2 phút với `--n 2`):

```bash
export TMPDIR=$HOME/.cache/tmp   # tránh đầy /tmp (xem mục 10)
mkdir -p $TMPDIR
uv run python -m src.orchestrator pipeline run \
  --product-id 1737346155651237176 --n 2 --dry-run \
  --out $TMPDIR/dry_out        # bỏ dòng này thì ghi vào data/pilot_runs/
```

| Tham số | Ý nghĩa (từ `--help`) |
|---|---|
| `--product-id` / `--product-url` / `--product-list` | Chọn sản phẩm (CSV giống `data/input/pilot_products.csv`, cột `product_url`) |
| `--n` | Số video tham khảo lấy (top theo GMV) |
| `--pipeline {auto,A,B}` | Chọn pipeline; với dry-run chỉ Pipeline A được nối |
| `--channel` | Kênh nhận video; dry-run tự dựng kênh giả `CH_DRY` |
| `--dry-run` (mặc định) / `--live` | `--live` cần thêm `--yes`; xem mục 5 |
| `--out` (mặc định `data/pilot_runs`), `--data-dir` (mặc định `data/input`), `--db`, `--allow-trial`, `--yes`, `--shop` | `--db` chỉ dùng với `--live` |

Cách hoạt động bên trong (từ `src/pilot/runner.py`, `dry_run.py`):

1. Tạo thư mục `<out>/<giờ>_<product_id>/` với DB riêng `factory.db`. `--out` mặc định `data/pilot_runs/` (`DEFAULT_PILOT_DIR`); lệnh `pilot report` đọc `<out>/latest.txt`.
2. Dựng môi trường giả: provider `fake` đọc `tests/dry_run/model_responses/` (D-034, mỗi file ghi "DỮ LIỆU GIẢ"), `FakeDownloader` (video lavfi), TTS giả, footage giả `owned`, claim giả, kênh `CH_DRY`, người duyệt `dry_run_simulator`.
3. `trend_run_pilot` (J0–J5): đọc CSV, lọc cứng (W = 90 ngày, D-021), tính chỉ số, nhãn xu hướng.
4. `reference_fetch` (giả) rồi `reference_analyze` (S1 → V3 → xóa file); `purge` luôn chạy trong `finally`.
5. `eval_label`: J8a + J8b, nhãn `MAU_HOC`.
6. `blueprint_build` rồi `blueprint_approval` (duyệt mô phỏng, chỉ chạy thử).
7. `make_video`: Director, Writer, Guard, render Pipeline A, Critic, nhãn `DANG`/`SUA`/`HUY`, tối đa 2 vòng sửa. Cổng G-1, G-2, G-4 có phán quyết từ nguồn đầy đủ (kiểm trùng lặp, quyền asset, nhãn AI; D-059, `src/pilot/own_gates.py`); thiếu dữ liệu hoặc lỗi thì `unverified` và video thành `HUY` (D-044).
8. `enqueue`: kiểm trùng lặp rồi vào `publish_items`.

Ngưỡng đọc từ: `configs/trend_scoring.yaml` (J2–J7), `configs/evaluation.yaml` (J8, chống chép, nhãn), `configs/production.yaml` (render, clip, Writer, Guard, Critic, vòng sửa), `configs/production_cost.yaml` (trần 5.000đ/video), `configs/publishing.yaml` (trùng lặp, hàng chờ), `configs/team.yaml` (duyệt).

Kết quả ghi ở (đã kiểm khi chạy thử):

| Đường dẫn | Nội dung |
|---|---|
| `<work>/factory.db` | DB riêng của lần chạy |
| `<work>/trend/<run_id>/` | `candidates_A.jsonl`, `metrics.jsonl`, `shortlist_product_<id>.json`, `category_profile.json`, `filter_log.json`, `cost_report_<run_id>.json/.md`, `run_manifest.json` |
| `<work>/runs/<genome_id>/` | `edit_plan.json`, `final.mp4`, `voice_master.wav`, `word_timestamps.json`, `subtitles.ass`, `qa_report.json`, `run_manifest.json`, `logs/` |
| `<work>/reports/` | `pilot_report.md`, `pilot_report.json`, `cost_report.json` |
| `<out>/latest.txt` | Đường dẫn lần chạy gần nhất (`<out>` mặc định `data/pilot_runs`) |

Cách kiểm tra đã chạy đúng:

- Cuối log có `[done] ...` cho từng bước và dòng `Blueprint: N; vào hàng chờ: N`; mã thoát 0 (2 nếu có điểm dừng).
- `orch pilot report` in `pilot_report.md`. Mục "Kiểm tra" phải có `reference_only_assets_in_pool_used: 0`, `queued_with_failed_gate: 0`, `every_queued_has_blueprint_genome_channel: True`, và dòng "`data/reference_cache/` rỗng sau lô: có".
- Mở `<work>/runs/<genome_id>/final.mp4` xem được; `qa_report.json` có trạng thái `pass`.
- Truy vấn: `sqlite3 <work>/factory.db "select variant_code, pre_publish_label, render_status from production_runs"`.

Giới hạn hiện tại:

- Mọi số trong báo cáo dry-run là giả (báo cáo ghi rõ). KPI mục 2.6 ghi "chờ dữ liệu (D3/D4, T11)".
- `--n` lớn hơn số video đã có sẵn trong CSV: hành vi chưa xác minh.
- Mutation L1–L2 để bù đủ 10 video, Pipeline B trong `pipeline run`, `GradeContext` đọc `ad_share`/R-4: chưa làm (S-033).

### 4.2. Hướng dẫn từng bước: `production render` với dữ liệu giả

Mục đích: dựng một video Pipeline A từ file kế hoạch JSON, TTS giả. Cần DB có `clips` có quyền production; cách dễ nhất là dùng DB của lần dry-run ở 4.1 (chứa clip giả `fake_c_*`).

Các bước (đã chạy thử, kết quả `Trạng thái: complete`, `QA sau render: pass`):

1. Chạy 4.1 để có `<work>/factory.db` và `<work>/runs/<genome_id>/edit_plan.json`.
2. Tạo file kế hoạch tối giản, chép từ `edit_plan.json`: giữ `genome_id`, `variant_code`, `product_id`, `blueprint_ids`, `title_internal`, `music_mood`, `slots`; trong mỗi slot giữ `slot_id`, `module_block`, `role`, `voiceover_vi`, `claim_refs`, `target_duration_sec`, `caption_highlight`, `sfx` (`clip_id` tùy chọn: clip Director đã chọn được thử trước).
   Lưu ý: không đưa nguyên `edit_plan.json` vào `--plan-file`. File này có thêm khóa `pipeline_type` và gây `TypeError: plan_pipeline_a() got multiple values for keyword argument 'pipeline_type'` (đã gặp khi thử; chưa sửa vì ngoài phạm vi tài liệu).
3. Chạy (chép DB ra chỗ khác để không đổi DB gốc của lần chạy):
   ```bash
   cp <work>/factory.db $TMPDIR/render_test.db
   uv run python -m src.orchestrator production render \
     --plan-file $TMPDIR/plan_min.json --db $TMPDIR/render_test.db \
     --out-root $TMPDIR/render_out
   ```
4. Kết quả: `<out-root>/<genome_id>/` có `edit_plan.json`, `final.mp4`, `qa_report.json`, `logs/`; TTS giả ở `<out-root>/_tts/`.

| Tham số `production render` | Ý nghĩa |
|---|---|
| `--plan-file` | JSON kế hoạch (bắt buộc) |
| `--db` | Mặc định `data/factory.db` |
| `--out-root` | Mặc định `data/runs` |
| `--live` | TTS Chirp 3: HD và ASR thật; cần `voice_id` và `SVF_GOOGLE_TTS_API_KEY` (mục 5) |
| `--include-review` | Cho phép clip đang chờ duyệt chất lượng |
| `--allow-trial` | Cho phép tác vụ chưa `qualified` khi `--live` |

Bên trong: in ước tính TTS → `run_pipeline_a`: preflight (chặn thiếu clip, quyền, thời lượng ngoài 15–60 giây, `configs/production.yaml`) → TTS và alignment dự phòng (không gọi ASR khi không `--live`) → phụ đề ASS → ghép ffmpeg → QA sau render. Kiểm tra: dòng `Trạng thái: complete` và `QA sau render: pass`; mã thoát 0.

Giới hạn: footage là tổng hợp (lavfi), chưa có footage K52 thật (Q-010); giọng thật chưa chọn.

### 4.3. Các chức năng chạy khô khác

Mỗi mục: mục đích, lệnh, bên trong, kết quả, kiểm tra, giới hạn. Mặc định `--db data/factory.db`.

| Chức năng | Lệnh chính (khô/giả) | Bên trong | Kết quả ghi ở | Kiểm tra | Giới hạn |
|---|---|---|---|---|---|
| Danh mục model | `orch models list` | Liệt kê tác vụ L1–S1, model, trạng thái kiểm định từ `configs/models.yaml` | Màn hình | Tác vụ hiện `trial` | Tất cả tác vụ đang `trial` |
| Thử một tác vụ | `orch models test --task L2 --input in.json` (provider `fake` đọc `tests/fixtures/model_responses/<TASK>/default.json`) | Gateway: ghép prompt, gọi provider, kiểm schema | `model_calls` | In kết quả | `--live` mới gọi model thật |
| Đo model | `orch models benchmark --task L2 --n 3` | Đo thời gian, token, số lần sửa | Màn hình | | Mẫu đầu trong `tests/golden/<task>/` |
| Chạy xu hướng (pilot) | `orch trend run --product 1737346155651237176 --pilot` | J0–J5 đọc CSV trong `--data-dir` (mặc định `data/input`), không mạng | `data/discovery/runs/<run_id>/` (hoặc `--out`) | `run_manifest.json` có `status: succeeded` | `--live` chưa nối; `--mode` chỉ A |
| Lập kế hoạch tải | `orch reference fetch --product 1737346155651237176 --top 10` | Không `--live`: chỉ in danh sách; giãn cách 15 giây, trần 200/ngày khi thật | Màn hình | | Không tải |
| Kế hoạch phân tích | `orch reference analyze --product ...` | Không `--live`: in kế hoạch S1 → V3 → xóa | Màn hình | | |
| Dọn cache | `orch reference purge` | Xóa mọi file sót trong `data/reference_cache/` | | Thư mục rỗng | |
| Storyboard từ ghi chú | `orch storyboard draft --video-id <id> --notes docs/d2_notes/<id>.txt` rồi `orch storyboard approve --video-id <id> --by dung` | L2 điền mẫu (provider fake khi không `--live`); người duyệt ký | `data/storyboards/` (hoặc `--storyboard-dir`) | File JSON, `approved_by` | `--audio` cần S1 (chạy thật); `--by` là người vận hành duyệt; việc đối chiếu với `team.yaml` cho lệnh này: chưa xác minh |
| Blueprint | `orch blueprint build --product-id 1737346155651237176` rồi `orch blueprint approve --blueprint-id <id> --by dung` | Mặc định in kế hoạch; chỉ nguồn `MAU_HOC`, bỏ video < 10 giây, lọc chép, E1 ≥ 0,85, QA mục 16.2 | `creative_blueprints` | `blueprint_json.review_status` | `--live` gọi L5 và E1 thật |
| Nạp footage | `orch assets index --product-id ... --file f.mp4 --rights-file r.json` | Không `--live` chỉ in kế hoạch; quyền chỉ `owned`/`licensed`/`shop_owned` | `media_assets`, `clips` (khi `--live`) | | `--live` gọi V1 thật |
| Lập kế hoạch sản xuất | `orch production plan --blueprint-id <id> --fake-responses <dir>` | Director, Writer, Validator, Guard, ước tính chi phí; không render | Màn hình, `creative_genomes` | | Chỉ Pipeline A đầy đủ |
| Vòng đầy đủ | `orch production make --blueprint-id <id> --fake-responses <dir>` | Plan, render, chấm, sửa tối đa 2 vòng (`configs/production.yaml` mục `repair`), nhãn | `production_runs`, `data/runs/` | `orch eval score --genome <id>` | Giọng giả khi không `--live` |
| Điểm của genome | `orch eval score --genome <id>` | In nhãn trước đăng, CQI, điểm kỹ thuật | Màn hình | | |
| Duyệt video | `orch approval status --variant-code <V>`; `approval approve --variant-code <V> --by dung`; `approval reject ... --by ... --note ...` | Duyệt 100% video đầu mỗi blueprint, 10% ngẫu nhiên (băm tất định, D-050), 100% ngành đặc biệt; loại một video buộc duyệt mọi video còn lại của blueprint | `production_runs.review_status` | `approval status` | |
| Pipeline B (kế hoạch) | `orch pipeline-b plan --plan-file p.json --shots-file s.json --character-id <id> [--has-footage]` | Ước tính chi phí ảnh và bước hạ bậc, không gọi backend | Màn hình | | Cần nhân vật đã đăng ký |
| Nhân vật | `orch character register --bible b.yaml`; `character approve --character-id <id> --by dung` | Nạp bible YAML và ảnh tham chiếu; ghi `approved_by` | `characters` | | Dũng cung cấp bible và ảnh (D-048) |
| Kênh đăng | `orch publish channels import --file configs/channels.yaml`, `publish channels list`; hoặc `orch channel add --shop S --handle @h --category <id> --category-name "<tên>"` | Nạp kênh; khớp kênh–sản phẩm theo tên danh mục chuẩn hóa (D-056) | `shops`, `channels` | `publish channels list` | `configs/channels.yaml` rỗng |
| Hàng chờ | `orch publish enqueue --variant-code <V> --channel-id <CH> [--fake-responses <dir>]`; `publish queue [--channel-id]`; `publish schedule --channel-id <CH> --start "2026-12-12 11:00"` | Kiểm hạn mức/ngày (`daily_post_cap`), giãn cách, chống chép; chặn video đã trùng | `publish_items` | `publish queue` | |
| Gói đăng và ghi nhận | `orch publish package --publish-id <id> --out-dir d`; `publish mark-posted --publish-id <id> --tiktok-video-id <t> --posted-by <ai> [--aigc-label-applied]`; `publish fail`, `publish withdraw`, `publish trace <tiktok_video_id>` | Gói P1 (JSON và `final.mp4`); người đăng thao tác trong app (D-006) | `--out-dir`, `publish_items` | `publish trace` | Chưa đăng thật |
| Báo cáo pilot | `orch pilot report [--run-dir <dir>]` | In `pilot_report.md` lần gần nhất | | | |
| Báo cáo chi phí | `orch cost report --month 2026-12` | Tổng hợp `cost_reports`, `model_calls` | Màn hình | | |
| Nhập sản phẩm | `orch product import --url <url> [--product-id ... --sku ...]` | Nạp sản phẩm từ `pilot_products_fastmoss.csv` trong `--data-dir` vào DB, không gọi FastMoss | `products` | In `Đã nạp ...` | Chỉ sản phẩm có trong CSV pilot |

Lệnh có `--db` mặc định tới `data/factory.db`. Khi thử, luôn truyền `--db` tới DB riêng để không ghi vào DB gốc.

---

## 5. Phần B: chưa chạy được thật

Tất cả lệnh `--live` chỉ chạy khi bạn yêu cầu. Lần đầu mỗi lệnh phải hỏi Dũng trước (CLAUDE.md, D-055, D-058).

### 5.1. `reference fetch --live` và `reference analyze --live`

| | |
|---|---|
| Cần | `uv sync --extra reference` (thư viện tải, chưa cài); video đã có trong `discovered_videos` (đã nạp từ `pilot_videos_fastmoss.csv`); Ollama chạy, `qwen3.5:4b`, PhoWhisper, `AITeamVN/Vietnamese_Embedding` (`orch models check`); `--allow-trial` vì S1, V3, L2 còn `trial` (G30) |
| Sau khi có đủ | `reference fetch --product 1737346155651237176 --top 10 --live`: tải từng video theo URL, giãn cách 15 giây, tối đa 200/ngày; bị chặn (403, 429, CAPTCHA) hoặc 3 lỗi liên tiếp thì dừng lô, chuyển người vận hành (G29). Rồi `reference analyze --product ... --live --allow-trial`: S1 cả lô, V3 cả lô, ghi `video_analyses`, xóa file. Nghe video đối chiếu 10 bản ghi S1 (G30) |
| Chi phí | Không tốn credit hay tiền API (model local); tốn thời gian GPU 6 GB, một model một lúc |
| Rủi ro | Tỷ lệ lỗi tải (đo theo G29); điều khoản TikTok (D-013, xem lại trước giai đoạn 2); golden S1 và V3 chưa có (D-035) nên chưa thể `models qualify` |

### 5.2. `models qualify` (L2, L5, L7, L8, L10, V1, V2, V3, S1)

| Tác vụ | Cần | Ghi chú |
|---|---|---|
| L2 | `tests/golden/L2/<id>/expected.json` đã có (D-040); thiếu `input.json` (lời thoại S1 + cảnh V3), tạo sau `reference analyze --live` | So storyboard L2 với D2 |
| L5 | Golden L5: blueprint mong đợi do người viết, chưa có | |
| L7, L8, L10 | Golden `tests/golden/L7`, `L8`, `L10` chưa có (D-035); ngưỡng ở `configs/evaluation.yaml` mục `l7_qualify`, `l8_qualify`, `l10_qualify` (D-052) | L6, L9 cũng còn `trial` |
| V1 | Footage mẫu có nhãn | |
| V2 | `tests/golden/V2/`: 40 ảnh nhãn G-7 (D11), chưa có; ngưỡng `v2_qualify` | Khi V2 còn `trial` mọi ảnh vào `g7_review`, video `needs_review` |
| V3, S1 | Golden V3, S1 chưa có; S1 cần đo WER và kiểm tay (G30) | |

Lệnh: `orch models qualify --task <T> --model <khóa trong models.yaml> --live`, rồi người duyệt chạy `orch models approve --task <T> --model <M> --by <tên>` để tác vụ thành `qualified` (Q-007). Chi phí: 0 nếu model local; nếu gán API cho tác vụ thì phải điền `monthly.model_api_usd` trong `configs/budget.yaml` (hiện `0`). Thêm golden đòi mở khóa bảo vệ file (mục 7).

### 5.3. `source probe --live` (FastMoss)

| | |
|---|---|
| Cần | FastMoss CLI/MCP đã đăng nhập; điền `fastmoss_mcp.terms_reviewed_at` và `balance_path` trong `configs/discovery_sources.yaml` (hiện `null`, D-035); `--yes` |
| Sau khi có đủ | `orch source probe --provider fastmoss_mcp --product-id 1737346155651237176 --videos 3 --live --yes`: gọi chuỗi lệnh của sản phẩm, lưu phản hồi thô vào `data/raw/fastmoss_mcp`, đối soát credit. Mục đích: kiểm tên tham số lồng (schema MCP), danh sách rỗng có bị trừ credit không (G3), `search_after` của `video_search` (G28), số dư `whoami` (G27) |
| Chi phí | Tối đa 5 credit (ghi ở `docs/progress.md`); trần ngân sách ở `configs/budget.yaml` (`fastmoss_credits` đang `null`, pilot ≈ 230) |
| Rủi ro | Mỗi lệnh tốn credit; không gọi lại dữ liệu đã có trong cache; hỏi Dũng trước khi chạy |

### 5.4. `production make --live` (TTS Google Chirp 3: HD)

| | |
|---|---|
| Cần | `voice_id` trong `configs/personas/default.yaml` (hiện `null`, Q-004, D-055: nghe thử rồi chọn); `SVF_GOOGLE_TTS_API_KEY` trong `.env` (D-043); font Be Vietnam Pro (file đã có trong `assets/fonts/`); hình sản phẩm hợp lệ K52 (Q-010); `models qualify` cho L6–L10 hoặc `--allow-trial`; ASR PhoWhisper cho alignment |
| Sau khi có đủ | `production make --blueprint-id <id> --live`: ước tính TTS (miễn phí 1 triệu ký tự/tháng, sau đó 30 USD/triệu ký tự), cost guard chặn nếu vượt hạn mức; gọi REST Google TTS (không dùng SDK); ASR căn thời gian; render; Critic L8; sửa tối đa 2 vòng; nhãn. Lệnh `production render --live` cũng dừng nếu thiếu `voice_id` hoặc khóa |
| Chi phí | Ước tính ở `configs/production_cost.yaml` (`tts.chars_per_video_estimate: 450`, trần 5.000đ/video, `cost_cap_vnd_per_video`) |
| Rủi ro | Lần đầu phải hỏi Dũng; chất lượng giọng và tốc độ nói (G22); ngưỡng blur, độ sáng, thời lượng (D-045) chưa đo trên footage thật |

### 5.5. `pipeline-b run --live` (Gemini Batch)

| | |
|---|---|
| Cần | Khóa `SVF_GEMINI_API_KEY`; nhân vật đã `character register` và `character approve --by` (bible YAML và ảnh do Dũng cung cấp, D-048); ảnh sản phẩm có quyền production (Q-010, D-046); `tests/golden/V2/` và V2 `qualified` (nếu không, ảnh vào `review`); `--shots-file` |
| Sau khi có đủ | `orch pipeline-b plan ...` xem chi phí và bước hạ bậc; rồi `orch pipeline-b run --plan-file ... --shots-file ... --character-id <id> --live --yes-cost`. Gọi Gemini Batch 1K (D-011), tạo ảnh, V2 kiểm nhân vật (`character_match`) và G-7, dựng video, nhãn AI `disclosure_required = true` |
| Chi phí | 0,034 USD/ảnh 1K qua Batch (`configs/production_cost.yaml`); 2–3 ảnh mới/video; hệ số tạo lại 1,3 [GĐ G22]; vượt 5.000đ thì hạ bậc theo `degrade_order`, vẫn vượt thì `HUY` lý do `cost_cap` |
| Rủi ro | Lần đầu phải hỏi Dũng; Director chưa chọn scene, pose, wardrobe cho B nên shot list do người cung cấp; B-ảnh chưa nối vào `pipeline run`; giá trị 1 USD = 26.280đ (`fx.usd_vnd`) cần đọc lại |

### 5.6. T11: nhập D3 và D4

| | |
|---|---|
| Cần | File xuất thật D3 (Shop Creative Hub) và D4 (GMV Max) đặt vào `tests/fixtures/creative_hub/`, `tests/fixtures/gmvmax/` (đang trống); ROI mục tiêu `ads.roi_target` trong `configs/category_profiles/990728.yaml` (Q-006); tên cột để viết `configs/import_mappings/` (đang trống) |
| Sau khi có đủ | Làm module nhập (`metrics import-gmvmax`, `metrics update`), tính `m`, `S_min`, ROI, gắn nhãn sau đăng `KHONG_CAN`, `KEM`, `TOT_CHUYEN_DOI`, rồi KPI mục 2.6 trong báo cáo pilot |
| Trạng thái | Chờ file thật; không dùng dữ liệu giả (quyết định của Dũng). Lệnh `metrics` hiện trả mã 2 |

### 5.7. Đăng thật (`configs/channels.yaml`)

| | |
|---|---|
| Cần | Kênh thật: `channels.yaml` điền `shop_id`, `handle`, `main_category_id`, `category_names` (D-056: khớp tên danh mục chuẩn hóa, không khớp thì từ chối), `daily_post_cap` ≤ 15; Q-006; giai đoạn hiện tại chưa đăng (D-020, D-031); `team.yaml` có người `poster` |
| Sau khi có đủ | `publish channels import` → `publish enqueue` (kiểm trùng lặp E1 thật, `--live`) → `publish schedule` → `publish package` → người đăng thao tác trong app TikTok và gắn giỏ (D-006) → `publish mark-posted` (`--aigc-label-applied` với video AI). Hệ thống không đăng tự động |
| Rủi ro | Ngưỡng 0,85 và Hamming 4 (G20, G31) chưa kiểm bằng E1 thật; hồ sơ đủ G-1…G-7 giữ `HUY` nếu nguồn phán quyết thiếu (D-044, D-059) |

---

## 6. Danh mục config (`configs/`)

| File | Chỉnh gì | Giá trị đề xuất chờ duyệt / `[GĐ]` | `null` hoặc trống |
|---|---|---|---|
| `models.yaml` | Provider, model, 16 tác vụ (L1–L10, V1–V3, E1, S1): prompt, nhiệt độ, `status` | Tất cả `status: trial`; model API (`claude-haiku-5-5`, Gemini, OpenAI-tương thích) chưa gán tác vụ | `model` của ô Gemini, ô cloud |
| `discovery_sources.yaml` | Nguồn D1–D7, kỳ lọc cho phép (7/14/28/90), `reference_fetcher` | 10 mục `[GĐ]` (G3, G27, G28, G29…) | `terms_reviewed_at`, `balance_path`, `proxy` |
| `trend_scoring.yaml` | J1–J7: `pilot`, hồ sơ, trọng số, nhãn xu hướng | `phash_mean_hamming_max: 8` [GĐ] | |
| `evaluation.yaml` | J8a, chống chép (8 âm tiết, `allow_phrases`, D-036), `labels`, `v2_qualify`, `l7/l8/l10_qualify` | `p_reach_max` [GĐ]; ngưỡng bộ chấm L7, L8, L10 (D-052, Dũng duyệt cho pilot) | |
| `eval_presets/*.yaml` | Hồ sơ lõi (`_core`) và 7 ngành (D-030): `thoi_trang`, `lam_dep`, `dien_tu`, `nha_cua`, `thuc_pham`, `tpbvsk`, `me_be` | | |
| `category_profiles/990728.yaml` | Hồ sơ danh mục sò lạnh (`W_days: 14` giữ cho chế độ B, D-021) | | `ads.roi_target` (chờ chuyên gia) |
| `production.yaml` | Render, clip, chất lượng, `campaign.duration_sec` 15–60, preflight, Writer, Guard, Critic, vòng sửa | Chất lượng clip và thời lượng (D-045, Dũng duyệt cho pilot, chỉnh sau lần `assets index --live` đầu); `black_frame_mean` [GĐ]; `tech_ok_min: 7` [GĐ G14] | |
| `production_cost.yaml` | Tỷ giá, trần `cost_cap_vnd_per_video: 5000`, đơn giá TTS, ảnh AI, FastMoss, thứ tự hạ bậc | `card_fee_pct`, `chars_per_video_estimate`, `regen_factor`, `trial.credits` [GĐ]; đơn giá đọc ngày 10/12/2026 | `fastmoss.trial.credits` |
| `budget.yaml` | Ngân sách tháng, thứ tự hạ cấp, `require_confirm_before_live: true` | | `fastmoss_credits`, `tts_vnd`, `image_ai_usd` (B6; `model_api_usd: 0`, `video_ai_usd: 0`) |
| `pipeline_b.yaml` | Độ phân giải ảnh 1K, `prompt_version`, sinh ảnh, chuyển động | | |
| `personas/default.yaml` | Giọng TTS: `tts_backend: google_chirp3_hd`, `language_code`, `model_version` | | `voice_id`, `style` (Q-004) |
| `subtitle_styles.yaml`, `tts_lexicon.yaml` | Kiểu phụ đề, từ điển chuẩn hóa số và thương hiệu | | |
| `team.yaml` | Thành viên, vai trò, tỷ lệ duyệt: blueprint 100%, video đầu 100%, ngẫu nhiên 10% [GĐ G15], ngành đặc biệt 100% | D-050 (Dũng duyệt cho pilot) | Vai trò của Phong, Tuấn, `chuyen_gia` |
| `publishing.yaml` | Chống trùng lặp (`text_similarity_max: 0.85`, `phash_hamming_max: 4`), hàng chờ, gói đăng | D-057 (Dũng duyệt cho pilot); 4 mục [GĐ] | |
| `channels.yaml` | Shop, kênh, hạn mức, giãn cách 30 phút, khung giờ | | Toàn bộ (tên shop, `handle`, `main_category_id`, `category_names`) |
| `import_mappings/` | Ánh xạ cột D3, D4 (T11) | | Thư mục trống |

---

## 7. Dữ liệu và thư mục

| Đường dẫn | Chứa | Commit | Bảo vệ |
|---|---|---|---|
| `data/` | `factory.db`, `input/` (CSV pilot), `runs/`, `storyboards/`, `reference_cache/` (tạm), `pilot_runs/`, `raw/` | Không (trừ `data/input/` theo repo); không sửa `data/input/pilot_*.csv` và `PILOT_SOLANH.md` | Hook `block_destructive.py` chặn xóa đệ quy và xóa `factory.db` |
| `assets/` | Footage, nhân vật, giọng, `fonts/BeVietnamPro-Bold.ttf` | Không | Chặn xóa đệ quy |
| `models/` | Model local tải về | Không | Chặn xóa đệ quy |
| `tests/fixtures/` | Dữ liệu thật dùng cho test: `storyboard/`, `fastmoss/`, `model_responses/`, `gmvmax/`, `creative_hub/`, `golden_videos/` (hai thư mục cuối trống) | Có | `protect_files.py` |
| `tests/golden/` | Bộ chuẩn `models qualify`: hiện có `L2/` | Có | `protect_files.py` |
| `tests/dry_run/model_responses/` | Phản hồi giả cho chạy thử (D-034, mỗi file ghi "DỮ LIỆU GIẢ") | Có | Không bảo vệ |
| `prompts/` | Mẫu prompt theo tác vụ: `L2`, `L5`–`L10`, `V1`–`V3` (`v1.md`), `README.md` quy ước | Có | Không bảo vệ |
| `docs/spec/` | Đặc tả v3.6 | Có | `protect_files.py` |
| `docs/` | `decisions.md` (D-xxx, Q-xxx), `progress.md`, `spec_issues.md` (S-xxx), `d2_notes/`, `tasks/` | Có | Không bảo vệ |

**Hook `protect_files.py`** (PreToolUse cho Edit/Write): chặn sửa `.env`, `.env.*`, `docs/spec/**`, `tests/fixtures/**`, `tests/golden/**` (ngoại lệ `.env.example`), để Claude không tự đổi đặc tả, dữ liệu nghiệm thu hay bí mật. Mở khóa tạm: người dùng chạy Claude Code với `SVF_ALLOW_PROTECTED=1`; chỉ làm khi có yêu cầu rõ (ví dụ chép storyboard đã duyệt vào fixtures, D-040). Các hook khác: `block_tiktok_download.py`, `block_destructive.py`, `secret_scan.py` (khi `git commit`), `lint_on_edit.py`, `tests_on_stop.py` (chạy pytest khi dừng, cảnh báo nếu quá 9 phút).

---

## 8. Quy trình vận hành khuyến nghị cho pilot K50/K51/K52

Sản phẩm `1737346155651237176`. "Dũng" làm việc cần quyết định hoặc thao tác ngoài hệ thống; "Claude Code" chạy lệnh trong repo.

| # | Bước | Ai | Điểm dừng duyệt |
|---|---|---|---|
| 1 | Cài môi trường, `check_env.py`, `models check`, `uv run pytest -q` | Dũng | |
| 2 | Chạy khô `pipeline run --dry-run` để xem luồng và báo cáo mẫu | Claude Code | Dũng xem `pilot_report.md` |
| 3 | Điền `terms_reviewed_at`, `balance_path`, `budget.yaml` (B6) | Dũng | Có |
| 4 | `source probe --live --yes` (tối đa 5 credit) | Claude Code, sau khi Dũng đồng ý | Hỏi trước khi chạy |
| 5 | `uv sync --extra reference`; `reference fetch --live` (10 video) | Claude Code, sau khi Dũng yêu cầu | Hỏi trước khi chạy |
| 6 | `reference analyze --live --allow-trial`; nghe đối chiếu S1 | Claude Code chạy, Dũng nghe | Dũng xác nhận G30 |
| 7 | Dựng `input.json` golden L2; `models qualify` L2, S1, V3, rồi L5 | Claude Code (cần mở khóa `tests/golden/`), Dũng duyệt `models approve` | Có |
| 8 | Dựng golden L7, L8, L10, V2; `models qualify`; chốt ngưỡng | Dũng viết golden; Claude Code chạy | Có |
| 9 | `blueprint build --live` rồi duyệt từng blueprint 100% (`blueprint approve --by`) | Claude Code chạy, Dũng duyệt | Có (duyệt 100%) |
| 10 | Có hình sản phẩm K52 hợp lệ: mua hàng mẫu và quay, hoặc shop đồng ý bằng văn bản; `assets index --live`; chỉnh ngưỡng chất lượng (D-045) | Dũng, rồi Claude Code | Có |
| 11 | Nghe thử giọng, điền `voice_id`; đặt `SVF_GOOGLE_TTS_API_KEY` | Dũng | Có |
| 12 | `production make --live` cho blueprint đầu; xem `final.mp4` | Claude Code | Dũng xem video đầu |
| 13 | `approval approve` theo tỷ lệ duyệt (`team.yaml`) | Dũng | Có |
| 14 | Pipeline B nếu cần: bible và ảnh nhân vật, `character register/approve`, `pipeline-b run --live --yes-cost` | Dũng, rồi Claude Code | Hỏi trước khi chạy |
| 15 | `publish enqueue` (E1 thật), `publish package`; chưa đăng thật ở giai đoạn này (D-020) | Claude Code | |
| 16 | Khi có D3, D4: T11 và KPI mục 2.6 | Dũng cung cấp file, Claude Code làm | Có |

---

## 9. Chi phí và giới hạn

| Nguồn chi phí | Mức (từ config) | Cost guard hiện có | Chưa có |
|---|---|---|---|
| FastMoss credit | Gói Basic 500, Pro 1.800, Max 5.000 credit/tháng; pilot ≈ 230; `source probe` tối đa 5 | `src/discovery/credits.py`: ngân sách ngày, đối soát số dư (lệch ≤ 2), dự phòng 10%, hạ cấp khi ước tính vượt 110%; `require_confirm_before_live: true` | `budget.monthly.fastmoss_credits` đang `null`; `balance_path` chưa điền; chưa đo credit riêng của `video_data_trends`, `product_sales_trend` (G3) |
| TTS Chirp 3: HD | Miễn phí 1 triệu ký tự/tháng, sau đó 30 USD/triệu ký tự; ước 450 ký tự/video | `production render` in ước tính; vượt hạn mức thì `block_paid_calls` chặn | `monthly.tts_vnd` `null` |
| Ảnh Gemini (B-ảnh) | 0,034 USD/ảnh 1K Batch; 2–3 ảnh/video | `pipeline-b plan` ước tính; `--live` cần `--yes-cost`; `apply_cost_cap` hạ bậc | `monthly.image_ai_usd` `null`; chưa thử Batch thật |
| Model API | `monthly.model_api_usd: 0` (chỉ local) | `src/models/cost_guard.py` đọc `model_api_usd` và tổng `model_calls.cost_usd` của tháng (D-051) | Chưa có tác vụ nào gán API; `block_paid_calls` dùng chung |
| Model local | Điện và thời gian GPU RTX 4050 6 GB; một model một lúc | `max_concurrency = 1` | |
| Trần mỗi video | 5.000đ, kiểm trước render | `gate_cost`, `apply_cost_cap` (HUY lý do `cost_cap`) | Chi phí thật so ước tính: chờ chạy thật (cảnh báo khi lệch > 30%) |
| Video AI trọn thời lượng | `video_ai_usd: 0` | | Không dùng ở giai đoạn 1–2 (D-005) |

Giới hạn khác: tối đa 200 video tham khảo/ngày, giãn cách 15 giây; pilot 1 sản phẩm gắn giỏ; chưa có kênh đăng; chạy một model GPU một lúc.

---

## 10. Xử lý sự cố thường gặp

| Hiện tượng | Nguyên nhân | Cách xử |
|---|---|---|
| Test ffmpeg lỗi, `No space left on device` | `/tmp` là tmpfs 3,9 GB; mỗi lần chạy đủ bộ test dùng khoảng 3,8 GB tại `/tmp/pytest-of-<user>` | `export TMPDIR=$HOME/.cache/tmp CLAUDE_CODE_TMPDIR=$HOME/.cache/tmp`; xóa đúng `/tmp/pytest-of-<user>` (hỏi trước khi xóa); hook `tests_on_stop.py` vẫn dùng `/tmp` nên có thể đầy lại |
| Hook chặn ghi (`Chặn sửa '...'`) | `protect_files.py`: đặc tả, fixtures, golden, `.env` | Hỏi người dùng; mở khóa tạm bằng `SVF_ALLOW_PROTECTED=1` nếu có yêu cầu rõ |
| Hook chặn lệnh tải video hay `rm -rf` | `block_tiktok_download.py`, `block_destructive.py` | Chỉ tải qua `reference fetch --live`; xóa thủ công khi cần |
| Hook báo "pytest chạy quá 9 phút" | Bộ test mất 13–16 phút vì render ffmpeg; `tests/conftest.py` chặn `socket.connect`, test dùng provider `fake` | Không phải gọi mạng; chạy lẻ theo file; `pytest-xdist` chưa dùng (chờ quyết định) |
| `PermissionError`/lỗi Ollama, `models check` THIẾU | Ollama chưa chạy hoặc WSL chưa `mirrored` | Mở Ollama trên Windows; kiểm `.wslconfig` `networkingMode=mirrored`; `curl` thử là việc của người dùng; `python3 scripts/check_env.py` |
| `Dừng: thiếu SVF_GOOGLE_TTS_API_KEY trong .env` | Thiếu khóa | Thêm khóa vào `.env` (tiền tố `SVF_`); không đưa vào chat hay commit |
| `Dừng: voice_id chưa chọn trong configs/personas/default.yaml` | Q-004 chưa trả lời | Nghe thử giọng Chirp 3: HD, điền `voice_id` |
| Render dừng, thiếu font | `assets/fonts/BeVietnamPro-Bold.ttf` thiếu | Đặt file vào `assets/fonts/` (D-042) |
| `Chặn: thời lượng 0.0s ngắn hơn tối thiểu 15s` | Từng xảy ra khi chưa biết thời lượng slot (S-031) | Đã sửa thành cảnh báo; nếu còn gặp: tổng `target_duration_sec` của slot phải trong 15–60 giây |
| `TypeError ... multiple values for keyword argument 'pipeline_type'` khi `production render` | Đưa nguyên `edit_plan.json` làm `--plan-file` | Bỏ khóa thừa (mục 4.2) |
| Mọi video `HUY`, lý do `gate_failed` | Cổng G-1, G-2, G-4 `unverified` do thiếu dữ liệu hoặc lỗi nguồn (D-044, D-059) | Xem `video_evals.gates_json`; sửa nguồn thiếu (kênh, clip có quyền, `disclosure_required`) |
| `source_frame_hash` chặn video | Khung hình video thành phẩm trùng mã băm với video gốc (từng gặp trong dry-run vì footage giả và video gốc giả cùng nền) | Dùng footage thật; trong test giả, dùng nền khác nhau |
| `--live` in kế hoạch rồi dừng, mã 2 | Thiếu `--yes` (`pipeline run`) hoặc `--yes-cost` (`pipeline-b run`) | Thêm cờ sau khi đọc ước tính chi phí |
| Blueprint không tạo được | Không có video `MAU_HOC`, hoặc thiếu storyboard (`chờ storyboard`) | `storyboard draft` rồi `approve`; chạy `eval_label` |
| `orch blueprint --help` in traceback `ValueError: unsupported format character ','` | Chuỗi help của `blueprint approve` chứa `100%` chưa thoát `%%` (`src/analysis/blueprint_cli.py:20`); lỗi có thật, tài liệu này không sửa code | Dùng `orch blueprint build --help` và `orch blueprint approve --help` (chạy được); lệnh `blueprint build/approve` không bị ảnh hưởng |
| `check` CI đỏ | Test hỏng thật hoặc hết dung lượng runner | `gh run view <id> --log-failed` |

---

## 11. Việc cần làm tiếp để có video thật đầu tiên (xếp theo thứ tự chặn)

| # | Việc | Chặn gì | Mã |
|---|---|---|---|
| 1 | Hình sản phẩm K52 hợp lệ: footage tự quay (`owned`) hoặc văn bản đồng ý của shop (`shop_owned`); điền `has_footage`/`shop_owned` trong `pilot_products.csv` (chỉ khi Dũng cho phép sửa) | Dựng Pipeline A và B thật | Q-010, D-033 |
| 2 | Nghe thử giọng, điền `voice_id`; đặt `SVF_GOOGLE_TTS_API_KEY` | `production make --live` | Q-004, D-043, D-055 |
| 3 | Điền `terms_reviewed_at`, `balance_path`; chọn ngân sách B6 | `source probe --live`, cost guard tháng | D-035, G27 |
| 4 | `uv sync --extra reference`, `reference fetch --live` (10 video), `reference analyze --live` | Có dữ liệu thật cho J8a, blueprint | G29, G30 |
| 5 | Dựng golden còn thiếu: S1, V3, input L2, L5, L7, L8, L10, V2 | `models qualify`; hiện mọi tác vụ `trial` | D-035, Q-007 |
| 6 | `models qualify` và `models approve` cho L2, L5, L7, L8, L10, V1, V2, V3, S1 | Bỏ `--allow-trial` | G24, G25 |
| 7 | `blueprint build --live`, duyệt blueprint 100% | Sinh video | D-050 |
| 8 | `assets index --live` trên footage K52; đo lại ngưỡng blur, sáng, thời lượng | Pool Pipeline A | D-045, S-023 |
| 9 | `production make --live` blueprint đầu, xem `final.mp4`, `approval approve` | Video thật đầu tiên | Q-004 |
| 10 | Nhân vật, bible, ảnh tham chiếu, `character approve`; `SVF_GEMINI_API_KEY`; `pipeline-b run --live --yes-cost` | Pipeline B (tùy chọn) | D-048 |
| 11 | Cấp kênh thật, ROI mục tiêu; `configs/channels.yaml` | Đăng thật | Q-006, D-031 |
| 12 | File D3, D4 thật; T11; KPI mục 2.6 | Báo cáo sau đăng | Q-006 |
| 13 | Kiểm ngưỡng 0,85 bằng E1 thật; nối Pipeline B vào `pipeline run`; mutation L1–L2, `GradeContext` | Hoàn tất pilot | S-033, G26 |

---

## Phụ lục: tự kiểm tra tài liệu

Đã chạy `--help` thật cho 20 nhóm lệnh (riêng `blueprint` lỗi traceback khi `--help` cấp nhóm, nên lấy từ `--help` của `blueprint build` và `blueprint approve`) và cho từng lệnh con đã dẫn trong tài liệu, trừ các lệnh liệt kê dưới đây.

Lệnh chưa chạy `--help` riêng cho từng lệnh con: `evolve seed`, `evolve next-generation`, `metrics update`, `metrics import-gmvmax` (nhóm `evolve` và `metrics` chỉ nhận `{lệnh con} rest` và trả mã 2; xác nhận từ code `add_noop`). `models list` và `models check` có `--help` nhưng chưa chạy lệnh thật cho tài liệu này.

Các điểm đã chạy thật khi viết tài liệu: `pipeline run --dry-run --n 2` (mã 0, 2 video `DANG` vào hàng chờ), `production render` với TTS giả (`complete`, QA `pass`).

Điểm chưa xác minh: hành vi `--n` lớn hơn số video có; `CAI_DAT.bat` và `setup_wsl.sh` trên máy mới; render thật với font Be Vietnam Pro; `storyboard approve --by` có đối chiếu `team.yaml` hay không.
