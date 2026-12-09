"""Feedback-based weight adjustment (bounded, gated by a minimum sample size).

Input: one example per recommendation that has a faculty consensus, holding the
factor values that were stored when the recommendation was made (0-1 each) and a
label (1 = accepted, 0 = rejected or corrected).

For each factor:  difference = mean(value | accepted) - mean(value | rejected)
  positive factors:   new weight = weight x (1 + clamp(rate x difference, -max_step, +max_step))
  redundancy penalty: new weight = weight x (1 - clamp(rate x difference, -max_step, +max_step))
so factors that are higher on accepted recommendations gain weight. A weight of 0
stays 0 (it is multiplied). This is a simple, explainable heuristic update, not a
trained model, and the result is never a probability.
"""
from __future__ import annotations

FACTORS = ("coverage", "prereq_fit", "availability", "freshness", "faculty_priority", "redundancy")
WEIGHT_KEY = {"coverage": "coverage", "prereq_fit": "prereq_fit", "availability": "availability",
              "freshness": "freshness", "faculty_priority": "faculty_priority", "redundancy": "redundancy_penalty"}
VOTE = {"accept": 1, "reject": -1, "correct": -1}


def consensus(decisions: list[str]) -> int | None:
    """1 = accepted, 0 = rejected/corrected, None = conflicting (tie) or no votes."""
    total = sum(VOTE[d] for d in decisions)
    if total > 0:
        return 1
    if total < 0:
        return 0
    return None


def _clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def propose(examples: list[tuple[dict, int]], weights: dict, *, rate: float, max_step: float, min_n: int) -> dict:
    n = len(examples)
    pos = [f for f, y in examples if y == 1]
    neg = [f for f, y in examples if y == 0]
    out = {"n": n, "accepted": len(pos), "rejected": len(neg), "min_n": min_n}
    if n < min_n:
        return {**out, "status": "below_minimum",
                "message": f"{n} validated feedback record(s); at least {min_n} are needed before weights may change. "
                           "Feedback is stored for evaluation only."}
    if not pos or not neg:
        return {**out, "status": "one_sided",
                "message": "All validated feedback has the same decision, so there is no accepted-vs-rejected contrast "
                           "to learn from. No weights change."}
    changes = []
    new = {}
    for f in FACTORS:
        mp = sum(x.get(f, 0.0) for x in pos) / len(pos)
        mn = sum(x.get(f, 0.0) for x in neg) / len(neg)
        diff = mp - mn
        step = _clamp(rate * diff, -max_step, max_step)
        mult = 1 - step if f == "redundancy" else 1 + step
        key = WEIGHT_KEY[f]
        old = float(weights[key])
        new[key] = round(old * mult, 4)
        changes.append({"factor": f, "weight_key": key, "mean_accepted": round(mp, 4), "mean_rejected": round(mn, 4),
                        "difference": round(diff, 4), "multiplier": round(mult, 4), "old": old, "new": new[key]})
    if sum(new[WEIGHT_KEY[f]] for f in FACTORS if f != "redundancy") <= 0:
        return {**out, "status": "degenerate", "message": "The update would leave no positive weight. No weights change."}
    unchanged = all(c["old"] == c["new"] for c in changes)
    return {**out, "status": "no_change" if unchanged else "ready", "changes": changes, "weights": new,
            "message": "Accepted and rejected recommendations do not differ in any weighted factor. No weights change."
            if unchanged else f"A new weight set can be created from {n} validated feedback record(s)."}
