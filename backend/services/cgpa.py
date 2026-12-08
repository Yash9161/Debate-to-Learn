"""CGPA / SGPA computation (Q-03 default formula, configurable scale).

Formula (default until the institution confirms its own, see OPEN_QUESTIONS Q-03):
  * For each course, only the latest graded attempt counts.
  * A course is "cleared" if that attempt's grade counts as a pass in the student's scale.
  * CGPA = sum(credits * grade points) / sum(credits) over cleared courses with credits > 0.
  * Courses whose latest graded attempt failed are reported as backlogs and are
    excluded from CGPA until cleared.
  * SGPA for a period uses the same rule over the attempts graded in that period
    (passed attempts only).
CGPA is an aggregate of marks. It is NOT evidence of topic-level mastery (CLAUDE.md rule 5).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

FORMULA_DESCRIPTION = (
    "CGPA = sum(credits x grade points) / sum(credits) over cleared courses, using each course's latest "
    "graded attempt. Failed courses are listed as backlogs and excluded until cleared. "
    "Default formula pending institutional confirmation (Q-03)."
)


@dataclass(frozen=True)
class Attempt:
    course_id: int
    course_code: str
    credits: float
    period_code: str
    period_order: int          # position of the period in chronological order
    attempt_no: int
    grade: str | None
    points: float | None       # None if grade is missing or not in the scale
    counts_as_pass: int | None


def _round(x: float) -> float:
    return round(x + 1e-12, 2)


def compute(attempts: Iterable[Attempt]) -> dict:
    attempts = list(attempts)
    graded = [a for a in attempts if a.grade is not None]
    unknown = sorted({a.grade for a in graded if a.points is None})
    graded = [a for a in graded if a.points is not None]

    latest: dict[int, Attempt] = {}
    for a in graded:
        cur = latest.get(a.course_id)
        if cur is None or (a.period_order, a.attempt_no) > (cur.period_order, cur.attempt_no):
            latest[a.course_id] = a

    cleared = [a for a in latest.values() if a.counts_as_pass]
    backlogs = sorted((a for a in latest.values() if not a.counts_as_pass), key=lambda a: a.course_code)

    credits = sum(a.credits for a in cleared if a.credits > 0)
    weighted = sum(a.credits * a.points for a in cleared if a.credits > 0)
    cgpa = _round(weighted / credits) if credits > 0 else None

    sgpa = []
    for period in sorted({(a.period_order, a.period_code) for a in graded}):
        passed = [a for a in graded if a.period_code == period[1] and a.counts_as_pass and a.credits > 0]
        pc = sum(a.credits for a in passed)
        sgpa.append({
            "period_code": period[1],
            "credits": pc,
            "sgpa": _round(sum(a.credits * a.points for a in passed) / pc) if pc > 0 else None,
        })

    reason = None
    if cgpa is None:
        reason = "No graded, cleared courses with credits yet." if not unknown else "Grades are not in the scale."
    return {
        "cgpa": cgpa,
        "cgpa_reason": reason,
        "credits_earned": credits,
        "courses_cleared": len(cleared),
        "backlogs": [{"course_code": a.course_code, "grade": a.grade, "period_code": a.period_code}
                     for a in backlogs],
        "sgpa": sgpa,
        "unknown_grades": unknown,
        "formula": FORMULA_DESCRIPTION,
    }
