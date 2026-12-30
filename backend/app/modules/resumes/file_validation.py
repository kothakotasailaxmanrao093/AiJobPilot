"""Decides whether an uploaded file is an acceptable resume.

The file's real type is read from its bytes; the extension and the browser's
Content-Type are not trusted. The extension must agree with the bytes, so a
DOCX renamed to .pdf (or anything else renamed) is rejected.

DOCX files are ZIP archives, so they are checked for "zip bombs" (tiny files
that expand to gigabytes) by reading the archive's directory, without
decompressing anything.

There is no malware scanner on the free hosting tier. Files are never
executed or rendered by the server: they are only parsed for text, and are
served back to their owner as downloads with `nosniff`.
"""

import io
import re
import unicodedata
import zipfile
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from app.core.errors import ValidationFailedError

PDF_MAGIC: Final = b"%PDF-"
ZIP_MAGIC: Final = b"PK\x03\x04"

DOCX_MAX_UNCOMPRESSED_BYTES: Final = 50 * 1024 * 1024
DOCX_MAX_ENTRIES: Final = 1000
DOCX_MAX_COMPRESSION_RATIO: Final = 200
MAX_FILENAME_LENGTH: Final = 150


class ResumeFileKind(StrEnum):
    PDF = "PDF"
    DOCX = "DOCX"


CONTENT_TYPES: Final = {
    ResumeFileKind.PDF: "application/pdf",
    ResumeFileKind.DOCX: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}
_EXTENSIONS: Final = {".pdf": ResumeFileKind.PDF, ".docx": ResumeFileKind.DOCX}


@dataclass(frozen=True, slots=True)
class ValidatedResumeFile:
    kind: ResumeFileKind
    filename: str
    content_type: str


def _reject(message: str) -> ValidationFailedError:
    return ValidationFailedError(message, details=[{"field": "file", "message": message}])


def clean_filename(raw_filename: str | None) -> str:
    """A display-safe file name: no folders, control characters or odd spacing."""
    name = (raw_filename or "").replace("\\", "/").rsplit("/", 1)[-1]
    name = "".join(ch for ch in name if unicodedata.category(ch)[0] != "C")
    name = re.sub(r"\s+", " ", name).strip(" .")
    if len(name) > MAX_FILENAME_LENGTH:
        stem, dot, extension = name.rpartition(".")
        name = f"{stem[: MAX_FILENAME_LENGTH - len(extension) - 1]}{dot}{extension}"
    return name


def detect_kind(content: bytes) -> ResumeFileKind | None:
    if content.startswith(PDF_MAGIC):
        return ResumeFileKind.PDF
    if content.startswith(ZIP_MAGIC) and _is_docx_archive(content):
        return ResumeFileKind.DOCX
    return None


def _is_docx_archive(content: bytes) -> bool:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            names = set(archive.namelist())
    except (zipfile.BadZipFile, ValueError):
        return False
    return "[Content_Types].xml" in names and "word/document.xml" in names


def _check_docx_archive(content: bytes) -> None:
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        entries = archive.infolist()
        if len(entries) > DOCX_MAX_ENTRIES:
            raise _reject("This Word file has an unusual structure and cannot be accepted.")
        total_uncompressed = 0
        for entry in entries:
            if entry.flag_bits & 0x1:
                raise _reject("Password-protected Word files are not supported.")
            total_uncompressed += entry.file_size
            if (
                entry.compress_size > 0
                and entry.file_size / entry.compress_size > DOCX_MAX_COMPRESSION_RATIO
            ):
                raise _reject("This Word file expands to an unsafe size and cannot be accepted.")
        if total_uncompressed > DOCX_MAX_UNCOMPRESSED_BYTES:
            raise _reject("This Word file expands to an unsafe size and cannot be accepted.")


def validate_resume_file(
    raw_filename: str | None, content: bytes, *, max_bytes: int
) -> ValidatedResumeFile:
    """Return the file's verified type, or raise a validation error a user can act on."""
    if not content:
        raise _reject("The file is empty.")
    if len(content) > max_bytes:
        raise _reject(f"The file is larger than {max_bytes // (1024 * 1024)} MB.")

    filename = clean_filename(raw_filename)
    extension = ("." + filename.rsplit(".", 1)[-1].lower()) if "." in filename else ""
    claimed_kind = _EXTENSIONS.get(extension)
    if claimed_kind is None:
        raise _reject("Upload a PDF (.pdf) or Word (.docx) file.")

    actual_kind = detect_kind(content)
    if actual_kind is None or actual_kind is not claimed_kind:
        raise _reject(
            f"This file is not a real {extension[1:].upper()} file. "
            "Export your resume as PDF or DOCX and try again."
        )
    if actual_kind is ResumeFileKind.DOCX:
        _check_docx_archive(content)

    return ValidatedResumeFile(
        kind=actual_kind, filename=filename, content_type=CONTENT_TYPES[actual_kind]
    )
