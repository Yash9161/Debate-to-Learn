-- 020_minor_degree: the B.E. Honours module is replaced by the Minor Degree module (decided by Yash, 2026-12-14).
-- Existing rule sets and rules are kept: the tables are renamed (foreign keys follow), and the protection
-- triggers and index are recreated under the new names with the new wording. Older activity-log entries keep
-- their original action names (history is not rewritten).

DROP TRIGGER IF EXISTS trg_honours_rules_frozen_ins;
DROP TRIGGER IF EXISTS trg_honours_rules_frozen_upd;
DROP TRIGGER IF EXISTS trg_honours_rules_frozen_del;
DROP TRIGGER IF EXISTS trg_honours_sets_no_unconfirm;
DROP INDEX IF EXISTS uq_honours_rule_sets_active;

ALTER TABLE honours_rule_sets RENAME TO minor_degree_rule_sets;
ALTER TABLE honours_rules RENAME TO minor_degree_rules;

CREATE UNIQUE INDEX uq_minor_degree_rule_sets_active ON minor_degree_rule_sets (active) WHERE active = 1;

CREATE TRIGGER trg_minor_degree_rules_frozen_ins BEFORE INSERT ON minor_degree_rules
WHEN (SELECT status FROM minor_degree_rule_sets WHERE id = NEW.rule_set_id) IN ('confirmed', 'retired')
BEGIN SELECT RAISE(ABORT, 'Rules of a confirmed or retired Minor Degree rule set cannot be changed'); END;

CREATE TRIGGER trg_minor_degree_rules_frozen_upd BEFORE UPDATE ON minor_degree_rules
WHEN (SELECT status FROM minor_degree_rule_sets WHERE id = OLD.rule_set_id) IN ('confirmed', 'retired')
BEGIN SELECT RAISE(ABORT, 'Rules of a confirmed or retired Minor Degree rule set cannot be changed'); END;

CREATE TRIGGER trg_minor_degree_rules_frozen_del BEFORE DELETE ON minor_degree_rules
WHEN (SELECT status FROM minor_degree_rule_sets WHERE id = OLD.rule_set_id) IN ('confirmed', 'retired')
BEGIN SELECT RAISE(ABORT, 'Rules of a confirmed or retired Minor Degree rule set cannot be changed'); END;

CREATE TRIGGER trg_minor_degree_sets_no_unconfirm BEFORE UPDATE OF status ON minor_degree_rule_sets
WHEN OLD.status = 'confirmed' AND NEW.status = 'awaiting_confirmation'
BEGIN SELECT RAISE(ABORT, 'A confirmed Minor Degree rule set cannot go back to awaiting confirmation; create a new set'); END;

-- Only the untouched placeholder is renamed; rule sets people entered keep their names.
UPDATE minor_degree_rule_sets SET name = 'Minor Degree eligibility (placeholder)'
WHERE name = 'B.E. Honours eligibility (placeholder)' AND status = 'awaiting_confirmation';
