"""Evaluation metrics (pure functions)."""
from __future__ import annotations

from collections import Counter


def majority_label(labels: list[str]) -> str | None:
    """Most common label; None on a tie between the top labels."""
    if not labels:
        return None
    counts = Counter(labels).most_common()
    if len(counts) > 1 and counts[0][1] == counts[1][1]:
        return None
    return counts[0][0]


def precision_recall_f1(pairs: list[tuple[float, bool]], cutoff: float) -> dict:
    """pairs = (score, truly_relevant). Predicted positive when score >= cutoff.
    Undefined ratios are returned as None (never 0 by convention)."""
    tp = sum(1 for s, t in pairs if s >= cutoff and t)
    fp = sum(1 for s, t in pairs if s >= cutoff and not t)
    fn = sum(1 for s, t in pairs if s < cutoff and t)
    tn = len(pairs) - tp - fp - fn
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    f1 = (2 * precision * recall / (precision + recall)
          if precision is not None and recall is not None and precision + recall > 0 else None)
    r = lambda x: None if x is None else round(x, 4)  # noqa: E731
    return {"cutoff": cutoff, "tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "precision": r(precision), "recall": r(recall), "f1": r(f1)}
