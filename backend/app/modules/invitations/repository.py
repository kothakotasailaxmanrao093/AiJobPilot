"""Data access for the `invitations` collection. Only token hashes are stored."""

from datetime import datetime
from typing import Any

from bson import ObjectId
from pymongo import ReturnDocument

from app.core.clock import utc_now
from app.db import collections
from app.db.mongo import Database
from app.modules.invitations.models import Invitation

# Matches invitations that can still be used.
_USABLE = {"accepted_at": None, "revoked_at": None}


class InvitationRepository:
    def __init__(self, database: Database) -> None:
        self._collection = database[collections.INVITATIONS]

    async def create(
        self, *, email: str, invited_by: str, token_hash: str, expires_at: datetime
    ) -> Invitation:
        document: dict[str, Any] = {
            "email": email,
            "invited_by": invited_by,
            "token_hash": token_hash,
            "created_at": utc_now(),
            "expires_at": expires_at,
            "accepted_at": None,
            "accepted_user_id": None,
            "revoked_at": None,
            "email_sent": False,
        }
        result = await self._collection.insert_one(document)
        document["_id"] = result.inserted_id
        return Invitation.from_document(document)

    async def find_usable_by_token_hash(self, token_hash: str) -> Invitation | None:
        document = await self._collection.find_one(
            {"token_hash": token_hash, **_USABLE, "expires_at": {"$gt": utc_now()}}
        )
        return Invitation.from_document(document) if document else None

    async def mark_accepted(self, invitation_id: str, user_id: str) -> bool:
        """Atomically accept a still-usable invitation; False if it was used meanwhile."""
        result = await self._collection.update_one(
            {"_id": ObjectId(invitation_id), **_USABLE},
            {"$set": {"accepted_at": utc_now(), "accepted_user_id": user_id}},
        )
        return result.modified_count == 1

    async def mark_email_sent(self, invitation_id: str) -> None:
        await self._collection.update_one(
            {"_id": ObjectId(invitation_id)}, {"$set": {"email_sent": True}}
        )

    async def revoke(self, invitation_id: str) -> Invitation | None:
        if not ObjectId.is_valid(invitation_id):
            return None
        document = await self._collection.find_one_and_update(
            {"_id": ObjectId(invitation_id), **_USABLE},
            {"$set": {"revoked_at": utc_now()}},
            return_document=ReturnDocument.AFTER,
        )
        return Invitation.from_document(document) if document else None

    async def revoke_open_for_email(self, email: str) -> int:
        """Revoke every unused invitation for `email` (used when re-inviting)."""
        result = await self._collection.update_many(
            {"email": email, **_USABLE}, {"$set": {"revoked_at": utc_now()}}
        )
        return result.modified_count

    async def find_by_id(self, invitation_id: str) -> Invitation | None:
        if not ObjectId.is_valid(invitation_id):
            return None
        document = await self._collection.find_one({"_id": ObjectId(invitation_id)})
        return Invitation.from_document(document) if document else None

    async def list_recent(self, *, skip: int, limit: int) -> tuple[list[Invitation], int]:
        total = await self._collection.count_documents({})
        cursor = self._collection.find({}).sort("created_at", -1).skip(skip).limit(limit)
        return [Invitation.from_document(document) async for document in cursor], total
