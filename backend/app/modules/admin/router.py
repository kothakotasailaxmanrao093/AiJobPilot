"""Platform administration endpoints: /api/v1/admin/*. SUPER_ADMIN only.

The role check is a router-level dependency, so every route added to this
router is protected automatically, including ones written later.
"""

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Query, status

from app.api.dependencies import (
    RequestMetadataDependency,
    SuperAdmin,
    get_audit_log_query_service,
    get_automation_run_repository,
    get_invitation_service,
    get_job_source_administration,
    get_job_sync_service,
    get_settings_dependency,
    get_starter_list_import,
    get_system_status_service,
    get_user_administration_service,
    get_user_repository,
    require_super_admin,
)
from app.common.schemas import Page, PageQuery, parse_object_id
from app.core.config import Settings
from app.core.errors import ConflictError
from app.integrations.job_boards.base import JobProvider
from app.modules.admin.schemas import SuspendUserRequest
from app.modules.admin.service import AuditLogQueryService, UserAdministrationService
from app.modules.audit.models import AuditAction, AuditLogEntry
from app.modules.automation.repository import AutomationRunRepository
from app.modules.automation.schemas import AutomationRunResponse, SystemStatusResponse
from app.modules.automation.service import SystemStatusService
from app.modules.invitations.schemas import (
    CreatedInvitationResponse,
    CreateInvitationRequest,
    InvitationResponse,
)
from app.modules.invitations.service import InvitationService
from app.modules.jobs.bulk_add import StarterListImport
from app.modules.jobs.schemas import (
    CreateJobSourceRequest,
    JobFeedResponse,
    JobSourceResponse,
    SuggestedBoardResponse,
    SyncResultResponse,
    UpdateJobSourceRequest,
)
from app.modules.jobs.service import JobSourceAdministration
from app.modules.jobs.suggestions import suggestions_not_added
from app.modules.jobs.sync_service import JobSyncService
from app.modules.users.models import UserRole, UserStatus
from app.modules.users.repository import UserRepository, UserSearchFilter
from app.modules.users.schemas import UserResponse

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_super_admin)])

UserAdministration = Annotated[UserAdministrationService, Depends(get_user_administration_service)]
Invitations = Annotated[InvitationService, Depends(get_invitation_service)]
JobSources = Annotated[JobSourceAdministration, Depends(get_job_source_administration)]


@router.get("/users", response_model=Page[UserResponse])
async def list_users(
    user_administration: UserAdministration,
    paging: Annotated[PageQuery, Depends()],
    search: Annotated[str | None, Query(max_length=120)] = None,
    role: UserRole | None = None,
    status: UserStatus | None = None,
) -> Page[UserResponse]:
    users, total = await user_administration.search_users(
        UserSearchFilter(email_contains=search, role=role, status=status),
        skip=paging.skip,
        limit=paging.page_size,
    )
    return Page(
        items=[UserResponse.from_user(user) for user in users],
        total=total,
        page=paging.page,
        page_size=paging.page_size,
    )


@router.get("/users/{user_id}", response_model=UserResponse)
async def get_user(user_id: str, user_administration: UserAdministration) -> UserResponse:
    parse_object_id(user_id)
    return UserResponse.from_user(await user_administration.get_user(user_id))


@router.post("/users/{user_id}/suspend", response_model=UserResponse)
async def suspend_user(
    user_id: str,
    body: SuspendUserRequest,
    admin: SuperAdmin,
    request_metadata: RequestMetadataDependency,
    user_administration: UserAdministration,
) -> UserResponse:
    parse_object_id(user_id)
    user = await user_administration.suspend_user(
        admin, user_id, reason=body.reason, request_metadata=request_metadata
    )
    return UserResponse.from_user(user)


@router.post("/users/{user_id}/reactivate", response_model=UserResponse)
async def reactivate_user(
    user_id: str,
    admin: SuperAdmin,
    request_metadata: RequestMetadataDependency,
    user_administration: UserAdministration,
) -> UserResponse:
    parse_object_id(user_id)
    user = await user_administration.reactivate_user(
        admin, user_id, request_metadata=request_metadata
    )
    return UserResponse.from_user(user)


