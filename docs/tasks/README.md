# Danh sách task giao cho Claude Code

Prompt giao việc cho Claude Code và vòng làm việc mỗi task: [docs/BUILD_PROMPT.md](../BUILD_PROMPT.md); tiến độ ghi ở [docs/progress.md](../progress.md).

Giao theo thứ tự; mỗi task một nhánh, một pull request. Task chỉ xong khi các mã test ở cột cuối pass và hai subagent kiểm tra không báo lỗi. T7 và T8 chạy song song được; T11 chỉ cần T1.

| Task | Việc | Sau | Skill | Test nghiệm thu |
|---|---|---|---|---|
| [T0](T00.md) | Khung repo, CI, kiểm hook | — | — | Hook chặn sửa docs/spec/ (thử bằng một lệnh Edit); CI chạy pytest + ruff + mypy và xanh trên repo rỗng |
| [T1](T01.md) | SQLite schema, hợp đồng Pydantic, migration | T0 | spec | SQL mục 18.1 tạo đủ 30 bảng trên DB trống, CHECK và FK hoạt động; validator Pydantic chặn đúng các ca sai (VideoEval, Channel, PublishItem, ModelsConfig) |
| [T1b](T01b.md) | Model Gateway và provider local | T1 | model-gateway, spec | MODEL-01, MODEL-02, MODEL-03, MODEL-04, MODEL-05, MODEL-06, MODEL-07, LLM-01 |
| [T2](T02.md) | Adapter FastMoss, đếm credit, cache, source probe | T1b | fastmoss-adapter, cost-guard | DISC-02, DISC-03, DISC-04, DISC-05, DISC-06, DISC-07, TREND-05, TREND-06, SRC-01 |
| [T2b](T02b.md) | Bộ tải video tham khảo (D7), Pass 2–3, xóa sau phân tích | T2 | reference-media, model-gateway | REF-01, REF-02, REF-03, REF-04; `models qualify --task S1`, `--task V3` |
| [T3](T03.md) | J0, J1, J2A biến thể pilot, J3, J4, J5 một lần đo | T2 | spec, fastmoss-adapter | RANK-01, RANK-02, TREND-02 |
| [T4](T04.md) | J8a: storyboard từ file và đường dự phòng của người vận hành | T3, T2b | evaluation-scoring, model-gateway, reference-media | PILOT-03, EVAL-09, REF-06; so với storyboard mẫu D2; `models qualify --task L2` đạt hoặc ghi rõ chưa đạt |
| [T5](T05.md) | Cổng G-1…G-7, cổng ngành, J8b, nhãn mục 7.10 với CQI tư vấn | T4 | compliance-gates, evaluation-scoring | EVAL-01, EVAL-02, EVAL-03, EVAL-04, EVAL-05, EVAL-06, EVAL-07, EVAL-08, EVAL-10, EVAL-11 |
| [T6](T06.md) | Blueprint one_to_one | T5 | blueprint-1to1, model-gateway | ANAL-01; `models qualify --task L5` |
| [T7](T07.md) | Pipeline A: TTS, phụ đề, render, QA sau render | T6 | vi-tts-subtitle, ffmpeg-render, model-gateway | AUDIO-01, AUDIO-02, RENDER-01, QA-01, PIPE-A-01 |
| [T8](T08.md) | Pipeline B bậc B-ảnh, Character Bible | T6 | pipeline-b-image, cost-guard, compliance-gates, model-gateway | PIPE-B-01, PIPE-B-02, COST-01; `models qualify --task V2` |
| [T9](T09.md) | Writer, Critic điểm kỹ thuật, nhãn DANG/SUA/HUY, trần chi phí, duyệt theo mẫu | T7 hoặc T8 | evaluation-scoring, cost-guard, model-gateway, compliance-gates | EVAL-05, COST-01, APPR-01, LLM-02; `models qualify` cho L7, L8, L10 |
| [T10](T10.md) | Publishing: kênh, khớp kênh, hàng chờ, kiểm trùng lặp và chống chép, gói đăng P1 | T9 | publishing-queue, reference-media | PUB-01, PUB-02, PUB-03, PUB-04, REF-05 |
| [T11](T11.md) | Nhập báo cáo D3/D4, nhãn kết quả | T1 | gmvmax-import | FEEDBACK-01, LABEL-01, LABEL-02, LABEL-03 |
| [T12](T12.md) | Lệnh pipeline run, báo cáo pilot | T10, T11 | pilot-run | PILOT-01, PILOT-02; chạy khô 1 sản phẩm với --dry-run, rồi chạy thật 1 sản phẩm |

## Giai đoạn tiếp theo — Kho có nhãn & Tự động hóa sản xuất ([NEXT_REQUIREMENTS.md](../NEXT_REQUIREMENTS.md))

| Task | Việc | Sau | Skill | Test nghiệm thu |
|---|---|---|---|---|
| [T13](T13.md) | Kho nhạc nền (BGM) & SFX có nhãn + auto-matcher (`audio_assets`, `0005`) | T12 (hoặc độc lập sau T1, T7) | reference-media, spec | LIB-AUD-01, LIB-AUD-02, LIB-AUD-03 |
| [T14](T14.md) | Nạp hàng loạt clip theo thư mục (`ROLE_TAXONOMY`) + tìm clip ngữ nghĩa E1 | T7 | model-gateway, reference-media | LIB-CLIP-01, LIB-CLIP-02 |
| [T15](T15.md) | Voice cloning tiếng Việt (`VieNeu-TTS` / `F5-TTS-Vietnamese`) + kho giọng `voices.yaml` | T7 | vi-tts-subtitle, model-gateway | TTS-VI-01, TTS-VI-02 |
| [T16](T16.md) | Auto-Edit Engine: auto BGM + mix `SFXCue` + `xfade`/`zoompan` + sub động (`pycaps`/ASS) | T13, T14, T15 | ffmpeg-render, vi-tts-subtitle | EDIT-AUTO-01, EDIT-AUTO-02, EDIT-AUTO-03 |
| [T17](T17.md) | Hiệu ứng hình ảnh bằng FFmpeg cho MP4 và Pipeline A/B, preset, biến thể và QA | MP4 độc lập, tích hợp T7/T8, phối hợp T16 | ffmpeg-render, compliance-gates | FX-01 đến FX-21 |

