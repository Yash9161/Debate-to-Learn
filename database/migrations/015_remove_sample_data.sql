-- 015: remove all SAMPLE data and everything built from it.
--
-- Deletes every row flagged is_sample = 1, the rows that only exist because of them (syllabus versions of
-- sample courses, matches, recommendations, learning paths, scores, labels, ratings, feedback), the sample
-- users, and the activity-log and sign-in-attempt rows those users produced. Real data is kept: collected
-- NPTEL / MIT OCW courses and their modules and runs, the collector's run history (only its "started by"
-- link becomes empty), settings, and the placeholder Honours rule set.
--
-- The delete-protection triggers on approved syllabi, grade points and Honours rules are dropped for the
-- deletion and recreated below WITHOUT the is_sample exception (immutability now applies to every row).
-- On a database without sample rows this only recreates the triggers. Rows that stay but were attributed to a
-- sample user (settings, thresholds, weights, catalogue runs) keep their data and lose only that link
-- (ON DELETE SET NULL).

CREATE TEMP TABLE _sample_removed AS SELECT
  (SELECT COUNT(*) FROM users WHERE is_sample = 1)               AS users,
  (SELECT COUNT(*) FROM students WHERE is_sample = 1)            AS students,
  (SELECT COUNT(*) FROM faculty WHERE is_sample = 1)             AS faculty,
  (SELECT COUNT(*) FROM courses WHERE is_sample = 1)             AS courses,
  (SELECT COUNT(*) FROM syllabus_versions WHERE is_sample = 1
      OR course_id IN (SELECT id FROM courses WHERE is_sample = 1)) AS syllabus_versions,
  (SELECT COUNT(*) FROM nptel_courses WHERE is_sample = 1)       AS nptel_courses,
  (SELECT COUNT(*) FROM activity_log
      WHERE user_id IN (SELECT id FROM users WHERE is_sample = 1)) AS activity_rows;

DROP TRIGGER IF EXISTS trg_syllabus_versions_no_delete_approved;
DROP TRIGGER IF EXISTS trg_topics_no_delete_approved;
DROP TRIGGER IF EXISTS trg_outcomes_no_delete_approved;
DROP TRIGGER IF EXISTS trg_grade_points_frozen_del;
DROP TRIGGER IF EXISTS trg_honours_rules_frozen_del;

-- 1. what sample users did (these rows would otherwise block deleting the user)
DELETE FROM activity_log WHERE user_id IN (SELECT id FROM users WHERE is_sample = 1);
DELETE FROM activity_log WHERE action IN ('seed_sample_data', 'remove_sample_data');
DELETE FROM login_attempts WHERE username IN (SELECT username FROM users WHERE is_sample = 1);
DELETE FROM explanation_ratings WHERE rated_by IN (SELECT id FROM users WHERE is_sample = 1);
DELETE FROM recommendation_feedback WHERE faculty_user_id IN (SELECT id FROM users WHERE is_sample = 1);
DELETE FROM alignment_labels WHERE labelled_by IN (SELECT id FROM users WHERE is_sample = 1);

-- 2. people; enrolments, runs, recommendations, paths and scores of a student go with them (ON DELETE CASCADE)
DELETE FROM students WHERE is_sample = 1 OR user_id IN (SELECT id FROM users WHERE is_sample = 1);
DELETE FROM faculty WHERE is_sample = 1 OR user_id IN (SELECT id FROM users WHERE is_sample = 1);

-- 3. syllabus versions of sample courses (also ones a person created from a sample version), newest first:
--    a version cannot be deleted while another version names it as parent, so delete leaves repeatedly.
DELETE FROM syllabus_versions
 WHERE (is_sample = 1 OR course_id IN (SELECT id FROM courses WHERE is_sample = 1))
   AND id NOT IN (SELECT parent_version_id FROM syllabus_versions WHERE parent_version_id IS NOT NULL);
DELETE FROM syllabus_versions
 WHERE (is_sample = 1 OR course_id IN (SELECT id FROM courses WHERE is_sample = 1))
   AND id NOT IN (SELECT parent_version_id FROM syllabus_versions WHERE parent_version_id IS NOT NULL);
