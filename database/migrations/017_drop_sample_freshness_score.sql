-- 017: the "sample" entry of the freshness-score setting belonged to the removed sample data and is no longer used.
UPDATE config_settings
   SET value_json = json_remove(value_json, '$.sample')
 WHERE key = 'recommendation.freshness_scores' AND json_extract(value_json, '$.sample') IS NOT NULL;
