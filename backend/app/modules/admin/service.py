"""Platform administration use cases (SUPER_ADMIN only; enforced at the route)."""

from app.core.errors import ConflictError, NotFoundError, PermissionDeniedError
from app.modules.audit.models import AuditAction, AuditLogEntry, RequestMetadata
from app.modules.audit.repository import AuditLogRepository
from app.modules.audit.service import AuditService
from app.modules.auth.repositories import RefreshSessionRepository, SessionRevocationReason
from app.modules.users.models import User, UserStatus
from app.modules.users.repository import UserRepository, UserSearchFilter


class UserAdministrationService:
    def __init__(
        self,
        users: UserRepository,
        sessions: RefreshSessionRepository,
        audit: AuditService,
    ) -> None:
        self._users = users
        self._sessions = sessions
        self._audit = audit

    async def search_users(
        self, search_filter: UserSearchFilter, *, skip: int, limit: int
    ) -> tuple[list[User], int]:
        return await self._users.search(search_filter, skip=skip, limit=limit)

    async def get_user(self, user_id: str) -> User:
        user = await self._users.find_by_id(user_id)
        if user is None:
            raise NotFoundError("User not found.")
        return user

    async def suspend_user(
        self, admin: User, user_id: str, *, reason: str, request_metadata: RequestMetadata
    ) -> User:
        target = await self.get_user(user_id)
        if target.id == admin.id:
            raise PermissionDeniedError("You cannot suspend your own account.")
        if target.status is UserStatus.SUSPENDED:
            raise ConflictError("This user is already suspended.")
        if target.is_super_admin and await self._users.count_active_super_admins() <= 1:
            raise ConflictError("The last active super admin cannot be suspended.")

        suspended = await self._set_status(target.id, UserStatus.SUSPENDED)
        await self._sessions.revoke_all_for_user(
            target.id, SessionRevocationReason.ACCOUNT_SUSPENDED
        )
        await self._audit.record(
            AuditAction.USER_SUSPENDED,
            request_metadata,
            actor_id=admin.id,
            target_user_id=target.id,
            metadata={"reason": reason},
        )
        return suspended

    async def reactivate_user(
        self, admin: User, user_id: str, *, request_metadata: RequestMetadata
    ) -> User:
        target = await self.get_user(user_id)
        if target.status is UserStatus.ACTIVE:
            raise ConflictError("This user is already active.")
        reactivated = await self._set_status(target.id, UserStatus.ACTIVE)
        await self._audit.record(
            AuditAction.USER_REACTIVATED,
            request_metadata,
            actor_id=admin.id,
            target_user_id=target.id,
        )
        return reactivated

    async def _set_status(self, user_id: str, status: UserStatus) -> User:
        updated = await self._users.update_fields(user_id, {"status": status.value})
        if updated is None:
            raise NotFoundError("User not found.")
        return updated


class AuditLogQueryService:
    def __init__(self, repository: AuditLogRepository) -> None:
        self._repository = repository

    async def list_entries(
        self, *, action: AuditAction | None, actor_id: str | None, skip: int, limit: int
    ) -> tuple[list[AuditLogEntry], int]:
        return await self._repository.list_recent(
            action=action, actor_id=actor_id, skip=skip, limit=limit
        )
