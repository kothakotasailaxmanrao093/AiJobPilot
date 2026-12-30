"""Calculates, stores and explains a user's job matches.

Matches are recalculated automatically, on the next request, whenever the
inputs change: the user's profile, experience or preferences (compared by a
fingerprint) or the job listing (compared by job count and the latest sync
time). Scoring all listed jobs takes well under a second at this scale, so
no background worker is needed yet.
"""

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Final

from bson import ObjectId

from app.core.clock import utc_now
from app.core.errors import NotFoundError
from app.integrations.job_boards.base import EmploymentType, Workplace
from app.modules.experiences.repository import ExperienceRepository
from app.modules.jobs.models import Job
from app.modules.jobs.repositories import JobRepository, JobSourceRepository
from app.modules.matching.candidate import Candidate, build_candidate
from app.modules.matching.job_signals import SIGNALS_VERSION, extract_job_signals
from app.modules.matching.models import JobMatch, MatchResult
from app.modules.matching.repository import RUNNING, JobMatchRepository, MatchRunRepository
from app.modules.matching.scoring import JobFacts, score_job
from app.modules.notifications.service import NotificationKind, NotificationService
from app.modules.preferences.service import PreferencesService
from app.modules.profiles.models import Profile
from app.modules.profiles.repository import ProfileRepository

logger = logging.getLogger(__name__)

# Bump when scoring rules change so every user's matches are recalculated.
SCORING_VERSION: Final = 1
# Only the best matches are stored (eligible first, then by score).
MAX_STORED_MATCHES: Final = 500
RUN_LOCK_TIMEOUT: Final = timedelta(minutes=2)
# Matches at or above this score are "strong" (and announced when new).
STRONG_SCORE: Final = 75


@dataclass(frozen=True, slots=True)
class MatchListing:
    matches: list[tuple[JobMatch, Job]]
    total: int
    computed_at: datetime | None
    is_updating: bool
    missing_inputs: list[str]


