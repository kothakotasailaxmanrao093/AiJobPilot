"""Profile domain model: the facts JobPilot may use when applying for jobs.

Provenance rule: the profile only ever holds facts the user has confirmed.
Each field records where its value came from (typed by the user, or accepted
from a resume suggestion) and when it was confirmed. Unconfirmed resume
extractions live on the resume as suggestions and never reach the profile
until the user accepts them.
"""

from datetime import datetime
from enum import StrEnum
from typing import Any, Final

from pydantic import BaseModel


class FieldSource(StrEnum):
    USER = "USER"
    RESUME_EXTRACTION = "RESUME_EXTRACTION"


class FieldProvenance(BaseModel):
    source: FieldSource
    resume_id: str | None = None
    verified_at: datetime


# The editable profile fields, in display order.
PROFILE_FIELD_NAMES: Final = (
    "headline",
    "phone",
    "location",
    "linkedin_url",
    "github_url",
    "portfolio_url",
    "summary",
    "skills",
    "years_of_experience",
    "work_authorization",
)


class Profile(BaseModel):
    """A profile as stored in the `profiles` collection (one per user)."""

    user_id: str
    headline: str | None = None
    phone: str | None = None
    location: str | None = None
    linkedin_url: str | None = None
    github_url: str | None = None
    portfolio_url: str | None = None
    summary: str | None = None
    skills: list[str] = []
    years_of_experience: int | None = None
    work_authorization: str | None = None
    field_sources: dict[str, FieldProvenance] = {}
    created_at: datetime | None = None
    updated_at: datetime | None = None

    def field_values(self) -> dict[str, Any]:
        return {name: getattr(self, name) for name in PROFILE_FIELD_NAMES}

    @classmethod
    def empty(cls, user_id: str) -> "Profile":
        return cls(user_id=user_id)

    @classmethod
    def from_document(cls, document: dict[str, Any]) -> "Profile":
        return cls(**{k: v for k, v in document.items() if k != "_id"})


def is_blank(value: Any) -> bool:
    return value is None or value == "" or value == []
