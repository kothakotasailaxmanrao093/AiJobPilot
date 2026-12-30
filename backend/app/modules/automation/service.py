"""Automation rules (per user) and the daily scheduled tasks.

There is no always-on worker on the free tier. Instead, `ScheduledTasks.run_all`
is called once or more a day, by `python -m app.cli.run_scheduled_tasks` or by
POST /api/v1/internal/cron (a GitHub Actions schedule calls it). Each task
records a run per day in `automation_runs`, and that record's unique index is
what makes extra calls harmless: a task that already ran today is skipped.

Automation only ever *prepares* applications. Approving and applying stay
with the user; nothing here contacts an employer.
"""

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.core.clock import utc_now
from app.core.config import Settings
from app.core.errors import AppError
from app.modules.applications.models import ApplicationOrigin
from app.modules.applications.repository import ApplicationRepository
from app.modules.applications.service import ApplicationService
from app.modules.audit.models import AuditAction, RequestMetadata
from app.modules.audit.service import AuditService
from app.modules.automation.models import AutomationRun, AutomationSettings, RunStatus, RunType
from app.modules.automation.repository import (
    AutomationRunRepository,
    AutomationSettingsRepository,
)
from app.modules.jobs.models import SourceHealth
from app.modules.jobs.repositories import JobRepository, JobSourceRepository
from app.modules.jobs.sync_service import JobSyncService
from app.modules.matching.service import MatchingService
from app.modules.notifications.service import NotificationKind, NotificationService
from app.modules.users.models import User
from app.modules.users.repository import UserRepository

logger = logging.getLogger(__name__)

# A submitted application with no news for this long gets one reminder.
FOLLOW_UP_AFTER_DAYS = 14
# Audit and application events show this as the "client" of automated actions.
SCHEDULER_METADATA = RequestMetadata(user_agent="jobpilot-scheduled-tasks")


class AutomationSettingsService:
    def __init__(self, repository: AutomationSettingsRepository, audit: AuditService) -> None:
        self._repository = repository
        self._audit = audit

    async def get_settings(self, user_id: str) -> AutomationSettings:
        return await self._repository.find(user_id) or AutomationSettings(user_id=user_id)

    async def update_settings(
        self,
        user: User,
        *,
        enabled: bool,
        min_score: int,
        daily_limit: int,
        request_metadata: RequestMetadata,
    ) -> AutomationSettings:
        saved = await self._repository.save(
            user.id,
            {
                "enabled": enabled,
                "min_score": min_score,
                "daily_limit": daily_limit,
                "updated_at": utc_now(),
            },
        )
        await self._audit.record(
            AuditAction.AUTOMATION_SETTINGS_CHANGED,
            request_metadata,
            actor_id=user.id,
            target_user_id=user.id,
            metadata={"enabled": enabled, "min_score": min_score, "daily_limit": daily_limit},
        )
        return saved


@dataclass(frozen=True, slots=True)
class TaskReport:
    """What one task did in this call, for the CLI output and the cron response."""

    task: RunType
    user_id: str | None
    outcome: str  # "ran", "skipped" (already ran for that date) or "failed"
    count: int = 0
    detail: str = ""


def local_date(now: datetime, timezone_name: str) -> str:
    """The calendar date at `now` in the user's timezone (UTC if the name is unknown)."""
    try:
        zone = ZoneInfo(timezone_name)
    except (ZoneInfoNotFoundError, ValueError):
        zone = ZoneInfo("UTC")
    return now.astimezone(zone).date().isoformat()


