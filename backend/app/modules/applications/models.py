"""Applications the user prepares, approves and submits on the employer's site.

JobPilot never submits to an employer by itself: the public Greenhouse and
Lever application APIs need the employer's own API key, so the only
permitted channel for a job seeker is the employer's apply page. JobPilot
prepares everything, the user approves, applies on the company site, and
confirms; tracking continues from there.
"""

from datetime import datetime
from enum import StrEnum
from typing import Any, Final

from pydantic import BaseModel


class ApplicationStatus(StrEnum):
    PREPARED = "PREPARED"  # drafted; the user is reviewing it
    APPROVED = "APPROVED"  # the user approved the packet; ready to apply
    SUBMITTED = "SUBMITTED"  # the user confirmed they applied on the company site
    INTERVIEWING = "INTERVIEWING"
    OFFER = "OFFER"
    REJECTED = "REJECTED"
    WITHDRAWN = "WITHDRAWN"


class ApplicationOrigin(StrEnum):
    USER = "USER"
    AUTOMATION = "AUTOMATION"  # prepared by the daily automation; still needs approval


# Which status may follow which. Everything else is refused.
ALLOWED_TRANSITIONS: Final[dict[ApplicationStatus, frozenset[ApplicationStatus]]] = {
    ApplicationStatus.PREPARED: frozenset(
        {ApplicationStatus.APPROVED, ApplicationStatus.WITHDRAWN}
    ),
    ApplicationStatus.APPROVED: frozenset(
        {ApplicationStatus.PREPARED, ApplicationStatus.SUBMITTED, ApplicationStatus.WITHDRAWN}
    ),
    ApplicationStatus.SUBMITTED: frozenset(
        {
            ApplicationStatus.INTERVIEWING,
            ApplicationStatus.OFFER,
            ApplicationStatus.REJECTED,
            ApplicationStatus.WITHDRAWN,
        }
    ),
    ApplicationStatus.INTERVIEWING: frozenset(
        {ApplicationStatus.OFFER, ApplicationStatus.REJECTED, ApplicationStatus.WITHDRAWN}
    ),
    ApplicationStatus.OFFER: frozenset({ApplicationStatus.WITHDRAWN}),
    ApplicationStatus.REJECTED: frozenset(),
    ApplicationStatus.WITHDRAWN: frozenset(),
}
EDITABLE_STATUSES: Final = frozenset({ApplicationStatus.PREPARED, ApplicationStatus.APPROVED})
CLOSED_STATUSES: Final = frozenset({ApplicationStatus.REJECTED, ApplicationStatus.WITHDRAWN})


class JobSnapshot(BaseModel):
    """The job as it was when the application was prepared (jobs can close and be deleted)."""

    title: str
    company_name: str
    location: str | None = None
    apply_url: str


class ApplicationAnswer(BaseModel):
    """A common application-form answer, copied from the user's confirmed profile."""

    key: str
    label: str
    value: str | None  # None: not in the profile; the form will need it from the user.


class Application(BaseModel):
    id: str
    user_id: str
    job_id: str
    status: ApplicationStatus
    origin: ApplicationOrigin
    job: JobSnapshot
    match_score: int | None = None
    resume_id: str | None = None
    resume_filename: str | None = None
    cover_letter: str = ""
    answers: list[ApplicationAnswer] = []
    notes: str = ""
    created_at: datetime
    updated_at: datetime
    approved_at: datetime | None = None
    submitted_at: datetime | None = None
    closed_at: datetime | None = None
    status_changed_at: datetime

    @classmethod
    def from_document(cls, document: dict[str, Any]) -> "Application":
        return cls(id=str(document["_id"]), **{k: v for k, v in document.items() if k != "_id"})


class ApplicationEvent(BaseModel):
    id: str
    application_id: str
    user_id: str
    from_status: ApplicationStatus | None
    to_status: ApplicationStatus
    note: str | None = None
    created_at: datetime

    @classmethod
    def from_document(cls, document: dict[str, Any]) -> "ApplicationEvent":
        return cls(id=str(document["_id"]), **{k: v for k, v in document.items() if k != "_id"})
