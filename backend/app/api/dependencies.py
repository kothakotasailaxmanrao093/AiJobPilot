"""FastAPI dependencies: service wiring and authorization.

Routes ask for what they need (`Depends(get_auth_service)`,
`Depends(require_super_admin)`) and stay free of construction details.
Tests replace any of these with `app.dependency_overrides`.

Authorization is always enforced here, on the server. Hiding a button in the
frontend is a convenience, never a security control.
"""

from collections.abc import Awaitable, Callable
from typing import Annotated

import httpx
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.client_ip import resolve_client_ip
from app.core.config import Settings
from app.core.errors import AccountSuspendedError, AuthenticationError, PermissionDeniedError
from app.core.logging import correlation_id_var
from app.core.rate_limiter import RateLimiter
from app.core.security.tokens import AccessTokenService
from app.db.mongo import Database
from app.integrations.email.sender import EmailSender
from app.integrations.storage.resume_file_storage import GridFsResumeFileStorage
from app.modules.admin.service import AuditLogQueryService, UserAdministrationService
from app.modules.applications.repository import ApplicationEventRepository, ApplicationRepository
from app.modules.applications.service import ApplicationService
from app.modules.audit.models import RequestMetadata
from app.modules.audit.repository import AuditLogRepository
from app.modules.audit.service import AuditService
from app.modules.auth.repositories import PasswordResetTokenRepository, RefreshSessionRepository
from app.modules.auth.service import AuthService, PasswordResetService, SessionIssuer
from app.modules.automation.factory import build_scheduled_tasks
from app.modules.automation.repository import (
    AutomationRunRepository,
    AutomationSettingsRepository,
)
from app.modules.automation.service import (
    AutomationSettingsService,
    ScheduledTasks,
    SystemStatusService,
)
from app.modules.dashboard.service import DashboardService
from app.modules.experiences.repository import ExperienceRepository
from app.modules.experiences.service import ExperienceService
from app.modules.invitations.repository import InvitationRepository
from app.modules.invitations.service import InvitationService
from app.modules.jobs.bulk_add import StarterListImport
from app.modules.jobs.manual_jobs import ManualJobService
from app.modules.jobs.repositories import JobRepository, JobSourceRepository
from app.modules.jobs.service import JobSearchService, JobSourceAdministration
from app.modules.jobs.sync_service import JobSyncService, build_job_sync_service
from app.modules.matching.repository import JobMatchRepository, MatchRunRepository
from app.modules.matching.service import MatchingService
from app.modules.notifications.service import NotificationService
from app.modules.preferences.repository import PreferencesRepository
from app.modules.preferences.service import PreferencesService
from app.modules.privacy.service import AccountDataService
from app.modules.profiles.repository import ProfileRepository
from app.modules.profiles.service import ProfileService
from app.modules.resumes.repository import ResumeRepository
from app.modules.resumes.service import ResumeService
from app.modules.users.models import User, UserRole
from app.modules.users.repository import UserRepository
from app.modules.users.service import AccountService

# ---------------------------------------------------------------------------
# Process-wide singletons, created in the application lifespan (app/main.py).
# ---------------------------------------------------------------------------


