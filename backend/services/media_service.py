"""Introduction-video evidence for NPTEL / free courses (multimodal AI).

Where media comes from (decided by Yash, 2026-12-14):
  1. NPTEL's own site: the course page names its course video (the first lecture) and the lesson page
     links the MP4 that NPTEL publishes. robots.txt of nptel.ac.in and of the media host is checked
     first, and only the first few minutes are read (HTTP range requests), never the whole lecture.
  2. Upload by an admin or faculty member: a video, audio file, image or transcript.
  3. YouTube: only the video's title, description and thumbnail, and only through the official
     YouTube Data API (free key in .env). Nothing is downloaded from YouTube itself.

Analysis turns each item into evidence: transcript pieces (speech model or published text), key-frame
vectors (image model), a short "what the frames show" description and the transcript's key terms.
Every step that cannot run (model missing, file unreadable, link refused) is recorded and shown; nothing
is filled in by guessing.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import urllib.parse
import uuid
from pathlib import Path

import numpy as np
from werkzeug.utils import secure_filename

from backend.ai import multimodal as mm
from backend.ai.media_models import ModelUnavailable
from backend.ai.video_io import MediaReadError, image_from_bytes, read_intro
from backend.database.db import transaction
from backend.models import rows, settings
from backend.services import catalog_parsers, embedding_service
from backend.services.audit_service import log_event
from backend.services.errors import ServiceError, not_found
from backend.utils.http_fetch import FetchError, PoliteFetcher

log = logging.getLogger(__name__)

SUBDIR = "media"
KINDS = ("video", "audio", "image", "transcript")
EXTENSIONS = {
    "video": (".mp4", ".m4v", ".mov", ".webm", ".mkv"),
    "audio": (".mp3", ".wav", ".m4a", ".ogg"),
    "image": (".png", ".jpg", ".jpeg", ".webp"),
    "transcript": (".txt", ".srt", ".vtt", ".pdf"),
}
KIND_LABELS = {"video": "Video", "audio": "Audio", "image": "Image", "transcript": "Transcript", "youtube": "YouTube details"}
SOURCE_LABELS = {"upload": "Uploaded", "nptel_site": "NPTEL website", "youtube_api": "YouTube Data API"}
YT_ID = re.compile(r"^[A-Za-z0-9_-]{6,20}$")


# ---------------------------------------------------------------- validation and storage
def _signature_ok(kind: str, ext: str, data: bytes) -> bool:
    head = data[:16]
    if kind == "video":
        return (len(data) > 12 and data[4:8] == b"ftyp") or head.startswith(b"\x1a\x45\xdf\xa3")
    if kind == "audio":
        return (head.startswith(b"ID3") or (len(head) > 1 and head[0] == 0xFF and (head[1] & 0xE0) == 0xE0)
                or (head.startswith(b"RIFF") and data[8:12] == b"WAVE") or head.startswith(b"OggS")
                or (len(data) > 12 and data[4:8] == b"ftyp"))
    if kind == "image":
        return (head.startswith(b"\x89PNG\r\n\x1a\n") or head.startswith(b"\xff\xd8\xff")
                or (head.startswith(b"RIFF") and data[8:12] == b"WEBP"))
    if kind == "transcript":
        if ext == ".pdf":
            return data[:1024].find(b"%PDF-") >= 0
        if b"\x00" in data[:4096]:
            return False
        try:
            data.decode("utf-8")
        except UnicodeDecodeError:
            return False
        return True
    return False


def validate_upload(kind: str, filename: str | None, data: bytes, *, max_mb: int) -> str:
    if kind not in KINDS:
        raise ServiceError("validation", "Choose what the file is: video, audio, image or transcript.", 400, "kind")
    if not filename:
        raise ServiceError("invalid_file", "Choose a file to upload.", 400, "file")
    ext = Path(filename).suffix.lower()
    if ext not in EXTENSIONS[kind]:
        raise ServiceError("invalid_file", f"A {kind} must be one of: {', '.join(EXTENSIONS[kind])}.", 400, "file")
    if not data:
        raise ServiceError("invalid_file", "The file is empty.", 400, "file")
    if len(data) > max_mb * 1024 * 1024:
        raise ServiceError("invalid_file", f"The file is larger than {max_mb} MB.", 413, "file")
    if not _signature_ok(kind, ext, data):
        raise ServiceError("invalid_file", f"This file's content is not a valid {ext} {kind} file.", 400, "file")
    return ext


def _store(upload_root: Path, ext: str, data: bytes, sub: str = "") -> str:
    folder = Path(upload_root) / SUBDIR / sub if sub else Path(upload_root) / SUBDIR
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4().hex}{ext}"
    (folder / name).write_bytes(data)
    return f"{SUBDIR}/{sub}/{name}" if sub else f"{SUBDIR}/{name}"


def resolve_stored(upload_root: Path, relative_path: str) -> Path:
    root = (Path(upload_root) / SUBDIR).resolve()
    path = (Path(upload_root) / relative_path).resolve()
    if root not in path.parents:
        raise ServiceError("not_found", "File not found.", 404)
    return path


def _delete_file(upload_root: Path, relative_path: str | None) -> None:
    if not relative_path:
        return
    try:
        resolve_stored(upload_root, relative_path).unlink(missing_ok=True)
    except (OSError, ServiceError):
        log.warning("Could not delete media file %s", relative_path)


def _course(conn, course_id: int):
    c = conn.execute("SELECT * FROM nptel_courses WHERE id = ?", (course_id,)).fetchone()
    if c is None:
        raise not_found("Course")
    return c


# ---------------------------------------------------------------- adding media
def create_upload(conn, course_id: int, kind: str, filename: str | None, data: bytes, *, user: dict,
                  upload_root: Path) -> int:
    _course(conn, course_id)
    max_mb = int(settings.get(conn, "multimodal.max_upload_mb"))
    ext = validate_upload(kind, filename, data, max_mb=max_mb)
    rel = _store(upload_root, ext, data)
    try:
        with transaction(conn):
            mid = rows.insert(conn, "course_media", {
                "course_id": course_id, "kind": kind, "source": "upload",
                "original_filename": (secure_filename(filename or "") or f"upload{ext}")[:200],
                "stored_path": rel, "size_bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
                "mime_type": ext.lstrip("."), "created_by": user["id"]})
            log_event(conn, "media_uploaded", user_id=user["id"], entity_type="nptel_course", entity_id=course_id,
                      details={"media_id": mid, "kind": kind, "size": len(data)})
    except Exception:
        _delete_file(upload_root, rel)
        raise
    return mid


def parse_youtube_id(value: str) -> str:
    v = (value or "").strip()
    if YT_ID.match(v):
        return v
    try:
        u = urllib.parse.urlsplit(v)
    except ValueError:
        u = None
    if u and u.scheme in ("http", "https"):
        host = (u.hostname or "").lower()
        if host in ("youtu.be",):
            cand = u.path.strip("/").split("/")[0]
        elif host.endswith("youtube.com"):
            q = urllib.parse.parse_qs(u.query)
            cand = (q.get("v") or [""])[0] or (u.path.split("/")[2] if u.path.startswith(("/embed/", "/shorts/")) else "")
        else:
            cand = ""
        if YT_ID.match(cand or ""):
            return cand
    raise ServiceError("validation", "Enter a YouTube link (youtube.com/watch?v=… or youtu.be/…) or a video id.", 400, "url")


def youtube_snippet(video_id: str, api_key: str, opener) -> dict:
    """Title, description and thumbnail URL from the YouTube Data API v3 (videos.list, 1 quota unit)."""
    url = ("https://www.googleapis.com/youtube/v3/videos?part=snippet&id=" + urllib.parse.quote(video_id)
           + "&key=" + urllib.parse.quote(api_key))
    try:
        status, body = opener(url)
    except FetchError:  # never echo the URL: it contains the API key
        raise ServiceError("youtube_api", "The YouTube Data API could not be reached (network error).", 502) from None
    if status != 200:
        raise ServiceError("youtube_api", f"The YouTube Data API answered HTTP {status}. Check YOUTUBE_API_KEY in .env.", 502)
    items = json.loads(body.decode("utf-8")).get("items") or []
    if not items:
        raise ServiceError("not_found", "YouTube has no public video with this id.", 404, "url")
    sn = items[0]["snippet"]
    thumbs = sn.get("thumbnails") or {}
    best = next((thumbs[k]["url"] for k in ("high", "medium", "default") if k in thumbs), None)
    return {"title": sn.get("title"), "description": sn.get("description"), "thumbnail_url": best}


def add_youtube(conn, course_id: int, value: str, *, user: dict, api_key: str, opener, upload_root: Path,
                found_on: str | None = None) -> int:
    """Link a YouTube video's details. found_on is the NPTEL course page the id was read from, if any."""
    _course(conn, course_id)
    vid = parse_youtube_id(value)
    if conn.execute("SELECT 1 FROM course_media WHERE course_id = ? AND youtube_video_id = ?", (course_id, vid)).fetchone():
        raise ServiceError("conflict", "This video is already linked to the course.", 409, "url")
    if not api_key:
        raise ServiceError("not_configured", "YouTube details need a free YouTube Data API key: set YOUTUBE_API_KEY in .env "
                           "(see docs/INSTALL.md). Without it, upload the video or use 'Find on NPTEL'.", 409)
    sn = youtube_snippet(vid, api_key, opener)
    rel = None
    if sn["thumbnail_url"] and sn["thumbnail_url"].startswith("https://i.ytimg.com/"):
        try:
            status, img = opener(sn["thumbnail_url"])
        except FetchError:
            status, img = 0, b""
        if status == 200 and _signature_ok("image", ".jpg", img):
            rel = _store(upload_root, ".jpg", img)
    with transaction(conn):
        mid = rows.insert(conn, "course_media", {
            "course_id": course_id, "kind": "youtube", "source": "youtube_api", "youtube_video_id": vid,
            "source_url": f"https://www.youtube.com/watch?v={vid}", "title": (sn["title"] or "")[:300] or None,
            "description": (sn["description"] or "")[:5000] or None, "stored_path": rel, "mime_type": "jpg" if rel else None,
            "created_by": user["id"]})
        details = {"media_id": mid, "video_id": vid}
        if found_on:
            details["found_on"] = found_on
        log_event(conn, "media_youtube_linked", user_id=user["id"], entity_type="nptel_course", entity_id=course_id,
                  details=details)
    return mid