class MatchingService:
    def __init__(
        self,
        profiles: ProfileRepository,
        experiences: ExperienceRepository,
        preferences: PreferencesService,
        jobs: JobRepository,
        sources: JobSourceRepository,
        matches: JobMatchRepository,
        runs: MatchRunRepository,
        notifications: NotificationService | None = None,
    ) -> None:
        self._profiles = profiles
        self._experiences = experiences
        self._preferences = preferences
        self._jobs = jobs
        self._sources = sources
        self._matches = matches
        self._runs = runs
        self._notifications = notifications

    async def list_matches(
        self, user_id: str, *, min_score: int, include_ineligible: bool, skip: int, limit: int
    ) -> MatchListing:
        candidate = await self._candidate(user_id)
        state = await self._ensure_fresh(user_id, candidate)
        stored, total = await self._matches.list(
            user_id,
            min_score=min_score,
            include_ineligible=include_ineligible,
            skip=skip,
            limit=limit,
        )
        jobs = await self._jobs.find_many([match.job_id for match in stored], viewer_id=user_id)
        return MatchListing(
            matches=[(match, jobs[match.job_id]) for match in stored if match.job_id in jobs],
            total=total,
            computed_at=state.get("computed_at") if state else None,
            is_updating=bool(state and state.get("status") == RUNNING),
            missing_inputs=missing_inputs(candidate),
        )

    async def explain(self, user_id: str, job_id: str) -> tuple[MatchResult, list[str]]:
        """Live score for one job (works for closed and duplicate jobs too)."""
        job = await self._jobs.find(job_id, viewer_id=user_id)
        if job is None:
            raise NotFoundError("Job not found.")
        candidate = await self._candidate(user_id)
        if job.signals_version != SIGNALS_VERSION:
            signals = extract_job_signals(job.title, job.description)
            job = job.model_copy(update=signals)
        return score_job(candidate, facts_from_job(job)), missing_inputs(candidate)

    async def _candidate(self, user_id: str) -> Candidate:
        profile = await self._profiles.find(user_id) or Profile.empty(user_id)
        preferences = await self._preferences.get_preferences(user_id)
        experiences = await self._experiences.list_for_user(user_id)
        return build_candidate(profile, preferences, experiences, today=utc_now().date())

    async def _catalogue_version(self, user_id: str) -> str:
        """Changes when the jobs this user can see change (a sync, or a job they added)."""
        latest = await self._sources.latest_sync_finished_at()
        count = await self._jobs.count_listed()
        own = await self._jobs.manual_version(user_id)
        return f"{count}:{latest.isoformat() if latest else '-'}:{own}"

    async def _ensure_fresh(self, user_id: str, candidate: Candidate) -> dict[str, Any] | None:
        fingerprint = f"{SCORING_VERSION}:{SIGNALS_VERSION}:{candidate.fingerprint()}"
        catalogue = await self._catalogue_version(user_id)
        state = await self._runs.find(user_id)
        if (
            state
            and state.get("inputs_fingerprint") == fingerprint
            and state.get("catalogue_version") == catalogue
        ):
            return state
        # MongoDB keeps milliseconds; round now so stored and returned times agree.
        now = utc_now()
        now = now.replace(microsecond=now.microsecond // 1000 * 1000)
        if not await self._runs.claim(user_id, now=now, stale_before=now - RUN_LOCK_TIMEOUT):
            return await self._runs.find(user_id)  # Another request is recalculating.
        previous_strong = (
            await self._matches.strong_job_ids(user_id, min_score=STRONG_SCORE) if state else None
        )
        try:
            scored = await self._score_listed_jobs(user_id, candidate, computed_at=now)
            kept = sorted(scored, key=lambda match: (match.eligible, match.score), reverse=True)
            kept = kept[:MAX_STORED_MATCHES]
            await self._matches.save_run(user_id, kept, computed_at=now)
        except Exception:
            await self._runs.release(user_id)
            raise
        if previous_strong is not None:
            await self._announce_new_strong(user_id, kept, previous_strong)
        logger.info("matches calculated", extra={"jobs_scored": len(scored), "stored": len(kept)})
        return await self._runs.finish(
            user_id, inputs_fingerprint=fingerprint, catalogue_version=catalogue,
            computed_at=now, jobs_scored=len(scored), matches_stored=len(kept),
        )  # fmt: skip

    async def summary(self, user_id: str) -> tuple[int, int, int | None]:
        """(eligible matches, strong matches, best score), freshly calculated."""
        await self._ensure_fresh(user_id, await self._candidate(user_id))
        return await self._matches.counts(user_id, strong_score=STRONG_SCORE)

    async def refresh(self, user_id: str) -> None:
        """Recalculate if anything changed (used by the daily tasks)."""
        await self._ensure_fresh(user_id, await self._candidate(user_id))

    async def best_eligible(self, user_id: str, *, min_score: int, limit: int) -> list[JobMatch]:
        await self.refresh(user_id)
        matches, _ = await self._matches.list(
            user_id, min_score=min_score, include_ineligible=False, skip=0, limit=limit
        )
        return matches

    async def _announce_new_strong(
        self, user_id: str, kept: list[JobMatch], previous: set[str]
    ) -> None:
        # Only after the first calculation, so a new user is not told "40 new matches".
        if self._notifications is None:
            return
        new = [
            m for m in kept if m.eligible and m.score >= STRONG_SCORE and m.job_id not in previous
        ]
        if not new:
            return
        count = len(new)
        await self._notifications.notify(
            user_id,
            NotificationKind.NEW_MATCHES,
            title=f"{count} new strong {'match' if count == 1 else 'matches'}",
            body="New jobs fit your profile and preferences well.",
            link="/app/matches?min=75",
        )

    async def _score_listed_jobs(
        self, user_id: str, candidate: Candidate, *, computed_at: datetime
    ) -> list[JobMatch]:
        documents = await self._jobs.listed_for_matching(user_id)
        await self._backfill_signals(documents)
        matches = []
        for document in documents:
            result = score_job(candidate, facts_from_document(document))
            matches.append(
                JobMatch(
                    **result.model_dump(),
                    user_id=user_id,
                    job_id=str(document["_id"]),
                    posted_at=document.get("posted_at"),
                    computed_at=computed_at,
                )
            )
        return matches

    async def _backfill_signals(self, documents: list[dict[str, Any]]) -> None:
        """Jobs synced before this signals version get their signals read now, once."""
        outdated = [
            doc["_id"] for doc in documents if doc.get("signals_version") != SIGNALS_VERSION
        ]
        if not outdated:
            return
        texts = await self._jobs.descriptions(outdated)
        updates: dict[ObjectId, dict[str, Any]] = {
            job_id: extract_job_signals(text.get("title", ""), text.get("description", ""))
            for job_id, text in texts.items()
        }
        await self._jobs.save_signals(updates)
        for document in documents:
            document.update(updates.get(document["_id"], {}))


def missing_inputs(candidate: Candidate) -> list[str]:
    """Profile gaps that make matching less accurate, for the UI to point out."""
    gaps = []
    if not candidate.desired_titles:
        gaps.append("DESIRED_TITLES")
    if not candidate.skills:
        gaps.append("SKILLS")
    if candidate.years_of_experience is None:
        gaps.append("EXPERIENCE")
    if not candidate.locations:
        gaps.append("LOCATIONS")
    return gaps


def facts_from_document(document: dict[str, Any]) -> JobFacts:
    salary = document.get("salary") or {}
    employment = document.get("employment_type")
    return JobFacts(
        title=document.get("title", ""),
        company_name=document.get("company_name", ""),
        location=document.get("location"),
        workplace=Workplace(document.get("workplace") or Workplace.UNKNOWN),
        employment_type=EmploymentType(employment) if employment else None,
        salary_minimum=salary.get("minimum"),
        salary_maximum=salary.get("maximum"),
        salary_currency=salary.get("currency"),
        salary_interval=salary.get("interval"),
        is_active=bool(document.get("is_active", True)),
        skills=tuple(document.get("skills") or ()),
        min_years_experience=document.get("min_years_experience"),
    )


def facts_from_job(job: Job) -> JobFacts:
    return facts_from_document(
        {
            **job.model_dump(
                include={
                    "title",
                    "company_name",
                    "location",
                    "is_active",
                    "skills",
                    "min_years_experience",
                }
            ),
            "workplace": job.workplace.value,
            "employment_type": job.employment_type.value if job.employment_type else None,
            "salary": job.salary.model_dump() if job.salary else None,
        }
    )
