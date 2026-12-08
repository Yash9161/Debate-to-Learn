-- DeepLearnEdu baseline schema (migration 001_baseline).
-- Applied by database/init_db.py through the migration runner; never edit after
-- release. Later changes go in database/migrations/NNN_*.sql.
--
-- Conventions
--   * Timestamps: UTC ISO-8601 text.
--   * is_sample = 1 marks rows created by seed scripts (shown with a SAMPLE DATA badge).
--   * Foreign keys are enforced (PRAGMA foreign_keys = ON is set per connection).

-- ---------------------------------------------------------------- users & audit
CREATE TABLE users (
    id              INTEGER PRIMARY KEY,
    username        TEXT    NOT NULL UNIQUE COLLATE NOCASE CHECK (length(trim(username)) BETWEEN 3 AND 64),
    password_hash   TEXT,                                   -- NULL = cannot log in until a password is set
    role            TEXT    NOT NULL CHECK (role IN ('student', 'faculty', 'admin')),
    full_name       TEXT    NOT NULL CHECK (length(trim(full_name)) > 0),
    email           TEXT,
    is_active       INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    is_sample       INTEGER NOT NULL DEFAULT 0 CHECK (is_sample IN (0, 1)),
    created_at      TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    last_login_at   TEXT
);

CREATE TABLE login_attempts (
    id              INTEGER PRIMARY KEY,
    username        TEXT    NOT NULL COLLATE NOCASE,
    ip_address      TEXT,
    success         INTEGER NOT NULL CHECK (success IN (0, 1)),
    attempted_at    TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);
CREATE INDEX idx_login_attempts_user_time ON login_attempts (username, attempted_at);
CREATE INDEX idx_login_attempts_ip_time   ON login_attempts (ip_address, attempted_at);

CREATE TABLE activity_log (
    id              INTEGER PRIMARY KEY,
    user_id         INTEGER REFERENCES users (id) ON DELETE SET NULL,
    action          TEXT    NOT NULL,
    entity_type     TEXT,
    entity_id       INTEGER,
    details_json    TEXT,
    ip_address      TEXT,
    created_at      TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);
CREATE INDEX idx_activity_log_time ON activity_log (created_at);