class ScheduledTasks:
    def __init__(
        self,
        *,
        users: UserRepository,
        runs: AutomationRunRepository,
        automation_settings: AutomationSettingsRepository,
        sync_service: JobSyncService,
        matching: MatchingService,
        applications: ApplicationService,
        application_repository: ApplicationRepository,
        notifications: NotificationService,
    ) -> None:
        self._users = users
        self._runs = runs
        self._settings = automation_settings
        self._sync = sync_service
        self._matching = matching
        self._applications = applications
        self._application_repository = application_repository
        self._notifications = notifications

    async def run_all(self) -> list[TaskReport]:
        """Run every daily task that has not run yet today. Safe to call repeatedly."""
        reports = [await self._job_sync()]
        enabled = await self._settings.enabled_user_ids()
        for user in await self._users.list_active():
            reports.append(await self._match_refresh(user))
            if user.id in enabled:
                reports.append(await self._auto_prepare(user))
        reports.append(await self._follow_ups())
        return reports

    # -- tasks ---------------------------------------------------------------

    async def _job_sync(self) -> TaskReport:
        now = utc_now()
        run_id = await self._runs.claim(RunType.JOB_SYNC, None, now.date().isoformat(), now=now)
        if run_id is None:
            return TaskReport(RunType.JOB_SYNC, None, "skipped")
        try:
            outcomes = await self._sync.sync_all_enabled()
        except Exception as error:  # recorded, then the next task runs
            return await self._fail(run_id, RunType.JOB_SYNC, None, error)
        failed = [o.source.company_name for o in outcomes if not o.succeeded]
        synced = len(outcomes) - len(failed)
        detail = f"{synced} of {len(outcomes)} job boards synced."
        if failed:
            detail += " Failed: " + ", ".join(failed) + "."
        status = RunStatus.FAILED if failed else RunStatus.SUCCEEDED
        await self._runs.finish(run_id, status, count=synced, detail=detail, now=utc_now())
        return TaskReport(RunType.JOB_SYNC, None, "failed" if failed else "ran", synced, detail)

    async def _match_refresh(self, user: User) -> TaskReport:
        run_id = await self._claim_for_user(RunType.MATCH_REFRESH, user)
        if run_id is None:
            return TaskReport(RunType.MATCH_REFRESH, user.id, "skipped")
        try:
            # Recalculates only if jobs or the user's inputs changed; it also
            # sends the "new strong matches" notification.
            await self._matching.refresh(user.id)
        except Exception as error:
            return await self._fail(run_id, RunType.MATCH_REFRESH, user.id, error)
        await self._runs.finish(run_id, RunStatus.SUCCEEDED, count=0, detail="", now=utc_now())
        return TaskReport(RunType.MATCH_REFRESH, user.id, "ran")

    async def _auto_prepare(self, user: User) -> TaskReport:
        settings = await self._settings.find(user.id)
        if settings is None or not settings.enabled:
            return TaskReport(RunType.AUTO_PREPARE, user.id, "skipped")
        today = local_date(utc_now(), user.timezone)
        run_id = await self._claim_for_user(RunType.AUTO_PREPARE, user)
        if run_id is None:
            return TaskReport(RunType.AUTO_PREPARE, user.id, "skipped")
        try:
            prepared = await self._prepare_best(user, settings)
        except Exception as error:
            return await self._fail(run_id, RunType.AUTO_PREPARE, user.id, error)
        if prepared:
            plural = "application" if prepared == 1 else "applications"
            await self._notifications.notify(
                user.id,
                NotificationKind.AUTOMATION,
                title=f"{prepared} {plural} prepared for you",
                body=(
                    f"Jobs scoring {settings.min_score} or more. Review each draft, then apply "
                    "on the company's site. Nothing has been sent."
                ),
                link="/app/applications",
                dedupe_key=f"auto-prepare:{user.id}:{today}",
            )
        detail = f"Prepared {prepared} (limit {settings.daily_limit}, score {settings.min_score}+)."
        await self._runs.finish(
            run_id, RunStatus.SUCCEEDED, count=prepared, detail=detail, now=utc_now()
        )
        return TaskReport(RunType.AUTO_PREPARE, user.id, "ran", prepared, detail)

    async def _prepare_best(self, user: User, settings: AutomationSettings) -> int:
        # Ask for more than the limit: some top jobs may already have an application.
        candidates = await self._matching.best_eligible(
            user.id, min_score=settings.min_score, limit=settings.daily_limit + 50
        )
        prepared = 0
        for match in candidates:
            if prepared >= settings.daily_limit:
                break
            if await self._application_repository.find_for_job(user.id, match.job_id):
                continue
            try:
                await self._applications.prepare(
                    user, match.job_id, SCHEDULER_METADATA, origin=ApplicationOrigin.AUTOMATION
                )
            except AppError as error:
                # Closed since matching, or prepared by the user a moment ago.
                logger.info(
                    "auto-prepare skipped a job",
                    extra={"job_id": match.job_id, "error": str(error)},
                )
                continue
            prepared += 1
        return prepared

    async def _follow_ups(self) -> TaskReport:
        now = utc_now()
        run_id = await self._runs.claim(RunType.FOLLOW_UPS, None, now.date().isoformat(), now=now)
        if run_id is None:
            return TaskReport(RunType.FOLLOW_UPS, None, "skipped")
        try:
            sent = 0
            cutoff = now - timedelta(days=FOLLOW_UP_AFTER_DAYS)
            for application in await self._application_repository.submitted_without_news(
                submitted_before=cutoff
            ):
                created = await self._notifications.notify(
                    application.user_id,
                    NotificationKind.FOLLOW_UP,
                    title=f"Any news from {application.job.company_name}?",
                    body=(
                        f"You applied for {application.job.title} over {FOLLOW_UP_AFTER_DAYS} "
                        "days ago. Consider a short follow-up, or record the outcome."
                    ),
                    link=f"/app/applications/{application.id}",
                    dedupe_key=f"follow-up:{application.id}",
                )
                await self._application_repository.mark_reminded(
                    application.user_id, application.id, now
                )
                sent += int(created)
        except Exception as error:
            return await self._fail(run_id, RunType.FOLLOW_UPS, None, error)
        detail = f"Sent {sent} follow-up {'reminder' if sent == 1 else 'reminders'}."
        await self._runs.finish(
            run_id, RunStatus.SUCCEEDED, count=sent, detail=detail, now=utc_now()
        )
        return TaskReport(RunType.FOLLOW_UPS, None, "ran", sent, detail)

    # -- helpers -------------------------------------------------------------

    async def _claim_for_user(self, run_type: RunType, user: User) -> str | None:
        now = utc_now()
        return await self._runs.claim(run_type, user.id, local_date(now, user.timezone), now=now)

    async def _fail(
        self, run_id: str, run_type: RunType, user_id: str | None, error: Exception
    ) -> TaskReport:
        # The class name only: messages can carry connection strings or user data.
        detail = f"Stopped by an unexpected error ({type(error).__name__}). See the server log."
        logger.exception("scheduled task failed", extra={"run_type": run_type.value})
        await self._runs.finish(run_id, RunStatus.FAILED, count=0, detail=detail, now=utc_now())
        return TaskReport(run_type, user_id, "failed", 0, detail)


