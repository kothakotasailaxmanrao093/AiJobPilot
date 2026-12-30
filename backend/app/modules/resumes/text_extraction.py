"""Pulls plain text out of a validated PDF or DOCX.

Runs in a worker thread (the parsers are synchronous) with page and character
caps so an unusual file cannot tie up the server for long. Scanned PDFs
(images of text) have no text layer; they are reported as such rather than
guessed at, because there is no OCR on the free tier.
"""

import io
import logging
from dataclasses import dataclass
from typing import Final

from app.modules.resumes.file_validation import ResumeFileKind

logger = logging.getLogger(__name__)

MAX_PDF_PAGES: Final = 30
MAX_TEXT_CHARS: Final = 100_000
MIN_USEFUL_TEXT_CHARS: Final = 50


@dataclass(frozen=True, slots=True)
class ExtractedText:
    text: str
    page_count: int | None
    error: str | None = None


def extract_text(kind: ResumeFileKind, content: bytes) -> ExtractedText:
    """Never raises: a file that cannot be read gives an `error` for the user."""
    try:
        result = _extract_pdf(content) if kind is ResumeFileKind.PDF else _extract_docx(content)
    except Exception:
        logger.info("resume text extraction failed", exc_info=True)
        return ExtractedText(
            text="", page_count=None, error="The file could not be read. It may be damaged."
        )
    if result.error is None and len(result.text.strip()) < MIN_USEFUL_TEXT_CHARS:
        return ExtractedText(
            text=result.text,
            page_count=result.page_count,
            error=(
                "No text was found. The file may be a scanned image; "
                "export it from your editor as a text-based PDF or DOCX."
            ),
        )
    return result


def _extract_pdf(content: bytes) -> ExtractedText:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(content))
    if reader.is_encrypted:
        return ExtractedText(
            text="", page_count=None, error="Password-protected PDFs cannot be read."
        )
    page_count = len(reader.pages)
    parts: list[str] = []
    length = 0
    for page in reader.pages[:MAX_PDF_PAGES]:
        page_text = page.extract_text() or ""
        parts.append(page_text)
        length += len(page_text)
        if length >= MAX_TEXT_CHARS:
            break
    return ExtractedText(text=_normalize("\n".join(parts)), page_count=page_count)


def _extract_docx(content: bytes) -> ExtractedText:
    from docx import Document

    document = Document(io.BytesIO(content))
    parts = [paragraph.text for paragraph in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            parts.append(" | ".join(cell.text for cell in row.cells))
    return ExtractedText(text=_normalize("\n".join(parts)), page_count=None)


def _normalize(text: str) -> str:
    lines = [" ".join(line.split()) for line in text.replace("\x00", "").splitlines()]
    return "\n".join(line for line in lines if line)[:MAX_TEXT_CHARS]