DELETE FROM syllabus_versions
 WHERE (is_sample = 1 OR course_id IN (SELECT id FROM courses WHERE is_sample = 1))
   AND id NOT IN (SELECT parent_version_id FROM syllabus_versions WHERE parent_version_id IS NOT NULL);
DELETE FROM syllabus_versions
 WHERE (is_sample = 1 OR course_id IN (SELECT id FROM courses WHERE is_sample = 1))
   AND id NOT IN (SELECT parent_version_id FROM syllabus_versions WHERE parent_version_id IS NOT NULL);
DELETE FROM syllabus_versions
 WHERE (is_sample = 1 OR course_id IN (SELECT id FROM courses WHERE is_sample = 1))
   AND id NOT IN (SELECT parent_version_id FROM syllabus_versions WHERE parent_version_id IS NOT NULL);
DELETE FROM syllabus_versions
 WHERE (is_sample = 1 OR course_id IN (SELECT id FROM courses WHERE is_sample = 1))
   AND id NOT IN (SELECT parent_version_id FROM syllabus_versions WHERE parent_version_id IS NOT NULL);

-- 4. academic structure, in dependency order (a failing RESTRICT here means a real record still depends on a
--    sample one; the whole migration is then rolled back and nothing changes)
DELETE FROM enrolments WHERE is_sample = 1;
DELETE FROM topic_evidence WHERE is_sample = 1;
DELETE FROM courses WHERE is_sample = 1;
DELETE FROM programs WHERE is_sample = 1;
DELETE FROM academic_periods WHERE is_sample = 1;
DELETE FROM departments WHERE is_sample = 1;
DELETE FROM grade_scales WHERE is_sample = 1;
DELETE FROM honours_rule_sets WHERE is_sample = 1;
DELETE FROM prerequisite_edges WHERE is_sample = 1;

-- 5. stand-in NPTEL courses (modules, runs, recommendations and prerequisite edges follow)
DELETE FROM nptel_courses WHERE is_sample = 1;

-- 6. sample accounts
DELETE FROM users WHERE is_sample = 1;

-- 7. protection triggers again, now for every row
CREATE TRIGGER trg_syllabus_versions_no_delete_approved BEFORE DELETE ON syllabus_versions
WHEN OLD.status = 'approved'
BEGIN SELECT RAISE(ABORT, 'Approved syllabus versions cannot be deleted'); END;

CREATE TRIGGER trg_topics_no_delete_approved BEFORE DELETE ON topics
WHEN (SELECT status FROM syllabus_versions WHERE id = OLD.version_id) = 'approved'
BEGIN SELECT RAISE(ABORT, 'Topics of an approved syllabus version cannot be deleted'); END;

CREATE TRIGGER trg_outcomes_no_delete_approved BEFORE DELETE ON learning_outcomes
WHEN (SELECT status FROM syllabus_versions WHERE id = OLD.version_id) = 'approved'
BEGIN SELECT RAISE(ABORT, 'Outcomes of an approved syllabus version cannot be deleted'); END;

CREATE TRIGGER trg_grade_points_frozen_del BEFORE DELETE ON grade_points
WHEN (SELECT status FROM grade_scales WHERE id = OLD.scale_id) = 'confirmed'
BEGIN SELECT RAISE(ABORT, 'Grade points of a confirmed grade scale cannot be changed'); END;

CREATE TRIGGER trg_honours_rules_frozen_del BEFORE DELETE ON honours_rules
WHEN (SELECT status FROM honours_rule_sets WHERE id = OLD.rule_set_id) IN ('confirmed', 'retired')
BEGIN SELECT RAISE(ABORT, 'Rules of a confirmed or retired Honours rule set cannot be changed'); END;

-- 8. one audit entry, only when something was removed
INSERT INTO activity_log (user_id, action, entity_type, details_json)
SELECT NULL, 'sample_data_removed', NULL,
       json_object('users', users, 'students', students, 'faculty', faculty, 'courses', courses,
                   'syllabus_versions', syllabus_versions, 'nptel_courses', nptel_courses,
                   'activity_rows_removed', activity_rows)
  FROM _sample_removed
 WHERE users + students + faculty + courses + syllabus_versions + nptel_courses > 0;
DROP TABLE _sample_removed;
