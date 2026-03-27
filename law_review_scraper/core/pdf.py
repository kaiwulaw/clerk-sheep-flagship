"""PDF text extraction via pdfplumber (optional dependency)."""
from __future__ import annotations

import io
import logging

log = logging.getLogger("lrs2026")

try:
    import pdfplumber
    HAS_PDFPLUMBER = True
except ImportError:
    HAS_PDFPLUMBER = False


def extract_pdf_text(pdf_bytes: bytes, max_pages: int = 6) -> str:
    """
    Extract plain text from the first `max_pages` pages of a PDF.
    Returns an empty string if pdfplumber is not installed or extraction fails.
    """
    if not HAS_PDFPLUMBER:
        return ""
    try:
        with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
            return "\n".join(p.extract_text() or "" for p in pdf.pages[:max_pages])
    except Exception as e:
        log.debug(f"pdfplumber error: {e}")
        return ""