def get_settings_dependency(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def get_database(request: Request) -> Database:
    database: Database = request.app.state.database
    return database


def get_rate_limiter(request: Request) -> RateLimiter:
    rate_limiter: RateLimiter = request.app.state.rate_limiter
    return rate_limiter


def get_email_sender(request: Request) -> EmailSender:
    email_sender: EmailSender = request.app.state.email_sender
    return email_sender


def get_http_client(request: Request) -> httpx.AsyncClient:
    client: httpx.AsyncClient = request.app.state.http_client
    return client


def get_access_token_service(request: Request) -> AccessTokenService:
    access_token_service: AccessTokenService = request.app.state.access_token_service
    return access_token_service


def get_request_metadata(request: Request) -> RequestMetadata:
    settings: Settings = request.app.state.settings
    return RequestMetadata(
        ip_address=resolve_client_ip(request, settings.trusted_proxy_hops),
        user_agent=(request.headers.get("user-agent") or "")[:300] or None,
        correlation_id=correlation_id_var.get(),
    )


# ---------------------------------------------------------------------------
# Repositories and services (cheap to build per request).
# ---------------------------------------------------------------------------

DatabaseDependency = Annotated[Database, Depends(get_database)]


def get_user_repository(database: DatabaseDependency) -> UserRepository:
    return UserRepository(database)


def get_refresh_session_repository(database: DatabaseDependency) -> RefreshSessionRepository:
    return RefreshSessionRepository(database)


def get_audit_service(database: DatabaseDependency) -> AuditService:
    return AuditService(AuditLogRepository(database))


def get_session_issuer(
    settings: Settings = Depends(get_settings_dependency),
    access_tokens: AccessTokenService = Depends(get_access_token_service),
    sessions: RefreshSessionRepository = Depends(get_refresh_session_repository),
) -> SessionIssuer:
    return SessionIssuer(settings, access_tokens, sessions)


def get_invitation_service(
    database: DatabaseDependency,
    settings: Settings = Depends(get_settings_dependency),
    users: UserRepository = Depends(get_user_repository),
    email_sender: EmailSender = Depends(get_email_sender),
    audit: AuditService = Depends(get_audit_service),
) -> InvitationService:
    return InvitationService(settings, InvitationRepository(database), users, email_sender, audit)


def get_auth_service(
    users: UserRepository = Depends(get_user_repository),
    sessions: RefreshSessionRepository = Depends(get_refresh_session_repository),
    session_issuer: SessionIssuer = Depends(get_session_issuer),
    audit: AuditService = Depends(get_audit_service),
    invitations: InvitationService = Depends(get_invitation_service),
) -> AuthService:
    return AuthService(users, sessions, session_issuer, audit, invitations)


def get_password_reset_service(
    database: DatabaseDependency,
    settings: Settings = Depends(get_settings_dependency),
    users: UserRepository = Depends(get_user_repository),
    sessions: RefreshSessionRepository = Depends(get_refresh_session_repository),
    email_sender: EmailSender = Depends(get_email_sender),
    audit: AuditService = Depends(get_audit_service),
) -> PasswordResetService:
    return PasswordResetService(
        settings, users, PasswordResetTokenRepository(database), sessions, email_sender, audit
    )


def get_account_service(
    users: UserRepository = Depends(get_user_repository),
    sessions: RefreshSessionRepository = Depends(get_refresh_session_repository),
    audit: AuditService = Depends(get_audit_service),
) -> AccountService:
    return AccountService(users, sessions, audit)


def get_user_administration_service(
    users: UserRepository = Depends(get_user_repository),
    sessions: RefreshSessionRepository = Depends(get_refresh_session_repository),
    audit: AuditService = Depends(get_audit_service),
) -> UserAdministrationService:
    return UserAdministrationService(users, sessions, audit)


def get_audit_log_query_service(database: DatabaseDependency) -> AuditLogQueryService:
    return AuditLogQueryService(AuditLogRepository(database))


def get_profile_service(database: DatabaseDependency) -> ProfileService:
    return ProfileService(ProfileRepository(database))


def get_experience_service(database: DatabaseDependency) -> ExperienceService:
    return ExperienceService(ExperienceRepository(database))


def get_preferences_service(database: DatabaseDependency) -> PreferencesService:
    return PreferencesService(PreferencesRepository(database))


def get_job_sync_service(
    database: DatabaseDependency,
    settings: Settings = Depends(get_settings_dependency),
    http_client: httpx.AsyncClient = Depends(get_http_client),
) -> JobSyncService:
    return build_job_sync_service(settings, database, http_client)


def get_job_source_administration(
    database: DatabaseDependency,
    sync_service: JobSyncService = Depends(get_job_sync_service),
    audit: AuditService = Depends(get_audit_service),
) -> JobSourceAdministration:
    return JobSourceAdministration(
        JobSourceRepository(database), JobRepository(database), sync_service, audit
    )


def get_starter_list_import(
    database: DatabaseDependency,
    settings: Settings = Depends(get_settings_dependency),
    administration: JobSourceAdministration = Depends(get_job_source_administration),
) -> StarterListImport:
    return StarterListImport(
        settings, administration, JobRepository(database), NotificationService(database)
    )


def get_job_search_service(
    database: DatabaseDependency,
    preferences: PreferencesService = Depends(get_preferences_service),
) -> JobSearchService:
    return JobSearchService(JobRepository(database), preferences)


def get_manual_job_service(database: DatabaseDependency) -> ManualJobService:
    return ManualJobService(JobRepository(database))


def get_notification_service(database: DatabaseDependency) -> NotificationService:
    return NotificationService(database)


def get_matching_service(
    database: DatabaseDependency,
    preferences: PreferencesService = Depends(get_preferences_service),
) -> MatchingService:
    return MatchingService(
        ProfileRepository(database),
        ExperienceRepository(database),
        preferences,
        JobRepository(database),
        JobSourceRepository(database),
        JobMatchRepository(database),
        MatchRunRepository(database),
        NotificationService(database),
    )


def get_application_service(
    database: DatabaseDependency,
    matching: MatchingService = Depends(get_matching_service),
    audit: AuditService = Depends(get_audit_service),
) -> ApplicationService:
    return ApplicationService(
        ApplicationRepository(database),
        ApplicationEventRepository(database),
        JobRepository(database),
        ProfileRepository(database),
        ExperienceRepository(database),
        ResumeRepository(database),
        matching,
        audit,
    )


def get_dashboard_service(
    database: DatabaseDependency, matching: MatchingService = Depends(get_matching_service)
) -> DashboardService:
    return DashboardService(ApplicationRepository(database), JobRepository(database), matching)


def get_automation_settings_service(
    database: DatabaseDependency, audit: AuditService = Depends(get_audit_service)
) -> AutomationSettingsService:
    return AutomationSettingsService(AutomationSettingsRepository(database), audit)


def get_scheduled_tasks(
    database: DatabaseDependency,
    settings: Settings = Depends(get_settings_dependency),
    http_client: httpx.AsyncClient = Depends(get_http_client),
) -> ScheduledTasks:
    return build_scheduled_tasks(settings, database, http_client)


def get_system_status_service(
    database: DatabaseDependency, settings: Settings = Depends(get_settings_dependency)
) -> SystemStatusService:
    return SystemStatusService(
        settings,
        JobSourceRepository(database),
        JobRepository(database),
        AutomationRunRepository(database),
    )


def get_automation_run_repository(database: DatabaseDependency) -> AutomationRunRepository:
    return AutomationRunRepository(database)


def get_account_data_service(
    database: DatabaseDependency,
    users: UserRepository = Depends(get_user_repository),
    audit: AuditService = Depends(get_audit_service),
) -> AccountDataService:
    return AccountDataService(database, users, GridFsResumeFileStorage(database), audit)


def get_resume_service(
    database: DatabaseDependency,
    settings: Settings = Depends(get_settings_dependency),
    profiles: ProfileService = Depends(get_profile_service),
    audit: AuditService = Depends(get_audit_service),
) -> ResumeService:
    return ResumeService(
        settings, ResumeRepository(database), GridFsResumeFileStorage(database), profiles, audit
    )


# ---------------------------------------------------------------------------
# Authentication and authorization.
# ---------------------------------------------------------------------------

_bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    access_tokens: AccessTokenService = Depends(get_access_token_service),
    users: UserRepository = Depends(get_user_repository),
) -> User:
    """The signed-in user, re-read from the database on every request.

    Re-reading (rather than trusting the token's claims) means a suspension or
    role change takes effect immediately, not when the token expires.
    """
    if credentials is None:
        raise AuthenticationError()
    claims = access_tokens.verify(credentials.credentials)
    user = await users.find_by_id(claims.user_id)
    if user is None:
        raise AuthenticationError("Invalid access token.")
    if not user.is_active:
        raise AccountSuspendedError()
    return user


def require_roles(*allowed_roles: UserRole) -> Callable[..., Awaitable[User]]:
    """Dependency factory: the current user, if they hold one of `allowed_roles`."""

    async def ensure_role(user: User = Depends(get_current_user)) -> User:
        if user.role not in allowed_roles:
            raise PermissionDeniedError()
        return user

    return ensure_role


CurrentUser = Annotated[User, Depends(get_current_user)]
require_super_admin = require_roles(UserRole.SUPER_ADMIN)
SuperAdmin = Annotated[User, Depends(require_super_admin)]
RequestMetadataDependency = Annotated[RequestMetadata, Depends(get_request_metadata)]
