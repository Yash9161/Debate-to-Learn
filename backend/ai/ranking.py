"""Heuristic recommendation score (pure functions).

    score = clip01( (w_cov*coverage + w_pre*prereq_fit + w_ava*availability
                     + w_fre*freshness + w_fac*faculty_priority - w_red*redundancy)
                    / (w_cov + w_pre + w_ava + w_fre + w_fac) )

Every factor is in [0, 1]. The score is a weighted heuristic used for ranking. It is
NOT a probability (CLAUDE.md rule 6). Given the stored factors and weights it can
always be recomputed exactly.
"""
from __future__ import annotations

POSITIVE = ("coverage", "prereq_fit", "availability", "freshness", "faculty_priority")
FORMULA = ("score = (w_coverage·coverage + w_prereq_fit·prereq_fit + w_availability·availability + "
           "w_freshness·freshness + w_faculty_priority·faculty_priority − w_redundancy·redundancy) ÷ "
           "(sum of the positive weights), limited to 0–1")


def weighted_score(factors: dict, weights: dict) -> dict:
    """Returns the score and each factor's signed contribution (same units as the score)."""
    denom = sum(weights[k] for k in POSITIVE)
    if denom <= 0:
        raise ValueError("At least one positive weight must be greater than zero.")
    contrib = {k: weights[k] * factors[k] / denom for k in POSITIVE}
    contrib["redundancy"] = -weights["redundancy_penalty"] * factors["redundancy"] / denom
    raw = sum(contrib.values())
    return {"score": round(min(1.0, max(0.0, raw)), 6), "raw": round(raw, 6),
            "contributions": {k: round(v, 6) for k, v in contrib.items()}}


def coverage(gaps: list[dict], sims: dict[int, float]) -> float:
    """gaps: [{'topic_id', 'need'}] with need = 1 - mastery; sims: topic_id -> similarity (0 if unmatched)."""
    total = sum(g["need"] for g in gaps)
    if total <= 0:
        return 0.0
    return sum(g["need"] * max(0.0, sims.get(g["topic_id"], 0.0)) for g in gaps) / total


def redundancy(met_sims: list[float], gap_sims: list[float]) -> float:
    """Share of this course's matched relevance that targets topics the student already masters."""
    met, gap = sum(max(0.0, s) for s in met_sims), sum(max(0.0, s) for s in gap_sims)
    return met / (met + gap) if met + gap > 0 else 0.0