def find_on_nptel(conn, course_id: int, *, user: dict, fetcher: PoliteFetcher, api_key: str = "",
                  opener=None, upload_root: Path | None = None) -> int:
    """Read the course page and its first lesson page on nptel.ac.in; store the published intro MP4 link.
    Many NPTEL courses publish their introduction only on YouTube (no MP4). Then the YouTube id that the
    course page itself names is linked through the official YouTube Data API (title, description, thumbnail)."""
    c = _course(conn, course_id)
    url = c["url"] or ""
    if not url.startswith(catalog_parsers.NPTEL_BASE + "/courses/"):
        raise ServiceError("validation", "Only NPTEL courses with an nptel.ac.in/courses link can be looked up on NPTEL.", 400)
    try:
        intro = catalog_parsers.parse_nptel_intro(fetcher.get(url))
        lesson = catalog_parsers.parse_nptel_lesson_media(fetcher.get(intro["lesson_url"])) if intro["lesson_url"] else None
    except catalog_parsers.FormatChanged as exc:
        raise ServiceError("format_changed", f"NPTEL's page layout has changed ({exc}); nothing was stored.", 502) from None
    except FetchError as exc:
        raise ServiceError("fetch_failed", f"NPTEL could not be read: {exc.reason}.", 502) from None
    mp4 = lesson["mp4_url"] if lesson else None
    if not mp4:
        yt_only = intro["youtube_id"] or (lesson or {}).get("youtube_id")
        if not yt_only:
            raise ServiceError("not_found", "NPTEL does not publish a video for this course's introduction.", 404)
        if not api_key:
            raise ServiceError("not_configured", "NPTEL publishes this course's introduction only on YouTube. Set "
                               "YOUTUBE_API_KEY in .env (see docs/INSTALL.md) to link its details.", 409)
        return add_youtube(conn, course_id, yt_only, user=user, api_key=api_key, opener=opener,
                           upload_root=upload_root, found_on=url)
    if not fetcher.allowed(mp4):
        raise ServiceError("disallowed", "The NPTEL media server's robots.txt does not allow reading this video.", 409)
    yt = intro["youtube_id"] or (lesson or {}).get("youtube_id")
    if conn.execute("SELECT 1 FROM course_media WHERE course_id = ? AND source = 'nptel_site' AND source_url = ?",
                    (course_id, mp4)).fetchone():
        raise ServiceError("conflict", "This course's NPTEL intro video is already linked.", 409)
    with transaction(conn):
        mid = rows.insert(conn, "course_media", {
            "course_id": course_id, "kind": "video", "source": "nptel_site", "source_url": mp4,
            "youtube_video_id": yt if yt and not conn.execute(
                "SELECT 1 FROM course_media WHERE course_id = ? AND youtube_video_id = ?", (course_id, yt)).fetchone() else None,
            "title": intro["title"], "mime_type": "mp4",
            "description": ("NPTEL says a transcript exists for this lecture." if lesson.get("transcript_available")
                            else "NPTEL lists no transcript for this lecture; speech is turned into text here."
                            if lesson.get("transcript_available") is False else None),
            "created_by": user["id"]})
        log_event(conn, "media_nptel_found", user_id=user["id"], entity_type="nptel_course", entity_id=course_id,
                  details={"media_id": mid, "url": mp4})
    return mid


