"""Records security-relevant and administrative events.

Metadata must never contain secrets (passwords, tokens) or resume contents.
"""

from typing import Any

from app.modules.audit.models import AuditAction, RequestMetadata
from app.modules.audit.repository import AuditLogRepository

TARGET_TYPE_USER = "user"


class AuditService:
    def __init__(self, repository: AuditLogRepository) -> None:
        self._repository = repository

    async def record(
        self,
        action: AuditAction,
        request_metadata: RequestMetadata,
        *,
        actor_id: str | None = None,
        target_user_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        await self._repository.append(
            action=action,
            actor_id=actor_id,
            target_type=TARGET_TYPE_USER if target_user_id else None,
            target_id=target_user_id,
            metadata=metadata or {},
            request_metadata=request_metadata,
        )
