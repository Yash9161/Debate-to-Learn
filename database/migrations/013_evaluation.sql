-- 013_evaluation: explanation-quality ratings and the evaluation report (Phase 13).

-- One rating per user per recommendation; rating again updates it.
CREATE UNIQUE INDEX uq_explanation_ratings_user ON explanation_ratings (recommendation_id, rated_by);
ALTER TABLE explanation_ratings ADD COLUMN updated_at TEXT;

INSERT INTO config_settings (key, value_json, value_type, description) VALUES
 ('evaluation.min_samples_for_report', '10', 'int',
  'Below this many judged items / ratings / rater pairs, a metric in the evaluation report is withheld as "insufficient data" (counts are still shown).');
