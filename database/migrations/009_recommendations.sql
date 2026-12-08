-- 009_recommendations: factor settings for the heuristic recommendation score (Phase 8).
-- All values are adjustable heuristics, not institutional rules.

CREATE INDEX idx_recommendation_runs_student ON recommendation_runs (student_id, id);
CREATE INDEX idx_recommendations_run ON recommendations (run_id, rank);

INSERT INTO config_settings (key, value_json, value_type, description) VALUES
 ('recommendation.availability_scores', '{"upcoming": 1.0, "running": 0.7, "ended": 0.2, "unknown": 0.5}', 'json',
  'Availability factor (0-1) by run status. "unknown" = no run dates recorded (also flagged as uncertain).'),
 ('recommendation.freshness_scores', '{"verified": 1.0, "stale": 0.5, "unverified": 0.3, "sample": 0.3}', 'json',
  'Data-freshness factor (0-1) by NPTEL verification status.'),
 ('recommendation.missing_prerequisite_value', '0.5', 'float',
  'Prerequisite-fit value used when a prerequisite cannot be judged or no prerequisite data exists (flagged as uncertain; never guessed).');
