"""Real aggregates for the dashboard. Every number is counted from stored data."""

from datetime import datetime, timedelta

from pydantic import BaseModel

from app.core.clock import utc_now
from app.modules.applications.models import ApplicationStatus
from app.modules.applications.repository import ApplicationRepository
from app.modules.jobs.repositories import JobRepository
from app.modules.matching.service import STRONG_SCORE, MatchingService

WEEKS_SHOWN = 8
# Statuses that mean the employer has responded.
RESPONDED = (ApplicationStatus.INTERVIEWING, ApplicationStatus.OFFER, ApplicationStatus.REJECTED)
APPLIED = (ApplicationStatus.SUBMITTED, *RESPONDED)


class WeekCount(BaseModel):
    week_start: str  # ISO date of the Monday (UTC)
    submitted: int


class DashboardSummary(BaseModel):
    applications_by_status: dict[ApplicationStatus, int]
    applications_to_do: int  # prepared or approved, waiting on the user
    applied_total: int  # ever applied (including those that later got an answer)
    applied_last_30_days: int
    # Share of applied applications (excluding withdrawn ones) that got an
    # answer. None until something has been applied for.
    response_rate: float | None
    submitted_per_week: list[WeekCount]
    eligible_matches: int
    strong_matches: int
    strong_score: int
    best_match_score: int | None
    listed_jobs: int


class DashboardService:
    def __init__(
        self, applications: ApplicationRepository, jobs: JobRepository, matching: MatchingService
    ) -> None:
        self._applications = applications
        self._jobs = jobs
        self._matching = matching

    async def summary(self, user_id: str) -> DashboardSummary:
        now = utc_now()
        raw = await self._applications.count_by_status(user_id)
        by_status = {status: raw.get(status.value, 0) for status in ApplicationStatus}
        applied = sum(by_status[status] for status in APPLIED)
        responded = sum(by_status[status] for status in RESPONDED)
        eligible, strong, best = await self._matching.summary(user_id)
        return DashboardSummary(
            applications_by_status=by_status,
            applications_to_do=by_status[ApplicationStatus.PREPARED]
            + by_status[ApplicationStatus.APPROVED],
            applied_total=applied,
            applied_last_30_days=await self._applications.count_submitted_since(
                user_id, now - timedelta(days=30)
            ),
            response_rate=round(responded / applied, 3) if applied else None,
            submitted_per_week=await self._weekly(user_id, now),
            eligible_matches=eligible,
            strong_matches=strong,
            strong_score=STRONG_SCORE,
            best_match_score=best,
            listed_jobs=await self._jobs.count_listed(),
        )

    async def _weekly(self, user_id: str, now: datetime) -> list[WeekCount]:
        this_monday = (now - timedelta(days=now.weekday())).date()
        first_monday = this_monday - timedelta(weeks=WEEKS_SHOWN - 1)
        since = datetime.combine(first_monday, datetime.min.time(), tzinfo=now.tzinfo)
        counts = {first_monday + timedelta(weeks=index): 0 for index in range(WEEKS_SHOWN)}
        for submitted_at in await self._applications.submitted_times_since(user_id, since):
            day = submitted_at.date()
            counts[day - timedelta(days=day.weekday())] += 1
        return [
            WeekCount(week_start=week.isoformat(), submitted=count)
            for week, count in counts.items()
        ]
