"""Data access for the append-only `audit_logs` collection."""

from typing import Any

from app.core.clock import utc_now
from app.db import collections
from app.db.mongo import Database
from app.modules.audit.models import AuditAction, AuditLogEntry, RequestMetadata


class AuditLogRepository:
    def __init__(self, database: Database) -> None:
        self._collection = database[collections.AUDIT_LOGS]

    async def append(
        self,
        *,
        action: AuditAction,
        actor_id: str | None,
        target_type: str | None,
        target_id: str | None,
        metadata: dict[str, Any],
        request_metadata: RequestMetadata,
    ) -> None:
        await self._collection.insert_one(
            {
                "action": action.value,
                "actor_id": actor_id,
                "target_type": target_type,
                "target_id": target_id,
                "metadata": metadata,
                "ip_address": request_metadata.ip_address,
                "user_agent": request_metadata.user_agent,
                "correlation_id": request_metadata.correlation_id,
                "created_at": utc_now(),
            }
        )

    async def list_recent(
        self, *, action: AuditAction | None, actor_id: str | None, skip: int, limit: int
    ) -> tuple[list[AuditLogEntry], int]:
        query: dict[str, Any] = {}
        if action:
            query["action"] = action.value
        if actor_id:
            query["actor_id"] = actor_id
        total = await self._collection.count_documents(query)
        cursor = self._collection.find(query).sort("created_at", -1).skip(skip).limit(limit)
        entries = [
            AuditLogEntry(
                id=str(document["_id"]),
                action=document["action"],
                actor_id=document.get("actor_id"),
                target_type=document.get("target_type"),
                target_id=document.get("target_id"),
                metadata=document.get("metadata", {}),
                ip_address=document.get("ip_address"),
                correlation_id=document.get("correlation_id"),
                created_at=document["created_at"],
            )
            async for document in cursor
        ]
        return entries, total
