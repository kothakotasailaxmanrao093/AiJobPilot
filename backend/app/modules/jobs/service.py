"""Job browsing for signed-in users, and job-source administration."""

from datetime import timedelta

from app.core.clock import utc_now
from app.core.errors import NotFoundError, ValidationFailedError
from app.integrations.job_boards.base import (
    EmploymentType,
    JobProvider,
    Workplace,
    is_valid_board_token,
)
from app.modules.audit.models import AuditAction, RequestMetadata
from app.modules.audit.service import AuditService
from app.modules.jobs.models import Job, JobSource
from app.modules.jobs.repositories import JobRepository, JobSearchFilter, JobSourceRepository
from app.modules.jobs.sync_service import JobSyncService, SyncOutcome, normalize_key
from app.modules.preferences.service import PreferencesService
from app.modules.users.models import User


class JobSearchService:
    def __init__(self, jobs: JobRepository, preferences: PreferencesService) -> None:
        self._jobs = jobs
        self._preferences = preferences

    async def search(
        self,
        user_id: str,
        *,
        text: str | None,
        location: str | None,
        workplace: Workplace | None,
        employment_type: EmploymentType | None,
        posted_within_days: int | None,
        hide_excluded_companies: bool,
        added_by_me: bool = False,
        skip: int,
        limit: int,
    ) -> tuple[list[Job], int]:
        excluded: tuple[str, ...] = ()
        if hide_excluded_companies:
            preferences = await self._preferences.get_preferences(user_id)
            excluded = tuple(normalize_key(company) for company in preferences.excluded_companies)
        search = JobSearchFilter(
            text=(text or "").strip() or None,
            location=(location or "").strip() or None,
            workplace=workplace,
            employment_type=employment_type,
            posted_after=(
                utc_now() - timedelta(days=posted_within_days) if posted_within_days else None
            ),
            excluded_company_keys=excluded,
            added_by_viewer=added_by_me,
        )
        return await self._jobs.search(search, viewer_id=user_id, skip=skip, limit=limit)

    async def get_job(self, user_id: str, job_id: str) -> Job:
        job = await self._jobs.find(job_id, viewer_id=user_id)
        if job is None:
            raise NotFoundError("Job not found.")
        return job


class JobSourceAdministration:
    def __init__(
        self,
        sources: JobSourceRepository,
        jobs: JobRepository,
        sync: JobSyncService,
        audit: AuditService,
    ) -> None:
        self._sources = sources
        self._jobs = jobs
        self._sync = sync
        self._audit = audit

    async def list_sources(self) -> list[JobSource]:
        return await self._sources.list_all()

    async def add_source(
        self,
        admin: User,
        *,
        provider: JobProvider,
        board_token: str,
        company_name: str,
        request_metadata: RequestMetadata,
    ) -> SyncOutcome:
        """Save the board and run its first sync. A board that does not exist
        (usually a typo) is removed again and reported, so nothing is left behind."""
        reason = self._sync.unavailable_reason(provider)
        if reason:
            raise ValidationFailedError(reason, details=[{"field": "provider", "message": reason}])
        token = board_token.strip().lower()
        if not is_valid_board_token(token, provider):
            raise ValidationFailedError(
                "Use the board name from the job board's web address, e.g. 'gitlab'.",
                details=[{"field": "board_token", "message": "Invalid board name."}],
            )
        source = await self._sources.create(
            provider=provider,
            board_token=token,
            company_name=company_name.strip(),
            created_by=admin.id,
        )
        await self._audit.record(
            AuditAction.JOB_SOURCE_CREATED,
            request_metadata,
            actor_id=admin.id,
            metadata={"source_id": source.id, "provider": provider.value, "board_token": token},
        )
        outcome = await self._sync.sync_source(source.id)
        if outcome.board_missing:
            await self._sources.delete(source.id)
            message = outcome.error or "No public job board was found with that name."
            raise ValidationFailedError(
                message, details=[{"field": "board_token", "message": message}]
            )
        return outcome

    async def update_source(
        self,
        admin: User,
        source_id: str,
        *,
        company_name: str | None,
        is_enabled: bool | None,
        request_metadata: RequestMetadata,
    ) -> JobSource:
        fields: dict[str, object] = {}
        if company_name is not None:
            fields["company_name"] = company_name.strip()
        if is_enabled is not None:
            fields["is_enabled"] = is_enabled
        source = (
            await self._sources.update_fields(source_id, fields)
            if fields
            else await self._sources.find(source_id)
        )
        if source is None:
            raise NotFoundError("Job source not found.")
        await self._audit.record(
            AuditAction.JOB_SOURCE_UPDATED,
            request_metadata,
            actor_id=admin.id,
            metadata={"source_id": source_id, "changes": sorted(fields)},
        )
        return source

    async def delete_source(
        self, admin: User, source_id: str, request_metadata: RequestMetadata
    ) -> int:
        """Remove the source and every job it brought in. Returns jobs deleted."""
        if not await self._sources.delete(source_id):
            raise NotFoundError("Job source not found.")
        deleted_jobs = await self._jobs.delete_for_source(source_id)
        await self._audit.record(
            AuditAction.JOB_SOURCE_DELETED,
            request_metadata,
            actor_id=admin.id,
            metadata={"source_id": source_id, "jobs_deleted": deleted_jobs},
        )
        return deleted_jobs

    async def sync_now(
        self, admin: User, source_id: str, request_metadata: RequestMetadata
    ) -> SyncOutcome:
        outcome = await self._sync.sync_source(source_id)
        await self._audit.record(
            AuditAction.JOB_SOURCE_SYNCED,
            request_metadata,
            actor_id=admin.id,
            metadata={"source_id": source_id, "succeeded": outcome.succeeded,
                      "added": outcome.added, "closed": outcome.closed},
        )  # fmt: skip
        return outcome
