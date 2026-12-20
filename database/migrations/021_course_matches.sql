-- 021_course_matches: faculty describe their own courses (description, picture) and "Auto match" them to external
-- NPTEL / MIT OpenCourseWare courses (DeepLearnEdu v2, PR 3). A match is evidence for a person to keep or remove,
-- never proof of equivalence (CLAUDE.md rule 4).

ALTER TABLE courses ADD COLUMN description TEXT;
ALTER TABLE courses ADD COLUMN image_path TEXT;          -- under UPLOAD_DIR/course-images, never derived from user input

CREATE TABLE course_matches (
    id               INTEGER PRIMARY KEY,
    course_id        INTEGER NOT NULL REFERENCES courses (id) ON DELETE CASCADE,
    nptel_course_id  INTEGER NOT NULL REFERENCES nptel_courses (id) ON DELETE CASCADE,
    score            REAL    CHECK (score IS NULL OR (score >= -1 AND score <= 1)),
    text_score       REAL,
    outline_score    REAL,
    image_score      REAL,
    evidence_json    TEXT    NOT NULL DEFAULT '{}' CHECK (json_valid(evidence_json)),
    source           TEXT    NOT NULL CHECK (source IN ('auto', 'manual')),
    status           TEXT    NOT NULL DEFAULT 'suggested' CHECK (status IN ('suggested', 'kept', 'removed')),
    model_name       TEXT,
    matched_at       TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    matched_by       INTEGER REFERENCES users (id) ON DELETE SET NULL,
    decided_at       TEXT,
    decided_by       INTEGER REFERENCES users (id) ON DELETE SET NULL,
    UNIQUE (course_id, nptel_course_id)
);
CREATE INDEX ix_course_matches_course ON course_matches (course_id, status);

INSERT INTO config_settings (key, value_json, value_type, description) VALUES
 ('course_match.top_n',            '5',    'int',   'How many external courses Auto match suggests for one course.'),
 ('course_match.shortlist',        '40',   'int',   'External courses compared week by week after the first pass on titles and descriptions.'),
 ('course_match.weight_outline',   '0.6',  'float', 'Auto match: weight of the course topics against the external course''s weekly outline.'),
 ('course_match.weight_text',      '0.3',  'float', 'Auto match: weight of the course title and description against the external title and description.'),
 ('course_match.weight_image',     '0.1',  'float', 'Auto match: weight of the course picture against the external course''s pictures and title (only when a picture and the image model are available; otherwise the other weights are renormalised).'),
 ('course_match.max_image_mb',     '5',    'int',   'Largest course picture accepted, in MB.');
