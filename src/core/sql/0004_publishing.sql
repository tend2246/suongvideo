-- T10 (D-049, D-056): hàng chờ đăng, nhãn AI, khớp kênh theo tên danh mục.
ALTER TABLE publish_items ADD COLUMN aigc_label_confirmed INTEGER NOT NULL DEFAULT 0;  -- người đăng xác nhận đã bật nhãn AI
ALTER TABLE publish_items ADD COLUMN caption TEXT;
ALTER TABLE publish_items ADD COLUMN block_reason TEXT;
ALTER TABLE publish_items ADD COLUMN source_video_id TEXT;                              -- video gốc (giãn cách, đếm theo kênh)
ALTER TABLE publish_items ADD COLUMN created_at DATETIME;
ALTER TABLE channels ADD COLUMN category_names_json TEXT;                               -- tên danh mục kênh nhận (D-056)
