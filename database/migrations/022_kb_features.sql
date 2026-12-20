-- 022_kb_features: knowledge-base edges and the six "why this course" features per student x subject x external
-- course (DeepLearnEdu v2, PR 4). Everything is computed from stored data and can be rebuilt at any time.

-- Typed edges of the knowledge base, read by NetworkX. Rebuilt per subject course by "Compute features".
CREATE TABLE kb_edges (
    id          INTEGER PRIMARY KEY,
    course_id   INTEGER NOT NULL REFERENCES courses (id) ON DELETE CASCADE,   -- the subject the edge was built for
    src_type    TEXT    NOT NULL CHECK (src_type IN ('student', 'course', 'topic', 'nptel_module', 'nptel_course')),
    src_id      INTEGER NOT NULL,
    rel         TEXT    NOT NULL CHECK (rel IN ('HAS_TOPIC', 'HAS_GAP', 'COVERED_BY', 'PART_OF', 'MATCHES')),
    dst_type    TEXT    NOT NULL CHECK (dst_type IN ('student', 'course', 'topic', 'nptel_module', 'nptel_course')),
    dst_id      INTEGER NOT NULL,
    weight      REAL,
    built_at    TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    UNIQUE (course_id, src_type, src_id, rel, dst_type, dst_id)
);
CREATE INDEX ix_kb_edges_src ON kb_edges (course_id, src_type, src_id);

-- One row per student, subject and candidate external course. features_json holds the six features (0..1 or null
-- when the data needed for that feature does not exist); score is the day-one weighted mean of the present ones.
CREATE TABLE student_course_features (
    id               INTEGER PRIMARY KEY,
    student_id       INTEGER NOT NULL REFERENCES students (id) ON DELETE CASCADE,
    course_id        INTEGER NOT NULL REFERENCES courses (id) ON DELETE CASCADE,
    nptel_course_id  INTEGER NOT NULL REFERENCES nptel_courses (id) ON DELETE CASCADE,
    features_json    TEXT    NOT NULL CHECK (json_valid(features_json)),
    evidence_json    TEXT    NOT NULL DEFAULT '{}' CHECK (json_valid(evidence_json)),
    score            REAL    CHECK (score IS NULL OR (score >= 0 AND score <= 1)),
    completeness     REAL    NOT NULL CHECK (completeness >= 0 AND completeness <= 1),
    rank             INTEGER,
    computed_at      TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    computed_by      INTEGER REFERENCES users (id) ON DELETE SET NULL,
    UNIQUE (student_id, course_id, nptel_course_id)
);
CREATE INDEX ix_scf_course ON student_course_features (course_id, student_id, rank);

INSERT INTO config_settings (key, value_json, value_type, description) VALUES
 ('v2.weight.topic_match',      '0.20', 'float', 'Day-one ranking: weight of how well the external course matches the subject (Auto match score).'),
 ('v2.weight.gap_coverage',     '0.30', 'float', 'Day-one ranking: weight of how much of the student''s weak topics the course''s weeks cover.'),
 ('v2.weight.prereq_readiness', '0.15', 'float', 'Day-one ranking: weight of whether the student meets the course''s recorded prerequisites.'),
 ('v2.weight.video_match',      '0.10', 'float', 'Day-one ranking: weight of the intro-video match with the student''s weak topics.'),
 ('v2.weight.trend_urgency',    '0.10', 'float', 'Day-one ranking: weight of falling scores in the weak topics the course covers.'),
 ('v2.weight.faculty_priority', '0.15', 'float', 'Day-one ranking: weight of topics the faculty member flagged as a priority.'),
 ('v2.cover_threshold',         '0.45', 'float', 'A week covers a topic when their text similarity is at least this (for gap coverage and the knowledge-base edges). Heuristic, uncalibrated.');
