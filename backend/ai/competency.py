"""Topic mastery from topic-level assessment evidence (pure functions).

mastery = sum(score) / sum(max_score) over a student's assessments for a topic
          (a heuristic proportion of marks, 0-1; NOT a probability).
status  = 'insufficient_evidence' if fewer than min_assessments records,
          'gap' if mastery < threshold, otherwise 'met'.

Course grades and CGPA are never used here (CLAUDE.md rule 5).
"""
from __future__ import annotations

INSUFFICIENT = "insufficient_evidence"
GAP = "gap"
MET = "met"


def topic_mastery(records: list[dict], *, min_assessments: int, threshold: float) -> dict:
    """records: dicts with 'score' and 'max_score' (max_score > 0)."""
    n = len(records)
    if n < max(1, min_assessments):
        return {"status": INSUFFICIENT, "mastery": None, "n": n,
                "reason": "No topic-level assessments recorded." if n == 0 else
                f"Only {n} assessment(s); at least {min_assessments} needed."}
    total = sum(r["max_score"] for r in records)
    got = sum(r["score"] for r in records)
    mastery = round(got / total, 4) if total > 0 else None
    if mastery is None:
        return {"status": INSUFFICIENT, "mastery": None, "n": n, "reason": "Assessments have no marks."}
    return {"status": GAP if mastery < threshold else MET, "mastery": mastery, "n": n, "reason": None}
