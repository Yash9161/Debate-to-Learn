-- 007_alignment: settings and indexes for semantic alignment (Phase 6).

CREATE INDEX idx_alignment_runs_version ON alignment_runs (version_id, id);
CREATE INDEX idx_alignment_labels_pair ON alignment_labels (topic_id, target_type, target_id);

INSERT INTO config_settings (key, value_json, value_type, description) VALUES
 ('alignment.top_k_per_topic', '5', 'int',
  'Number of best-matching NPTEL modules and NPTEL courses stored per syllabus topic in each alignment run.');
