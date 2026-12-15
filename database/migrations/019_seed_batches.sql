-- 019_seed_batches: records which rows a seed run created, so one command can remove exactly those rows again.
-- Used by database/seed_college.py (decided by Yash, 2026-12-14: seeded people are kept as real data, with a
-- backup first and a reversible seed). Nothing else writes these tables.

CREATE TABLE seed_batches (
    id              INTEGER PRIMARY KEY,
    name            TEXT    NOT NULL UNIQUE CHECK (length(trim(name)) > 0),
    description     TEXT,
    status          TEXT    NOT NULL DEFAULT 'applied' CHECK (status IN ('applied', 'removing', 'removed')),
    backup_file     TEXT,
    summary_json    TEXT    NOT NULL DEFAULT '{}' CHECK (json_valid(summary_json)),
    applied_at      TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    removed_at      TEXT
);

CREATE TABLE seed_rows (
    batch_id        INTEGER NOT NULL REFERENCES seed_batches (id) ON DELETE CASCADE,
    table_name      TEXT    NOT NULL CHECK (table_name IN (
                        'departments', 'programs', 'academic_periods', 'courses', 'users', 'faculty', 'students',
                        'faculty_courses', 'enrolments', 'syllabus_versions', 'topics', 'topic_evidence')),
    row_id          INTEGER NOT NULL,
    PRIMARY KEY (batch_id, table_name, row_id)
);
CREATE INDEX idx_seed_rows_lookup ON seed_rows (table_name, row_id);

-- Approved syllabi stay undeletable, except the ones of a seeded course while its batch is being removed.
DROP TRIGGER IF EXISTS trg_syllabus_versions_no_delete_approved;
DROP TRIGGER IF EXISTS trg_topics_no_delete_approved;
DROP TRIGGER IF EXISTS trg_outcomes_no_delete_approved;

CREATE TRIGGER trg_syllabus_versions_no_delete_approved BEFORE DELETE ON syllabus_versions
WHEN OLD.status = 'approved' AND NOT EXISTS (
    SELECT 1 FROM seed_rows r JOIN seed_batches b ON b.id = r.batch_id
    WHERE b.status = 'removing' AND r.table_name = 'courses' AND r.row_id = OLD.course_id)
BEGIN SELECT RAISE(ABORT, 'Approved syllabus versions cannot be deleted'); END;

CREATE TRIGGER trg_topics_no_delete_approved BEFORE DELETE ON topics
WHEN (SELECT status FROM syllabus_versions WHERE id = OLD.version_id) = 'approved' AND NOT EXISTS (
    SELECT 1 FROM seed_rows r JOIN seed_batches b ON b.id = r.batch_id
    WHERE b.status = 'removing' AND r.table_name = 'courses'
      AND r.row_id = (SELECT course_id FROM syllabus_versions WHERE id = OLD.version_id))
BEGIN SELECT RAISE(ABORT, 'Topics of an approved syllabus version cannot be deleted'); END;

CREATE TRIGGER trg_outcomes_no_delete_approved BEFORE DELETE ON learning_outcomes
WHEN (SELECT status FROM syllabus_versions WHERE id = OLD.version_id) = 'approved' AND NOT EXISTS (
    SELECT 1 FROM seed_rows r JOIN seed_batches b ON b.id = r.batch_id
    WHERE b.status = 'removing' AND r.table_name = 'courses'
      AND r.row_id = (SELECT course_id FROM syllabus_versions WHERE id = OLD.version_id))
BEGIN SELECT RAISE(ABORT, 'Outcomes of an approved syllabus version cannot be deleted'); END;