-- ---------------------------------------------------------------- institution
CREATE TABLE departments (
    id              INTEGER PRIMARY KEY,
    code            TEXT    NOT NULL UNIQUE COLLATE NOCASE CHECK (length(trim(code)) > 0),
    name            TEXT    NOT NULL CHECK (length(trim(name)) > 0),
    is_sample       INTEGER NOT NULL DEFAULT 0 CHECK (is_sample IN (0, 1)),
    created_at      TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE TABLE programs (
    id                  INTEGER PRIMARY KEY,
    department_id       INTEGER NOT NULL REFERENCES departments (id) ON DELETE RESTRICT,
    code                TEXT    NOT NULL COLLATE NOCASE CHECK (length(trim(code)) > 0),
    name                TEXT    NOT NULL,
    degree              TEXT    NOT NULL DEFAULT 'B.E.',
    duration_semesters  INTEGER NOT NULL DEFAULT 8 CHECK (duration_semesters BETWEEN 1 AND 12),
    is_sample           INTEGER NOT NULL DEFAULT 0 CHECK (is_sample IN (0, 1)),
    UNIQUE (department_id, code)
);

-- An academic period is an offering window (e.g. an academic-year half).
CREATE TABLE academic_periods (
    id              INTEGER PRIMARY KEY,
    code            TEXT    NOT NULL UNIQUE COLLATE NOCASE,
    label           TEXT    NOT NULL,
    start_date      TEXT,
    end_date        TEXT,
    is_sample       INTEGER NOT NULL DEFAULT 0 CHECK (is_sample IN (0, 1)),
    CHECK (start_date IS NULL OR end_date IS NULL OR start_date <= end_date)
);

-- Grade scale -> grade points (Q-03: official scale not yet confirmed).
CREATE TABLE grade_scales (
    id              INTEGER PRIMARY KEY,
    name            TEXT    NOT NULL UNIQUE,
    status          TEXT    NOT NULL DEFAULT 'awaiting_confirmation'
                            CHECK (status IN ('awaiting_confirmation', 'confirmed', 'retired')),
    source_document TEXT,
    is_sample       INTEGER NOT NULL DEFAULT 0 CHECK (is_sample IN (0, 1))
);

CREATE TABLE grade_points (
    scale_id        INTEGER NOT NULL REFERENCES grade_scales (id) ON DELETE CASCADE,
    grade           TEXT    NOT NULL,
    points          REAL    NOT NULL CHECK (points >= 0),
    counts_as_pass  INTEGER NOT NULL CHECK (counts_as_pass IN (0, 1)),
    PRIMARY KEY (scale_id, grade)
);

CREATE TABLE courses (
    id              INTEGER PRIMARY KEY,
    department_id   INTEGER NOT NULL REFERENCES departments (id) ON DELETE RESTRICT,
    code            TEXT    NOT NULL UNIQUE COLLATE NOCASE CHECK (length(trim(code)) > 0),
    title           TEXT    NOT NULL CHECK (length(trim(title)) > 0),
    credits         REAL    NOT NULL CHECK (credits >= 0),
    semester        INTEGER CHECK (semester IS NULL OR semester BETWEEN 1 AND 12),
    course_type     TEXT    NOT NULL DEFAULT 'core' CHECK (course_type IN ('core', 'elective', 'lab', 'other')),
    is_sample       INTEGER NOT NULL DEFAULT 0 CHECK (is_sample IN (0, 1)),
    created_at      TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE TABLE faculty (
    id              INTEGER PRIMARY KEY,
    user_id         INTEGER NOT NULL UNIQUE REFERENCES users (id) ON DELETE RESTRICT,
    department_id   INTEGER REFERENCES departments (id) ON DELETE RESTRICT,
    employee_code   TEXT    UNIQUE COLLATE NOCASE,
    designation     TEXT,
    expertise       TEXT,
    is_sample       INTEGER NOT NULL DEFAULT 0 CHECK (is_sample IN (0, 1))
);

CREATE TABLE faculty_courses (
    faculty_id      INTEGER NOT NULL REFERENCES faculty (id) ON DELETE CASCADE,
    course_id       INTEGER NOT NULL REFERENCES courses (id) ON DELETE CASCADE,
    period_id       INTEGER NOT NULL REFERENCES academic_periods (id) ON DELETE CASCADE,
    PRIMARY KEY (faculty_id, course_id, period_id)
);

CREATE TABLE students (
    id                  INTEGER PRIMARY KEY,
    user_id             INTEGER NOT NULL UNIQUE REFERENCES users (id) ON DELETE RESTRICT,
    program_id          INTEGER NOT NULL REFERENCES programs (id) ON DELETE RESTRICT,
    roll_no             TEXT    NOT NULL UNIQUE COLLATE NOCASE CHECK (length(trim(roll_no)) > 0),
    admission_year      INTEGER CHECK (admission_year IS NULL OR admission_year BETWEEN 1950 AND 2100),
    current_semester    INTEGER CHECK (current_semester IS NULL OR current_semester BETWEEN 1 AND 12),
    grade_scale_id      INTEGER REFERENCES grade_scales (id) ON DELETE RESTRICT,
    is_sample           INTEGER NOT NULL DEFAULT 0 CHECK (is_sample IN (0, 1))
);

CREATE TABLE enrolments (
    id              INTEGER PRIMARY KEY,
    student_id      INTEGER NOT NULL REFERENCES students (id) ON DELETE CASCADE,
    course_id       INTEGER NOT NULL REFERENCES courses (id) ON DELETE RESTRICT,
    period_id       INTEGER NOT NULL REFERENCES academic_periods (id) ON DELETE RESTRICT,
    attempt_no      INTEGER NOT NULL DEFAULT 1 CHECK (attempt_no >= 1),
    grade           TEXT,                                -- NULL = in progress / not graded
    status          TEXT    NOT NULL DEFAULT 'enrolled'
                            CHECK (status IN ('enrolled', 'completed', 'failed', 'withdrawn')),
    is_sample       INTEGER NOT NULL DEFAULT 0 CHECK (is_sample IN (0, 1)),
    UNIQUE (student_id, course_id, period_id, attempt_no)
);

-- ---------------------------------------------------------------- syllabus (immutable once approved)
CREATE TABLE syllabus_versions (
    id                  INTEGER PRIMARY KEY,
    course_id           INTEGER NOT NULL REFERENCES courses (id) ON DELETE RESTRICT,
    version_label       TEXT    NOT NULL CHECK (length(trim(version_label)) > 0),
    regulation          TEXT,
    effective_period_id INTEGER REFERENCES academic_periods (id) ON DELETE RESTRICT,
    status              TEXT    NOT NULL DEFAULT 'draft'
                                CHECK (status IN ('draft', 'approved', 'rejected', 'extraction_failed')),
    source              TEXT    NOT NULL CHECK (source IN ('pdf', 'manual', 'import')),
    source_file         TEXT,
    extraction_error    TEXT,
    parent_version_id   INTEGER REFERENCES syllabus_versions (id) ON DELETE RESTRICT,
    created_by          INTEGER REFERENCES users (id) ON DELETE SET NULL,
    approved_by         INTEGER REFERENCES users (id) ON DELETE SET NULL,
    approved_at         TEXT,
    is_sample           INTEGER NOT NULL DEFAULT 0 CHECK (is_sample IN (0, 1)),
    created_at          TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    UNIQUE (course_id, version_label),
    CHECK (status <> 'approved' OR approved_at IS NOT NULL)
);

CREATE TABLE topics (
    id              INTEGER PRIMARY KEY,
    version_id      INTEGER NOT NULL REFERENCES syllabus_versions (id) ON DELETE CASCADE,
    unit_no         INTEGER,
    unit_title      TEXT,
    order_no        INTEGER NOT NULL DEFAULT 0,
    text            TEXT    NOT NULL CHECK (length(trim(text)) > 0),
    is_sample       INTEGER NOT NULL DEFAULT 0 CHECK (is_sample IN (0, 1))
);
CREATE INDEX idx_topics_version ON topics (version_id);

CREATE TABLE learning_outcomes (
    id              INTEGER PRIMARY KEY,
    version_id      INTEGER NOT NULL REFERENCES syllabus_versions (id) ON DELETE CASCADE,
    code            TEXT    NOT NULL,
    description     TEXT    NOT NULL CHECK (length(trim(description)) > 0),
    is_sample       INTEGER NOT NULL DEFAULT 0 CHECK (is_sample IN (0, 1)),
    UNIQUE (version_id, code)
);

CREATE TABLE topic_outcomes (
    topic_id        INTEGER NOT NULL REFERENCES topics (id) ON DELETE CASCADE,
    outcome_id      INTEGER NOT NULL REFERENCES learning_outcomes (id) ON DELETE CASCADE,
    PRIMARY KEY (topic_id, outcome_id)
);

-- Approved versions are frozen. Sample rows may still be removed by the seed tool.
CREATE TRIGGER trg_syllabus_versions_no_update_approved
BEFORE UPDATE ON syllabus_versions
WHEN OLD.status = 'approved'
BEGIN
    SELECT RAISE(ABORT, 'Approved syllabus versions are immutable; create a new version instead');
END;

CREATE TRIGGER trg_syllabus_versions_no_delete_approved
BEFORE DELETE ON syllabus_versions
WHEN OLD.status = 'approved' AND OLD.is_sample = 0
BEGIN
    SELECT RAISE(ABORT, 'Approved syllabus versions cannot be deleted');
END;

CREATE TRIGGER trg_topics_no_insert_approved
BEFORE INSERT ON topics
WHEN (SELECT status FROM syllabus_versions WHERE id = NEW.version_id) = 'approved'
BEGIN
    SELECT RAISE(ABORT, 'Cannot add topics to an approved syllabus version');
END;

CREATE TRIGGER trg_topics_no_update_approved
BEFORE UPDATE ON topics
WHEN (SELECT status FROM syllabus_versions WHERE id = OLD.version_id) = 'approved'
BEGIN
    SELECT RAISE(ABORT, 'Topics of an approved syllabus version are immutable');
END;

CREATE TRIGGER trg_topics_no_delete_approved
BEFORE DELETE ON topics
WHEN (SELECT status FROM syllabus_versions WHERE id = OLD.version_id) = 'approved' AND OLD.is_sample = 0
BEGIN
    SELECT RAISE(ABORT, 'Topics of an approved syllabus version cannot be deleted');
END;

CREATE TRIGGER trg_outcomes_no_insert_approved
BEFORE INSERT ON learning_outcomes
WHEN (SELECT status FROM syllabus_versions WHERE id = NEW.version_id) = 'approved'
BEGIN
    SELECT RAISE(ABORT, 'Cannot add outcomes to an approved syllabus version');
END;

CREATE TRIGGER trg_outcomes_no_update_approved
BEFORE UPDATE ON learning_outcomes
WHEN (SELECT status FROM syllabus_versions WHERE id = OLD.version_id) = 'approved'
BEGIN
    SELECT RAISE(ABORT, 'Outcomes of an approved syllabus version are immutable');
END;

CREATE TRIGGER trg_outcomes_no_delete_approved
BEFORE DELETE ON learning_outcomes
WHEN (SELECT status FROM syllabus_versions WHERE id = OLD.version_id) = 'approved' AND OLD.is_sample = 0
BEGIN
    SELECT RAISE(ABORT, 'Outcomes of an approved syllabus version cannot be deleted');
END;

-- Faculty "teaching needs" (Q-12): topics a teacher wants NPTEL support for.
CREATE TABLE faculty_needs (
    id              INTEGER PRIMARY KEY,
    faculty_id      INTEGER NOT NULL REFERENCES faculty (id) ON DELETE CASCADE,
    topic_id        INTEGER NOT NULL REFERENCES topics (id) ON DELETE CASCADE,
    priority        INTEGER NOT NULL DEFAULT 1 CHECK (priority BETWEEN 1 AND 3),
    note            TEXT,
    created_at      TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    UNIQUE (faculty_id, topic_id)
);

-- ---------------------------------------------------------------- NPTEL (manual entry / import only)
CREATE TABLE nptel_courses (
    id                  INTEGER PRIMARY KEY,
    external_id         TEXT    UNIQUE COLLATE NOCASE,      -- NPTEL course id as given in the source file
    title               TEXT    NOT NULL CHECK (length(trim(title)) > 0),
    discipline          TEXT,
    institute           TEXT,
    instructor          TEXT,
    duration_weeks      INTEGER CHECK (duration_weeks IS NULL OR duration_weeks BETWEEN 1 AND 52),
    level               TEXT,
    prerequisites_text  TEXT,                               -- stored verbatim; never auto-converted to edges
    url                 TEXT,
    source              TEXT    NOT NULL CHECK (source IN ('manual', 'import', 'seed')),
    is_verified         INTEGER NOT NULL DEFAULT 0 CHECK (is_verified IN (0, 1)),
    last_verified_date  TEXT,
    is_sample           INTEGER NOT NULL DEFAULT 0 CHECK (is_sample IN (0, 1)),
    created_at          TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    updated_at          TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    CHECK (is_verified = 0 OR last_verified_date IS NOT NULL),
    CHECK (NOT (is_sample = 1 AND is_verified = 1))
);

-- Availability: one row per offering/run of a course.
CREATE TABLE nptel_runs (
    id              INTEGER PRIMARY KEY,
    course_id       INTEGER NOT NULL REFERENCES nptel_courses (id) ON DELETE CASCADE,
    run_period      TEXT    NOT NULL,                       -- e.g. 'Jan-2027'
    start_date      TEXT,
    end_date        TEXT,
    exam_date       TEXT,
    is_sample       INTEGER NOT NULL DEFAULT 0 CHECK (is_sample IN (0, 1)),
    UNIQUE (course_id, run_period),
    CHECK (start_date IS NULL OR end_date IS NULL OR start_date <= end_date)
);

CREATE TABLE nptel_modules (
    id              INTEGER PRIMARY KEY,
    course_id       INTEGER NOT NULL REFERENCES nptel_courses (id) ON DELETE CASCADE,
    week_no         INTEGER CHECK (week_no IS NULL OR week_no BETWEEN 1 AND 52),
    title           TEXT    NOT NULL CHECK (length(trim(title)) > 0),
    topics_text     TEXT,
    is_sample       INTEGER NOT NULL DEFAULT 0 CHECK (is_sample IN (0, 1))
);
CREATE INDEX idx_nptel_modules_course ON nptel_modules (course_id);

-- ---------------------------------------------------------------- competency evidence (Q-02)
CREATE TABLE topic_evidence (
    id              INTEGER PRIMARY KEY,
    student_id      INTEGER NOT NULL REFERENCES students (id) ON DELETE CASCADE,
    topic_id        INTEGER NOT NULL REFERENCES topics (id) ON DELETE CASCADE,
    assessment_name TEXT    NOT NULL CHECK (length(trim(assessment_name)) > 0),
    score           REAL    NOT NULL,
    max_score       REAL    NOT NULL,
    assessed_on     TEXT,
    source          TEXT    NOT NULL CHECK (source IN ('manual', 'import', 'seed')),
    imported_by     INTEGER REFERENCES users (id) ON DELETE SET NULL,
    is_sample       INTEGER NOT NULL DEFAULT 0 CHECK (is_sample IN (0, 1)),
    created_at      TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    CHECK (max_score > 0 AND score >= 0 AND score <= max_score)
);
CREATE INDEX idx_topic_evidence_student ON topic_evidence (student_id, topic_id);

-- ---------------------------------------------------------------- prerequisite graph edges (never guessed)
CREATE TABLE prerequisite_edges (
    id              INTEGER PRIMARY KEY,
    src_type        TEXT    NOT NULL CHECK (src_type IN ('course', 'topic', 'nptel_course')),
    src_id          INTEGER NOT NULL,
    dst_type        TEXT    NOT NULL CHECK (dst_type IN ('course', 'topic', 'nptel_course')),
    dst_id          INTEGER NOT NULL,
    source          TEXT    NOT NULL CHECK (source IN ('manual', 'import', 'seed')),
    verified        INTEGER NOT NULL DEFAULT 0 CHECK (verified IN (0, 1)),
    note            TEXT,
    created_by      INTEGER REFERENCES users (id) ON DELETE SET NULL,
    is_sample       INTEGER NOT NULL DEFAULT 0 CHECK (is_sample IN (0, 1)),
    created_at      TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    UNIQUE (src_type, src_id, dst_type, dst_id),
    CHECK (NOT (src_type = dst_type AND src_id = dst_id))
);
-- Polymorphic endpoints cannot use FOREIGN KEY; integrity is enforced by triggers.
CREATE TRIGGER trg_prereq_endpoints_exist
BEFORE INSERT ON prerequisite_edges
WHEN NOT (
    CASE NEW.src_type
        WHEN 'course'       THEN EXISTS (SELECT 1 FROM courses       WHERE id = NEW.src_id)
        WHEN 'topic'        THEN EXISTS (SELECT 1 FROM topics        WHERE id = NEW.src_id)
        WHEN 'nptel_course' THEN EXISTS (SELECT 1 FROM nptel_courses WHERE id = NEW.src_id)
    END
    AND
    CASE NEW.dst_type
        WHEN 'course'       THEN EXISTS (SELECT 1 FROM courses       WHERE id = NEW.dst_id)
        WHEN 'topic'        THEN EXISTS (SELECT 1 FROM topics        WHERE id = NEW.dst_id)
        WHEN 'nptel_course' THEN EXISTS (SELECT 1 FROM nptel_courses WHERE id = NEW.dst_id)
    END
)
BEGIN
    SELECT RAISE(ABORT, 'Prerequisite edge endpoint does not exist');
END;
CREATE TRIGGER trg_prereq_cleanup_course AFTER DELETE ON courses BEGIN
    DELETE FROM prerequisite_edges WHERE (src_type = 'course' AND src_id = OLD.id) OR (dst_type = 'course' AND dst_id = OLD.id);
END;
CREATE TRIGGER trg_prereq_cleanup_topic AFTER DELETE ON topics BEGIN
    DELETE FROM prerequisite_edges WHERE (src_type = 'topic' AND src_id = OLD.id) OR (dst_type = 'topic' AND dst_id = OLD.id);
END;
CREATE TRIGGER trg_prereq_cleanup_nptel AFTER DELETE ON nptel_courses BEGIN
    DELETE FROM prerequisite_edges WHERE (src_type = 'nptel_course' AND src_id = OLD.id) OR (dst_type = 'nptel_course' AND dst_id = OLD.id);
END;

-- ---------------------------------------------------------------- configuration
CREATE TABLE config_settings (
    key             TEXT    PRIMARY KEY,
    value_json      TEXT    NOT NULL CHECK (json_valid(value_json)),
    value_type      TEXT    NOT NULL CHECK (value_type IN ('int', 'float', 'bool', 'str', 'json')),
    description     TEXT    NOT NULL,
    updated_by      INTEGER REFERENCES users (id) ON DELETE SET NULL,
    updated_at      TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE TABLE similarity_thresholds (
    id              INTEGER PRIMARY KEY,
    strong          REAL    NOT NULL,
    partial         REAL    NOT NULL,
    weak            REAL    NOT NULL,
    active          INTEGER NOT NULL DEFAULT 0 CHECK (active IN (0, 1)),
    calibration     TEXT    NOT NULL DEFAULT 'uncalibrated' CHECK (calibration IN ('uncalibrated', 'evaluated')),
    eval_f1         REAL,
    eval_n          INTEGER,
    note            TEXT,
    created_by      INTEGER REFERENCES users (id) ON DELETE SET NULL,
    created_at      TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    CHECK (strong <= 1 AND weak >= -1 AND strong >= partial AND partial >= weak)
);
CREATE UNIQUE INDEX uq_similarity_thresholds_active ON similarity_thresholds (active) WHERE active = 1;

CREATE TABLE weight_sets (
    id                  INTEGER PRIMARY KEY,
    name                TEXT    NOT NULL,
    coverage            REAL    NOT NULL CHECK (coverage >= 0),
    prereq_fit          REAL    NOT NULL CHECK (prereq_fit >= 0),
    redundancy_penalty  REAL    NOT NULL CHECK (redundancy_penalty >= 0),
    availability        REAL    NOT NULL CHECK (availability >= 0),
    freshness           REAL    NOT NULL CHECK (freshness >= 0),
    faculty_priority    REAL    NOT NULL CHECK (faculty_priority >= 0),
    source              TEXT    NOT NULL CHECK (source IN ('default', 'manual', 'feedback')),
    parent_id           INTEGER REFERENCES weight_sets (id) ON DELETE RESTRICT,
    active              INTEGER NOT NULL DEFAULT 0 CHECK (active IN (0, 1)),
    note                TEXT,
    created_by          INTEGER REFERENCES users (id) ON DELETE SET NULL,
    created_at          TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    CHECK (coverage + prereq_fit + redundancy_penalty + availability + freshness + faculty_priority > 0)
);
CREATE UNIQUE INDEX uq_weight_sets_active ON weight_sets (active) WHERE active = 1;

-- Honours eligibility (Q-01). Values are never invented: a placeholder set holds no rules.
CREATE TABLE honours_rule_sets (
    id              INTEGER PRIMARY KEY,
    name            TEXT    NOT NULL,
    status          TEXT    NOT NULL CHECK (status IN ('awaiting_confirmation', 'confirmed', 'retired')),
    source_document TEXT,
    effective_from  TEXT,
    active          INTEGER NOT NULL DEFAULT 0 CHECK (active IN (0, 1)),
    note            TEXT,
    is_sample       INTEGER NOT NULL DEFAULT 0 CHECK (is_sample IN (0, 1)),
    created_at      TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    CHECK (status <> 'confirmed' OR source_document IS NOT NULL)
);
CREATE UNIQUE INDEX uq_honours_rule_sets_active ON honours_rule_sets (active) WHERE active = 1;

CREATE TABLE honours_rules (
    id              INTEGER PRIMARY KEY,
    rule_set_id     INTEGER NOT NULL REFERENCES honours_rule_sets (id) ON DELETE CASCADE,
    criterion       TEXT    NOT NULL,                       -- e.g. 'cgpa', 'backlogs', 'extra_credits'
    operator        TEXT    NOT NULL CHECK (operator IN ('>=', '<=', '>', '<', '=')),
    value           TEXT    NOT NULL,
    description     TEXT    NOT NULL
);

-- ---------------------------------------------------------------- AI outputs
CREATE TABLE embeddings (
    text_hash       TEXT    NOT NULL,
    model_name      TEXT    NOT NULL,
    dim             INTEGER NOT NULL CHECK (dim > 0),
    vector          BLOB    NOT NULL,
    created_at      TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    PRIMARY KEY (text_hash, model_name)
);

CREATE TABLE alignment_runs (
    id              INTEGER PRIMARY KEY,
    version_id      INTEGER NOT NULL REFERENCES syllabus_versions (id) ON DELETE CASCADE,
    threshold_id    INTEGER NOT NULL REFERENCES similarity_thresholds (id) ON DELETE RESTRICT,
    model_name      TEXT    NOT NULL,
    status          TEXT    NOT NULL DEFAULT 'completed' CHECK (status IN ('running', 'completed', 'failed')),
    error           TEXT,
    created_by      INTEGER REFERENCES users (id) ON DELETE SET NULL,
    created_at      TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE TABLE alignments (
    id              INTEGER PRIMARY KEY,
    run_id          INTEGER NOT NULL REFERENCES alignment_runs (id) ON DELETE CASCADE,
    topic_id        INTEGER NOT NULL REFERENCES topics (id) ON DELETE CASCADE,
    target_type     TEXT    NOT NULL CHECK (target_type IN ('nptel_module', 'nptel_course')),
    target_id       INTEGER NOT NULL,
    cosine          REAL    NOT NULL CHECK (cosine BETWEEN -1.0001 AND 1.0001),
    band            TEXT    NOT NULL CHECK (band IN ('strong', 'partial', 'weak', 'none')),
    UNIQUE (run_id, topic_id, target_type, target_id)
);
CREATE INDEX idx_alignments_topic ON alignments (topic_id);

-- Faculty ground-truth labels used to evaluate thresholds (P/R/F1).
CREATE TABLE alignment_labels (
    id              INTEGER PRIMARY KEY,
    topic_id        INTEGER NOT NULL REFERENCES topics (id) ON DELETE CASCADE,
    target_type     TEXT    NOT NULL CHECK (target_type IN ('nptel_module', 'nptel_course')),
    target_id       INTEGER NOT NULL,
    label           TEXT    NOT NULL CHECK (label IN ('match', 'partial', 'no_match')),
    labelled_by     INTEGER NOT NULL REFERENCES users (id) ON DELETE RESTRICT,
    created_at      TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    UNIQUE (topic_id, target_type, target_id, labelled_by)
);

CREATE TABLE recommendation_runs (
    id              INTEGER PRIMARY KEY,
    student_id      INTEGER NOT NULL REFERENCES students (id) ON DELETE CASCADE,
    weight_set_id   INTEGER NOT NULL REFERENCES weight_sets (id) ON DELETE RESTRICT,
    threshold_id    INTEGER NOT NULL REFERENCES similarity_thresholds (id) ON DELETE RESTRICT,
    status          TEXT    NOT NULL DEFAULT 'completed' CHECK (status IN ('running', 'completed', 'failed')),
    error           TEXT,
    data_snapshot_json TEXT CHECK (data_snapshot_json IS NULL OR json_valid(data_snapshot_json)),
    created_by      INTEGER REFERENCES users (id) ON DELETE SET NULL,
    created_at      TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

-- score/confidence are heuristic (0-1 stored, shown 0-100), NOT probabilities.
CREATE TABLE recommendations (
    id                  INTEGER PRIMARY KEY,
    run_id              INTEGER NOT NULL REFERENCES recommendation_runs (id) ON DELETE CASCADE,
    nptel_course_id     INTEGER NOT NULL REFERENCES nptel_courses (id) ON DELETE CASCADE,
    rank                INTEGER,
    recommended         INTEGER NOT NULL CHECK (recommended IN (0, 1)),
    score               REAL    NOT NULL,
    confidence          REAL    CHECK (confidence IS NULL OR confidence BETWEEN 0 AND 1),
    factors_json        TEXT    NOT NULL CHECK (json_valid(factors_json)),
    uncertainty_json    TEXT    CHECK (uncertainty_json IS NULL OR json_valid(uncertainty_json)),
    UNIQUE (run_id, nptel_course_id)
);

CREATE TABLE recommendation_feedback (
    id                          INTEGER PRIMARY KEY,
    recommendation_id           INTEGER NOT NULL REFERENCES recommendations (id) ON DELETE CASCADE,
    faculty_user_id             INTEGER NOT NULL REFERENCES users (id) ON DELETE RESTRICT,
    decision                    TEXT    NOT NULL CHECK (decision IN ('accept', 'reject', 'correct')),
    corrected_nptel_course_id   INTEGER REFERENCES nptel_courses (id) ON DELETE SET NULL,
    relevance_grade             INTEGER CHECK (relevance_grade IS NULL OR relevance_grade BETWEEN 0 AND 2),
    reason                      TEXT,
    created_at                  TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    CHECK (decision <> 'correct' OR corrected_nptel_course_id IS NOT NULL)
);

CREATE TABLE explanation_ratings (
    id                  INTEGER PRIMARY KEY,
    recommendation_id   INTEGER NOT NULL REFERENCES recommendations (id) ON DELETE CASCADE,
    rated_by            INTEGER NOT NULL REFERENCES users (id) ON DELETE RESTRICT,
    rating              INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    comment             TEXT,
    created_at          TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    UNIQUE (recommendation_id, rated_by)
);
