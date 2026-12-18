SHELL := /usr/bin/env bash
.SHELLFLAGS := -euo pipefail -c
.DEFAULT_GOAL := help

export PATH := $(HOME)/.local/bin:$(PATH)
export PYTHONUNBUFFERED := 1

N ?= 10
DATE ?=
CSV ?=
PRODUCT ?=
DOWNLOADER ?= videodl
CACHE_DIR ?=
DB ?= data/factory.db
VIDEO_ID ?=
LIMIT ?= 20
PHASE ?= 1
SRT_DIR ?= data/srt
TREND_OUT ?= data/trend_reports
TREND_JSON ?= $(TREND_OUT)/latest.json
SCRIPTS_COUNT ?= 10
SCRIPTS_OUT ?= data/generated_scripts
PRODUCT_NOTE ?=
DRIVE_REMOTE ?= gdrive
DRIVE_DIR ?= suongvideo/batches
DRIVE_MOUNT ?=
MODELS_CONFIG ?=

ifneq ($(strip $(MODELS_CONFIG)),)
  export SVF_MODELS_CONFIG := $(MODELS_CONFIG)
endif

# Hỗ trợ cú pháp ngắn `make download 20`, `make preview 20`, `make colab-download 20`.
POS_TARGET := $(firstword $(MAKECMDGOALS))
ifneq ($(filter download preview colab-download,$(POS_TARGET)),)
  POS_ARGS := $(wordlist 2,$(words $(MAKECMDGOALS)),$(MAKECMDGOALS))
  ifneq ($(wordlist 2,2,$(POS_ARGS)),)
    $(error Chỉ truyền tối đa 1 số lượng sau '$(POS_TARGET)', ví dụ: make $(POS_TARGET) 20)
  endif
  POS_N := $(firstword $(POS_ARGS))
  ifneq ($(strip $(POS_N)),)
    $(eval $(POS_N):;@:)
    .PHONY: $(POS_N)
  endif
endif

TOP := $(or $(strip $(POS_N)),$(strip $(N)),10)
TODAY := $(or $(strip $(DATE)),$(shell date +%F))
COLAB_DIR := data/colab_bundles/$(TODAY)
COLAB_ZIP := data/colab_bundles/colab_$(TODAY).zip

define run_fetch
	@[[ "$(TOP)" =~ ^[1-9][0-9]*$$ ]] || { echo "Lỗi: số lượng phải là số nguyên dương (ví dụ: make $(1) 20)" >&2; exit 2; }
	@if [ "$(DOWNLOADER)" = "videodl" ]; then \
		EXTRA="videodl"; \
	elif [ "$(DOWNLOADER)" = "yt-dlp" ]; then \
		EXTRA="reference"; \
	else \
		echo "Lỗi: DOWNLOADER phải là 'videodl' hoặc 'yt-dlp'" >&2; exit 2; \
	fi; \
	if [ -n "$(CSV)" ]; then \
		[ -f "$(CSV)" ] || { echo "Lỗi: không tìm thấy file CSV: $(CSV)" >&2; exit 2; }; \
		CSV_PATH="$(CSV)"; \
	else \
		CSV_PATH="$$(python3 scripts/latest_fastmoss_csv.py $(if $(DATE),--date "$(DATE)",))"; \
	fi; \
	echo "Chạy reference fetch: CSV=$$CSV_PATH | --top $(TOP) | db=$(3)$(if $(4), | cache=$(4),) | downloader=$(DOWNLOADER)$(if $(2), | LIVE,)"; \
	uv run --extra "$$EXTRA" python -X utf8 -m src.orchestrator reference fetch \
		--db "$(3)" \
		--input-csv "$$CSV_PATH" \
		--top "$(TOP)" \
		--downloader "$(DOWNLOADER)" \
		$(if $(PRODUCT),--product "$(PRODUCT)",) \
		$(if $(4),--cache-dir "$(4)",) \
		$(2) $(if $(5),|| { rc=$$?; { [ "$$rc" -eq 1 ] && [ -n "$$(find "$(4)" -name '*.mp4' -print -quit 2>/dev/null)" ]; } || exit "$$rc"; echo "Cảnh báo: có video không tải được; vẫn đóng gói các video đã tải." >&2; },)
endef

.PHONY: help new-day latest preview download colab-download colab-pack colab-push list inspect inspect-plan inspect-report trend-report trend-analyze trend-scripts-plan trend-scripts

