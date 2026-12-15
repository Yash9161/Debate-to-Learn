-- 026_vtu_minor_degree_rules: Minor Degree eligibility is applied automatically from VTU's published rules
-- (asked for by Yash on 2026-12-15: "auto mode, no manual criteria to fill").
--
-- Sources (official, Visvesvaraya Technological University, vtu.ac.in):
--   [1] "VTU Regulations Governing the Award of 'Minor' at B.E./B.Tech. Degree Programs" (2022)
--       https://vtu.ac.in/wp-content/uploads/2022/07/notification-Minor-Regulations.pdf
--       3.1 no active backlogs up to the 3rd semester at registration; 3.2 CGPA >= 5.0 up to the 3rd semester at
--       registration and through completion; 3.3 CGPA >= 5.0 and no backlogs to keep the registration active;
--       5.2 18 additional credits, earned in the 4th to 8th semesters only.
--   [2] VTU "Frequently Asked Questions - Minor degree program" (Dec 2023)
--       https://vtu.ac.in/wp-content/uploads/2023/12/FAQ-for-minor-degree-program.pdf
--       registration opens after the 3rd-semester results; courses from the 4th semester; CGPA >= 5.0.
--   [3] VTU "Regulations 2022" for B.E./B.Tech. (2022 scheme), clauses 6.1 / 6.2 (grade table) and 7.3 (minor)
--       https://vtu.ac.in/wp-content/uploads/2023/05/Regulations-Clr-BE-BTECH-2022-611-02052023.pdf
--
-- What this migration does (no existing record is deleted or overwritten):
--   1. Adds the VTU 10-point grade scale from [3] as a confirmed scale (only if no scale has that name).
--   2. Gives that scale to students that have no grade scale yet (students with a scale keep theirs).
--   3. Adds a confirmed rule set with the three registration criteria from [1]/[2] and makes it the active set.
--      Earlier rule sets are kept; they are only made inactive.

-- 1. VTU grade scale (2022 scheme). Points are added while the scale is not yet confirmed, then it is confirmed
--    (confirmed scales are frozen by trg_grade_points_frozen_*).
INSERT OR IGNORE INTO grade_scales (name, status, source_document)
VALUES ('VTU 10-point grade scale (B.E./B.Tech. 2022 scheme)', 'awaiting_confirmation',
        'VTU Regulations 2022 (B.E./B.Tech.), clauses 6.1-6.3: https://vtu.ac.in/wp-content/uploads/2023/05/Regulations-Clr-BE-BTECH-2022-611-02052023.pdf');

INSERT INTO grade_points (scale_id, grade, points, counts_as_pass)
SELECT gs.id, v.grade, v.points, v.pass
FROM grade_scales gs,
     (SELECT 'O' AS grade, 10.0 AS points, 1 AS pass UNION ALL SELECT 'A+', 9.0, 1 UNION ALL SELECT 'A', 8.0, 1
      UNION ALL SELECT 'B+', 7.0, 1 UNION ALL SELECT 'B', 6.0, 1 UNION ALL SELECT 'C', 5.0, 1
      UNION ALL SELECT 'P', 4.0, 1 UNION ALL SELECT 'F', 0.0, 0) v
WHERE gs.name = 'VTU 10-point grade scale (B.E./B.Tech. 2022 scheme)'
  AND gs.status = 'awaiting_confirmation'
  AND NOT EXISTS (SELECT 1 FROM grade_points gp WHERE gp.scale_id = gs.id);

UPDATE grade_scales SET status = 'confirmed'
WHERE name = 'VTU 10-point grade scale (B.E./B.Tech. 2022 scheme)' AND status = 'awaiting_confirmation';

-- 2. Students without a grade scale get the VTU scale.
UPDATE students
SET grade_scale_id = (SELECT id FROM grade_scales WHERE name = 'VTU 10-point grade scale (B.E./B.Tech. 2022 scheme)')
WHERE grade_scale_id IS NULL;

-- 3. VTU Minor Degree rule set (automatic).
INSERT INTO minor_degree_rule_sets (name, status, source_document, effective_from, active, note)
VALUES ('VTU Minor Degree eligibility (automatic)', 'awaiting_confirmation',
        'VTU Regulations Governing the Award of ''Minor'' at B.E./B.Tech. Degree Programs (2022), clauses 3.1-3.3 and 5.2; VTU Minor degree FAQ (2023)',
        '2022-07-01', 0,
        'Applied automatically from VTU''s published rules. Award also needs 18 additional credits earned in the 4th to 8th semesters through University-approved courses; Honours and Minor cannot be taken together. Sources: https://vtu.ac.in/wp-content/uploads/2022/07/notification-Minor-Regulations.pdf https://vtu.ac.in/wp-content/uploads/2023/12/FAQ-for-minor-degree-program.pdf');

INSERT INTO minor_degree_rules (rule_set_id, criterion, operator, value, description)
SELECT id, 'current_semester', '>=', '4',
       'Registration opens after the 3rd-semester results; Minor courses are taken from the 4th semester (VTU Minor regulations 5.2, FAQ).'
FROM minor_degree_rule_sets WHERE name = 'VTU Minor Degree eligibility (automatic)' AND status = 'awaiting_confirmation';

INSERT INTO minor_degree_rules (rule_set_id, criterion, operator, value, description)
SELECT id, 'cgpa', '>=', '5.0',
       'CGPA of at least 5.0 at registration and kept through completion (VTU Minor regulations 3.2, 3.3).'
FROM minor_degree_rule_sets WHERE name = 'VTU Minor Degree eligibility (automatic)' AND status = 'awaiting_confirmation';

INSERT INTO minor_degree_rules (rule_set_id, criterion, operator, value, description)
SELECT id, 'backlogs', '=', '0',
       'No active backlogs at registration or while the Minor registration is active (VTU Minor regulations 3.1, 3.3).'
FROM minor_degree_rule_sets WHERE name = 'VTU Minor Degree eligibility (automatic)' AND status = 'awaiting_confirmation';

UPDATE minor_degree_rule_sets SET status = 'confirmed'
WHERE name = 'VTU Minor Degree eligibility (automatic)' AND status = 'awaiting_confirmation';

UPDATE minor_degree_rule_sets SET active = 0 WHERE active = 1;
UPDATE minor_degree_rule_sets SET active = 1
WHERE id = (SELECT MAX(id) FROM minor_degree_rule_sets WHERE name = 'VTU Minor Degree eligibility (automatic)' AND status = 'confirmed');
