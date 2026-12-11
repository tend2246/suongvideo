-- T9 (D-050): kết quả duyệt của người duyệt cho từng video (duyệt theo mẫu, mục 16.6).
ALTER TABLE production_runs ADD COLUMN review_status TEXT;   -- approved | rejected | NULL (chưa duyệt)
ALTER TABLE production_runs ADD COLUMN review_note TEXT;
