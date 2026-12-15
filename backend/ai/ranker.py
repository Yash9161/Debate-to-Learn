"""Learned ranking for v2 (LightGBM LambdaRank) over the six "why this course" features.

Training data are real student decisions only: an accepted course is label 1, a course the student asked to change
away from is label 0. One group = one student and one subject, so the model learns which of the courses shown to the
same student was preferred. Missing features stay NaN (LightGBM handles them); nothing is filled in or guessed.
pred_contrib gives per-feature SHAP contributions, used in the "why this course" explanation.
"""
from __future__ import annotations

import math

import numpy as np

from backend.ai.features import FEATURES


class RankerUnavailable(RuntimeError):
    pass


def _lgb():
    try:
        import lightgbm  # noqa: PLC0415  (optional heavy dependency, imported on use)
    except ImportError as e:   # pragma: no cover - depends on the install
        raise RankerUnavailable("LightGBM is not installed; run: pip install -r requirements.txt") from e
    return lightgbm


def matrix(rows: list[dict]) -> np.ndarray:
    return np.array([[np.nan if r.get(k) is None else float(r[k]) for k in FEATURES] for r in rows], dtype=float)


def train(samples: list[dict]) -> tuple[str, dict]:
    """samples: [{"group": key, "label": 0|1, "features": {...}}], any order. Returns (model_text, info)."""
    lgb = _lgb()
    samples = sorted(samples, key=lambda s: str(s["group"]))
    groups, sizes = [], []
    for s in samples:
        if groups and groups[-1] == s["group"]:
            sizes[-1] += 1
        else:
            groups.append(s["group"])
            sizes.append(1)
    X = matrix([s["features"] for s in samples])
    y = np.array([s["label"] for s in samples], dtype=int)
    model = lgb.LGBMRanker(objective="lambdarank", n_estimators=60, learning_rate=0.1, num_leaves=7,
                           min_child_samples=2, min_data_in_bin=1, random_state=0, deterministic=True,
                           force_col_wise=True, n_jobs=1, verbose=-1)
    model.fit(X, y, group=sizes)
    text = model.booster_.model_to_string()
    return text, {"algorithm": f"lightgbm {lgb.__version__} LGBMRanker lambdarank", "groups": len(sizes)}


def load(model_text: str):
    return _lgb().Booster(model_str=model_text)


def predict(booster, rows: list[dict]) -> list[float]:
    if not rows:
        return []
    return [float(v) for v in booster.predict(matrix(rows))]


def contributions(booster, row: dict) -> dict[str, float]:
    """SHAP contribution of each feature to this row's learned score (the bias term is left out)."""
    out = booster.predict(matrix([row]), pred_contrib=True)[0]
    return {k: float(out[i]) for i, k in enumerate(FEATURES)}


def pairwise_accuracy(samples: list[dict], scores: list[float]) -> float | None:
    """Share of (accepted, changed) pairs inside a group where the accepted course scored higher."""
    by: dict = {}
    for s, v in zip(samples, scores):
        by.setdefault(s["group"], []).append((s["label"], v))
    good = total = 0
    for items in by.values():
        for la, va in items:
            for lb, vb in items:
                if la == 1 and lb == 0:
                    total += 1
                    good += 1 if va > vb else 0
    return round(good / total, 4) if total else None


def margin(best: float, second: float | None) -> float:
    """0..1 margin between two learned scores (logistic of the difference, rescaled); 0.5 with nothing to compare."""
    if second is None:
        return 0.5
    return max(0.0, min(1.0, 2 * (1 / (1 + math.exp(-(best - second))) - 0.5)))
