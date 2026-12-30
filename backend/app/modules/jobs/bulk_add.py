"""Add every company on the starter list in one go, in the background.

Boards are added one at a time, each with its first sync, with a pause between
them (the same pace as a person clicking "Add" on each). The run stops early
if the database gets close to its storage limit, so the free Atlas cluster
never fills up. When it finishes, the admin gets a notification with the
result.
"""

import asyncio
import logging
from dataclasses import dataclass, field
from typing import Final

from app.core.config import Settings
from app.core.errors import AppError
from app.modules.audit.models import RequestMetadata
from app.modules.jobs.repositories import JobRepository
from app.modules.jobs.service import JobSourceAdministration
from app.modules.jobs.suggestions import suggestions_not_added
from app.modules.notifications.service import NotificationKind, NotificationService
from app.modules.users.models import User

logger = logging.getLogger(__name__)

PAUSE_BETWEEN_BOARDS_SECONDS: Final = 1.0
# Stop adding boards once the database uses this share of its storage limit,
# leaving room for users' own data and for jobs to change over time.
STORAGE_STOP_RATIO: Final = 0.8

# One run at a time per process (the API runs as a single instance).
_running = asyncio.Lock()


@dataclass
class BulkAddReport:
    added: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)
    jobs_added: int = 0
    stopped_for_storage: bool = False


class StarterListImport:
    def __init__(
        self,
        settings: Settings,
        administration: JobSourceAdministration,
        jobs: JobRepository,
        notifications: NotificationService,
    ) -> None:
        self._settings = settings
        self._administration = administration
        self._jobs = jobs
        self._notifications = notifications

    @staticmethod
    def is_running() -> bool:
        return _running.locked()

    async def pending_count(self) -> int:
        return len(suggestions_not_added(await self._administration.list_sources()))

    async def add_all(self, admin: User, request_metadata: RequestMetadata) -> BulkAddReport:
        report = BulkAddReport()
        if _running.locked():
            return report
        async with _running:
            try:
                await self._add_each(admin, request_metadata, report)
            except Exception:
                logger.exception("adding the starter list crashed")
            await self._announce(admin, report)
        return report

    async def _add_each(
        self, admin: User, request_metadata: RequestMetadata, report: BulkAddReport
    ) -> None:
        stop_at_mb = self._settings.database_storage_limit_mb * STORAGE_STOP_RATIO
        boards = suggestions_not_added(await self._administration.list_sources())
        for index, board in enumerate(boards):
            if await self._jobs.database_used_mb() >= stop_at_mb:
                report.stopped_for_storage = True
                logger.warning("starter list stopped: database storage limit near")
                return
            if index:
                await asyncio.sleep(PAUSE_BETWEEN_BOARDS_SECONDS)
            try:
                outcome = await self._administration.add_source(
                    admin,
                    provider=board.provider,
                    board_token=board.board_token,
                    company_name=board.company_name,
                    request_metadata=request_metadata,
                )
            except AppError:
                # Already added meanwhile, or the board no longer exists.
                report.failed.append(board.company_name)
                continue
            if outcome.succeeded:
                report.added.append(board.company_name)
                report.jobs_added += outcome.added
            else:
                report.failed.append(board.company_name)

    async def _announce(self, admin: User, report: BulkAddReport) -> None:
        count = len(report.added)
        body = f"{count} {'company' if count == 1 else 'companies'} added"
        body += f" with {report.jobs_added:,} open jobs."
        if report.failed:
            body += f" Could not add: {', '.join(report.failed[:10])}"
            body += "…" if len(report.failed) > 10 else "."
        if report.stopped_for_storage:
            body += (
                " Stopped early: the database is nearly at its storage limit "
                f"({self._settings.database_storage_limit_mb} MB)."
            )
        await self._notifications.notify(
            admin.id,
            NotificationKind.JOB_SOURCES,
            title="Popular companies added",
            body=body,
            link="/app/admin/job-sources",
        )
