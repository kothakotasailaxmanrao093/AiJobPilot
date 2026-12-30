"""Authentication use cases: registration, login, token refresh, logout and password reset."""

import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.core.clock import utc_now
from app.core.config import Settings
from app.core.errors import (
    AccountSuspendedError,
    AuthenticationError,
    InvalidCredentialsError,
    ValidationFailedError,
)
from app.core.security.passwords import (
    burn_password_verification_time,
    find_password_policy_violation,
    hash_password,
    password_needs_rehash,
    verify_password,
)
from app.core.security.tokens import AccessTokenService, generate_opaque_token, hash_opaque_token
from app.integrations.email.sender import EmailSender, OutgoingEmail
from app.modules.audit.models import AuditAction, RequestMetadata
from app.modules.audit.service import AuditService
from app.modules.auth.repositories import (
    PasswordResetTokenRepository,
    RefreshSessionRepository,
    SessionRevocationReason,
)
from app.modules.invitations.service import InvitationService
from app.modules.users.models import User, UserRole
from app.modules.users.repository import UserRepository

logger = logging.getLogger(__name__)

# Two tabs refreshing at the same moment both present the same token. A replay
# inside this window is treated as that benign race, not as token theft.
_CONCURRENT_REFRESH_GRACE = timedelta(seconds=10)
_INVALID_RESET_LINK_MESSAGE = "This reset link is invalid or has expired. Request a new one."


@dataclass(frozen=True, slots=True)
class IssuedSession:
    user: User
    access_token: str
    access_token_expires_at: datetime
    refresh_token: str
    refresh_token_expires_at: datetime


def ensure_password_meets_policy(password: str, email: str, *, field_name: str) -> None:
    violation = find_password_policy_violation(password, email)
    if violation:
        raise ValidationFailedError(details=[{"field": field_name, "message": violation}])


class SessionIssuer:
    """Creates an access token plus a stored, rotating refresh token."""

    def __init__(
        self,
        settings: Settings,
        access_tokens: AccessTokenService,
        sessions: RefreshSessionRepository,
    ) -> None:
        self._settings = settings
        self._access_tokens = access_tokens
        self._sessions = sessions

    async def issue(
        self, user: User, request_metadata: RequestMetadata, *, family_id: str | None = None
    ) -> IssuedSession:
        access_token, access_expires_at = self._access_tokens.issue(user.id, user.role.value)
        refresh_token = generate_opaque_token()
        refresh_expires_at = utc_now() + timedelta(days=self._settings.refresh_token_ttl_days)
        await self._sessions.create(
            user_id=user.id,
            family_id=family_id or uuid.uuid4().hex,
            token_hash=hash_opaque_token(refresh_token),
            expires_at=refresh_expires_at,
            request_metadata=request_metadata,
        )
        return IssuedSession(
            user=user,
            access_token=access_token,
            access_token_expires_at=access_expires_at,
            refresh_token=refresh_token,
            refresh_token_expires_at=refresh_expires_at,
        )


