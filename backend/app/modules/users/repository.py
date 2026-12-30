"""Data access for the `users` collection. No business rules live here."""

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from bson import ObjectId
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from app.core.clock import utc_now
from app.core.errors import ConflictError
from app.db import collections
from app.db.mongo import Database
from app.modules.users.models import User, UserRole, UserStatus


@dataclass(frozen=True, slots=True)
class UserSearchFilter:
    email_contains: str | None = None
    role: UserRole | None = None
    status: UserStatus | None = None


class UserRepository:
    def __init__(self, database: Database) -> None:
        self._collection = database[collections.USERS]

    async def create(
        self,
        *,
        email: str,
        full_name: str,
        password_hash: str,
        role: UserRole,
        timezone: str,
    ) -> User:
        now = utc_now()
        document: dict[str, Any] = {
            "email": email,
            "full_name": full_name,
            "password_hash": password_hash,
            "role": role.value,
            "status": UserStatus.ACTIVE.value,
            "timezone": timezone,
            "created_at": now,
            "updated_at": now,
            "last_login_at": None,
            "password_changed_at": now,
        }
        try:
            result = await self._collection.insert_one(document)
        except DuplicateKeyError as exc:
            raise ConflictError("An account with this email already exists.") from exc
        document["_id"] = result.inserted_id
        return User.from_document(document)

    async def find_by_id(self, user_id: str) -> User | None:
        if not ObjectId.is_valid(user_id):
            return None
        document = await self._collection.find_one({"_id": ObjectId(user_id)})
        return User.from_document(document) if document else None

    async def find_by_email(self, email: str) -> User | None:
        document = await self._collection.find_one({"email": email})
        return User.from_document(document) if document else None

    async def update_fields(self, user_id: str, fields: dict[str, Any]) -> User | None:
        document = await self._collection.find_one_and_update(
            {"_id": ObjectId(user_id)},
            {"$set": {**fields, "updated_at": utc_now()}},
            return_document=ReturnDocument.AFTER,
        )
        return User.from_document(document) if document else None

    async def record_login(self, user_id: str, logged_in_at: datetime) -> None:
        await self._collection.update_one(
            {"_id": ObjectId(user_id)}, {"$set": {"last_login_at": logged_in_at}}
        )

    async def update_password_hash(self, user_id: str, password_hash: str) -> None:
        now = utc_now()
        await self._collection.update_one(
            {"_id": ObjectId(user_id)},
            {
                "$set": {
                    "password_hash": password_hash,
                    "password_changed_at": now,
                    "updated_at": now,
                }
            },
        )

    async def list_active(self) -> list[User]:
        """Every active user (the daily tasks run for each). Fine at invite-only scale."""
        cursor = self._collection.find({"status": UserStatus.ACTIVE.value})
        return [User.from_document(document) async for document in cursor]

    async def count_active_super_admins(self) -> int:
        return await self._collection.count_documents(
            {"role": UserRole.SUPER_ADMIN.value, "status": UserStatus.ACTIVE.value}
        )

    async def search(
        self, search_filter: UserSearchFilter, *, skip: int, limit: int
    ) -> tuple[list[User], int]:
        query: dict[str, Any] = {}
        if search_filter.email_contains:
            # Escape so user input is matched literally, never as a regex pattern.
            query["email"] = {"$regex": re.escape(search_filter.email_contains.lower())}
        if search_filter.role:
            query["role"] = search_filter.role.value
        if search_filter.status:
            query["status"] = search_filter.status.value

        total = await self._collection.count_documents(query)
        cursor = self._collection.find(query).sort("created_at", -1).skip(skip).limit(limit)
        users = [User.from_document(document) async for document in cursor]
        return users, total
