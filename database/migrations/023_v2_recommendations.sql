-- 023_v2_recommendations: per-subject recommendations faculty run, publish, rerun or decline (DeepLearnEdu v2, PR 5).
-- One row per proposal round; older rounds are kept as 'superseded' so the history of every student is visible.

CREATE TABLE recommendations_v2 (
    id                INTEGER PRIMARY KEY,
    student_id        INTEGER NOT NULL REFERENCES students (id) ON DELETE CASCADE,
    course_id         INTEGER NOT NULL REFERENCES courses (id) ON DELETE CASCADE,          -- the subject
    nptel_course_id   INTEGER NOT NULL REFERENCES nptel_courses (id) ON DELETE CASCADE,    -- the recommended course
    round             INTEGER NOT NULL DEFAULT 1 CHECK (round >= 1),
    score             REAL    CHECK (score IS NULL OR (score >= 0 AND score <= 1)),
    confidence        INTEGER NOT NULL CHECK (confidence BETWEEN 0 AND 100),
    features_json     TEXT    NOT NULL CHECK (json_valid(features_json)),
    evidence_json     TEXT    NOT NULL DEFAULT '{}' CHECK (json_valid(evidence_json)),
    alternatives_json TEXT    NOT NULL DEFAULT '[]' CHECK (json_valid(alternatives_json)),
    status            TEXT    NOT NULL DEFAULT 'proposed'
                              CHECK (status IN ('proposed', 'published', 'accepted', 'change_requested', 'declined', 'superseded')),
    reason            TEXT,                                   -- the student's or faculty member's reason, when given
    created_by        INTEGER REFERENCES users (id) ON DELETE SET NULL,
    created_at        TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    published_at      TEXT,
    decided_at        TEXT
);
CREATE INDEX ix_rec_v2_course ON recommendations_v2 (course_id, status);
CREATE INDEX ix_rec_v2_student ON recommendations_v2 (student_id, course_id);
-- At most one open recommendation per student and subject (older rounds become 'superseded' or keep their outcome).
CREATE UNIQUE INDEX uq_rec_v2_open ON recommendations_v2 (student_id, course_id)
    WHERE status IN ('proposed', 'published', 'accepted');

CREATE TABLE recommendation_events (
    id                 INTEGER PRIMARY KEY,
    recommendation_id  INTEGER NOT NULL REFERENCES recommendations_v2 (id) ON DELETE CASCADE,
    event              TEXT    NOT NULL CHECK (event IN ('proposed', 'published', 'declined', 'superseded', 'accepted',
                                                         'change_requested', 'admin_changed')),
    actor_id           INTEGER REFERENCES users (id) ON DELETE SET NULL,
    reason             TEXT,
    created_at         TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);
CREATE INDEX ix_rec_events_rec ON recommendation_events (recommendation_id);
