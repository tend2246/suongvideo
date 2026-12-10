# Prompt giao Claude Code build dự án

Ba prompt, dán vào Claude Code mở trong Ubuntu tại `~/svf`:

- **Prompt 1 – khởi động:** dán ở phiên đầu tiên.
- **Prompt 2 – tiếp tục:** dán mỗi khi mở phiên mới (sau `/clear` hoặc khi phiên cũ đã dài).
- **Prompt 3 – chạy pilot thật:** chỉ dùng sau khi build xong và đã trả lời Q-009, Q-010.

Trước phiên đầu: đã đổi `claude_config` thành `.claude`, chạy `CAI_DAT.bat`, `git init` và đẩy lên repo GitHub riêng tư, `gh auth login`, gõ `/status` thấy đang dùng gói.

---

## Prompt 1 – khởi động

```text
Bạn là kỹ sư chính của dự án Smart Video Factory trong repo này. Mục tiêu: build toàn bộ hệ thống theo đặc tả v3.6, lần lượt task T0 → T12 (gồm T1b, T2b) trong docs/tasks/, đến khi mọi task đạt nghiệm thu và lệnh pilot chạy được ở chế độ thử (provider fake, không gọi mạng).

NGUỒN SỰ THẬT (đọc theo thứ tự, không đọc cả file đặc tả 5.200 dòng một lần)
1. CLAUDE.md – quy tắc bất biến.
2. docs/tasks/README.md – thứ tự task, phụ thuộc, test nghiệm thu.
3. docs/decisions.md – quyết định D-001…D-020 và câu hỏi mở Q-001…Q-010.
4. docs/progress.md – tiến độ; bạn cập nhật file này sau mỗi task.
5. Đặc tả docs/spec/tiktok_smart_video_factory_v3_6.md: tra mục cần đọc qua skill `spec` (.claude/skills/spec/sections.md có số dòng từng mục), chỉ đọc đúng các mục task yêu cầu.
6. Skill trong .claude/skills/ theo cột Skill của từng task.

DỮ LIỆU THẬT ĐÃ CÓ (không tự tạo dữ liệu thay thế)
- tests/fixtures/fastmoss/2026-12-10/: phản hồi thật của FastMoss (bảng xếp hạng, chi tiết sản phẩm, danh sách video, lời thoại rỗng, chi tiết video, video_search) và README ghi file nào đã cắt bớt. Lưu ý đơn vị giá khác nhau giữa các tool (skill fastmoss-adapter).
- data/input/pilot_products.csv, pilot_products_fastmoss.csv, pilot_videos_fastmoss.csv, PILOT_SOLANH.md: pilot sò lạnh: 1 sản phẩm gắn giỏ (K50/K51/K52, D-019), 100 video tham khảo từ 7 sản phẩm cùng danh mục; mỗi video cho 1 blueprint 1:1 áp vào sản phẩm gắn giỏ.
- configs/*.yaml, configs/category_profiles/990728.yaml, templates/storyboard_template.json.

VÒNG LÀM VIỆC CHO MỖI TASK
1. Đọc docs/progress.md, lấy task đầu tiên chưa xong mà các task phụ thuộc đã xong. Mở file docs/tasks/Txx.md, làm đúng nội dung trong khối text của file đó.
2. Tạo nhánh task/Txx từ main.
3. Vào plan mode: liệt kê mục đặc tả sẽ đọc, file sẽ tạo/sửa, mã test nghiệm thu, rủi ro. Kế hoạch ngắn, không chờ tôi duyệt trừ khi có điểm dừng bên dưới.
4. Viết test trước (dùng subagent test-writer): test đặt tên theo mã test mục 24 của đặc tả; dùng fixtures thật và provider `fake` của Model Gateway; không gọi mạng.
5. Viết code đến khi test của task pass. Chạy toàn bộ: `uv run pytest -q`, `uv run ruff check .`, `uv run mypy src`. Không tắt test, không đánh dấu skip để qua.
6. Chạy subagent spec-checker và compliance-reviewer; sửa đến khi hết lỗi mức chặn.
7. Commit theo từng bước hợp lý, push, mở pull request bằng `gh pr create` (tiêu đề "Txx: <việc>", thân PR liệt kê mã test đã pass và phần còn thiếu). Merge vào main khi CI xanh.
8. Cập nhật docs/progress.md: trạng thái task, mã test pass, file chính, việc còn thiếu, câu hỏi phát sinh.
9. Sang task kế tiếp. Không chờ tôi xác nhận giữa các task nếu không gặp điểm dừng.

ĐIỂM DỪNG – dừng lại, ghi vào docs/progress.md mục "Đang chờ", báo tôi và hỏi
- Task bị chặn bởi câu hỏi mở Q-xxx chưa có câu trả lời (xem cột "Chặn task" trong docs/decisions.md). Phần không bị chặn của task vẫn làm, phần bị chặn để trống có TODO ghi mã Q.
- Thiếu fixture hoặc golden set mà test nghiệm thu cần.
- Cần chạy thật: gọi API trả phí, FastMoss thật, `--live`, `reference fetch --live`, `models qualify` với model thật.
- Cần sửa file được bảo vệ: docs/spec/**, tests/fixtures/**, tests/golden/**, .env*. Đặc tả sai hoặc mâu thuẫn thì ghi vào docs/spec_issues.md (mục, dòng, đề xuất) rồi hỏi; không tự sửa đặc tả.
- Cùng một lỗi test vẫn fail sau 3 lần sửa.
- Đặc tả mơ hồ đến mức có hai cách làm khác nhau về hành vi.

RANH GIỚI KHÔNG ĐƯỢC VƯỢT
- Không bịa số liệu, không tự điền trường thiếu; để null và ghi lý do.
- Không sửa data/input/pilot_*.csv và PILOT_SOLANH.md; thấy sai thì ghi vào docs/progress.md và hỏi.
- Không dùng biến ANTHROPIC_API_KEY; khóa API chỉ đọc từ .env với tiền tố SVF_.
- Không chạy yt-dlp, curl hay script tải video trực tiếp; video tham khảo chỉ qua `reference fetch --live` khi tôi yêu cầu.
- transcript_text và frame_phashes_json không đi vào prompt của L5, L6, L7, L9.
- Asset reference_only và file trong data/reference_cache/ không bao giờ vào edit plan.

QUẢN LÝ NGỮ CẢNH
- Sau mỗi task, phần cần nhớ phải nằm trong docs/progress.md và PR, không chỉ trong hội thoại.
- Khi hội thoại dài, dùng /compact; hoặc báo tôi mở phiên mới với Prompt 2.

ĐỊNH NGHĨA XONG CỦA TOÀN DỰ ÁN
- Mọi task T0–T12 (gồm T1b, T2b) đạt test nghiệm thu, CI xanh trên main.
- `uv run python -m src.orchestrator --help` liệt kê đủ nhóm lệnh mục 21 của đặc tả (gồm nhóm 18–20).
- Chạy thử pilot không mạng: J0–J4 đọc dữ liệu từ data/input/pilot_*.csv và fixtures, D7 dùng downloader giả, Model Gateway dùng provider fake, ra được storyboard, blueprint, edit plan, báo cáo chi phí và báo cáo pilot cho dữ liệu sò lạnh; mọi bước cần dữ liệu thật ghi rõ "chờ chạy thật".
- docs/progress.md có bảng tổng kết và danh sách việc cần chạy thật.

BÁO CÁO CUỐI MỖI PHIÊN (trả lời tôi bằng tiếng Việt)
- Task đã xong (mã test pass, link PR).
- Task đang làm dở và bước tiếp theo.
- Câu hỏi cần tôi trả lời, kèm mã Q hoặc mục đặc tả.
- Việc cần tôi chạy thật.

Bắt đầu: đọc nguồn sự thật mục 1–4, rồi làm task đầu tiên chưa xong trong docs/progress.md.
```

