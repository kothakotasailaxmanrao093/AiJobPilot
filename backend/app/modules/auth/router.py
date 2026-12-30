"""Authentication endpoints: /api/v1/auth/*.

The refresh token is set as an httpOnly cookie scoped to this router's path,
so the browser only sends it to auth endpoints and scripts cannot read it.
"""

from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, Response, status

from app.api.dependencies import (
    CurrentUser,
    RequestMetadataDependency,
    get_account_service,
    get_auth_service,
    get_invitation_service,
    get_password_reset_service,
    get_rate_limiter,
    get_settings_dependency,
)
from app.core.config import Settings
from app.core.errors import AuthenticationError
from app.core.rate_limiter import RateLimiter
from app.modules.auth.schemas import (
    AuthResponse,
    ForgotPasswordRequest,
    LoginRequest,
    MessageResponse,
    RegisterRequest,
    ResetPasswordRequest,
)
from app.modules.auth.service import AuthService, IssuedSession, PasswordResetService
from app.modules.invitations.schemas import InvitationPreviewResponse, InvitationTokenRequest
from app.modules.invitations.service import InvitationService
from app.modules.users.schemas import ChangePasswordRequest, UserResponse
from app.modules.users.service import AccountService

AUTH_ROUTE_PREFIX = "/api/v1/auth"
REFRESH_COOKIE_NAME = "jp_refresh"
router = APIRouter(prefix="/auth", tags=["auth"])

# (requests allowed, window in seconds) per client IP, and per email where relevant.
_LOGIN_LIMIT_PER_IP = (20, 60)
_LOGIN_LIMIT_PER_EMAIL = (10, 15 * 60)
_REGISTER_LIMIT_PER_IP = (10, 60 * 60)
_INVITE_LOOKUP_LIMIT_PER_IP = (30, 60 * 60)
_PASSWORD_RESET_LIMIT_PER_IP = (10, 60 * 60)
_PASSWORD_RESET_LIMIT_PER_EMAIL = (3, 60 * 60)

SettingsDependency = Annotated[Settings, Depends(get_settings_dependency)]
RateLimiterDependency = Annotated[RateLimiter, Depends(get_rate_limiter)]
AuthServiceDependency = Annotated[AuthService, Depends(get_auth_service)]
RefreshCookie = Annotated[str | None, Cookie(alias=REFRESH_COOKIE_NAME)]


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def register(
    body: RegisterRequest,
    response: Response,
    request_metadata: RequestMetadataDependency,
    auth_service: AuthServiceDependency,
    rate_limiter: RateLimiterDependency,
    settings: SettingsDependency,
) -> AuthResponse:
    await rate_limiter.hit(f"register:ip:{request_metadata.ip_address}", *_REGISTER_LIMIT_PER_IP)
    session = await auth_service.register(
        invitation_token=body.invitation_token,
        password=body.password,
        full_name=body.full_name,
        timezone=body.timezone,
        request_metadata=request_metadata,
    )
    return _start_session(response, session, settings)


@router.post("/invitations/lookup", response_model=InvitationPreviewResponse)
async def look_up_invitation(
    body: InvitationTokenRequest,
    request_metadata: RequestMetadataDependency,
    rate_limiter: RateLimiterDependency,
    invitation_service: InvitationService = Depends(get_invitation_service),
) -> InvitationPreviewResponse:
    """Check an invite link before showing the sign-up form. The token is
    sent in the body rather than the URL so it never lands in access logs."""
    await rate_limiter.hit(f"invite:ip:{request_metadata.ip_address}", *_INVITE_LOOKUP_LIMIT_PER_IP)
    invitation = await invitation_service.find_usable(body.token)
    return InvitationPreviewResponse(email=invitation.email, expires_at=invitation.expires_at)


@router.post("/login", response_model=AuthResponse)
async def login(
    body: LoginRequest,
    response: Response,
    request_metadata: RequestMetadataDependency,
    auth_service: AuthServiceDependency,
    rate_limiter: RateLimiterDependency,
    settings: SettingsDependency,
) -> AuthResponse:
    await rate_limiter.hit(f"login:ip:{request_metadata.ip_address}", *_LOGIN_LIMIT_PER_IP)
    await rate_limiter.hit(f"login:email:{body.email}", *_LOGIN_LIMIT_PER_EMAIL)
    session = await auth_service.login(
        email=body.email, password=body.password, request_metadata=request_metadata
    )
    return _start_session(response, session, settings)


