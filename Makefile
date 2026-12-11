SHELL := /usr/bin/env bash
.SHELLFLAGS := -euo pipefail -c
.DEFAULT_GOAL := help

export PATH := $(HOME)/.local/bin:$(PATH)

N ?= 10
DATE ?=
CSV ?=
PRODUCT ?=
DOWNLOADER ?= videodl
CACHE_DIR ?=
DB ?= data/factory.db
VIDEO_ID ?=
LIMIT ?= 20

# Hỗ trợ cú pháp ngắn `make download 20` hoặc `make preview 20` (ngoài `make download N=20`).
POS_TARGET := $(firstword $(MAKECMDGOALS))
ifneq ($(filter download preview,$(POS_TARGET)),)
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
	echo "Chạy reference fetch: CSV=$$CSV_PATH | --top $(TOP) | downloader=$(DOWNLOADER)$(if $(2), | LIVE,)"; \
	uv run --extra "$$EXTRA" python -X utf8 -m src.orchestrator reference fetch \
		--db "$(DB)" \
		--input-csv "$$CSV_PATH" \
		--top "$(TOP)" \
		--downloader "$(DOWNLOADER)" \
		$(if $(PRODUCT),--product "$(PRODUCT)",) \
		$(if $(CACHE_DIR),--cache-dir "$(CACHE_DIR)",) \
		$(2)
endef

.PHONY: help new-day latest preview download list inspect inspect-plan inspect-report

help: ## Hiển thị hướng dẫn các lệnh Make
	@echo "Lệnh tải & inspect video tham khảo hằng ngày:"
	@echo ""
	@echo "  make new-day               Tạo thư mục ngày hôm nay (data/input/$(TODAY)/)"
	@echo "  make latest                Xem thư mục ngày mới nhất và file CSV được chọn"
	@echo "  make preview [n]           Xem trước n video sẽ tải từ ngày mới nhất (mặc định 10, không tải)"
	@echo "  make download [n]          Tải thật n video từ ngày mới nhất (mặc định 10)"
	@echo "  make list                  Liệt kê 20 file MP4 tải về mới nhất"
	@echo "  make inspect-plan          Xem kế hoạch inspect (S1 -> V3 -> L2, không chạy model, không xóa MP4)"
	@echo "  make inspect               Phân tích nội dung video đã tải (S1 -> V3 -> L2 -> xóa MP4) và xuất báo cáo"
	@echo "  make inspect-report        Xem lại báo cáo nội dung đã inspect từ $(DB)"
	@echo ""
	@echo "Tùy chọn thêm (truyền cuối lệnh):"
	@echo "  DATE=2026-12-11            Chọn thư mục ngày cụ thể thay vì ngày mới nhất"
	@echo "  CSV=path/to/file.csv       Chỉ định trực tiếp file CSV"
	@echo "  PRODUCT=1737346155651237176  Lọc theo product_id"
	@echo "  VIDEO_ID=7691614911352343815 Chỉ định 1 video_id khi inspect"
	@echo "  LIMIT=20                   Số video tối đa in trong inspect-report"
	@echo "  DOWNLOADER=yt-dlp          Đổi bộ tải (mặc định: videodl)"
	@echo "  CACHE_DIR=path/to/dir      Đổi thư mục lưu video"
	@echo "  DB=path/to/factory.db      Đổi file SQLite (mặc định: data/factory.db)"

new-day: ## Tạo thư mục ngày hôm nay trong data/input/YYYY-MM-DD/
	@mkdir -p "data/input/$(TODAY)"
	@echo "Đã sẵn sàng thư mục: data/input/$(TODAY)"
	@echo "Chép file CSV video từ FastMoss vào thư mục trên, rồi chạy: make preview 20 hoặc make download 20"

latest: ## Xem thư mục ngày mới nhất và file CSV được chọn
	@python3 scripts/latest_fastmoss_csv.py $(if $(DATE),--date "$(DATE)",)

preview: ## Xem trước n video sẽ tải từ thư mục ngày mới nhất (dry-run)
	$(call run_fetch,preview,)

download: ## Tải thật n video từ thư mục ngày mới nhất
	$(call run_fetch,download,--live)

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
		$(if $(CACHE_DIR),--cache-dir "$(CACHE_DIR)",)

inspect: ## Inspect nội dung video đã tải (S1 -> V3 -> L2) và xuất báo cáo ra data/inspect_reports/
	@PENDING=$$(python3 scripts/inspect_report.py --db "$(DB)" \
		$(if $(CACHE_DIR),--cache-dir "$(CACHE_DIR)",) \
		$(if $(VIDEO_ID),--video-id "$(VIDEO_ID)",) \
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
			--live --allow-trial; \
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
