"""CGPA formula tests against hand-computed values."""
from backend.services.cgpa import Attempt, compute

PASS = 1
FAIL = 0


def a(course, credits, period, order, grade, points, passed, attempt=1):
    return Attempt(course_id=course, course_code=f"C{course}", credits=credits, period_code=period,
                   period_order=order, attempt_no=attempt, grade=grade, points=points, counts_as_pass=passed)


def test_no_attempts():
    r = compute([])
    assert r["cgpa"] is None and r["cgpa_reason"] and r["credits_earned"] == 0 and r["backlogs"] == []


def test_ungraded_only():
    r = compute([a(1, 4, "P1", 0, None, None, None)])
    assert r["cgpa"] is None and r["courses_cleared"] == 0


def test_credit_weighted_average():
    # (4*8 + 3*6) / 7 = 50/7 = 7.142857 -> 7.14
    r = compute([a(1, 4, "P1", 0, "A", 8, PASS), a(2, 3, "P1", 0, "B", 6, PASS)])
    assert r["cgpa"] == 7.14 and r["credits_earned"] == 7 and r["courses_cleared"] == 2


def test_failed_course_is_backlog_and_excluded():
    # Only course 1 counts: 4*9/4 = 9.0
    r = compute([a(1, 4, "P1", 0, "A+", 9, PASS), a(2, 3, "P1", 0, "F", 0, FAIL)])
    assert r["cgpa"] == 9.0
    assert [b["course_code"] for b in r["backlogs"]] == ["C2"]


def test_cleared_on_retake_uses_latest_attempt():
    # Course 2 failed in P1, passed with B(6) in P2: (4*9 + 3*6)/7 = 54/7 = 7.714 -> 7.71
    r = compute([a(1, 4, "P1", 0, "A+", 9, PASS), a(2, 3, "P1", 0, "F", 0, FAIL),
                 a(2, 3, "P2", 1, "B", 6, PASS, attempt=2)])
    assert r["cgpa"] == 7.71 and r["backlogs"] == [] and r["courses_cleared"] == 2


def test_latest_graded_attempt_counts():
    # Default formula: only the latest graded attempt of a course counts.
    r = compute([a(1, 4, "P1", 0, "B", 6, PASS), a(1, 4, "P2", 1, "A", 8, PASS, attempt=2)])
    assert r["cgpa"] == 8.0 and r["credits_earned"] == 4


def test_zero_credit_courses_do_not_affect_cgpa():
    r = compute([a(1, 0, "P1", 0, "O", 10, PASS), a(2, 2, "P1", 0, "C", 5, PASS)])
    assert r["cgpa"] == 5.0 and r["credits_earned"] == 2


def test_only_zero_credit_courses():
    r = compute([a(1, 0, "P1", 0, "O", 10, PASS)])
    assert r["cgpa"] is None


def test_grade_missing_from_scale_is_reported():
    r = compute([a(1, 4, "P1", 0, "Z", None, None), a(2, 4, "P1", 0, "A", 8, PASS)])
    assert r["unknown_grades"] == ["Z"] and r["cgpa"] == 8.0


def test_sgpa_per_period():
    r = compute([a(1, 4, "P1", 0, "A", 8, PASS), a(2, 4, "P1", 0, "B", 6, PASS),
                 a(3, 2, "P2", 1, "O", 10, PASS), a(4, 2, "P2", 1, "F", 0, FAIL)])
    assert r["sgpa"] == [{"period_code": "P1", "credits": 8, "sgpa": 7.0},
                         {"period_code": "P2", "credits": 2, "sgpa": 10.0}]
    # CGPA = (32 + 24 + 20) / 10 = 7.6
    assert r["cgpa"] == 7.6


def test_rounding_half_up():
    # (1*8 + 1*7.01) / 2 = 7.505 -> 7.51 (not banker's rounding to 7.5)
    r = compute([a(1, 1, "P1", 0, "X", 8, PASS), a(2, 1, "P1", 0, "Y", 7.01, PASS)])
    assert r["cgpa"] == 7.51


def test_formula_is_described():
    assert "latest" in compute([])["formula"]
