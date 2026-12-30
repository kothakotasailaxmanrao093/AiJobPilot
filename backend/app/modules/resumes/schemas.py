"""Request and response bodies for /resumes."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.common.schemas import ApiModel
from app.modules.resumes.file_validation import ResumeFileKind
from app.modules.resumes.models import Resume, ResumeStatus
from app.modules.resumes.suggestions import ResumeSuggestions

TEXT_PREVIEW_CHARS = 3000

SuggestionField = Literal["phone", "linkedin_url", "github_url", "portfolio_url", "skills"]


class ResumeResponse(BaseModel):
    id: str
    filename: str
    kind: ResumeFileKind
    size_bytes: int
    status: ResumeStatus
    parse_error: str | None
    page_count: int | None
    is_default: bool
    created_at: datetime

    @classmethod
    def from_resume(cls, resume: Resume) -> "ResumeResponse":
        return cls(**resume.model_dump(include=set(cls.model_fields)))


class ResumeDetailResponse(ResumeResponse):
    """One resume with what was found in it, for the review screen."""

    suggestions: ResumeSuggestions
    text_preview: str
    text_length: int

    @classmethod
    def from_resume(cls, resume: Resume) -> "ResumeDetailResponse":
        return cls(
            **ResumeResponse.from_resume(resume).model_dump(),
            suggestions=resume.suggestions,
            text_preview=resume.text[:TEXT_PREVIEW_CHARS],
            text_length=len(resume.text),
        )


class ApplySuggestionsRequest(ApiModel):
    """Which suggestions the user accepts. Values come from the stored
    extraction, never from the client, so provenance cannot be forged."""

    fields: Annotated[list[SuggestionField], Field(min_length=1, max_length=5)]
