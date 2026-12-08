-- 011_honours: lock confirmed Honours rule sets (Phase 10).
-- Rules are entered by an admin from the institution's official document; none are seeded.

CREATE TRIGGER trg_honours_rules_frozen_ins BEFORE INSERT ON honours_rules
WHEN (SELECT status FROM honours_rule_sets WHERE id = NEW.rule_set_id) IN ('confirmed', 'retired')
BEGIN
    SELECT RAISE(ABORT, 'Rules of a confirmed or retired Honours rule set cannot be changed');
END;
CREATE TRIGGER trg_honours_rules_frozen_upd BEFORE UPDATE ON honours_rules
WHEN (SELECT status FROM honours_rule_sets WHERE id = OLD.rule_set_id) IN ('confirmed', 'retired')
BEGIN
    SELECT RAISE(ABORT, 'Rules of a confirmed or retired Honours rule set cannot be changed');
END;
CREATE TRIGGER trg_honours_rules_frozen_del BEFORE DELETE ON honours_rules
WHEN (SELECT status FROM honours_rule_sets WHERE id = OLD.rule_set_id) IN ('confirmed', 'retired')
     AND (SELECT is_sample FROM honours_rule_sets WHERE id = OLD.rule_set_id) = 0
BEGIN
    SELECT RAISE(ABORT, 'Rules of a confirmed or retired Honours rule set cannot be changed');
END;
CREATE TRIGGER trg_honours_sets_no_unconfirm BEFORE UPDATE OF status ON honours_rule_sets
WHEN OLD.status = 'confirmed' AND NEW.status = 'awaiting_confirmation'
BEGIN
    SELECT RAISE(ABORT, 'A confirmed Honours rule set cannot go back to awaiting confirmation; create a new set');
END;
