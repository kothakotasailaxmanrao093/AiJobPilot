"""In-app notifications. Every method takes `user_id`; there is no email yet.

Producers: matching (new strong matches), the daily tasks (follow-up
reminders, applications prepared by automation). `dedupe_key` makes a
producer safe to run twice: the unique index refuses the second copy.
"""

from datetime import datetime
from enum import StrEnum
from typing import Any

from bson import ObjectId
from pydantic import BaseModel
from pymongo import DESCENDING
from pymongo.errors import DuplicateKeyError

from app.core.clock import utc_now
from app.core.errors import NotFoundError
from app.db import collections
from app.db.mongo import Database


class NotificationKind(StrEnum):
    NEW_MATCHES = "NEW_MATCHES"
    FOLLOW_UP = "FOLLOW_UP"
    AUTOMATION = "AUTOMATION"
    JOB_SOURCES = "JOB_SOURCES"


class Notification(BaseModel):
    id: str
    user_id: str
    kind: NotificationKind
    title: str
    body: str
    link: str | None = None
    created_at: datetime
    read_at: datetime | None = None

    @classmethod
    def from_document(cls, document: dict[str, Any]) -> "Notification":
        fields = {k: v for k, v in document.items() if k not in ("_id", "dedupe_key")}
        return cls(id=str(document["_id"]), **fields)


class NotificationService:
    def __init__(self, database: Database) -> None:
        self._collection = database[collections.NOTIFICATIONS]

    async def notify(
        self,
        user_id: str,
        kind: NotificationKind,
        *,
        title: str,
        body: str,
        link: str | None = None,
        dedupe_key: str | None = None,
    ) -> bool:
        """Create a notification. False if one with the same dedupe key exists."""
        document: dict[str, Any] = {
            "user_id": user_id,
            "kind": kind.value,
            "title": title,
            "body": body,
            "link": link,
            "created_at": utc_now(),
            "read_at": None,
        }
        if dedupe_key:
            document["dedupe_key"] = dedupe_key
        try:
            await self._collection.insert_one(document)
        except DuplicateKeyError:
            return False
        return True

    async def list_for_user(
        self, user_id: str, *, unread_only: bool, skip: int, limit: int
    ) -> tuple[list[Notification], int]:
        query: dict[str, Any] = {"user_id": user_id}
        if unread_only:
            query["read_at"] = None
        total = await self._collection.count_documents(query)
        cursor = (
            self._collection.find(query)
            .sort([("created_at", DESCENDING), ("_id", DESCENDING)])
            .skip(skip)
            .limit(limit)
        )
        return [Notification.from_document(document) async for document in cursor], total

    async def unread_count(self, user_id: str) -> int:
        return await self._collection.count_documents({"user_id": user_id, "read_at": None})

    async def mark_read(self, user_id: str, notification_id: str) -> None:
        if not ObjectId.is_valid(notification_id):
            raise NotFoundError("Notification not found.")
        result = await self._collection.update_one(
            {"_id": ObjectId(notification_id), "user_id": user_id},
            {"$set": {"read_at": utc_now()}},
        )
        if result.matched_count == 0:
            raise NotFoundError("Notification not found.")

    async def mark_all_read(self, user_id: str) -> int:
        result = await self._collection.update_many(
            {"user_id": user_id, "read_at": None}, {"$set": {"read_at": utc_now()}}
        )
        return result.modified_count
