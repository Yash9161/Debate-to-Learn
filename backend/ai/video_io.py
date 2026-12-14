"""Read only the introduction of a video or audio file (PyAV, which bundles FFmpeg; no separate install).

read_intro() decodes at most `seconds` of audio (16 kHz mono, what the speech model expects) and one
frame every `frame_every` seconds of the same part. The source can be an uploaded file or an http(s)
URL; for a URL FFmpeg fetches only the bytes it needs (HTTP range requests), so a 50-minute lecture is
never downloaded in full.
"""
from __future__ import annotations

import io

import numpy as np

SAMPLE_RATE = 16000


class MediaReadError(Exception):
    """The file or URL could not be read as audio/video. The message is shown to the user as-is."""


def _open(source: str):
    try:
        import av
    except ImportError:
        raise MediaReadError("The PyAV package (video reading) is not installed. Install the multimodal "
                             "requirements, see docs/INSTALL.md.") from None
    try:
        return av.open(source, timeout=30) if source.startswith(("http://", "https://")) else av.open(source)
    except Exception as exc:
        raise MediaReadError(f"The video could not be opened ({type(exc).__name__}). "
                             "It may be damaged, in an unsupported format, or the link may be unreachable.") from None


def read_intro(source: str, *, seconds: float, frame_every: float, want_audio: bool = True,
               want_frames: bool = True, max_frames: int = 30) -> dict:
    """Returns {"audio": float32 array or None, "frames": [(t_sec, PIL.Image)], "duration": seconds or None,
    "analysed_seconds": float}."""
    out = {"audio": None, "frames": [], "duration": None, "analysed_seconds": 0.0}
    if want_audio:
        c = _open(source)
        try:
            if c.duration:
                out["duration"] = c.duration / 1_000_000
            astream = next((s for s in c.streams if s.type == "audio"), None)
            if astream is not None:
                import av
                resampler = av.AudioResampler(format="flt", layout="mono", rate=SAMPLE_RATE)
                chunks, n = [], 0
                limit = int(seconds * SAMPLE_RATE)
                for frame in c.decode(astream):
                    for rf in resampler.resample(frame):
                        arr = rf.to_ndarray().reshape(-1)
                        chunks.append(arr)
                        n += arr.shape[0]
                    if n >= limit:
                        break
                if chunks:
                    out["audio"] = np.concatenate(chunks)[:limit].astype(np.float32)
                    out["analysed_seconds"] = out["audio"].shape[0] / SAMPLE_RATE
        except MediaReadError:
            raise
        except Exception as exc:
            raise MediaReadError(f"The audio track could not be decoded ({type(exc).__name__}).") from None
        finally:
            c.close()
    if want_frames:
        c = _open(source)
        try:
            if c.duration and not out["duration"]:
                out["duration"] = c.duration / 1_000_000
            vstream = next((s for s in c.streams if s.type == "video"), None)
            if vstream is not None:
                vstream.codec_context.thread_type = "AUTO"
                next_t = 0.0
                for frame in c.decode(vstream):
                    if frame.time is None:
                        continue
                    if frame.time > seconds or len(out["frames"]) >= max_frames:
                        break
                    if frame.time + 1e-6 >= next_t:
                        img = frame.to_image()
                        img.thumbnail((448, 448))
                        out["frames"].append((round(float(frame.time), 2), img))
                        next_t = frame.time + frame_every
                out["analysed_seconds"] = max(out["analysed_seconds"], min(seconds, out["duration"] or seconds))
        except Exception as exc:
            raise MediaReadError(f"The video frames could not be decoded ({type(exc).__name__}).") from None
        finally:
            c.close()
    if out["audio"] is None and not out["frames"]:
        raise MediaReadError("The file has neither an audio track nor video frames that could be read.")
    return out


def image_from_bytes(data: bytes):
    """Decode an uploaded image or a fetched thumbnail into an RGB PIL image."""
    try:
        from PIL import Image
        img = Image.open(io.BytesIO(data))
        img.load()
        return img.convert("RGB")
    except Exception as exc:
        raise MediaReadError(f"The image could not be read ({type(exc).__name__}).") from None
