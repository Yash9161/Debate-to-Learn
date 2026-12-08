-- 006_nptel: keys used when NPTEL data is re-imported (updates instead of duplicates).

-- A module is identified by course + week + title (week may be unknown).
CREATE UNIQUE INDEX uq_nptel_modules_key ON nptel_modules (course_id, COALESCE(week_no, 0), title);
CREATE INDEX idx_nptel_runs_course ON nptel_runs (course_id);
