"""Request and response bodies for /applications."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.common.schemas import ApiModel
from app.modules.applications.models import (
    ALLOWED_TRANSITIONS,
    Application,
    ApplicationAnswer,
    ApplicationEvent,
    ApplicationOrigin,
    ApplicationStatus,
    JobSnapshot,
)
from app.modules.matching.models import EligibilityCheck

Note = Annotated[str, Field(max_length=1000)]


class PrepareApplicationRequest(ApiModel):
    job_id: str = Field(min_length=1, max_length=64)


class PrepareForMatchesRequest(ApiModel):
    """Prepare drafts for every eligible match scoring at least `min_score`."""

    min_score: int = Field(default=75, ge=50, le=100)
    limit: int = Field(default=20, ge=1, le=50)


class UpdateApplicationRequest(ApiModel):
    cover_letter: str | None = Field(default=None, max_length=10_000)
    notes: str | None = Field(default=None, max_length=5000)
    resume_id: str | None = Field(default=None, max_length=64)
    clear_resume: bool = False


class StatusNoteRequest(ApiModel):
    note: Note | None = None


class OutcomeRequest(ApiModel):
    status: Literal["INTERVIEWING", "OFFER", "REJECTED"]
    note: Note | None = None


class ApplicationSummaryResponse(BaseModel):
    id: str
    job_id: str
    status: ApplicationStatus
    origin: ApplicationOrigin
    job: JobSnapshot
    match_score: int | None
    created_at: datetime
    updated_at: datetime
    submitted_at: datetime | None

    @classmethod
    def from_application(cls, application: Application) -> "ApplicationSummaryResponse":
        return cls(**application.model_dump(include=set(cls.model_fields)))


class ApplicationResponse(ApplicationSummaryResponse):
    resume_id: str | None
    resume_filename: str | None
    cover_letter: str
    answers: list[ApplicationAnswer]
    notes: str
    approved_at: datetime | None
    closed_at: datetime | None
    # What the user can do next, so the UI never offers a refused action.
    allowed_next: list[ApplicationStatus]

    @classmethod
    def from_application(cls, application: Application) -> "ApplicationResponse":
        return cls(
            **application.model_dump(include=set(cls.model_fields) - {"allowed_next"}),
            allowed_next=sorted(ALLOWED_TRANSITIONS[application.status]),
        )


class PreparedApplicationResponse(BaseModel):
    application: ApplicationResponse
    warnings: list[EligibilityCheck]


class ApplicationEventResponse(BaseModel):
    from_status: ApplicationStatus | None
    to_status: ApplicationStatus
    note: str | None
    created_at: datetime

    @classmethod
    def from_event(cls, event: ApplicationEvent) -> "ApplicationEventResponse":
        return cls(**event.model_dump(include=set(cls.model_fields)))


class BatchPrepareResponse(BaseModel):
    prepared: list[ApplicationSummaryResponse]
    already_prepared: int
    failed: int
