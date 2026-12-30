"""Reads job boards and keeps the `jobs` collection in step with them.

One sync of one source:
1. Take the source's lock (so two syncs never run at once).
2. Read every job from the board.
3. Upsert them (new jobs added, known jobs refreshed, re-listed jobs re-opened).
4. Close jobs the board no longer lists. Only after a *successful* read, so a
   network error never closes anything.
5. Hide jobs another board already lists (cross-source duplicates).
6. Delete jobs closed longer than the retention period (keeps storage small).
7. Record health: success or the error, and counts.

There is no background worker on the free tier: syncs run when an admin asks,
or from `python -m app.cli.sync_jobs` (which a scheduler can call).
"""

import asyncio
import hashlib
import logging
import re
from dataclasses import dataclass
from datetime import timedelta
from typing import Any, Final

import httpx

from app.core.clock import utc_now
from app.core.config import Settings
from app.core.errors import ConflictError, NotFoundError
from app.db.mongo import Database
from app.integrations.job_boards.base import (
    FEED_PROVIDERS,
    SEARCH_PROVIDERS,
    BoardNotFoundError,
    FetchedJob,
    JobBoardError,
    JobProvider,
)
from app.integrations.job_boards.registry import create_job_board_client
from app.modules.jobs.models import JobSource
from app.modules.jobs.repositories import JobRepository, JobSourceRepository
from app.modules.matching.job_signals import extract_job_signals
from app.modules.preferences.repository import PreferencesRepository

logger = logging.getLogger(__name__)

SYNC_LOCK_TIMEOUT: Final = timedelta(minutes=15)
PAUSE_BETWEEN_SOURCES_SECONDS: Final = 1.0
# Search providers return different results each day, so their jobs are only
# closed after not appearing for this long.
SEARCH_JOB_CLOSE_AFTER: Final = timedelta(days=14)


def normalize_key(value: str | None) -> str:
    """Lowercase, punctuation-free form used for matching names."""
    return re.sub(r"[^a-z0-9]+", " ", (value or "").lower()).strip()


