"""Local speech and image models for the multimodal pipeline (no paid APIs, CPU only).

  * Speech: faster-whisper "base" (MIT; CTranslate2). Turns the introduction video's audio into text.
  * Images: CLIP ViT-B/32 through sentence-transformers (already used for text). Puts frames and topic
    text in one vector space, so a frame can be compared with a syllabus topic.

Both follow the text model's rules (CLAUDE.md rule 12): load from models/<name>; download once into that
folder only if ALLOW_MODEL_DOWNLOAD is on; otherwise report 'unavailable' with a reason and a fix, and
the rest of the app keeps working (a recommendation then says the video evidence is not available).
"""
from __future__ import annotations

import logging
import os
import threading
from pathlib import Path

import numpy as np

log = logging.getLogger(__name__)

HOW_TO_FIX = ("See docs/OFFLINE_MODEL.md, section 'Multimodal models': copy the model folder into models/, "
              "or set ALLOW_MODEL_DOWNLOAD=1 in .env on a machine with internet and analyse once.")


class ModelUnavailable(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


class _LazyModel:
    name = "model"
    package = "package"

    def __init__(self, model_dir: Path, allow_download: bool):
        self.model_dir = Path(model_dir)
        self.allow_download = allow_download
        self._model = None
        self._error: str | None = None
        self._lock = threading.Lock()

    def _present(self) -> bool:
        raise NotImplementedError

    def _load_local(self):
        raise NotImplementedError

    def _download(self):
        raise NotImplementedError

    def status(self) -> dict:
        state = "ready" if self._model is not None else ("unavailable" if self._error else "not_loaded")
        return {"state": state, "model_name": self.name, "model_dir": self.model_dir.name,
                "files_present": self._present(), "download_allowed": self.allow_download,
                "reason": self._error, "how_to_fix": HOW_TO_FIX if state == "unavailable" else None}

    def load(self):
        with self._lock:
            if self._model is not None:
                return self._model
            try:
                if self._present():
                    os.environ.setdefault("HF_HUB_OFFLINE", "1")
                    model = self._load_local()
                elif self.allow_download:
                    log.info("%s not found in %s; downloading once", self.name, self.model_dir)
                    model = self._download()
                else:
                    self._error = (f"Model files are not in models/{self.model_dir.name} and downloading is turned off "
                                   "(ALLOW_MODEL_DOWNLOAD=0).")
                    raise ModelUnavailable(self._error)
            except ModelUnavailable:
                raise
            except ImportError as exc:
                self._error = f"The {self.package} package is not installed ({type(exc).__name__})."
                raise ModelUnavailable(self._error) from None
            except Exception as exc:
                log.exception("%s failed to load", self.name)
                self._error = (f"The {self.name} model could not be loaded or downloaded ({type(exc).__name__}). "
                               "Check the internet connection or install it offline.")
                raise ModelUnavailable(self._error) from None
            self._model, self._error = model, None
            return model


class WhisperSpeechModel(_LazyModel):
    """faster-whisper; transcribe() takes 16 kHz mono float32 audio."""
    name = "faster-whisper-base"
    package = "faster-whisper"
    size = "base"

    def _present(self) -> bool:
        return (self.model_dir / "model.bin").exists() and (self.model_dir / "config.json").exists()

    def _load_local(self):
        from faster_whisper import WhisperModel
        return WhisperModel(str(self.model_dir), device="cpu", compute_type="int8")

    def _download(self):
        from faster_whisper import WhisperModel
        from faster_whisper.utils import download_model
        self.model_dir.mkdir(parents=True, exist_ok=True)
        path = download_model(self.size, output_dir=str(self.model_dir))
        return WhisperModel(path, device="cpu", compute_type="int8")

    def transcribe(self, audio: np.ndarray) -> dict:
        model = self.load()
        segments, info = model.transcribe(audio.astype(np.float32), beam_size=1, vad_filter=True,
                                          condition_on_previous_text=False)
        segs = [{"start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip()} for s in segments]
        return {"segments": [s for s in segs if s["text"]], "language": info.language}


class ClipVisionModel(_LazyModel):
    """CLIP ViT-B/32 via sentence-transformers: images and short texts into the same normalised space."""
    name = "clip-ViT-B-32"
    package = "sentence-transformers"
    hub_name = "sentence-transformers/clip-ViT-B-32"

    def _present(self) -> bool:
        return (self.model_dir / "modules.json").exists()

    def _load_local(self):
        from sentence_transformers import SentenceTransformer
        return SentenceTransformer(str(self.model_dir), device="cpu")

    def _download(self):
        from sentence_transformers import SentenceTransformer
        model = SentenceTransformer(self.hub_name, device="cpu")
        self.model_dir.mkdir(parents=True, exist_ok=True)
        model.save(str(self.model_dir))
        return model

    def encode_images(self, images: list) -> np.ndarray:
        if not images:
            return np.zeros((0, 512), dtype=np.float32)
        vecs = self.load().encode(images, batch_size=16, normalize_embeddings=True, convert_to_numpy=True,
                                  show_progress_bar=False)
        return np.asarray(vecs, dtype=np.float32)

    def encode_texts(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, 512), dtype=np.float32)
        vecs = self.load().encode(texts, batch_size=64, normalize_embeddings=True, convert_to_numpy=True,
                                  show_progress_bar=False)
        return np.asarray(vecs, dtype=np.float32)

    def text_embedder(self):
        """Adapter for embedding_service.embed (cached CLIP text vectors of topic text)."""
        outer = self

        class _Text:
            name = outer.name + "/text"

            def encode(self, texts):
                return outer.encode_texts(texts)
        return _Text()


def get_speech_model(app):
    if app.config.get("SPEECH_MODEL") is not None:
        return app.config["SPEECH_MODEL"]
    m = app.extensions.get("dle_speech")
    if m is None:
        models_root = Path(app.config["MODEL_DIR"]).parent
        m = WhisperSpeechModel(models_root / "faster-whisper-base", app.config["ALLOW_MODEL_DOWNLOAD"])
        app.extensions["dle_speech"] = m
    return m


def get_vision_model(app):
    if app.config.get("VISION_MODEL") is not None:
        return app.config["VISION_MODEL"]
    m = app.extensions.get("dle_vision")
    if m is None:
        models_root = Path(app.config["MODEL_DIR"]).parent
        m = ClipVisionModel(models_root / "clip-ViT-B-32", app.config["ALLOW_MODEL_DOWNLOAD"])
        app.extensions["dle_vision"] = m
    return m
