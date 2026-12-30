"""The signed-in user's applications: /api/v1/applications.

Nothing here contacts an employer. "Submitted" is recorded when the user
confirms they applied on the company's own site.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.api.dependencies import CurrentUser, RequestMetadataDependency, get_application_service
from app.common.schemas import Page, PageQuery, parse_object_id
from app.modules.applications.models import ApplicationStatus
from app.modules.applications.schemas import (
    ApplicationEventResponse,
    ApplicationResponse,
    ApplicationSummaryResponse,
    BatchPrepareResponse,
    OutcomeRequest,
    PrepareApplicationRequest,
    PreparedApplicationResponse,
    PrepareForMatchesRequest,
    StatusNoteRequest,
    UpdateApplicationRequest,
)
from app.modules.applications.service import ApplicationService

router = APIRouter(prefix="/applications", tags=["applications"])

Applications = Annotated[ApplicationService, Depends(get_application_service)]


@router.post("", response_model=PreparedApplicationResponse, status_code=status.HTTP_201_CREATED)
async def prepare_application(
    body: PrepareApplicationRequest,
    current_user: CurrentUser,
    applications: Applications,
    request_metadata: RequestMetadataDependency,
) -> PreparedApplicationResponse:
    """Draft an application for a job from the user's confirmed profile. 409 if one exists."""
    parse_object_id(body.job_id)
    prepared = await applications.prepare(current_user, body.job_id, request_metadata)
    return PreparedApplicationResponse(
        application=ApplicationResponse.from_application(prepared.application),
        warnings=prepared.warnings,
    )


@router.post("/prepare-matches", response_model=BatchPrepareResponse)
async def prepare_for_matches(
    body: PrepareForMatchesRequest,
    current_user: CurrentUser,
    applications: Applications,
    request_metadata: RequestMetadataDependency,
) -> BatchPrepareResponse:
    """Prepare drafts for all eligible matches at or above `min_score` (at most
    `limit`), skipping jobs that already have one. Nothing is sent to employers."""
    result = await applications.prepare_for_matches(
        current_user, request_metadata, min_score=body.min_score, limit=body.limit
    )
    return BatchPrepareResponse(
        prepared=[ApplicationSummaryResponse.from_application(item) for item in result.prepared],
        already_prepared=result.already_prepared,
        failed=result.failed,
    )


@router.get("", response_model=Page[ApplicationSummaryResponse])
async def list_applications(
    current_user: CurrentUser,
    applications: Applications,
    paging: Annotated[PageQuery, Depends()],
    status_filter: Annotated[list[ApplicationStatus] | None, Query(alias="status")] = None,
    job_id: Annotated[str | None, Query(max_length=64)] = None,
) -> Page[ApplicationSummaryResponse]:
    items, total = await applications.list_applications(
        current_user.id,
        statuses=status_filter,
        job_id=job_id,
        skip=paging.skip,
        limit=paging.page_size,
    )
    return Page(
        items=[ApplicationSummaryResponse.from_application(item) for item in items],
        total=total,
        page=paging.page,
        page_size=paging.page_size,
    )


@router.get("/{application_id}", response_model=ApplicationResponse)
async def get_application(
    application_id: str, current_user: CurrentUser, applications: Applications
) -> ApplicationResponse:
    parse_object_id(application_id)
    return ApplicationResponse.from_application(
        await applications.get(current_user.id, application_id)
    )


@router.patch("/{application_id}", response_model=ApplicationResponse)
async def update_application(
    application_id: str,
    body: UpdateApplicationRequest,
    current_user: CurrentUser,
    applications: Applications,
) -> ApplicationResponse:
    """Edit the cover letter, resume or notes. Editing an approved packet needs re-approval."""
    parse_object_id(application_id)
    updated = await applications.update(
        current_user.id,
        application_id,
        cover_letter=body.cover_letter,
        notes=body.notes,
        resume_id=body.resume_id,
        clear_resume=body.clear_resume,
    )
    return ApplicationResponse.from_application(updated)


async def _change(
    applications: ApplicationService,
    current_user: CurrentUser,
    application_id: str,
    to_status: ApplicationStatus,
    request_metadata: RequestMetadataDependency,
    note: str | None,
) -> ApplicationResponse:
    parse_object_id(application_id)
    updated = await applications.change_status(
        current_user, application_id, to_status, request_metadata, note=note
    )
    return ApplicationResponse.from_application(updated)


@router.post("/{application_id}/approve", response_model=ApplicationResponse)
async def approve_application(
    application_id: str,
    current_user: CurrentUser,
    applications: Applications,
    request_metadata: RequestMetadataDependency,
) -> ApplicationResponse:
    return await _change(
        applications,
        current_user,
        application_id,
        ApplicationStatus.APPROVED,
        request_metadata,
        None,
    )


@router.post("/{application_id}/submitted", response_model=ApplicationResponse)
async def confirm_submitted(
    application_id: str,
    current_user: CurrentUser,
    applications: Applications,
    request_metadata: RequestMetadataDependency,
    body: StatusNoteRequest | None = None,
) -> ApplicationResponse:
    """The user confirms they applied on the company site. Only after approval."""
    return await _change(
        applications, current_user, application_id, ApplicationStatus.SUBMITTED,
        request_metadata, body.note if body else None,
    )  # fmt: skip


@router.post("/{application_id}/outcome", response_model=ApplicationResponse)
async def record_outcome(
    application_id: str,
    body: OutcomeRequest,
    current_user: CurrentUser,
    applications: Applications,
    request_metadata: RequestMetadataDependency,
) -> ApplicationResponse:
    return await _change(
        applications, current_user, application_id, ApplicationStatus(body.status),
        request_metadata, body.note,
    )  # fmt: skip


@router.post("/{application_id}/withdraw", response_model=ApplicationResponse)
async def withdraw_application(
    application_id: str,
    current_user: CurrentUser,
    applications: Applications,
    request_metadata: RequestMetadataDependency,
    body: StatusNoteRequest | None = None,
) -> ApplicationResponse:
    return await _change(
        applications, current_user, application_id, ApplicationStatus.WITHDRAWN,
        request_metadata, body.note if body else None,
    )  # fmt: skip


@router.get("/{application_id}/events", response_model=list[ApplicationEventResponse])
async def application_timeline(
    application_id: str, current_user: CurrentUser, applications: Applications
) -> list[ApplicationEventResponse]:
    parse_object_id(application_id)
    events = await applications.timeline(current_user.id, application_id)
    return [ApplicationEventResponse.from_event(event) for event in events]