help: ## Hiển thị hướng dẫn các lệnh Make
	@echo "Lệnh tải & inspect video tham khảo hằng ngày:"
	@echo ""
	@echo "  make new-day               Tạo thư mục ngày hôm nay (data/input/$(TODAY)/)"
	@echo "  make latest                Xem thư mục ngày mới nhất và file CSV được chọn"
	@echo "  make preview [n]           Xem trước n video sẽ tải từ ngày mới nhất (mặc định 10, không tải)"
	@echo "  make download [n]          Tải thật n video từ ngày mới nhất (mặc định 10)"
	@echo "  make colab-download [n]    Tải n video vào gói riêng $(COLAB_DIR) + nén $(COLAB_ZIP) + tự đẩy Drive nếu có"
	@echo "  make colab-pack            Đóng gói dữ liệu đã tải thành $(COLAB_ZIP) để đưa lên Colab"
	@echo "  make colab-push            Đẩy gói $(COLAB_ZIP) mới nhất lên thư mục Google Drive '$(DRIVE_DIR)'"
	@echo "  make list                  Liệt kê 20 file MP4 tải về mới nhất"
	@echo "  make inspect-plan          Xem kế hoạch inspect (mặc định PHASE=1: S1 + Cleaner + SRT + L2, bỏ V3)"
	@echo "  make inspect               Phân tích video đã tải (PHASE=1: lời thoại, giữ MP4 cho Phase 2; PHASE=2: thêm V3, xóa MP4)"
	@echo "  make inspect-report        Xem lại báo cáo nội dung đã inspect từ $(DB)"
	@echo "  make trend-report          Lọc trùng kịch bản & thống kê xu hướng Hook/Format từ $(DB) (không cần GPU)"
	@echo "  make trend-analyze         Lọc trùng + dùng AI tổng hợp góc thắng & công thức Hook ra $(TREND_OUT)/"
	@echo "  make trend-scripts-plan    Xem kế hoạch 10 góc kịch bản sẽ sinh (không gọi model)"
	@echo "  make trend-scripts         Sinh $(SCRIPTS_COUNT) kịch bản khác nhau + file .srt từ xu hướng ra $(SCRIPTS_OUT)/"
	@echo ""
	@echo "Tùy chọn thêm (truyền cuối lệnh):"
	@echo "  DATE=2026-12-11            Chọn thư mục ngày cụ thể thay vì ngày mới nhất"
	@echo "  CSV=path/to/file.csv       Chỉ định trực tiếp file CSV"
	@echo "  PRODUCT=1737346155651237176  Lọc theo product_id"
	@echo "  VIDEO_ID=7691614911352343815 Chỉ định 1 video_id khi inspect"
	@echo "  LIMIT=20                   Số video tối đa in trong inspect-report"
	@echo "  PHASE=1|2                  1: lời thoại + lọc chính tả + SRT + storytelling (mặc định); 2: thêm V3 khung hình"
	@echo "  SRT_DIR=data/srt           Thư mục xuất file phụ đề .srt"
	@echo "  TREND_OUT=data/trend_reports  Thư mục xuất báo cáo phân tích xu hướng"
	@echo "  SCRIPTS_COUNT=10           Số kịch bản khác nhau muốn sinh (mặc định: 10)"
	@echo "  SCRIPTS_OUT=data/generated_scripts  Thư mục xuất 10 kịch bản + SRT"
	@echo "  PRODUCT_NOTE='...'         Ghi chú ưu đãi/đặc điểm riêng của sản phẩm khi viết kịch bản"
	@echo "  DOWNLOADER=yt-dlp          Đổi bộ tải (mặc định: videodl)"
	@echo "  CACHE_DIR=path/to/dir      Đổi thư mục lưu video"
	@echo "  DB=path/to/factory.db      Đổi file SQLite (mặc định: data/factory.db)"
	@echo "  MODELS_CONFIG=configs/models.colab.yaml  Đổi cấu hình model (mặc định: configs/models.yaml)"
	@echo "  DRIVE_DIR=suongvideo       Tên thư mục trên Google Drive"
	@echo "  DRIVE_REMOTE=gdrive        Tên remote rclone (hoặc dùng DRIVE_MOUNT='/mnt/g/My Drive')"

