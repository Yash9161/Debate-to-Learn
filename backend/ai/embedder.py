"""Sentence embeddings with all-MiniLM-L6-v2 (local, CPU, no paid APIs).

Loading order:
  1. Load from MODEL_DIR (default models/all-MiniLM-L6-v2) with the Hugging Face hub set offline.
  2. If missing and ALLOW_MODEL_DOWNLOAD is on, download once and save into MODEL_DIR.
  3. Otherwise the embedder reports 'unavailable' with a reason; features that need it
     return a clear error and the rest of the app keeps working (CLAUDE.md rule 12).
"""
from __future__ import annotations

import logging
import os
import threading
from pathlib import Path
from typing import Protocol

import numpy as np

log = logging.getLogger(__name__)

HUB_NAME = "sentence-transformers/all-MiniLM-L6-v2"
HOW_TO_FIX = ("See docs/OFFLINE_MODEL.md: copy the 'all-MiniLM-L6-v2' folder into models/, "
              "or enable ALLOW_MODEL_DOWNLOAD=1 in .env on a machine with internet.")


class EmbeddingUnavailable(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


class Embedder(Protocol):
    name: str

    def status(self) -> dict: ...

    def encode(self, texts: list[str]) -> np.ndarray: ...


class SentenceTransformerEmbedder:
    name = "all-MiniLM-L6-v2"

    def __init__(self, model_dir: Path, allow_download: bool):
        self.model_dir = Path(model_dir)
        self.allow_download = allow_download
        self._model = None
        self._error: str | None = None
        self._lock = threading.Lock()

    def _present(self) -> bool:
        return (self.model_dir / "modules.json").exists() and (self.model_dir / "config.json").exists()

    def status(self) -> dict:
        state = "ready" if self._model is not None else ("unavailable" if self._error else "not_loaded")
        return {
            "state": state, "model_name": self.name, "model_dir": self.model_dir.name,
            "files_present": self._present(), "download_allowed": self.allow_download,
            "reason": self._error, "how_to_fix": HOW_TO_FIX if state == "unavailable" else None,
        }

    def load(self):
        with self._lock:
            if self._model is not None:
                return self._model
            try:
                from sentence_transformers import SentenceTransformer
            except Exception as exc:  # package missing or broken install
                self._error = f"The sentence-transformers package is not installed ({type(exc).__name__})."
                raise EmbeddingUnavailable(self._error) from None
            try:
                if self._present():
                    os.environ.setdefault("HF_HUB_OFFLINE", "1")
                    os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
                    model = SentenceTransformer(str(self.model_dir), device="cpu")
                elif self.allow_download:
                    log.info("Model not found in %s; downloading %s once", self.model_dir, HUB_NAME)
                    model = SentenceTransformer(HUB_NAME, device="cpu")
                    self.model_dir.mkdir(parents=True, exist_ok=True)
                    model.save(str(self.model_dir))
                else:
                    self._error = (f"Model files are not in models/{self.model_dir.name} and downloading is "
                                   "turned off (ALLOW_MODEL_DOWNLOAD=0).")
                    raise EmbeddingUnavailable(self._error)
            except EmbeddingUnavailable:
                raise
            except Exception as exc:
                log.exception("Embedding model failed to load")
                self._error = (f"The model could not be loaded or downloaded ({type(exc).__name__}). "
                               "Check the internet connection or install the model offline.")
                raise EmbeddingUnavailable(self._error) from None
            self._model, self._error = model, None
            return model

    def encode(self, texts: list[str]) -> np.ndarray:
        model = self.load()
        vectors = model.encode(texts, batch_size=64, normalize_embeddings=True, convert_to_numpy=True,
                               show_progress_bar=False)
        return np.asarray(vectors, dtype=np.float32)


def get_embedder(app) -> Embedder:
    """One embedder per app. Tests may inject app.config['EMBEDDER']."""
    if app.config.get("EMBEDDER") is not None:
        return app.config["EMBEDDER"]
    emb = app.extensions.get("dle_embedder")
    if emb is None:
        emb = SentenceTransformerEmbedder(app.config["MODEL_DIR"], app.config["ALLOW_MODEL_DOWNLOAD"])
        app.extensions["dle_embedder"] = emb
    return emb