# ---------------------------------------------------------------- analysis
def _transcript_from_file(path: Path, ext: str) -> str:
    data = path.read_bytes()
    if ext == ".pdf":
        import pymupdf
        with pymupdf.open(stream=data, filetype="pdf") as doc:
            text = "\n".join(page.get_text() for page in doc)
    else:
        text = data.decode("utf-8", errors="replace")
        if ext in (".srt", ".vtt"):
            lines = [ln for ln in text.splitlines() if ln.strip() and not ln.strip().isdigit() and "-->" not in ln
                     and not ln.startswith("WEBVTT")]
            text = "\n".join(lines)
    return text


def analyse(conn, media_id: int, *, user: dict, speech, vision, text_embedder, upload_root: Path,
            fetcher: PoliteFetcher | None = None) -> dict:
    m = rows.get(conn, "course_media", media_id)
    if m is None:
        raise not_found("Media")
    seconds = float(settings.get(conn, "multimodal.analyse_seconds"))
    every = float(settings.get(conn, "multimodal.frame_every_seconds"))
    with transaction(conn):
        rows.update(conn, "course_media", media_id, {"status": "processing", "error": None})

    notes: list[str] = []
    segments: list[dict] = []
    images: list[tuple[float | None, object]] = []
    transcript, t_source, language, duration, analysed_s = None, None, None, None, None
    try:
        source = None
        if m["stored_path"]:
            source = str(resolve_stored(upload_root, m["stored_path"]))
        elif m["source"] == "nptel_site" and m["source_url"]:
            if fetcher is not None and not fetcher.allowed(m["source_url"]):
                raise MediaReadError("The NPTEL media server's robots.txt does not allow reading this video.")
            source = m["source_url"]

        if m["kind"] in ("video", "audio") and source:
            got = read_intro(source, seconds=seconds, frame_every=every, want_frames=m["kind"] == "video")
            duration, analysed_s = got["duration"], got["analysed_seconds"]
            images = list(got["frames"])
            if got["audio"] is not None:
                try:
                    res = speech.transcribe(got["audio"])
                    segments = mm.chunk_segments(res["segments"])
                    transcript = " ".join(s["text"] for s in res["segments"]) or None
                    t_source, language = ("speech_model", res.get("language")) if transcript else (None, None)
                    if not transcript:
                        notes.append("No speech was found in the analysed part.")
                except ModelUnavailable as exc:
                    notes.append(f"Speech model not available: {exc.reason}")
            else:
                notes.append("The file has no audio track.")
        elif m["kind"] == "image" and source:
            images = [(None, image_from_bytes(Path(source).read_bytes()))]
        elif m["kind"] == "transcript" and source:
            transcript = _transcript_from_file(Path(source), Path(source).suffix.lower()).strip() or None
            if not transcript:
                raise MediaReadError("The transcript file has no readable text.")
            segments, t_source = mm.chunk_text(transcript), "upload"
        elif m["kind"] == "youtube":
            text = " ".join(x for x in (m["title"], m["description"]) if x)
            if text.strip():
                transcript, t_source = text, "youtube_description"
                segments = mm.chunk_text(text)
            if source:
                try:
                    images = [(None, image_from_bytes(Path(source).read_bytes()))]
                except MediaReadError as exc:
                    notes.append(f"Thumbnail skipped: {exc}")
        if m["kind"] == "transcript" and m["source"] != "upload":
            t_source = "nptel_site"

        frame_rows, labels = [], None
        if images:
            try:
                vecs = vision.encode_images([im for _, im in images])
                keys = list(mm.VISUAL_LABELS)
                label_vecs = vision.encode_texts([mm.VISUAL_LABELS[k] for k in keys])
                labels = mm.visual_label_shares(vecs, label_vecs, keys)
                for i, ((t, im), vec) in enumerate(zip(images, vecs)):
                    buf_path = None
                    try:
                        import io
                        b = io.BytesIO()
                        im.convert("RGB").save(b, format="JPEG", quality=70)
                        buf_path = _store(upload_root, ".jpg", b.getvalue(), sub="frames")
                    except Exception:
                        log.warning("Could not save a frame preview")
                    frame_rows.append({"seq": i, "at_sec": t, "image_path": buf_path, "model_name": vision.name,
                                       "dim": int(vec.shape[0]), "vector": np.asarray(vec, dtype=np.float32).tobytes()})
            except ModelUnavailable as exc:
                notes.append(f"Image model not available: {exc.reason}")

        if segments and text_embedder is not None:
            try:  # warm the text-vector cache so recommendations do not wait for it
                embedding_service.embed(conn, text_embedder, [s["text"] for s in segments])
            except Exception as exc:  # the text model is optional at this stage; matching will say so
                notes.append(f"Text model not available yet ({type(exc).__name__}); topic matching will retry.")

        if not segments and not frame_rows:
            raise MediaReadError("Nothing could be analysed: " + ("; ".join(notes) if notes else "no speech, text or frames found."))

        old_frames = [r[0] for r in conn.execute("SELECT image_path FROM media_frames WHERE media_id = ?", (media_id,))]
        with transaction(conn):
            conn.execute("DELETE FROM media_segments WHERE media_id = ?", (media_id,))
            conn.execute("DELETE FROM media_frames WHERE media_id = ?", (media_id,))
            for i, s in enumerate(segments):
                rows.insert(conn, "media_segments", {"media_id": media_id, "seq": i, "start_sec": s["start"],
                                                     "end_sec": s["end"], "text": s["text"][:4000]})
            for fr in frame_rows:
                rows.insert(conn, "media_frames", {"media_id": media_id, **fr})
            rows.update(conn, "course_media", media_id, {
                "status": "analysed", "error": "; ".join(notes) or None,
                "transcript_text": (transcript or None) and transcript[:100000], "transcript_source": t_source,
                "transcript_language": language, "duration_seconds": duration, "analysed_seconds": analysed_s,
                "speech_model": getattr(speech, "name", None) if t_source == "speech_model" else None,
                "vision_model": vision.name if frame_rows else None,
                "visual_labels_json": json.dumps(labels) if labels else None,
                "key_terms_json": json.dumps(mm.key_terms([s["text"] for s in segments])) if segments else None,
                "analysed_at": _now(conn)})
            log_event(conn, "media_analysed", user_id=user["id"], entity_type="course_media", entity_id=media_id,
                      details={"segments": len(segments), "frames": len(frame_rows), "notes": notes})
        for p in old_frames:
            _delete_file(upload_root, p)
    except (MediaReadError, ServiceError) as exc:
        msg = str(exc) if isinstance(exc, MediaReadError) else exc.message
        with transaction(conn):
            rows.update(conn, "course_media", media_id, {"status": "failed", "error": msg[:1000]})
            log_event(conn, "media_analysis_failed", user_id=user["id"], entity_type="course_media", entity_id=media_id,
                      details={"error": msg[:300]})
    return item(conn, media_id)