new-day: ## Tạo thư mục ngày hôm nay trong data/input/YYYY-MM-DD/
	@mkdir -p "data/input/$(TODAY)"
	@echo "Đã sẵn sàng thư mục: data/input/$(TODAY)"
	@echo "Chép file CSV video từ FastMoss vào thư mục trên, rồi chạy: make preview 20 hoặc make download 20"

latest: ## Xem thư mục ngày mới nhất và file CSV được chọn
	@python3 scripts/latest_fastmoss_csv.py $(if $(DATE),--date "$(DATE)",)

preview: ## Xem trước n video sẽ tải từ thư mục ngày mới nhất (dry-run)
	$(call run_fetch,preview,,$(DB),$(CACHE_DIR))

download: ## Tải thật n video từ thư mục ngày mới nhất
	$(call run_fetch,download,--live,$(DB),$(CACHE_DIR))

colab-download: ## Tải n video vào cache của gói (dùng chung DB để giữ trần/ngày), nén ZIP và tự đẩy Drive nếu có
	$(call run_fetch,colab-download,--live,$(DB),$(COLAB_DIR)/cache,allow-partial)
	@python3 -c "import sqlite3, sys; src = sqlite3.connect(sys.argv[1]); dst = sqlite3.connect(sys.argv[2]); src.backup(dst); dst.close(); src.close()" "$(DB)" "$(COLAB_DIR)/factory.db"
	@python3 -c "import shutil; out = shutil.make_archive('data/colab_bundles/colab_$(TODAY)', 'zip', '$(COLAB_DIR)'); print('Đã đóng gói Colab:', out)"
	@python3 scripts/push_to_drive.py --zip "$(COLAB_ZIP)" --drive-dir "$(DRIVE_DIR)" --remote "$(DRIVE_REMOTE)" $(if $(DRIVE_MOUNT),--mount "$(DRIVE_MOUNT)",) --optional

colab-pack: ## Đóng gói cache + DB thành ZIP để đưa lên Google Colab
	@if [ -d "$(COLAB_DIR)/cache" ] && [ -f "$(COLAB_DIR)/factory.db" ]; then \
		python3 -c "import shutil; out = shutil.make_archive('data/colab_bundles/colab_$(TODAY)', 'zip', '$(COLAB_DIR)'); print('Đã đóng gói Colab:', out)"; \
	elif [ -d "$(or $(strip $(CACHE_DIR)),data/reference_cache)" ] && [ -f "$(DB)" ]; then \
		python3 -c "import shutil, pathlib; d = pathlib.Path('$(COLAB_DIR)'); d.mkdir(parents=True, exist_ok=True); c = d / 'cache'; shutil.rmtree(c, ignore_errors=True); shutil.copytree('$(or $(strip $(CACHE_DIR)),data/reference_cache)', c); shutil.copy2('$(DB)', d / 'factory.db'); out = shutil.make_archive('data/colab_bundles/colab_$(TODAY)', 'zip', d); print('Đã đóng gói Colab:', out)"; \
	else \
		echo "Chưa có cache và DB để đóng gói. Hãy chạy 'make colab-download 20' trước." >&2; exit 2; \
	fi

colab-push: ## Đẩy gói colab_YYYY-MM-DD.zip mới nhất lên thư mục Google Drive 'suongvideo'
	@python3 scripts/push_to_drive.py $(if $(DATE),--date "$(DATE)",) --drive-dir "$(DRIVE_DIR)" --remote "$(DRIVE_REMOTE)" $(if $(DRIVE_MOUNT),--mount "$(DRIVE_MOUNT)",)

footage: ## Tải video của kênh đã được chủ kênh đồng ý, lọc mặt người, nạp vào kho cảnh (D-060)
	@[ -n "$(CSV)" ] && [ -n "$(KENH)" ] && [ -n "$(QUYEN)" ] && [ -n "$(PRODUCT)" ] || { \
		echo "Cách dùng: make footage CSV=data/input/links.csv KENH=@tenkenh PRODUCT=tainghe QUYEN='chủ kênh đồng ý qua Zalo ngày ...'" >&2; exit 2; }
	@uv run --extra videodl python -X utf8 -m src.orchestrator assets fetch \
		--db "$(DB)" --csv "$(CSV)" --channel "$(KENH)" --permission "$(QUYEN)" \
		--product-id "$(PRODUCT)" --top "$(TOP)" --live --allow-trial

