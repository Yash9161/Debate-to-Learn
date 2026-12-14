-- 024_v2_accept_lock: students accept a published course or ask for a change; an accepted course is locked
-- (DeepLearnEdu v2, PR 6). Only an admin can change an accepted course, and the database enforces it:
--   * an accepted row can be updated only in the same statement that records the admin in unlocked_by;
--   * a row can be inserted already accepted only when an admin creates it (the admin's replacement course).
-- The service layer checks the same rules first and logs every change with the admin's reason.

ALTER TABLE recommendations_v2 ADD COLUMN unlocked_by INTEGER REFERENCES users (id) ON DELETE SET NULL;

CREATE TRIGGER trg_rec_v2_accepted_locked
BEFORE UPDATE ON recommendations_v2
WHEN OLD.status = 'accepted'
 AND NOT (OLD.unlocked_by IS NULL
          AND NEW.unlocked_by IS NOT NULL
          AND EXISTS (SELECT 1 FROM users WHERE id = NEW.unlocked_by AND role = 'admin'))
BEGIN
    SELECT RAISE(ABORT, 'An accepted course is locked; only an administrator can change it.');
END;

CREATE TRIGGER trg_rec_v2_accepted_insert_admin_only
BEFORE INSERT ON recommendations_v2
WHEN NEW.status = 'accepted'
 AND NOT EXISTS (SELECT 1 FROM users WHERE id = NEW.created_by AND role = 'admin')
BEGIN
    SELECT RAISE(ABORT, 'Only an administrator can assign an accepted course directly.');
END;
