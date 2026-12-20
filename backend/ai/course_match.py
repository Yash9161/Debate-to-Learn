"""Pure scoring for Auto match: one of our courses against external (NPTEL / MIT OCW) courses.

All inputs are unit-normalised vectors; outputs are cosine-based heuristics, never probabilities.
"""
from __future__ import annotations

import numpy as np


def combine(parts: dict[str, float | None], weights: dict[str, float]) -> float | None:
    """Weighted mean of the parts that exist; missing parts are left out and the rest renormalised."""
    used = {k: v for k, v in parts.items() if v is not None and weights.get(k, 0) > 0}
    total = sum(weights[k] for k in used)
    if not used or total <= 0:
        return None
    return sum(weights[k] * used[k] for k in used) / total


def outline_coverage(topic_vecs: np.ndarray, module_vecs: np.ndarray) -> tuple[float | None, list[int]]:
    """How well an external outline covers our topics: mean over our topics of the best cosine with any week.

    Returns (score, best week index for each topic). None when either side is empty."""
    if topic_vecs.size == 0 or module_vecs.size == 0:
        return None, []
    sims = topic_vecs @ module_vecs.T
    best = sims.argmax(axis=1)
    return float(sims.max(axis=1).mean()), [int(i) for i in best]


def shortlist(query_vec: np.ndarray, pool: np.ndarray, k: int) -> list[int]:
    """Indices of the k most similar rows of pool (first pass on titles and descriptions)."""
    if pool.size == 0 or k <= 0:
        return []
    sims = pool @ query_vec
    k = min(k, len(sims))
    idx = np.argpartition(-sims, k - 1)[:k]
    return [int(i) for i in idx[np.argsort(-sims[idx])]]
