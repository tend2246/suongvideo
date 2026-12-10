-- Migration 0002: video_metric_snapshots thêm hai trường có trong snapshot mục 5.6 nhưng thiếu ở DDL mục 18.1.
-- source_updated_at: hai lần đo cùng giá trị tính là một lần đo (mục 5.6 quy tắc 6, DISC-07).
-- units_sold: FastMoss chỉ có số món bán, orders = null (Q-001, mục 5.5).
ALTER TABLE video_metric_snapshots ADD COLUMN source_updated_at DATETIME;
ALTER TABLE video_metric_snapshots ADD COLUMN units_sold INTEGER;
