-- dle:foreign_keys=off
-- 016: drop the is_sample flag. No sample rows can exist after 015, so the flag, the SAMPLE DATA badge and the
-- "sample" filters have no purpose any more.
--
-- Seventeen tables lose the column with ALTER TABLE ... DROP COLUMN. nptel_courses has a table-level CHECK
-- on it, which SQLite cannot drop in place, so that table is rebuilt (SQLite's documented 12-step procedure:
-- foreign keys off for the rebuild, foreign_key_check before commit; the runner does both for this header).
-- The rebuild copies every row unchanged, with its id, so references from modules, runs, recommendations and
-- prerequisite edges stay valid.

ALTER TABLE users DROP COLUMN is_sample;
ALTER TABLE departments DROP COLUMN is_sample;
ALTER TABLE programs DROP COLUMN is_sample;
ALTER TABLE academic_periods DROP COLUMN is_sample;
ALTER TABLE grade_scales DROP COLUMN is_sample;
ALTER TABLE courses DROP COLUMN is_sample;
ALTER TABLE faculty DROP COLUMN is_sample;
ALTER TABLE students DROP COLUMN is_sample;
ALTER TABLE enrolments DROP COLUMN is_sample;
ALTER TABLE syllabus_versions DROP COLUMN is_sample;
ALTER TABLE topics DROP COLUMN is_sample;
ALTER TABLE learning_outcomes DROP COLUMN is_sample;
ALTER TABLE nptel_runs DROP COLUMN is_sample;
ALTER TABLE nptel_modules DROP COLUMN is_sample;
ALTER TABLE topic_evidence DROP COLUMN is_sample;
ALTER TABLE prerequisite_edges DROP COLUMN is_sample;
ALTER TABLE honours_rule_sets DROP COLUMN is_sample;

CREATE TABLE nptel_courses_new (
    id                  INTEGER PRIMARY KEY,
    external_id         TEXT    UNIQUE COLLATE NOCASE,
    title               TEXT    NOT NULL CHECK (length(trim(title)) > 0),
    discipline          TEXT,
    institute           TEXT,
    instructor          TEXT,
    duration_weeks      INTEGER CHECK (duration_weeks IS NULL OR duration_weeks BETWEEN 1 AND 52),
    level               TEXT,
    prerequisites_text  TEXT,
    url                 TEXT,
    source              TEXT    NOT NULL CHECK (source IN ('manual', 'import', 'seed')),
    is_verified         INTEGER NOT NULL DEFAULT 0 CHECK (is_verified IN (0, 1)),
    last_verified_date  TEXT,
    created_at          TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    updated_at          TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    provider            TEXT    NOT NULL DEFAULT 'NPTEL',
    description         TEXT,
    language            TEXT,
    self_paced          INTEGER NOT NULL DEFAULT 0 CHECK (self_paced IN (0, 1)),
    collector           TEXT,
    collected_from      TEXT,
    collected_at        TEXT,
    details_collected_at TEXT,
    hidden              INTEGER NOT NULL DEFAULT 0 CHECK (hidden IN (0, 1)),
    CHECK (is_verified = 0 OR last_verified_date IS NOT NULL)
);

INSERT INTO nptel_courses_new
  (id, external_id, title, discipline, institute, instructor, duration_weeks, level, prerequisites_text, url, source,
   is_verified, last_verified_date, created_at, updated_at, provider, description, language, self_paced, collector,
   collected_from, collected_at, details_collected_at, hidden)
SELECT id, external_id, title, discipline, institute, instructor, duration_weeks, level, prerequisites_text, url, source,
   is_verified, last_verified_date, created_at, updated_at, provider, description, language, self_paced, collector,
   collected_from, collected_at, details_collected_at, hidden
  FROM nptel_courses;

DROP TABLE nptel_courses;
PRAGMA legacy_alter_table = ON;
ALTER TABLE nptel_courses_new RENAME TO nptel_courses;
PRAGMA legacy_alter_table = OFF;

CREATE INDEX idx_nptel_courses_provider ON nptel_courses (provider);

CREATE TRIGGER trg_prereq_cleanup_nptel AFTER DELETE ON nptel_courses
BEGIN
  DELETE FROM prerequisite_edges
   WHERE (src_type = 'nptel_course' AND src_id = OLD.id) OR (dst_type = 'nptel_course' AND dst_id = OLD.id);
END;
