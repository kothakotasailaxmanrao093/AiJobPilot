"""What kind of jobs the user wants. Used for matching from Phase 4 onwards.

Automation settings (daily limits, auto-apply) are added in Phase 7; nothing
here can make JobPilot apply for anything.
"""

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel


class WorkplacePreference(StrEnum):
    REMOTE_ONLY = "REMOTE_ONLY"
    HYBRID_OR_REMOTE = "HYBRID_OR_REMOTE"
    ANY = "ANY"


class EmploymentType(StrEnum):
    FULL_TIME = "FULL_TIME"
    PART_TIME = "PART_TIME"
    CONTRACT = "CONTRACT"
    INTERNSHIP = "INTERNSHIP"


class ApplicationPreferences(BaseModel):
    """A document in `application_preferences` (one per user)."""

    user_id: str
    desired_titles: list[str] = []
    locations: list[str] = []
    workplace: WorkplacePreference = WorkplacePreference.ANY
    employment_types: list[EmploymentType] = [EmploymentType.FULL_TIME]
    minimum_salary: int | None = None
    salary_currency: str | None = None
    excluded_companies: list[str] = []
    updated_at: datetime | None = None

    @classmethod
    def defaults(cls, user_id: str) -> "ApplicationPreferences":
        return cls(user_id=user_id)

    @classmethod
    def from_document(cls, document: dict[str, Any]) -> "ApplicationPreferences":
        return cls(**{k: v for k, v in document.items() if k not in ("_id", "created_at")})
