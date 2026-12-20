-- 025_v2_ranker: learned ranking from real student decisions (DeepLearnEdu v2, PR 7).
-- A LightGBM LambdaRank model is trained on accepted (1) and change-requested (0) recommendations, using the same six
-- features as the day-one score. It is used only once enough real decisions exist; until then ranking keeps the fixed
-- weights and the app says so. The model text is kept in the database, so there is no extra file to copy.

CREATE TABLE ranker_models (
    id              INTEGER PRIMARY KEY,
    status          TEXT    NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'retired')),
    algorithm       TEXT    NOT NULL,                          -- e.g. 'lightgbm 4.7.0 LGBMRanker lambdarank'
    features_json   TEXT    NOT NULL CHECK (json_valid(features_json)),
    model_text      TEXT    NOT NULL,
    n_decisions     INTEGER NOT NULL CHECK (n_decisions >= 0),
    n_accepted      INTEGER NOT NULL CHECK (n_accepted >= 0),
    n_changed       INTEGER NOT NULL CHECK (n_changed >= 0),
    n_groups        INTEGER NOT NULL CHECK (n_groups >= 0),
    metrics_json    TEXT    NOT NULL DEFAULT '{}' CHECK (json_valid(metrics_json)),
    trained_by      INTEGER REFERENCES users (id) ON DELETE SET NULL,
    trained_at      TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);
CREATE UNIQUE INDEX uq_ranker_active ON ranker_models (status) WHERE status = 'active';

INSERT INTO config_settings (key, value_json, value_type, description) VALUES
 ('v2.ranker.min_decisions', '30', 'int', 'Learned ranking starts only after this many real student decisions (accepted or change requested), with both kinds present.'),
 ('v2.ranker.min_groups',    '5',  'int', 'Learned ranking also needs this many student-subject pairs with more than one decided course (LambdaRank learns from comparisons).');