@router.post("/refresh", response_model=AuthResponse)
async def refresh(
    response: Response,
    request_metadata: RequestMetadataDependency,
    auth_service: AuthServiceDependency,
    settings: SettingsDependency,
    refresh_token: RefreshCookie = None,
) -> AuthResponse:
    """Exchange the refresh cookie for a new access token (and a rotated cookie)."""
    if not refresh_token:
        raise AuthenticationError("You are not signed in.")
    try:
        session = await auth_service.refresh(refresh_token, request_metadata)
    except AuthenticationError:
        clear_refresh_cookie(response, settings)
        raise
    return _start_session(response, session, settings)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    response: Response,
    request_metadata: RequestMetadataDependency,
    auth_service: AuthServiceDependency,
    settings: SettingsDependency,
    refresh_token: RefreshCookie = None,
) -> None:
    if refresh_token:
        await auth_service.logout(refresh_token, request_metadata)
    clear_refresh_cookie(response, settings)


@router.post(
    "/forgot-password", response_model=MessageResponse, status_code=status.HTTP_202_ACCEPTED
)
async def forgot_password(
    body: ForgotPasswordRequest,
    request_metadata: RequestMetadataDependency,
    rate_limiter: RateLimiterDependency,
    reset_service: PasswordResetService = Depends(get_password_reset_service),
) -> MessageResponse:
    await rate_limiter.hit(f"reset:ip:{request_metadata.ip_address}", *_PASSWORD_RESET_LIMIT_PER_IP)
    await rate_limiter.hit(f"reset:email:{body.email}", *_PASSWORD_RESET_LIMIT_PER_EMAIL)
    await reset_service.request_reset(body.email, request_metadata)
    # Identical response whether or not the account exists.
    return MessageResponse(
        message="If an account exists for that email, a reset link is on its way."
    )


@router.post("/reset-password", response_model=MessageResponse)
async def reset_password(
    body: ResetPasswordRequest,
    request_metadata: RequestMetadataDependency,
    rate_limiter: RateLimiterDependency,
    reset_service: PasswordResetService = Depends(get_password_reset_service),
) -> MessageResponse:
    await rate_limiter.hit(f"reset:ip:{request_metadata.ip_address}", *_PASSWORD_RESET_LIMIT_PER_IP)
    await reset_service.reset_password(
        token=body.token, new_password=body.new_password, request_metadata=request_metadata
    )
    return MessageResponse(message="Your password has been changed. You can sign in now.")


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
async def change_password(
    body: ChangePasswordRequest,
    current_user: CurrentUser,
    request_metadata: RequestMetadataDependency,
    auth_service: AuthServiceDependency,
    account_service: AccountService = Depends(get_account_service),
    refresh_token: RefreshCookie = None,
) -> None:
    """Change password; every other signed-in device is signed out."""
    current_family_id = await auth_service.find_session_family_id(refresh_token, current_user.id)
    await account_service.change_password(
        current_user,
        current_password=body.current_password,
        new_password=body.new_password,
        current_session_family_id=current_family_id,
        request_metadata=request_metadata,
    )


def _start_session(response: Response, session: IssuedSession, settings: Settings) -> AuthResponse:
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=session.refresh_token,
        expires=session.refresh_token_expires_at,
        path=AUTH_ROUTE_PREFIX,
        httponly=True,
        secure=settings.refresh_cookie_secure,
        samesite=settings.refresh_cookie_samesite,
    )
    response.headers["Cache-Control"] = "no-store"
    return AuthResponse(
        access_token=session.access_token,
        expires_at=session.access_token_expires_at,
        user=UserResponse.from_user(session.user),
    )


def clear_refresh_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        path=AUTH_ROUTE_PREFIX,
        httponly=True,
        secure=settings.refresh_cookie_secure,
        samesite=settings.refresh_cookie_samesite,
    )