@dataclass(frozen=True, slots=True)
class SystemStatus:
    cron_configured: bool
    job_sources_by_health: dict[str, int]
    last_job_sync_at: datetime | None
    listed_jobs: int
    latest_runs: list[AutomationRun]
    failed_runs_last_7_days: int


class SystemStatusService:
    """What an admin needs to know the daily tasks and job boards are working."""

    def __init__(
        self,
        settings: Settings,
        sources: JobSourceRepository,
        jobs: JobRepository,
        runs: AutomationRunRepository,
    ) -> None:
        self._settings = settings
        self._sources = sources
        self._jobs = jobs
        self._runs = runs

    async def status(self) -> SystemStatus:
        by_health = {health.value: 0 for health in SourceHealth}
        for source in await self._sources.list_all():
            by_health[source.health.value] += 1
        latest = [await self._runs.latest(run_type) for run_type in RunType]
        return SystemStatus(
            cron_configured=bool(self._settings.cron_secret),
            job_sources_by_health=by_health,
            last_job_sync_at=await self._sources.latest_sync_finished_at(),
            listed_jobs=await self._jobs.count_listed(),
            latest_runs=[run for run in latest if run is not None],
            failed_runs_last_7_days=await self._runs.count_failed_since(
                utc_now() - timedelta(days=7)
            ),
        )
