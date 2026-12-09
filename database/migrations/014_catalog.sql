-- 014_catalog: automated course-catalogue collection from official sites (Phase 15).
-- Collected records keep their source URL and collection date. Manual and CSV records
-- are never overwritten by the collector (it only fills their empty fields).

ALTER TABLE nptel_courses ADD COLUMN provider TEXT NOT NULL DEFAULT 'NPTEL';
ALTER TABLE nptel_courses ADD COLUMN description TEXT;
ALTER TABLE nptel_courses ADD COLUMN language TEXT;
-- 1 = no fixed runs: can be started any time (e.g. MIT OpenCourseWare).
ALTER TABLE nptel_courses ADD COLUMN self_paced INTEGER NOT NULL DEFAULT 0 CHECK (self_paced IN (0, 1));
-- Set only on records created or refreshed by the collector.
ALTER TABLE nptel_courses ADD COLUMN collector TEXT;
ALTER TABLE nptel_courses ADD COLUMN collected_from TEXT;
ALTER TABLE nptel_courses ADD COLUMN collected_at TEXT;
-- When the course's own page (outline, runs, description) was last read.
ALTER TABLE nptel_courses ADD COLUMN details_collected_at TEXT;
-- 1 = admin excluded this course from matching and recommendations.
ALTER TABLE nptel_courses ADD COLUMN hidden INTEGER NOT NULL DEFAULT 0 CHECK (hidden IN (0, 1));
CREATE INDEX idx_nptel_courses_provider ON nptel_courses (provider);

CREATE TABLE catalog_runs (
    id              INTEGER PRIMARY KEY,
    source          TEXT    NOT NULL,
    trigger         TEXT    NOT NULL CHECK (trigger IN ('manual', 'schedule')),
    status          TEXT    NOT NULL DEFAULT 'running' CHECK (status IN ('running', 'completed', 'partial', 'failed')),
    pages_fetched   INTEGER NOT NULL DEFAULT 0,
    courses_seen    INTEGER NOT NULL DEFAULT 0,
    courses_added   INTEGER NOT NULL DEFAULT 0,
    courses_updated INTEGER NOT NULL DEFAULT 0,
    details_fetched INTEGER NOT NULL DEFAULT 0,
    errors_json     TEXT    NOT NULL DEFAULT '[]' CHECK (json_valid(errors_json)),
    message         TEXT,
    stop_requested  INTEGER NOT NULL DEFAULT 0 CHECK (stop_requested IN (0, 1)),
    started_by      INTEGER REFERENCES users (id) ON DELETE SET NULL,
    started_at      TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    finished_at     TEXT
);
CREATE INDEX idx_catalog_runs_source ON catalog_runs (source, id);

INSERT INTO config_settings (key, value_json, value_type, description) VALUES
 ('catalog.sources_enabled', '["nptel", "ocw"]', 'json',
  'Catalogue sources the collector may use. Only sources whose robots.txt and terms allow automated collection are offered.'),
 ('catalog.refresh_days', '7', 'int',
  'While the app is running, collect again when the last completed collection of a source is older than this many days. 0 = only when an admin clicks Collect now.'),
 ('catalog.request_delay_seconds', '1.0', 'float',
  'Pause between two requests to the same site (politeness).'),
 ('catalog.details_max_age_days', '30', 'int',
  'Course detail pages (weekly outline, runs) are fetched again when older than this many days.'),
 ('catalog.max_detail_pages_per_run', '0', 'int',
  'Upper limit of course detail pages fetched per collection (0 = no limit). The rest are fetched next time.');

-- New statuses for collected records, added without overwriting values an admin may have changed.
UPDATE config_settings SET value_json = json_set(value_json, '$.self_paced', 1.0)
 WHERE key = 'recommendation.availability_scores' AND json_extract(value_json, '$.self_paced') IS NULL;
UPDATE config_settings SET value_json = json_set(value_json, '$.collected', 0.8)
 WHERE key = 'recommendation.freshness_scores' AND json_extract(value_json, '$.collected') IS NULL;
UPDATE config_settings SET description = description || ' "self_paced" = no fixed runs, can start any time.'
 WHERE key = 'recommendation.availability_scores';
UPDATE config_settings SET description = description || ' "collected" = fetched automatically from the official site within the freshness window, not checked by a person.'
 WHERE key = 'recommendation.freshness_scores';