@router.get("/audit-logs", response_model=Page[AuditLogEntry])
async def list_audit_logs(
    paging: Annotated[PageQuery, Depends()],
    audit_logs: AuditLogQueryService = Depends(get_audit_log_query_service),
    action: AuditAction | None = None,
    actor_id: Annotated[str | None, Query(max_length=24)] = None,
) -> Page[AuditLogEntry]:
    entries, total = await audit_logs.list_entries(
        action=action, actor_id=actor_id, skip=paging.skip, limit=paging.page_size
    )
    return Page(items=entries, total=total, page=paging.page, page_size=paging.page_size)


@router.post(
    "/invitations", response_model=CreatedInvitationResponse, status_code=status.HTTP_201_CREATED
)
async def create_invitation(
    body: CreateInvitationRequest,
    admin: SuperAdmin,
    request_metadata: RequestMetadataDependency,
    invitations: Invitations,
) -> CreatedInvitationResponse:
    """Invite someone. The link is returned here once, so it can be shared by
    hand even if the invitation email could not be sent (`email_sent`)."""
    created = await invitations.invite(admin, body.email, request_metadata)
    return CreatedInvitationResponse(
        **InvitationResponse.from_invitation(created.invitation).model_dump(),
        invite_link=created.invite_link,
    )


@router.get("/invitations", response_model=Page[InvitationResponse])
async def list_invitations(
    paging: Annotated[PageQuery, Depends()], invitations: Invitations
) -> Page[InvitationResponse]:
    items, total = await invitations.list_invitations(skip=paging.skip, limit=paging.page_size)
    return Page(
        items=[InvitationResponse.from_invitation(item) for item in items],
        total=total,
        page=paging.page,
        page_size=paging.page_size,
    )


@router.post("/invitations/{invitation_id}/revoke", response_model=InvitationResponse)
async def revoke_invitation(
    invitation_id: str,
    admin: SuperAdmin,
    request_metadata: RequestMetadataDependency,
    invitations: Invitations,
) -> InvitationResponse:
    parse_object_id(invitation_id)
    revoked = await invitations.revoke(admin, invitation_id, request_metadata)
    return InvitationResponse.from_invitation(revoked)


@router.get("/job-sources", response_model=list[JobSourceResponse])
async def list_job_sources(job_sources: JobSources) -> list[JobSourceResponse]:
    return [JobSourceResponse.from_source(source) for source in await job_sources.list_sources()]


@router.get("/job-sources/suggestions", response_model=list[SuggestedBoardResponse])
async def list_suggested_job_sources(job_sources: JobSources) -> list[SuggestedBoardResponse]:
    """Starter companies with working public boards that are not added yet."""
    existing = await job_sources.list_sources()
    return [SuggestedBoardResponse.from_board(board) for board in suggestions_not_added(existing)]


@router.get("/job-sources/feeds", response_model=list[JobFeedResponse])
async def list_job_feeds(
    job_sources: JobSources, settings: Settings = Depends(get_settings_dependency)
) -> list[JobFeedResponse]:
    """Job feeds JobPilot supports: Himalayas and Jobicy (free, no key) and Adzuna (key)."""
    sources = await job_sources.list_sources()
    feeds = [
        (JobProvider.HIMALAYAS, "Himalayas remote jobs", "india", True),
        (JobProvider.JOBICY, "Jobicy remote jobs", "india", True),
        (JobProvider.ADZUNA, "Adzuna job search", "in", settings.adzuna_configured),
    ]
    responses: list[JobFeedResponse] = []
    for provider, name, default_region, configured in feeds:
        added = next((s for s in sources if s.provider is provider), None)
        responses.append(
            JobFeedResponse(
                provider=provider,
                name=name,
                country=added.board_token if added else default_region,
                configured=configured,
                source_id=added.id if added else None,
            )
        )
    return responses