FOOTAGE_ZIP = data/colab_bundles/footage_$(PRODUCT).zip
FOOTAGE_DIR = assets/$(PRODUCT)/$(patsubst @%,%,$(KENH))

footage-download: ## Chỉ tải video của kênh đã đồng ý, nén và đẩy lên Drive cho Colab lọc + dựng (D-062)
	@[ -n "$(CSV)" ] && [ -n "$(KENH)" ] && [ -n "$(QUYEN)" ] && [ -n "$(PRODUCT)" ] || { \
		echo "Cách dùng: make footage-download CSV=data/input/links.csv KENH=@tenkenh PRODUCT=tainghe QUYEN='chủ kênh đồng ý qua Zalo ngày ...'" >&2; exit 2; }
	@uv run --extra videodl python -X utf8 -m src.orchestrator assets fetch \
		--db "$(DB)" --csv "$(CSV)" --channel "$(KENH)" --permission "$(QUYEN)" \
		--product-id "$(PRODUCT)" --top "$(TOP)" --live --download-only || { \
		rc=$$?; [ "$$rc" -eq 1 ] || exit "$$rc"; echo "Cảnh báo: có video không tải được; vẫn đóng gói các video đã tải." >&2; }
	@[ -n "$$(find "$(FOOTAGE_DIR)" -name '*.mp4' -print -quit 2>/dev/null)" ] || { echo "Lỗi: chưa tải được video nào, không đóng gói." >&2; exit 1; }
	@mkdir -p data/colab_bundles
	@python3 -c "import shutil, sys; print('Đã đóng gói:', shutil.make_archive(sys.argv[1].removesuffix('.zip'), 'zip', sys.argv[2]))" "$(FOOTAGE_ZIP)" "$(FOOTAGE_DIR)"
	@python3 scripts/push_to_drive.py --zip "$(FOOTAGE_ZIP)" --drive-dir suongvideo/footage --remote "$(DRIVE_REMOTE)" $(if $(DRIVE_MOUNT),--mount "$(DRIVE_MOUNT)",) --optional

KB ?=
GIONG ?= Hải Đăng
REVIEW ?=
VIDEO_OUT ?= data/videos

video: ## Dựng MP4 nháp: kịch bản + kho cảnh + giọng VieNeu-TTS miễn phí (D-061)
	@[ -n "$(PRODUCT)" ] || { \
		echo "Cách dùng: make video PRODUCT=tainghe DB=data/tainghe.db SCRIPTS_OUT=data/tainghe/scripts [KB=KB03] [GIONG='Ngọc Linh']" >&2; exit 2; }
	@uv run --with vieneu --with "tokenizers<1" python -X utf8 -m src.orchestrator production draft \
		--db "$(DB)" --scripts "$(SCRIPTS_OUT)/latest.json" --product-id "$(PRODUCT)" \
		--voice "$(GIONG)" --out-root "$(VIDEO_OUT)" \
		$(if $(KB),--script "$(KB)",) $(if $(filter 1,$(REVIEW)),--include-review,)

list: ## Liệt kê 20 file MP4 tải về mới nhất
	@if [ -d "data/reference_cache" ]; then \
		find ./data/reference_cache -type f -name '*.mp4' -printf '%TY-%Tm-%Td %TH:%TM:%TS %s %p\n' | sort -r | head -n 20; \
	else \
		echo "Chưa có thư mục data/reference_cache"; \
	fi

inspect-plan: ## Xem kế hoạch inspect (không chạy model, không xóa file)
	@uv run python -X utf8 -m src.orchestrator reference analyze \
		--db "$(DB)" \
		$(if $(PRODUCT),--product "$(PRODUCT)",) \
		$(if $(VIDEO_ID),--video-id "$(VIDEO_ID)",) \
		$(if $(CACHE_DIR),--cache-dir "$(CACHE_DIR)",) \
		--phase "$(PHASE)" \
		--srt-dir "$(SRT_DIR)" \
		$(if $(filter 1,$(PHASE)),--keep-files,)

