"""Evaluation metrics (pure functions)."""
from __future__ import annotations

import math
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


# ---------------------------------------------------------------- ranking (SYN-25)
def precision_at_k(relevant: list[bool], k: int) -> float | None:
    """Share of relevant items among the first k judged items (k is cut to the list length).
    None when there are no judged items."""
    top = relevant[:k]
    return round(sum(top) / len(top), 4) if top else None


def dcg(gains: list[float]) -> float:
    """Discounted cumulative gain with linear gain: sum(gain_i / log2(i + 1)), i starting at 1."""
    return sum(g / math.log2(i + 1) for i, g in enumerate(gains, start=1))


def ndcg_at_k(gains: list[float], k: int) -> float | None:
    """NDCG@k over the judged list (in system order). The ideal ordering uses the same
    judged items sorted by gain. None when the ideal DCG is 0 (no relevant item judged)."""
    ideal = dcg(sorted(gains, reverse=True)[:k])
    if ideal == 0:
        return None
    return round(dcg(gains[:k]) / ideal, 4)


# ---------------------------------------------------------------- agreement (SYN-28)
def cohen_kappa(pairs: list[tuple[str, str]]) -> dict:
    """Cohen's kappa for pairs of ratings (rater 1, rater 2) on the same items.
    kappa = (p_o - p_e) / (1 - p_e); None when undefined (no pairs, or p_e = 1)."""
    n = len(pairs)
    if n == 0:
        return {"n": 0, "observed": None, "expected": None, "kappa": None}
    cats = sorted({c for p in pairs for c in p})
    p_o = sum(1 for a, b in pairs if a == b) / n
    first = Counter(a for a, _ in pairs)
    second = Counter(b for _, b in pairs)
    p_e = sum(first[c] / n * second[c] / n for c in cats)
    kappa = None if p_e == 1 else (p_o - p_e) / (1 - p_e)
    return {"n": n, "observed": round(p_o, 4), "expected": round(p_e, 4),
            "kappa": None if kappa is None else round(kappa, 4)}


def rater_pairs(ratings_by_item: dict) -> list[tuple[str, str]]:
    """All unordered rater pairs per item, both orders included so kappa does not depend on
    which rater is called 'first' (pooled pairwise agreement for items with 2+ raters)."""
    out: list[tuple[str, str]] = []
    for ratings in ratings_by_item.values():
        for i in range(len(ratings)):
            for j in range(i + 1, len(ratings)):
                out += [(ratings[i], ratings[j]), (ratings[j], ratings[i])]
    return out