def _now(conn) -> str:
    return conn.execute("SELECT strftime('%Y-%m-%dT%H:%M:%SZ', 'now')").fetchone()[0]


# ---------------------------------------------------------------- reading
def item(conn, media_id: int) -> dict:
    m = rows.get(conn, "course_media", media_id)
    if m is None:
        raise not_found("Media")
    frames = [dict(r) for r in conn.execute("SELECT id, seq, at_sec, image_path IS NOT NULL AS has_image FROM media_frames "
                                            "WHERE media_id = ? ORDER BY seq", (media_id,))]
    nseg = conn.execute("SELECT COUNT(*) FROM media_segments WHERE media_id = ?", (media_id,)).fetchone()[0]
    t = m["transcript_text"] or ""
    return {"id": m["id"], "course_id": m["course_id"], "kind": m["kind"], "kind_label": KIND_LABELS[m["kind"]],
            "source": m["source"], "source_label": SOURCE_LABELS[m["source"]], "source_url": m["source_url"],
            "youtube_video_id": m["youtube_video_id"], "title": m["title"], "description": m["description"],
            "original_filename": m["original_filename"], "size_bytes": m["size_bytes"], "status": m["status"],
            "notes": m["error"], "duration_seconds": m["duration_seconds"], "analysed_seconds": m["analysed_seconds"],
            "transcript_source": m["transcript_source"], "transcript_language": m["transcript_language"],
            "transcript_preview": (t[:600] + ("…" if len(t) > 600 else "")) if t else None,
            "transcript_words": len(t.split()) if t else 0,
            "speech_model": m["speech_model"], "vision_model": m["vision_model"],
            "visual_labels": json.loads(m["visual_labels_json"]) if m["visual_labels_json"] else [],
            "key_terms": json.loads(m["key_terms_json"]) if m["key_terms_json"] else [],
            "segments": nseg, "frames": frames, "collected_at": m["collected_at"], "analysed_at": m["analysed_at"]}


