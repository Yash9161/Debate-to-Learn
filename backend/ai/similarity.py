"""Cosine similarity and strong/partial/weak bands.

Similarity is evidence that two texts are about related things, not proof that an
NPTEL module covers a syllabus topic (CLAUDE.md rule 4).
"""
from __future__ import annotations

import numpy as np

BANDS = ("strong", "partial", "weak", "none")


def band(score: float, strong: float, partial: float, weak: float) -> str:
    if score >= strong:
        return "strong"
    if score >= partial:
        return "partial"
    if score >= weak:
        return "weak"
    return "none"


def cosine_matrix(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Rows of a vs rows of b. Inputs are normalised here, so any embedder works."""
    if a.size == 0 or b.size == 0:
        return np.zeros((a.shape[0], b.shape[0]), dtype=np.float32)
    a = a / np.clip(np.linalg.norm(a, axis=1, keepdims=True), 1e-12, None)
    b = b / np.clip(np.linalg.norm(b, axis=1, keepdims=True), 1e-12, None)
    return np.clip(a @ b.T, -1.0, 1.0)


def top_k(scores: np.ndarray, k: int) -> list[list[int]]:
    """Indices of the k highest scores per row, best first (stable for ties)."""
    if scores.shape[1] == 0:
        return [[] for _ in range(scores.shape[0])]
    k = min(k, scores.shape[1])
    return [list(np.argsort(-row, kind="stable")[:k]) for row in scores]
