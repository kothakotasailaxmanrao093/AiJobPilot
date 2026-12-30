"""Persistence for refresh sessions and password reset tokens.

Only SHA-256 digests of tokens are stored. Both collections have TTL indexes,
so expired records are removed by MongoDB automatically.
"""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from pymongo import ReturnDocument

from app.core.clock import utc_now
from app.db import collections
from app.db.mongo import Database
from app.modules.audit.models import RequestMetadata


class SessionRevocationReason(StrEnum):
    ROTATED = "ROTATED"
    LOGOUT = "LOGOUT"
    REUSE_DETECTED = "REUSE_DETECTED"
    PASSWORD_CHANGED = "PASSWORD_CHANGED"
    ACCOUNT_SUSPENDED = "ACCOUNT_SUSPENDED"


@dataclass(frozen=True, slots=True)
class RefreshSession:
    user_id: str
    family_id: str
    revoked_at: datetime | None
    revoked_reason: SessionRevocationReason | None


class RefreshSessionRepository:
    """A refresh session is one token in a rotation chain (`family_id`).

    Each refresh consumes the presented token and issues the next one in the
    same family. Presenting an already-consumed token means it was stolen, so
    the whole family is revoked.
    """

    def __init__(self, database: Database) -> None:
        self._collection = database[collections.REFRESH_SESSIONS]

    async def create(
        self,
        *,
        user_id: str,
        family_id: str,
        token_hash: str,
        expires_at: datetime,
        request_metadata: RequestMetadata,
    ) -> None:
        await self._collection.insert_one(
            {
                "user_id": user_id,
                "family_id": family_id,
                "token_hash": token_hash,
                "expires_at": expires_at,
                "created_at": utc_now(),
                "revoked_at": None,
                "revoked_reason": None,
                "ip_address": request_metadata.ip_address,
                "user_agent": request_metadata.user_agent,
            }
        )

    async def consume_active(self, token_hash: str) -> RefreshSession | None:
        """Atomically mark an active session as rotated and return it.

        The atomic update guarantees two concurrent refreshes with the same
        token cannot both succeed.
        """
        now = utc_now()
        document = await self._collection.find_one_and_update(
            {"token_hash": token_hash, "revoked_at": None, "expires_at": {"$gt": now}},
            {"$set": {"revoked_at": now, "revoked_reason": SessionRevocationReason.ROTATED.value}},
            return_document=ReturnDocument.BEFORE,
        )
        return _to_session(document) if document else None

    async def find_by_token_hash(self, token_hash: str) -> RefreshSession | None:
        document = await self._collection.find_one({"token_hash": token_hash})
        return _to_session(document) if document else None

    async def revoke_by_token_hash(
        self, token_hash: str, reason: SessionRevocationReason
    ) -> RefreshSession | None:
        document = await self._collection.find_one_and_update(
            {"token_hash": token_hash, "revoked_at": None},
            {"$set": {"revoked_at": utc_now(), "revoked_reason": reason.value}},
        )
        return _to_session(document) if document else None

    async def revoke_family(self, family_id: str, reason: SessionRevocationReason) -> None:
        await self._collection.update_many(
            {"family_id": family_id, "revoked_at": None},
            {"$set": {"revoked_at": utc_now(), "revoked_reason": reason.value}},
        )

    async def revoke_all_for_user(
        self, user_id: str, reason: SessionRevocationReason, *, keep_family_id: str | None = None
    ) -> None:
        query: dict[str, object] = {"user_id": user_id, "revoked_at": None}
        if keep_family_id:
            query["family_id"] = {"$ne": keep_family_id}
        await self._collection.update_many(
            query, {"$set": {"revoked_at": utc_now(), "revoked_reason": reason.value}}
        )


class PasswordResetTokenRepository:
    def __init__(self, database: Database) -> None:
        self._collection = database[collections.PASSWORD_RESET_TOKENS]

    async def replace_for_user(
        self, *, user_id: str, token_hash: str, expires_at: datetime
    ) -> None:
        """Store a new reset token; any earlier unused token for the user stops working."""
        await self._collection.delete_many({"user_id": user_id, "used_at": None})
        await self._collection.insert_one(
            {
                "user_id": user_id,
                "token_hash": token_hash,
                "expires_at": expires_at,
                "used_at": None,
                "created_at": utc_now(),
            }
        )

    async def find_valid_user_id(self, token_hash: str) -> str | None:
        """User id of an unused, unexpired token, without consuming it."""
        document = await self._collection.find_one(
            {"token_hash": token_hash, "used_at": None, "expires_at": {"$gt": utc_now()}}
        )
        return str(document["user_id"]) if document else None

    async def consume(self, token_hash: str) -> str | None:
        """Atomically mark a valid token as used; return its user id, or None."""
        now = utc_now()
        document = await self._collection.find_one_and_update(
            {"token_hash": token_hash, "used_at": None, "expires_at": {"$gt": now}},
            {"$set": {"used_at": now}},
        )
        return str(document["user_id"]) if document else None


def _to_session(document: dict[str, object]) -> RefreshSession:
    revoked_reason = document.get("revoked_reason")
    revoked_at = document.get("revoked_at")
    return RefreshSession(
        user_id=str(document["user_id"]),
        family_id=str(document["family_id"]),
        revoked_at=revoked_at if isinstance(revoked_at, datetime) else None,
        revoked_reason=SessionRevocationReason(str(revoked_reason)) if revoked_reason else None,
    )
