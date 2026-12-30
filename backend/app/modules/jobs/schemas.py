"""Request and response bodies for /jobs and /admin/job-sources."""

from datetime import datetime
from urllib.parse import urlparse

from pydantic import BaseModel, Field, field_validator

from app.common.schemas import ApiModel
from app.integrations.job_boards.base import (
    EmploymentType,
    JobProvider,
    Workplace,
    board_page_url,
)
from app.modules.jobs.models import Job, JobSource, Salary, SourceHealth, SyncState
from app.modules.jobs.suggestions import BoardGroup, SuggestedBoard
from app.modules.jobs.sync_service import SyncOutcome


class JobSummaryResponse(BaseModel):
    id: str
    title: str
    company_name: str
    location: str | None
    workplace: Workplace
    employment_type: EmploymentType | None
    department: str | None
    salary: Salary | None
    posted_at: datetime | None
    provider: JobProvider | None  # None for a job the user added by hand.
    added_by_you: bool = False

    @classmethod
    def from_job(cls, job: Job) -> "JobSummaryResponse":
        return cls(
            **job.model_dump(include=set(cls.model_fields) - {"added_by_you"}),
            added_by_you=job.is_manual,
        )


class JobDetailResponse(JobSummaryResponse):
    description: str
    apply_url: str
    is_active: bool
    first_seen_at: datetime
    last_seen_at: datetime
    closed_at: datetime | None

    @classmethod
    def from_job(cls, job: Job) -> "JobDetailResponse":
        return cls(
            **job.model_dump(include=set(cls.model_fields) - {"added_by_you"}),
            added_by_you=job.is_manual,
        )


class AddManualJobRequest(ApiModel):
    """A job the user found elsewhere, typed in by them. Nothing is fetched."""

    url: str = Field(min_length=8, max_length=2000, description="The job's web address")
    title: str = Field(min_length=1, max_length=200)
    company_name: str = Field(min_length=1, max_length=120)
    location: str | None = Field(default=None, max_length=200)
    workplace: Workplace = Workplace.UNKNOWN
    employment_type: EmploymentType | None = None
    description: str = Field(default="", max_length=15_000)

    @field_validator("url")
    @classmethod
    def _web_address(cls, value: str) -> str:
        value = value.strip()
        parsed = urlparse(value)
        # Only links people can open: no javascript:, data: or file: addresses.
        if parsed.scheme not in ("http", "https") or not parsed.hostname or " " in value:
            raise ValueError("Paste the job's full web address, starting with https://.")
        return value

    @field_validator("title", "company_name")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Required.")
        return value

    @field_validator("location")
    @classmethod
    def _optional_text(cls, value: str | None) -> str | None:
        return (value or "").strip() or None

    @field_validator("description")
    @classmethod
    def _trimmed(cls, value: str) -> str:
        return value.strip()


class CreateJobSourceRequest(ApiModel):
    provider: JobProvider
    board_token: str = Field(min_length=1, max_length=100)
    company_name: str = Field(min_length=1, max_length=120)


class UpdateJobSourceRequest(ApiModel):
    company_name: str | None = Field(default=None, min_length=1, max_length=120)
    is_enabled: bool | None = None


class JobSourceResponse(BaseModel):
    id: str
    provider: JobProvider
    board_token: str
    company_name: str
    is_enabled: bool
    health: SourceHealth
    sync: SyncState
    board_url: str
    created_at: datetime

    @classmethod
    def from_source(cls, source: JobSource) -> "JobSourceResponse":
        return cls(
            **source.model_dump(include={"id", "provider", "board_token", "company_name",
                                         "is_enabled", "sync", "created_at"}),
            health=source.health,
            board_url=board_page_url(source.provider, source.board_token),
        )  # fmt: skip


class SyncResultResponse(BaseModel):
    source: JobSourceResponse
    succeeded: bool
    added: int
    closed: int
    seen: int
    error: str | None

    @classmethod
    def from_outcome(cls, outcome: SyncOutcome) -> "SyncResultResponse":
        return cls(
            source=JobSourceResponse.from_source(outcome.source),
            succeeded=outcome.succeeded,
            added=outcome.added,
            closed=outcome.closed,
            seen=outcome.seen,
            error=outcome.error,
        )


class SuggestedBoardResponse(BaseModel):
    provider: JobProvider
    board_token: str
    company_name: str
    group: BoardGroup
    board_url: str

    @classmethod
    def from_board(cls, board: SuggestedBoard) -> "SuggestedBoardResponse":
        return cls(
            provider=board.provider,
            board_token=board.board_token,
            company_name=board.company_name,
            group=board.group,
            board_url=board_page_url(board.provider, board.board_token),
        )


class JobFeedResponse(BaseModel):
    """A job feed (jobs from many companies) and whether it is on."""

    provider: JobProvider
    name: str
    country: str  # The source's board token: a country (Adzuna) or region ("india").
    configured: bool  # It can be turned on (Adzuna: its API key is in the settings).
    source_id: str | None  # Set once an admin has added it.
