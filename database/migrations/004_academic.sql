-- 004_academic: integrity rules for academic records and forced password change.

-- Set when an admin sets/generates a password; cleared when the user changes it.
ALTER TABLE users ADD COLUMN must_change_password INTEGER NOT NULL DEFAULT 0
    CHECK (must_change_password IN (0, 1));

CREATE INDEX idx_enrolments_student ON enrolments (student_id);
CREATE INDEX idx_faculty_courses_course ON faculty_courses (course_id);

-- Profiles must match the account role.
CREATE TRIGGER trg_faculty_role_check BEFORE INSERT ON faculty
WHEN (SELECT role FROM users WHERE id = NEW.user_id) IS NOT 'faculty'
BEGIN
    SELECT RAISE(ABORT, 'A faculty profile requires a user with role faculty');
END;

CREATE TRIGGER trg_students_role_check BEFORE INSERT ON students
WHEN (SELECT role FROM users WHERE id = NEW.user_id) IS NOT 'student'
BEGIN
    SELECT RAISE(ABORT, 'A student profile requires a user with role student');
END;

CREATE TRIGGER trg_users_role_change_with_profile BEFORE UPDATE OF role ON users
WHEN NEW.role <> OLD.role
     AND (EXISTS (SELECT 1 FROM faculty WHERE user_id = OLD.id)
          OR EXISTS (SELECT 1 FROM students WHERE user_id = OLD.id))
BEGIN
    SELECT RAISE(ABORT, 'Cannot change the role of a user who has a faculty or student profile');
END;

-- A grade must exist in the student's grade scale.
CREATE TRIGGER trg_enrolments_grade_in_scale_ins BEFORE INSERT ON enrolments
WHEN NEW.grade IS NOT NULL AND NOT EXISTS (
    SELECT 1 FROM grade_points gp JOIN students s ON s.grade_scale_id = gp.scale_id
    WHERE s.id = NEW.student_id AND gp.grade = NEW.grade)
BEGIN
    SELECT RAISE(ABORT, 'Grade is not defined in the student''s grade scale');
END;

CREATE TRIGGER trg_enrolments_grade_in_scale_upd BEFORE UPDATE OF grade ON enrolments
WHEN NEW.grade IS NOT NULL AND NOT EXISTS (
    SELECT 1 FROM grade_points gp JOIN students s ON s.grade_scale_id = gp.scale_id
    WHERE s.id = NEW.student_id AND gp.grade = NEW.grade)
BEGIN
    SELECT RAISE(ABORT, 'Grade is not defined in the student''s grade scale');
END;

-- A confirmed grade scale is frozen (grades already awarded depend on it).
CREATE TRIGGER trg_grade_points_frozen_ins BEFORE INSERT ON grade_points
WHEN (SELECT status FROM grade_scales WHERE id = NEW.scale_id) = 'confirmed'
BEGIN
    SELECT RAISE(ABORT, 'Grade points of a confirmed grade scale cannot be changed');
END;
CREATE TRIGGER trg_grade_points_frozen_upd BEFORE UPDATE ON grade_points
WHEN (SELECT status FROM grade_scales WHERE id = OLD.scale_id) = 'confirmed'
BEGIN
    SELECT RAISE(ABORT, 'Grade points of a confirmed grade scale cannot be changed');
END;
CREATE TRIGGER trg_grade_points_frozen_del BEFORE DELETE ON grade_points
WHEN (SELECT status FROM grade_scales WHERE id = OLD.scale_id) = 'confirmed'
     AND (SELECT is_sample FROM grade_scales WHERE id = OLD.scale_id) = 0
BEGIN
    SELECT RAISE(ABORT, 'Grade points of a confirmed grade scale cannot be changed');
END;

INSERT INTO config_settings (key, value_json, value_type, description) VALUES
 ('import.max_rows', '5000', 'int', 'Maximum data rows accepted in one CSV import file.');