@router.post("/job-sources/suggestions/add-all", status_code=status.HTTP_202_ACCEPTED)
async def add_all_suggested_job_sources(
    admin: SuperAdmin,
    request_metadata: RequestMetadataDependency,
    background_tasks: BackgroundTasks,
    starter_list: StarterListImport = Depends(get_starter_list_import),
) -> dict[str, int | str]:
    """Add every starter company not added yet, one at a time, in the background.
    Takes several minutes; the admin is notified when it finishes."""
    if starter_list.is_running():
        raise ConflictError("The popular companies are already being added.")
    pending = await starter_list.pending_count()
    if pending:
        background_tasks.add_task(starter_list.add_all, admin, request_metadata)
    return {"status": "started" if pending else "nothing_to_add", "count": pending}


@router.post("/job-sources", response_model=SyncResultResponse, status_code=status.HTTP_201_CREATED)
async def add_job_source(
    body: CreateJobSourceRequest,
    admin: SuperAdmin,
    request_metadata: RequestMetadataDependency,
    job_sources: JobSources,
) -> SyncResultResponse:
    """Add a company's public job board and read it for the first time."""
    outcome = await job_sources.add_source(
        admin,
        provider=body.provider,
        board_token=body.board_token,
        company_name=body.company_name,
        request_metadata=request_metadata,
    )
    return SyncResultResponse.from_outcome(outcome)


@router.patch("/job-sources/{source_id}", response_model=JobSourceResponse)
async def update_job_source(
    source_id: str,
    body: UpdateJobSourceRequest,
    admin: SuperAdmin,
    request_metadata: RequestMetadataDependency,
    job_sources: JobSources,
) -> JobSourceResponse:
    parse_object_id(source_id)
    source = await job_sources.update_source(
        admin,
        source_id,
        company_name=body.company_name,
        is_enabled=body.is_enabled,
        request_metadata=request_metadata,
    )
    return JobSourceResponse.from_source(source)


@router.delete("/job-sources/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_job_source(
    source_id: str,
    admin: SuperAdmin,
    request_metadata: RequestMetadataDependency,
    job_sources: JobSources,
) -> None:
    """Remove the board and every job it brought in."""
    parse_object_id(source_id)
    await job_sources.delete_source(admin, source_id, request_metadata)


@router.post("/job-sources/{source_id}/sync", response_model=SyncResultResponse)
async def sync_job_source(
    source_id: str,
    admin: SuperAdmin,
    request_metadata: RequestMetadataDependency,
    job_sources: JobSources,
) -> SyncResultResponse:
    """Read the board now and wait for the result (a few seconds)."""
    parse_object_id(source_id)
    outcome = await job_sources.sync_now(admin, source_id, request_metadata)
    return SyncResultResponse.from_outcome(outcome)


@router.post("/job-sources/sync-all", status_code=status.HTTP_202_ACCEPTED)
async def sync_all_job_sources(
    background_tasks: BackgroundTasks,
    sync_service: JobSyncService = Depends(get_job_sync_service),
) -> dict[str, str]:
    """Start syncing every enabled board in the background; poll the list for progress."""
    background_tasks.add_task(sync_service.sync_all_enabled)
    return {"status": "started"}


@router.get("/system/status", response_model=SystemStatusResponse)
async def system_status(
    status_service: SystemStatusService = Depends(get_system_status_service),
) -> SystemStatusResponse:
    """Job board health and the latest run of each daily task."""
    return SystemStatusResponse.from_status(await status_service.status())


@router.get("/automation-runs", response_model=Page[AutomationRunResponse])
async def list_automation_runs(
    paging: Annotated[PageQuery, Depends()],
    runs: AutomationRunRepository = Depends(get_automation_run_repository),
    users: UserRepository = Depends(get_user_repository),
) -> Page[AutomationRunResponse]:
    items, total = await runs.recent(skip=paging.skip, limit=paging.page_size)
    emails: dict[str, str] = {}
    for user_id in {run.user_id for run in items if run.user_id}:
        user = await users.find_by_id(user_id)
        if user is not None:
            emails[user_id] = user.email
    return Page(
        items=[AutomationRunResponse.from_run(run, emails.get(run.user_id or "")) for run in items],
        total=total,
        page=paging.page,
        page_size=paging.page_size,
    )