inspect: ## Inspect nội dung video đã tải (PHASE=1: lời thoại + SRT + L2, giữ MP4 cho Phase 2; PHASE=2: thêm V3, xóa MP4)
	@PENDING=$$(python3 scripts/inspect_report.py --db "$(DB)" \
		$(if $(CACHE_DIR),--cache-dir "$(CACHE_DIR)",) \
		$(if $(VIDEO_ID),--video-id "$(VIDEO_ID)",) \
		--phase "$(PHASE)" \
		--count-pending); \
	if [ "$$PENDING" -gt 0 ]; then \
		command -v ffmpeg >/dev/null && command -v ffprobe >/dev/null || { \
			echo "Thiếu ffmpeg/ffprobe. Cài trên Ubuntu: sudo apt update && sudo apt install -y ffmpeg" >&2; \
			exit 2; \
		}; \
		uv run python -X utf8 -m src.orchestrator models check || { \
			echo "Dừng: models check chưa đạt (chưa xóa video nào trong cache)." >&2; \
			exit 2; \
		}; \
		if uv run python -c "import faster_whisper" >/dev/null 2>&1; then \
			WITH_ARGS=(); \
		else \
			WITH_ARGS=(--with faster-whisper); \
		fi; \
		uv run "$${WITH_ARGS[@]}" python -X utf8 -m src.orchestrator reference analyze \
			--db "$(DB)" \
			$(if $(PRODUCT),--product "$(PRODUCT)",) \
			$(if $(VIDEO_ID),--video-id "$(VIDEO_ID)",) \
			$(if $(CACHE_DIR),--cache-dir "$(CACHE_DIR)",) \
			--phase "$(PHASE)" \
			--srt-dir "$(SRT_DIR)" \
			--live --allow-trial $(if $(filter 1,$(PHASE)),--keep-files,); \
	else \
		echo "[inspect] Không có video mới chờ phân tích trong cache; xuất báo cáo từ $(DB)."; \
	fi
	@python3 scripts/inspect_report.py --db "$(DB)" \
		$(if $(VIDEO_ID),--video-id "$(VIDEO_ID)",) \
		--limit "$(LIMIT)"

inspect-report: ## Xem và xuất lại báo cáo nội dung video đã inspect từ DB
	@python3 scripts/inspect_report.py --db "$(DB)" \
		$(if $(VIDEO_ID),--video-id "$(VIDEO_ID)",) \
		--limit "$(LIMIT)"

TREND_LIMIT ?= $(if $(filter-out 20,$(LIMIT)),$(LIMIT),100)

trend-report: ## Lọc trùng kịch bản & thống kê xu hướng Hook/Format từ DB (không cần GPU)
	@uv run python -X utf8 -m src.orchestrator trend analyze \
		--db "$(DB)" \
		$(if $(PRODUCT),--product "$(PRODUCT)",) \
		$(if $(VIDEO_ID),--video-id "$(VIDEO_ID)",) \
		--limit "$(TREND_LIMIT)" \
		--out-dir "$(TREND_OUT)"

trend-analyze: ## Lọc trùng + gọi AI tổng hợp góc thắng & công thức Hook ra $(TREND_OUT)/
	@uv run python -X utf8 -m src.orchestrator trend analyze \
		--db "$(DB)" \
		$(if $(PRODUCT),--product "$(PRODUCT)",) \
		$(if $(VIDEO_ID),--video-id "$(VIDEO_ID)",) \
		--limit "$(TREND_LIMIT)" \
		--out-dir "$(TREND_OUT)" \
		--live --allow-trial

trend-scripts-plan: ## Xem kế hoạch 10 góc kịch bản sẽ sinh (không gọi model)
	@uv run python -X utf8 -m src.orchestrator trend scripts \
		--db "$(DB)" \
		--trend-json "$(TREND_JSON)" \
		--count "$(SCRIPTS_COUNT)" \
		$(if $(PRODUCT),--product "$(PRODUCT)",) \
		$(if $(PRODUCT_NOTE),--product-note "$(PRODUCT_NOTE)",) \
		--out-dir "$(SCRIPTS_OUT)"

trend-scripts: ## Sinh N kịch bản khác nhau (mặc định 10) + SRT từ báo cáo xu hướng
	@uv run python -X utf8 -m src.orchestrator trend scripts \
		--db "$(DB)" \
		--trend-json "$(TREND_JSON)" \
		--count "$(SCRIPTS_COUNT)" \
		$(if $(PRODUCT),--product "$(PRODUCT)",) \
		$(if $(PRODUCT_NOTE),--product-note "$(PRODUCT_NOTE)",) \
		--out-dir "$(SCRIPTS_OUT)" \
		--live --allow-trial
