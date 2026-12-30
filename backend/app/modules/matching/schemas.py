"""Response bodies for /matches and /jobs/{id}/match."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from app.modules.jobs.schemas import JobSummaryResponse
from app.modules.matching.models import EligibilityCheck, MatchFactor, MatchResult
from app.modules.matching.service import MatchListing

MissingInput = Literal["DESIRED_TITLES", "SKILLS", "EXPERIENCE", "LOCATIONS"]


class MatchExplanation(BaseModel):
    score: int
    eligible: bool
    factors: list[MatchFactor]
    checks: list[EligibilityCheck]
    matched_skills: list[str]
    missing_skills: list[str]

    @classmethod
    def from_result(cls, result: MatchResult) -> "MatchExplanation":
        return cls(**result.model_dump(include=set(cls.model_fields)))


class MatchSummaryResponse(MatchExplanation):
    job: JobSummaryResponse


class MatchPageResponse(BaseModel):
    items: list[MatchSummaryResponse]
    total: int
    page: int
    page_size: int
    # When the stored matches were calculated (null before the first run).
    computed_at: datetime | None
    # True while another request is recalculating; results may be a little old.
    is_updating: bool
    # Profile gaps that make matching less accurate.
    missing_inputs: list[MissingInput]

    @classmethod
    def from_listing(
        cls, listing: MatchListing, *, page: int, page_size: int
    ) -> "MatchPageResponse":
        return cls(
            items=[
                MatchSummaryResponse(
                    **MatchExplanation.from_result(match).model_dump(),
                    job=JobSummaryResponse.from_job(job),
                )
                for match, job in listing.matches
            ],
            total=listing.total,
            page=page,
            page_size=page_size,
            computed_at=listing.computed_at,
            is_updating=listing.is_updating,
            missing_inputs=listing.missing_inputs,
        )


class JobMatchResponse(MatchExplanation):
    job_id: str
    missing_inputs: list[MissingInput]
