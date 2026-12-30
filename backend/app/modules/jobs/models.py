"""Job discovery domain: job sources (boards an admin added) and jobs."""

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel

from app.integrations.job_boards.base import EmploymentType, JobProvider, Workplace


class SyncStatus(StrEnum):
    IDLE = "IDLE"
    RUNNING = "RUNNING"


class SourceHealth(StrEnum):
    NEVER_SYNCED = "NEVER_SYNCED"
    HEALTHY = "HEALTHY"
    FAILING = "FAILING"
    DISABLED = "DISABLED"


class SyncState(BaseModel):
    status: SyncStatus = SyncStatus.IDLE
    last_started_at: datetime | None = None
    last_finished_at: datetime | None = None
    last_success_at: datetime | None = None
    last_error: str | None = None
    consecutive_failures: int = 0
    jobs_active: int = 0
    jobs_added_last_run: int = 0
    jobs_closed_last_run: int = 0


class JobSource(BaseModel):
    """A company job board to read, e.g. Greenhouse board "gitlab"."""

    id: str
    provider: JobProvider
    board_token: str
    company_name: str
    is_enabled: bool = True
    created_by: str
    created_at: datetime
    sync: SyncState = SyncState()

    @property
    def health(self) -> SourceHealth:
        if not self.is_enabled:
            return SourceHealth.DISABLED
        if self.sync.consecutive_failures > 0:
            return SourceHealth.FAILING
        if self.sync.last_success_at is None:
            return SourceHealth.NEVER_SYNCED
        return SourceHealth.HEALTHY

    @classmethod
    def from_document(cls, document: dict[str, Any]) -> "JobSource":
        return cls(id=str(document["_id"]), **{k: v for k, v in document.items() if k != "_id"})


class Salary(BaseModel):
    minimum: float | None = None
    maximum: float | None = None
    currency: str | None = None
    interval: str | None = None


MANUAL_SOURCE_PREFIX = "manual:"


def manual_source_id(user_id: str) -> str:
    """The source id of the jobs one user added by hand ("manual:<user id>")."""
    return f"{MANUAL_SOURCE_PREFIX}{user_id}"


class Job(BaseModel):
    """A job in the `jobs` collection.

    Jobs read from a job board are shared: every user sees them. A job a user
    added by hand (pasting its link and details) has `owner_user_id` set and no
    provider, and only that user can see it.
    """

    id: str
    source_id: str
    provider: JobProvider | None = None  # None: added by hand.
    owner_user_id: str | None = None
    external_id: str
    title: str
    company_name: str
    location: str | None = None
    workplace: Workplace = Workplace.UNKNOWN
    employment_type: EmploymentType | None = None
    department: str | None = None
    description: str = ""
    apply_url: str
    salary: Salary | None = None
    posted_at: datetime | None = None
    source_updated_at: datetime | None = None
    is_active: bool = True
    duplicate_of: str | None = None
    first_seen_at: datetime
    last_seen_at: datetime
    closed_at: datetime | None = None
    # Read from the posting at sync time for matching (Phase 4). Jobs synced
    # before Phase 4 have none until matching backfills them.
    skills: list[str] = []
    min_years_experience: int | None = None
    signals_version: int | None = None

    @property
    def is_manual(self) -> bool:
        return self.owner_user_id is not None

    @classmethod
    def from_document(cls, document: dict[str, Any]) -> "Job":
        fields = {
            k: v
            for k, v in document.items()
            if k not in ("_id", "dedupe_fingerprint", "company_key", "search_text")
        }
        return cls(id=str(document["_id"]), **fields)
