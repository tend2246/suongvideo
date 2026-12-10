---
name: model-gateway
description: Quy tắc dựng và dùng Model Gateway (src/models/) cho mọi lệnh gọi LLM, VLM, embedding, ASR. Dùng khi viết hoặc sửa code gọi model, thêm tác vụ L1–S1, viết prompt, thêm provider, chạy models check/test/benchmark/qualify, hoặc gán API cho một tác vụ.
---

# Model Gateway (đặc tả mục 11.9, 11.10, 19.6, 22.4)

## Quy tắc

1. Chỉ `src/models/` được import SDK model (`ollama`, `anthropic`, `google-genai`, `openai`, `sentence_transformers`, `faster_whisper`). Module khác gọi `gateway.json()`, `gateway.text()`, `gateway.embed()`, `gateway.transcribe()` kèm mã tác vụ.
2. Cấu hình duy nhất: `configs/models.yaml`, nạp và kiểm bằng `ModelsConfig` (mục 19.6). Lỗi tham chiếu, thiếu `vision`, `num_ctx` vượt `max_ctx` → lỗi khi nạp, không chạy.
3. Provider `ollama` dùng API gốc `/api/chat` (không dùng lớp tương thích OpenAI của Ollama) để đặt `options.num_ctx`, `format`, `keep_alive`, `think`.
4. Schema đầu ra là model Pydantic; truyền `model_json_schema()` cho provider; kiểm lại bằng Pydantic; sai thì gửi lại kèm thông báo lỗi tối đa `retries` lần; vẫn sai → `fallback` → hết thì `status = failed`, bản ghi nghiệp vụ gắn `review_required`.
5. Prompt nằm ở `prompts/<task_id>/v<n>.md` (Jinja2). Phần cố định đứng đầu, phần thay đổi đứng cuối. `prompt_version` = tên file. Đổi nội dung prompt = tạo file v mới, không sửa file cũ.
6. Mỗi lần gọi ghi một dòng `model_calls` (mục 18.1), kể cả lần sửa và dự phòng. Cache theo `task_id` + `model_ref` + `prompt_version` + `input_hash`.
7. Laptop-6GB: `max_concurrency = 1`; mỗi lúc một model; gom lệnh theo model; ảnh cạnh dài ≤ 1024 px, ≤ 6 ảnh/lệnh; `think: false` cho trích xuất và chấm.
8. Ước tính token trước khi gọi; vượt `num_ctx − max_tokens` sau khi rút gọn → `context_overflow`, không gọi.
9. `--live` chỉ dùng tác vụ `qualified`; `--allow-trial` cho phép `trial` và ghi `model_status = trial` vào manifest.
10. Khóa API đọc từ biến `SVF_*` qua `api_key_env`. Không đọc `ANTHROPIC_API_KEY`.
11. `mode: batch` dùng Batch API của Anthropic hoặc Gemini; prompt caching cho phần cố định khi provider có `cache`.
12. Video tham khảo (D7, mục 5.3): lô chạy S1 cho cả lô → V3 cho cả lô → L2 cho cả lô. S1 nhận audio của video tham khảo và bản nói của người vận hành; V3 nhận contact sheet khung hình; L2 nhận lời thoại từ S1 và mô tả cảnh từ V3 (hoặc phần mô tả của người vận hành).
13. Prompt của L5, L6, L7, L9 không được chứa `transcript_text` hay `frame_phashes_json` của video gốc (REF-06); hàm dựng input của các tác vụ này không truy vấn hai cột đó.
14. Test chỉ dùng provider `fake` (đọc `tests/fixtures/model_responses/<task_id>/*.json`). Không test nào gọi Ollama hay API thật.

## Cấu trúc code

```text
src/models/
  gateway.py      # ModelGateway: json, text, embed, transcribe
  config.py       # nạp models.yaml -> ModelsConfig (mục 19.6)
  prompts.py      # nạp prompt Jinja2, prompt_version
  repair.py       # kiểm Pydantic, thông báo lỗi để gửi lại
  usage_log.py    # bảng model_calls, cache, tính cost_usd
  qualify.py      # chạy tests/golden/<task_id>/, ghi model_qualifications
  providers/ollama.py, openai_compatible.py, anthropic.py, gemini.py,
            local_embedding.py, local_asr.py, fake.py
```

## Lệnh CLI (mục 21, nhóm 18)

`models list` · `models check` · `models test --task <mã>` · `models benchmark --task <mã> --n 10` · `models qualify --task <mã> --model <khóa>` · `models approve --task <mã> --model <khóa> --by <tên>`

`models check` kiểm: Ollama trả lời ở `base_url`; model đã kéo (`/api/tags`); digest khớp `models.yaml`; thư mục model embedding và ASR có file; biến `SVF_*` cần cho tác vụ đang gán API có giá trị.

## Kiểm định (mục 11.10)

- Bộ dữ liệu chuẩn ở `tests/golden/<task_id>/`. Thiếu thì `models qualify` dừng và báo cần dữ liệu gì.
- Kết quả ghi `data/model_qualification/<task_id>/<model_key>/<ngày>.json` và bảng `model_qualifications`.
- Chỉ người dùng chạy `models approve`; code không tự đổi `status` sang `qualified`.

## Kiểm tra

MODEL-01, MODEL-02, MODEL-03, MODEL-04, MODEL-05, MODEL-06, MODEL-07, LLM-01, LLM-02.
