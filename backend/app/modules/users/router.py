"""The signed-in user's own account: /api/v1/users/me.

There is intentionally no endpoint that takes another user's id here: a user
can only ever address their own record, which rules out IDOR by construction.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from app.api.dependencies import (
    CurrentUser,
    RequestMetadataDependency,
    get_account_data_service,
    get_account_service,
    get_rate_limiter,
    get_settings_dependency,
)
from app.core.clock import utc_now
from app.core.config import Settings
from app.core.rate_limiter import RateLimiter
from app.modules.auth.router import clear_refresh_cookie
from app.modules.privacy.service import AccountDataService
from app.modules.users.schemas import DeleteAccountRequest, UpdateCurrentUserRequest, UserResponse
from app.modules.users.service import AccountService

# Exports are heavy (every resume file); deletion takes a password, so limit guessing.
_EXPORT_LIMIT = (5, 60 * 60)
_DELETE_LIMIT = (5, 15 * 60)

AccountData = Annotated[AccountDataService, Depends(get_account_data_service)]
Limiter = Annotated[RateLimiter, Depends(get_rate_limiter)]

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me", response_model=UserResponse)
async def get_current_user_account(current_user: CurrentUser) -> UserResponse:
    return UserResponse.from_user(current_user)


@router.patch("/me", response_model=UserResponse)
async def update_current_user_account(
    body: UpdateCurrentUserRequest,
    current_user: CurrentUser,
    account_service: AccountService = Depends(get_account_service),
) -> UserResponse:
    updated_user = await account_service.update_settings(
        current_user, full_name=body.full_name, timezone=body.timezone
    )
    return UserResponse.from_user(updated_user)


@router.get(
    "/me/export",
    response_class=Response,
    responses={200: {"content": {"application/zip": {}}}},
)
async def export_my_data(
    current_user: CurrentUser,
    account_data: AccountData,
    rate_limiter: Limiter,
    request_metadata: RequestMetadataDependency,
) -> Response:
    """Everything JobPilot stores about you, as a ZIP (JSON plus your resume files)."""
    await rate_limiter.hit(f"export:user:{current_user.id}", *_EXPORT_LIMIT)
    archive = await account_data.export_archive(current_user, request_metadata)
    filename = f"jobpilot-data-{utc_now().date().isoformat()}.zip"
    return Response(
        content=archive,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


@router.post("/me/delete", status_code=status.HTTP_204_NO_CONTENT)
async def delete_my_account(
    body: DeleteAccountRequest,
    response: Response,
    current_user: CurrentUser,
    account_data: AccountData,
    rate_limiter: Limiter,
    request_metadata: RequestMetadataDependency,
    settings: Annotated[Settings, Depends(get_settings_dependency)],
) -> None:
    """Permanently delete your account and all of your data. Needs your password."""
    await rate_limiter.hit(f"delete-account:user:{current_user.id}", *_DELETE_LIMIT)
    await account_data.delete_account(
        current_user, password=body.password, request_metadata=request_metadata
    )
    clear_refresh_cookie(response, settings)