def dedupe_fingerprint(company: str, title: str, location: str | None) -> str:
    key = "|".join(normalize_key(part) for part in (company, title, location))
    return hashlib.sha256(key.encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class SyncOutcome:
    source: JobSource
    succeeded: bool
    added: int = 0
    closed: int = 0
    seen: int = 0
    error: str | None = None
    board_missing: bool = False  # The board does not exist (e.g. a typo in its name).


class JobSyncService:
    def __init__(
        self,
        settings: Settings,
        sources: JobSourceRepository,
        jobs: JobRepository,
        http_client: httpx.AsyncClient,
        preferences: PreferencesRepository | None = None,
    ) -> None:
        self._settings = settings
        self._sources = sources
        self._jobs = jobs
        self._http = http_client
        self._preferences = preferences

    def unavailable_reason(self, provider: JobProvider) -> str | None:
        """Why boards of this provider cannot be added here, or None if they can."""
        if provider is JobProvider.ADZUNA and not self._settings.adzuna_configured:
            return (
                "Adzuna is not set up: add ADZUNA_APP_ID and ADZUNA_APP_KEY "
                "(free from developer.adzuna.com) to the API settings and restart it."
            )
        return None

    async def sync_source(self, source_id: str) -> SyncOutcome:
        source = await self._sources.claim_for_sync(
            source_id, stale_before=utc_now() - SYNC_LOCK_TIMEOUT
        )
        if source is None:
            if await self._sources.find(source_id) is None:
                raise NotFoundError("Job source not found.")
            raise ConflictError("This job board is already being synced. Try again shortly.")

        started_at = utc_now()
        searches = (
            await self._preferences.search_queries(limit=self._settings.adzuna_max_searches)
            if source.provider in SEARCH_PROVIDERS and self._preferences is not None
            else []
        )
        client = create_job_board_client(
            source.provider, self._http, self._settings, searches=searches
        )
        try:
            fetched = await client.fetch_jobs(source.board_token)
        except JobBoardError as exc:
            logger.warning(
                "job board sync failed", extra={"source_id": source.id, "error": str(exc)}
            )
            failed = await self._sources.record_sync_failure(source.id, str(exc))
            return SyncOutcome(
                source=failed or source,
                succeeded=False,
                error=str(exc),
                board_missing=isinstance(exc, BoardNotFoundError),
            )
        except Exception:
            logger.exception("job board sync crashed", extra={"source_id": source.id})
            message = "Unexpected error while reading this job board."
            failed = await self._sources.record_sync_failure(source.id, message)
            return SyncOutcome(source=failed or source, succeeded=False, error=message)

        fetched = fetched[: self._settings.job_source_max_jobs]
        documents = [self._to_document(source, job) for job in self._unique(fetched)]
        result = await self._jobs.upsert_many(documents, seen_at=started_at)
        close_before = (
            started_at - SEARCH_JOB_CLOSE_AFTER if source.provider in FEED_PROVIDERS else started_at
        )
        closed_ids = await self._jobs.close_unseen(source.id, seen_before=close_before)
        closed_ids += await self._jobs.close_expired(source.id, now=started_at)
        await self._jobs.release_duplicates_of(closed_ids)
        await self._jobs.mark_cross_source_duplicates(source.id, result.added_ids)
        retention_cutoff = utc_now() - timedelta(days=self._settings.closed_job_retention_days)
        await self._jobs.delete_closed_before(retention_cutoff)

        updated = await self._sources.record_sync_success(
            source.id,
            jobs_active=await self._jobs.count_active(source.id),
            added=len(result.added_ids),
            closed=len(closed_ids),
        )
        logger.info(
            "job board synced",
            extra={"source_id": source.id, "seen": result.seen, "added": len(result.added_ids),
                   "closed": len(closed_ids)},
        )  # fmt: skip
        return SyncOutcome(
            source=updated or source,
            succeeded=True,
            added=len(result.added_ids),
            closed=len(closed_ids),
            seen=result.seen,
        )

    async def sync_all_enabled(self) -> list[SyncOutcome]:
        """Sync every enabled source, one at a time, pausing politely between them."""
        outcomes: list[SyncOutcome] = []
        for index, source in enumerate(await self._sources.list_enabled()):
            if index:
                await asyncio.sleep(PAUSE_BETWEEN_SOURCES_SECONDS)
            try:
                outcomes.append(await self.sync_source(source.id))
            except ConflictError:
                logger.info("skipping source already syncing", extra={"source_id": source.id})
        return outcomes

    @staticmethod
    def _unique(jobs: list[FetchedJob]) -> list[FetchedJob]:
        seen: set[str] = set()
        unique: list[FetchedJob] = []
        for job in jobs:
            if job.external_id not in seen:
                seen.add(job.external_id)
                unique.append(job)
        return unique

    @staticmethod
    def _to_document(source: JobSource, job: FetchedJob) -> dict[str, Any]:
        # The admin-chosen company name wins (Lever's API has no display name),
        # except for feeds, whose jobs each come from a different company.
        company = (
            job.company_name
            if source.provider in FEED_PROVIDERS
            else source.company_name or job.company_name
        )
        return {
            "source_id": source.id,
            "provider": source.provider.value,
            "external_id": job.external_id,
            "title": job.title,
            "company_name": company,
            "company_key": normalize_key(company),
            "location": job.location,
            "workplace": job.workplace.value,
            "employment_type": job.employment_type.value if job.employment_type else None,
            "department": job.department,
            "description": job.description,
            "apply_url": job.apply_url,
            "salary": (
                {
                    "minimum": job.salary.minimum,
                    "maximum": job.salary.maximum,
                    "currency": job.salary.currency,
                    "interval": job.salary.interval,
                }
                if job.salary
                else None
            ),
            "posted_at": job.posted_at,
            "source_updated_at": job.source_updated_at,
            "expires_at": job.expires_at,
            "dedupe_fingerprint": dedupe_fingerprint(company, job.title, job.location),
            "search_text": " ".join(
                part.lower() for part in (job.title, company, job.department or "") if part
            ),
            **extract_job_signals(job.title, job.description),
        }


def build_job_sync_service(
    settings: Settings, database: Database, http_client: httpx.AsyncClient
) -> JobSyncService:
    """The sync service with everything it reads, for the API, CLI and daily tasks."""
    return JobSyncService(
        settings,
        JobSourceRepository(database),
        JobRepository(database),
        http_client,
        PreferencesRepository(database),
    )
