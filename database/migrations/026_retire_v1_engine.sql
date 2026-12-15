-- 026_retire_v1_engine: the v1 recommendation engine, v1 feedback learning and the LightGBM learned ranker are removed
-- from the app (master plan, phase A). The v2 six-factor engine (recommendations_v2) is the only engine.
--
-- No record is deleted: every v1 table is renamed legacy_* and kept read-only by convention (nothing in the app writes
-- to it any more). SQLite updates the foreign keys between these tables on rename, so the history stays consistent.
-- Only the settings that nothing reads any more are removed.

ALTER TABLE recommendation_runs      RENAME TO legacy_recommendation_runs;
ALTER TABLE recommendations          RENAME TO legacy_recommendations;
ALTER TABLE recommendation_feedback  RENAME TO legacy_recommendation_feedback;
ALTER TABLE explanation_ratings      RENAME TO legacy_explanation_ratings;
ALTER TABLE learning_paths           RENAME TO legacy_learning_paths;
ALTER TABLE weight_sets              RENAME TO legacy_weight_sets;
ALTER TABLE ranker_models            RENAME TO legacy_ranker_models;

DELETE FROM config_settings WHERE key IN (
    'recommendation.top_k', 'recommendation.availability_scores', 'recommendation.freshness_scores',
    'recommendation.missing_prerequisite_value',
    'feedback.learning_enabled', 'feedback.min_sample_size', 'feedback.learning_rate', 'feedback.max_step',
    'v2.ranker.min_decisions', 'v2.ranker.min_groups'
);
