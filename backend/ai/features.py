"""The six "why this course" features (DeepLearnEdu v2) and the day-one ranking.

Each feature is a number from 0 to 1, or None when the data it needs does not exist (never guessed). The day-one
score is the weighted mean of the features that exist; completeness is the share of features that exist. Both are
heuristics, never probabilities. A learned ranker (later PR) uses the same features.
"""
from __future__ import annotations

FEATURES = ("topic_match", "gap_coverage", "prereq_readiness", "video_match", "trend_urgency", "faculty_priority")
LABELS = {"topic_match": "Topic match", "gap_coverage": "Gap coverage", "prereq_readiness": "Prerequisite readiness",
          "video_match": "Intro-video match", "trend_urgency": "Score-trend urgency",
          "faculty_priority": "Faculty priority"}


def clamp01(x: float | None) -> float | None:
    return None if x is None else max(0.0, min(1.0, float(x)))


def day_one(features: dict[str, float | None], weights: dict[str, float]) -> tuple[float | None, float]:
    """(score, completeness). Missing features are left out and the remaining weights renormalised."""
    present = [k for k in FEATURES if features.get(k) is not None]
    completeness = len(present) / len(FEATURES)
    total = sum(weights.get(k, 0.0) for k in present)
    if not present or total <= 0:
        return None, completeness
    return round(sum(weights[k] * features[k] for k in present) / total, 6), round(completeness, 4)


def trend_urgency(covered_gaps: list[dict], trends: dict[int, dict | None], *, max_boost: float) -> float | None:
    """Mean falling-trend strength over the weak topics the course covers; None if none of them has a trend."""
    vals = []
    for g in covered_gaps:
        t = trends.get(g["topic_id"])
        if t is None:
            continue
        drop = -t["change"] if t["direction"] == "falling" else 0.0
        vals.append(min(1.0, drop / max_boost) if max_boost > 0 else 0.0)
    return round(sum(vals) / len(vals), 6) if vals else None