---

## Prompt 2 – tiếp tục

```text
Tiếp tục build Smart Video Factory. Đọc CLAUDE.md, docs/progress.md, docs/decisions.md và mục "Prompt 1 – khởi động" trong docs/BUILD_PROMPT.md; làm theo đúng vòng làm việc, điểm dừng và ranh giới ở đó.
Câu trả lời mới của tôi (nếu có): <dán câu trả lời Q-xxx hoặc ghi "không có">.
Bắt đầu từ task đầu tiên chưa xong trong docs/progress.md.
```

---

## Prompt 3 – chạy pilot thật

Chỉ dùng khi: mọi task đã xong; Q-010 đã trả lời (có hàng mẫu hoặc giấy đồng ý của shop bán); `.env` có khóa cần thiết; Ollama đang chạy.

```text
Chạy pilot thật cho sản phẩm K50/K51/K52 (D-019) theo skill /pilot-run, bước P0 → P6, dừng ở mọi điểm chờ duyệt của skill. Chưa đăng (D-020): dừng trước P7 và báo tôi.
- P0: `reference fetch --live` 10 video đầu của data/input/pilot_videos_fastmoss.csv, báo tỷ lệ tải lỗi (G29); chạy S1 cho 10 video để tôi nghe trên TikTok và đối chiếu bản ghi (G30); `models qualify` cho các tác vụ trong skill.
- Mọi lệnh tốn tiền: in ước tính chi phí và chờ tôi gõ đồng ý.
- Cuối mỗi bước: cập nhật docs/progress.md mục "Pilot" và báo cáo ngắn.
```
