"""Resume records. The file bytes live in GridFS; this is the metadata."""

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel

from app.modules.resumes.file_validation import ResumeFileKind
from app.modules.resumes.suggestions import ResumeSuggestions


class ResumeStatus(StrEnum):
    PARSED = "PARSED"  # Text was extracted; suggestions are available.
    PARSE_FAILED = "PARSE_FAILED"  # Stored, but no usable text (see parse_error).


class Resume(BaseModel):
    """A document in the `resumes` collection."""

    id: str
    user_id: str
    file_id: str
    filename: str
    content_type: str
    kind: ResumeFileKind
    size_bytes: int
    status: ResumeStatus
    parse_error: str | None = None
    page_count: int | None = None
    text: str = ""
    suggestions: ResumeSuggestions = ResumeSuggestions()
    is_default: bool = False
    created_at: datetime

    @classmethod
    def from_document(cls, document: dict[str, Any]) -> "Resume":
        return cls(id=str(document["_id"]), **{k: v for k, v in document.items() if k != "_id"})
