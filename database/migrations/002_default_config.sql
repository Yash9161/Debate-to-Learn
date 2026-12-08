-- 002_default_config: operational defaults required for the app to run.
--
-- These are adjustable heuristic settings, NOT institutional facts:
--   * Similarity thresholds are marked 'uncalibrated' until evaluated against
--     faculty-labelled pairs (CLAUDE.md rule 4).
--   * The weight set is an initial default for a heuristic score (rule 6).
--   * The Honours rule set is a placeholder with NO rules and NO thresholds
--     (rule 8, open question Q-01).

INSERT INTO config_settings (key, value_json, value_type, description) VALUES
 ('recommendation.top_k',                 '5',     'int',   'Number of top recommendations shown; also K for Precision@K and NDCG@K.'),
 ('competency.min_assessments_per_topic', '1',     'int',   'Minimum topic-level assessments before a mastery value is shown; below this the UI shows "Insufficient evidence".'),
 ('competency.mastery_threshold',         '0.6',   'float', 'Heuristic default: mastery (score/max, 0-1) below this marks a topic as a gap. Adjustable; not an institutional rule.'),
 ('feedback.learning_enabled',            'false', 'bool',  'If true, validated faculty feedback may create a new weight set (only once the minimum sample size is met).'),
 ('feedback.min_sample_size',             '30',    'int',   'Minimum validated feedback records before feedback-based re-weighting is allowed.'),
 ('nptel.freshness_max_age_days',         '180',   'int',   'NPTEL records not verified within this many days are flagged as stale.'),
 ('auth.login_max_failures',              '5',     'int',   'Failed logins allowed per username/IP within the window before blocking.'),
 ('auth.login_window_minutes',            '15',    'int',   'Window for counting failed logins.'),
 ('embedding.model_name',                 '"all-MiniLM-L6-v2"', 'str', 'Sentence-transformers model used for semantic alignment.'),
 ('evaluation.min_labels_for_metrics',    '20',    'int',   'Below this number of labels, evaluation metrics are shown as "insufficient labels".');

INSERT INTO similarity_thresholds (strong, partial, weak, active, calibration, note) VALUES
 (0.70, 0.50, 0.35, 1, 'uncalibrated',
  'Initial uncalibrated default. Must be evaluated against faculty-labelled examples before results are relied on.');

INSERT INTO weight_sets (name, coverage, prereq_fit, redundancy_penalty, availability, freshness, faculty_priority, source, active, note) VALUES
 ('Initial default', 0.40, 0.20, 0.15, 0.15, 0.10, 0.00, 'default', 1,
  'Initial heuristic weights, not tuned. Scores are heuristic and are not probabilities.');

INSERT INTO honours_rule_sets (name, status, active, note) VALUES
 ('B.E. Honours eligibility (placeholder)', 'awaiting_confirmation', 1,
  'Awaiting institutional confirmation. No criteria or thresholds are configured, so eligibility cannot be determined.');
