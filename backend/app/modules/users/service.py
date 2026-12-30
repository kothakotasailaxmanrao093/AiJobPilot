"""Use cases a signed-in user performs on their own account."""

from app.core.errors import InvalidCredentialsError, NotFoundError
from app.core.security.passwords import hash_password, verify_password
from app.modules.audit.models import AuditAction, RequestMetadata
from app.modules.audit.service import AuditService
from app.modules.auth.repositories import RefreshSessionRepository, SessionRevocationReason
from app.modules.auth.service import ensure_password_meets_policy
from app.modules.users.models import User
from app.modules.users.repository import UserRepository


class AccountService:
    def __init__(
        self, users: UserRepository, sessions: RefreshSessionRepository, audit: AuditService
    ) -> None:
        self._users = users
        self._sessions = sessions
        self._audit = audit

    async def update_settings(
        self, user: User, *, full_name: str | None, timezone: str | None
    ) -> User:
        changes = {
            field: value
            for field, value in {"full_name": full_name, "timezone": timezone}.items()
            if value is not None
        }
        if not changes:
            return user
        updated_user = await self._users.update_fields(user.id, changes)
        if updated_user is None:
            raise NotFoundError()
        return updated_user

    async def change_password(
        self,
        user: User,
        *,
        current_password: str,
        new_password: str,
        current_session_family_id: str | None,
        request_metadata: RequestMetadata,
    ) -> None:
        """Change the password and sign out every other session."""
        if not verify_password(current_password, user.password_hash):
            raise InvalidCredentialsError("Current password is incorrect.")
        ensure_password_meets_policy(new_password, user.email, field_name="new_password")
        await self._users.update_password_hash(user.id, hash_password(new_password))
        await self._sessions.revoke_all_for_user(
            user.id,
            SessionRevocationReason.PASSWORD_CHANGED,
            keep_family_id=current_session_family_id,
        )
        await self._audit.record(
            AuditAction.PASSWORD_CHANGED, request_metadata, actor_id=user.id, target_user_id=user.id
        )