class AuthService:
    def __init__(
        self,
        users: UserRepository,
        sessions: RefreshSessionRepository,
        session_issuer: SessionIssuer,
        audit: AuditService,
        invitations: InvitationService,
    ) -> None:
        self._users = users
        self._sessions = sessions
        self._session_issuer = session_issuer
        self._audit = audit
        self._invitations = invitations

    async def register(
        self,
        *,
        invitation_token: str,
        password: str,
        full_name: str,
        timezone: str,
        request_metadata: RequestMetadata,
    ) -> IssuedSession:
        """Create an account from a pending invitation (JobPilot is invite-only)."""
        invitation = await self._invitations.find_usable(invitation_token)
        email = invitation.email
        # Checked before anything is written, so a weak password keeps the invite usable.
        ensure_password_meets_policy(password, email, field_name="password")
        user = await self._users.create(
            email=email,
            full_name=full_name,
            password_hash=hash_password(password),
            # Public registration can only ever create a USER.
            role=UserRole.USER,
            timezone=timezone,
        )
        await self._invitations.mark_accepted(invitation, user.id)
        await self._audit.record(
            AuditAction.USER_REGISTERED,
            request_metadata,
            actor_id=user.id,
            target_user_id=user.id,
            metadata={"invitation_id": invitation.id},
        )
        return await self._session_issuer.issue(user, request_metadata)

    async def login(
        self, *, email: str, password: str, request_metadata: RequestMetadata
    ) -> IssuedSession:
        user = await self._users.find_by_email(email)
        if user is None:
            burn_password_verification_time(password)
            await self._audit.record(
                AuditAction.LOGIN_FAILED, request_metadata, metadata={"reason": "unknown_email"}
            )
            raise InvalidCredentialsError()

        if not verify_password(password, user.password_hash):
            await self._audit.record(
                AuditAction.LOGIN_FAILED,
                request_metadata,
                target_user_id=user.id,
                metadata={"reason": "wrong_password"},
            )
            raise InvalidCredentialsError()

        if not user.is_active:
            raise AccountSuspendedError()

        if password_needs_rehash(user.password_hash):
            await self._users.update_password_hash(user.id, hash_password(password))

        await self._users.record_login(user.id, utc_now())
        await self._audit.record(
            AuditAction.LOGIN_SUCCEEDED, request_metadata, actor_id=user.id, target_user_id=user.id
        )
        return await self._session_issuer.issue(user, request_metadata)

    async def refresh(self, refresh_token: str, request_metadata: RequestMetadata) -> IssuedSession:
        token_hash = hash_opaque_token(refresh_token)
        session = await self._sessions.consume_active(token_hash)
        if session is None:
            await self._handle_unusable_refresh_token(token_hash, request_metadata)
            raise AuthenticationError("Your session has ended. Please sign in again.")

        user = await self._users.find_by_id(session.user_id)
        if user is None:
            raise AuthenticationError("Your session has ended. Please sign in again.")
        if not user.is_active:
            await self._sessions.revoke_all_for_user(
                user.id, SessionRevocationReason.ACCOUNT_SUSPENDED
            )
            raise AccountSuspendedError()
        return await self._session_issuer.issue(user, request_metadata, family_id=session.family_id)

    async def logout(self, refresh_token: str, request_metadata: RequestMetadata) -> None:
        session = await self._sessions.revoke_by_token_hash(
            hash_opaque_token(refresh_token), SessionRevocationReason.LOGOUT
        )
        if session:
            await self._sessions.revoke_family(session.family_id, SessionRevocationReason.LOGOUT)
            await self._audit.record(AuditAction.LOGOUT, request_metadata, actor_id=session.user_id)

    async def find_session_family_id(self, refresh_token: str | None, user_id: str) -> str | None:
        """Session family of the caller's own refresh token, if they sent one."""
        if not refresh_token:
            return None
        session = await self._sessions.find_by_token_hash(hash_opaque_token(refresh_token))
        if session is None or session.user_id != user_id:
            return None
        return session.family_id

    async def _handle_unusable_refresh_token(
        self, token_hash: str, request_metadata: RequestMetadata
    ) -> None:
        """Revoke the whole session family when a rotated token is replayed."""
        session = await self._sessions.find_by_token_hash(token_hash)
        if session is None or session.revoked_reason is not SessionRevocationReason.ROTATED:
            return
        if session.revoked_at and utc_now() - session.revoked_at < _CONCURRENT_REFRESH_GRACE:
            return
        await self._sessions.revoke_family(
            session.family_id, SessionRevocationReason.REUSE_DETECTED
        )
        await self._audit.record(
            AuditAction.REFRESH_TOKEN_REUSE_DETECTED,
            request_metadata,
            target_user_id=session.user_id,
        )
        logger.warning("refresh token reuse detected; session family revoked")


class PasswordResetService:
    def __init__(
        self,
        settings: Settings,
        users: UserRepository,
        reset_tokens: PasswordResetTokenRepository,
        sessions: RefreshSessionRepository,
        email_sender: EmailSender,
        audit: AuditService,
    ) -> None:
        self._settings = settings
        self._users = users
        self._reset_tokens = reset_tokens
        self._sessions = sessions
        self._email_sender = email_sender
        self._audit = audit

    async def request_reset(self, email: str, request_metadata: RequestMetadata) -> None:
        """Email a reset link if the account exists.

        The caller always gets the same response, so this cannot be used to
        discover which emails are registered.
        """
        user = await self._users.find_by_email(email)
        if user is None or not user.is_active:
            return

        token = generate_opaque_token()
        ttl_minutes = self._settings.password_reset_token_ttl_minutes
        await self._reset_tokens.replace_for_user(
            user_id=user.id,
            token_hash=hash_opaque_token(token),
            expires_at=utc_now() + timedelta(minutes=ttl_minutes),
        )
        reset_link = f"{self._settings.frontend_base_url.rstrip('/')}/reset-password?token={token}"
        await self._email_sender.send(
            OutgoingEmail(
                to_address=user.email,
                subject="Reset your JobPilot AI password",
                text_body=(
                    f"Hi {user.full_name},\n\n"
                    f"Use this link to choose a new password. It expires in {ttl_minutes} minutes "
                    f"and works once:\n\n{reset_link}\n\n"
                    "If you did not ask for this, you can ignore this email."
                ),
            )
        )
        await self._audit.record(
            AuditAction.PASSWORD_RESET_REQUESTED, request_metadata, target_user_id=user.id
        )

    async def reset_password(
        self, *, token: str, new_password: str, request_metadata: RequestMetadata
    ) -> None:
        token_hash = hash_opaque_token(token)
        user_id = await self._reset_tokens.find_valid_user_id(token_hash)
        user = await self._users.find_by_id(user_id) if user_id else None
        if user is None:
            raise ValidationFailedError(_INVALID_RESET_LINK_MESSAGE)
        # Check the policy before consuming, so a weak password does not burn the link.
        ensure_password_meets_policy(new_password, user.email, field_name="new_password")
        if await self._reset_tokens.consume(token_hash) is None:
            raise ValidationFailedError(_INVALID_RESET_LINK_MESSAGE)

        await self._users.update_password_hash(user.id, hash_password(new_password))
        # Anyone holding an old session (possibly an attacker) is signed out.
        await self._sessions.revoke_all_for_user(user.id, SessionRevocationReason.PASSWORD_CHANGED)
        await self._audit.record(
            AuditAction.PASSWORD_RESET_COMPLETED, request_metadata, target_user_id=user.id
        )
