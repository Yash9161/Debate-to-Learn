-- 012_feedback_compare: faculty feedback on recommendations, feedback-based weight
-- updates (gated, off by default) and curriculum version comparison (Phase 12).

-- One feedback record per faculty member per recommendation; saving again updates it.
CREATE UNIQUE INDEX uq_recommendation_feedback_faculty
    ON recommendation_feedback (recommendation_id, faculty_user_id);
ALTER TABLE recommendation_feedback ADD COLUMN updated_at TEXT;

-- For weight sets created from feedback: which recommendations were used and how the
-- weights were changed, so every learned set can be audited and reverted.
ALTER TABLE weight_sets ADD COLUMN feedback_basis_json TEXT
    CHECK (feedback_basis_json IS NULL OR json_valid(feedback_basis_json));

INSERT INTO config_settings (key, value_json, value_type, description) VALUES
 ('feedback.learning_rate', '0.5', 'float',
  'How strongly the accepted-vs-rejected difference of a factor changes its weight (multiplier = 1 + rate x difference).'),
 ('feedback.max_step', '0.2', 'float',
  'Largest relative change of any one weight in a single feedback update (0.2 = at most +/-20%).'),
 ('compare.changed_topic_ratio', '0.6', 'float',
  'Text-similarity ratio (0-1, difflib) at or above which a topic missing from one version is shown as a reworded topic of the other, instead of removed + added.');