def list_for_course(conn, course_id: int) -> list[dict]:
    _course(conn, course_id)
    return [item(conn, r[0]) for r in conn.execute("SELECT id FROM course_media WHERE course_id = ? ORDER BY id", (course_id,))]


def frame_file(conn, frame_id: int, upload_root: Path) -> Path:
    r = conn.execute("SELECT image_path FROM media_frames WHERE id = ?", (frame_id,)).fetchone()
    if r is None or not r[0]:
        raise not_found("Frame")
    path = resolve_stored(upload_root, r[0])
    if not path.exists():
        raise not_found("Frame")
    return path


def delete(conn, media_id: int, *, user: dict, upload_root: Path) -> None:
    m = rows.get(conn, "course_media", media_id)
    if m is None:
        raise not_found("Media")
    frames = [r[0] for r in conn.execute("SELECT image_path FROM media_frames WHERE media_id = ?", (media_id,))]
    with transaction(conn):
        rows.delete(conn, "course_media", media_id)
        log_event(conn, "media_deleted", user_id=user["id"], entity_type="nptel_course", entity_id=m["course_id"],
                  details={"media_id": media_id, "kind": m["kind"]})
    for p in [m["stored_path"], *frames]:
        _delete_file(upload_root, p)


def overview(conn) -> dict:
    by_status = {r[0]: r[1] for r in conn.execute("SELECT status, COUNT(*) FROM course_media GROUP BY status")}
    courses = conn.execute("SELECT COUNT(DISTINCT course_id) FROM course_media WHERE status = 'analysed'").fetchone()[0]
    total = conn.execute("SELECT COUNT(*) FROM nptel_courses").fetchone()[0]
    recent = [dict(r) for r in conn.execute(
        """SELECT m.id, m.course_id, n.title AS course_title, m.kind, m.source, m.status, m.analysed_at, m.collected_at
           FROM course_media m JOIN nptel_courses n ON n.id = m.course_id ORDER BY m.id DESC LIMIT 20""")]
    for r in recent:
        r["kind_label"], r["source_label"] = KIND_LABELS[r["kind"]], SOURCE_LABELS[r["source"]]
    return {"media_by_status": {k: by_status.get(k, 0) for k in ("pending", "processing", "analysed", "failed")},
            "courses_with_video_evidence": courses, "courses_total": total, "recent": recent}


