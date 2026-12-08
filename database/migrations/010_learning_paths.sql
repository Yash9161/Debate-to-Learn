-- 010_learning_paths: stored learning-path snapshots (Phase 9).
-- A path is rebuilt from the latest recommendation run whenever asked, and kept so its
-- feasibility can be evaluated later (path-feasibility metric, P13).

CREATE TABLE learning_paths (
    id                      INTEGER PRIMARY KEY,
    student_id              INTEGER NOT NULL REFERENCES students (id) ON DELETE CASCADE,
    recommendation_run_id   INTEGER REFERENCES recommendation_runs (id) ON DELETE SET NULL,
    status                  TEXT    NOT NULL CHECK (status IN ('feasible', 'feasible_with_unknowns', 'infeasible', 'empty')),
    steps_json              TEXT    NOT NULL CHECK (json_valid(steps_json)),
    issues_json             TEXT    NOT NULL CHECK (json_valid(issues_json)),
    created_by              INTEGER REFERENCES users (id) ON DELETE SET NULL,
    created_at              TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);
CREATE INDEX idx_learning_paths_student ON learning_paths (student_id, id);
