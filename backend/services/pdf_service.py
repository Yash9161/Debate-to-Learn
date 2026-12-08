"""PDF upload validation, safe storage and text extraction (PyMuPDF)."""
from __future__ import annotations

import hashlib
import logging
import uuid
from dataclasses import dataclass
from pathlib import Path

from werkzeug.utils import secure_filename

from backend.services.errors import ServiceError
from backend.services.syllabus_extract import remove_repeated_lines

log = logging.getLogger(__name__)

PDF_MAGIC = b"%PDF-"
SUBDIR = "syllabi"


class ExtractionError(Exception):
    """The PDF is a valid upload but text could not be extracted. Shown to the user as-is."""


@dataclass
class StoredFile:
    relative_path: str        # e.g. "syllabi/3f2c....pdf" (never derived from user input)
    original_filename: str
    sha256: str
    size: int


def validate_pdf_upload(filename: str | None, data: bytes) -> None:
    if not filename:
        raise ServiceError("invalid_file", "Choose a PDF file to upload.", 400, "file")
    if not filename.lower().endswith(".pdf"):
        raise ServiceError("invalid_file", "Only .pdf files are accepted.", 400, "file")
    if not data:
        raise ServiceError("invalid_file", "The file is empty.", 400, "file")
    # The PDF header must appear at the start of the file (spec allows up to 1024 bytes of junk).
    pos = data[:1024].find(PDF_MAGIC)
    if pos < 0:
        raise ServiceError("invalid_file", "This file is not a PDF (its content does not start with %PDF-).", 400, "file")


def store_pdf(upload_root: Path, filename: str, data: bytes) -> StoredFile:
    target_dir = Path(upload_root) / SUBDIR
    target_dir.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4().hex}.pdf"
    (target_dir / name).write_bytes(data)
    return StoredFile(relative_path=f"{SUBDIR}/{name}",
                      original_filename=(secure_filename(filename) or "syllabus.pdf")[:200],
                      sha256=hashlib.sha256(data).hexdigest(), size=len(data))


def resolve_stored(upload_root: Path, relative_path: str) -> Path:
    """Resolve a stored path and refuse anything outside the upload folder."""
    root = (Path(upload_root) / SUBDIR).resolve()
    path = (Path(upload_root) / relative_path).resolve()
    if root not in path.parents:
        raise ServiceError("not_found", "File not found.", 404)
    return path


def delete_stored(upload_root: Path, relative_path: str | None) -> None:
    if not relative_path:
        return
    try:
        resolve_stored(upload_root, relative_path).unlink(missing_ok=True)
    except (OSError, ServiceError):
        log.warning("Could not delete stored file %s", relative_path)


def extract_text(data: bytes, *, max_pages: int, min_chars: int) -> tuple[str, int]:
    """Return (text, page_count). Raises ExtractionError with a user-facing reason."""
    import pymupdf  # imported lazily so the app still starts if the package is missing

    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception as exc:  # PyMuPDF raises several types for damaged files
        log.info("PDF open failed: %s", exc)
        raise ExtractionError("The PDF could not be opened; the file may be damaged.") from None
    try:
        if doc.needs_pass or doc.is_encrypted:
            raise ExtractionError("The PDF is password-protected. Upload an unprotected copy.")
        if doc.page_count == 0:
            raise ExtractionError("The PDF has no pages.")
        if doc.page_count > max_pages:
            raise ExtractionError(f"The PDF has {doc.page_count} pages; the limit is {max_pages}. "
                                  "Upload only the syllabus pages for this course.")
        pages = []
        for page in doc:
            try:
                pages.append(page.get_text("text", sort=True))
            except Exception as exc:
                log.info("Page text extraction failed: %s", exc)
                raise ExtractionError(f"Text could not be read from page {page.number + 1}.") from None
        text = remove_repeated_lines(pages)
        if len("".join(text.split())) < min_chars:
            raise ExtractionError("No readable text was found. The PDF is probably a scanned image; "
                                  "enter the topics manually (OCR is not supported).")
        return text, doc.page_count
    finally:
        doc.close()
