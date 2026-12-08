"""Embeddings with a SQLite cache keyed by (sha256(normalised text), model name)."""
from __future__ import annotations

import hashlib
import sqlite3

import numpy as np

from backend.database.db import transaction


def normalise(text: str) -> str:
    return " ".join((text or "").split())


def text_hash(text: str) -> str:
    return hashlib.sha256(normalise(text).encode("utf-8")).hexdigest()


def embed(conn: sqlite3.Connection, embedder, texts: list[str]) -> np.ndarray:
    """Return one vector per text (same order), encoding only texts not already cached."""
    if not texts:
        return np.zeros((0, 0), dtype=np.float32)
    hashes = [text_hash(t) for t in texts]
    cached: dict[str, np.ndarray] = {}
    unique = list(dict.fromkeys(hashes))
    for i in range(0, len(unique), 500):
        chunk = unique[i:i + 500]
        marks = ",".join("?" for _ in chunk)
        for row in conn.execute(f"SELECT text_hash, dim, vector FROM embeddings WHERE model_name = ? "
                                f"AND text_hash IN ({marks})", (embedder.name, *chunk)):
            cached[row["text_hash"]] = np.frombuffer(row["vector"], dtype=np.float32, count=row["dim"])
    missing = {}
    for h, t in zip(hashes, texts):
        if h not in cached and h not in missing:
            missing[h] = normalise(t)
    if missing:
        vectors = embedder.encode(list(missing.values()))
        with transaction(conn):
            for h, vec in zip(missing.keys(), vectors):
                vec = np.asarray(vec, dtype=np.float32)
                cached[h] = vec
                conn.execute("INSERT OR REPLACE INTO embeddings (text_hash, model_name, dim, vector) VALUES (?, ?, ?, ?)",
                             (h, embedder.name, int(vec.shape[0]), vec.tobytes()))
    return np.vstack([cached[h] for h in hashes])