def video_evidence(conn, course_ids: list[int]) -> dict[int, dict]:
    """Analysed evidence per course: transcript pieces ({text, start, media_id}) and key-frame vectors
    (all analysed media of the course pooled)."""
    if not course_ids:
        return {}
    marks = ",".join("?" for _ in course_ids)
    out: dict[int, dict] = {}
    for r in conn.execute(f"SELECT id, course_id, kind, source, title FROM course_media WHERE status = 'analysed' "
                          f"AND course_id IN ({marks}) ORDER BY id", tuple(course_ids)):
        e = out.setdefault(r["course_id"], {"media": [], "segments": [], "frames": [], "frame_model": None})
        e["media"].append({"id": r["id"], "kind": r["kind"], "source": r["source"], "title": r["title"]})
        e["segments"] += [{"text": s["text"], "start": s["start_sec"], "media_id": r["id"]} for s in conn.execute(
            "SELECT text, start_sec FROM media_segments WHERE media_id = ? ORDER BY seq", (r["id"],))]
        for f in conn.execute("SELECT model_name, dim, vector FROM media_frames WHERE media_id = ? ORDER BY seq", (r["id"],)):
            e["frames"].append(np.frombuffer(f["vector"], dtype=np.float32, count=f["dim"]))
            e["frame_model"] = f["model_name"]
    for e in out.values():
        e["frames"] = np.vstack(e["frames"]) if e["frames"] else np.zeros((0, 0), dtype=np.float32)
    return out
