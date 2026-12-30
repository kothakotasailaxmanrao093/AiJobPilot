"""Builds ScheduledTasks from the app's shared resources.

Used by both the cron endpoint and the CLI, so the two always run the same code.
"""

import httpx

from app.core.config import Settings
from app.db.mongo import Database
from app.modules.applications.repository import (
    ApplicationEventRepository,
    ApplicationRepository,
)
from app.modules.applications.service import ApplicationService
from app.modules.audit.repository import AuditLogRepository
from app.modules.audit.service import AuditService
from app.modules.automation.repository import (
    AutomationRunRepository,
    AutomationSettingsRepository,
)
from app.modules.automation.service import ScheduledTasks
from app.modules.experiences.repository import ExperienceRepository
from app.modules.jobs.repositories import JobRepository, JobSourceRepository
from app.modules.jobs.sync_service import build_job_sync_service
from app.modules.matching.repository import JobMatchRepository, MatchRunRepository
from app.modules.matching.service import MatchingService
from app.modules.notifications.service import NotificationService
from app.modules.preferences.repository import PreferencesRepository
from app.modules.preferences.service import PreferencesService
from app.modules.profiles.repository import ProfileRepository
from app.modules.resumes.repository import ResumeRepository
from app.modules.users.repository import UserRepository


def build_scheduled_tasks(
    settings: Settings, database: Database, http_client: httpx.AsyncClient
) -> ScheduledTasks:
    notifications = NotificationService(database)
    matching = MatchingService(
        ProfileRepository(database),
        ExperienceRepository(database),
        PreferencesService(PreferencesRepository(database)),
        JobRepository(database),
        JobSourceRepository(database),
        JobMatchRepository(database),
        MatchRunRepository(database),
        notifications,
    )
    application_repository = ApplicationRepository(database)
    applications = ApplicationService(
        application_repository,
        ApplicationEventRepository(database),
        JobRepository(database),
        ProfileRepository(database),
        ExperienceRepository(database),
        ResumeRepository(database),
        matching,
        AuditService(AuditLogRepository(database)),
    )
    return ScheduledTasks(
        users=UserRepository(database),
        runs=AutomationRunRepository(database),
        automation_settings=AutomationSettingsRepository(database),
        sync_service=build_job_sync_service(settings, database, http_client),
        matching=matching,
        applications=applications,
        application_repository=application_repository,
        notifications=notifications,
    )
