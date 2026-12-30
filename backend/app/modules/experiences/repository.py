"""Data access for the `experiences` collection.

Every method takes `user_id` and puts it in the filter, so an id belonging to
another user simply matches nothing.
"""

from typing import Any

from bson import ObjectId
from pymongo import DESCENDING, ReturnDocument

from app.core.clock import utc_now
from app.db import collections
from app.db.mongo import Database
from app.modules.experiences.models import Experience
from app.modules.profiles.models import FieldSource


class ExperienceRepository:
    def __init__(self, database: Database) -> None:
        self._collection = database[collections.EXPERIENCES]

    async def list_for_user(self, user_id: str) -> list[Experience]:
        cursor = self._collection.find({"user_id": user_id}).sort(
            [("start_month", DESCENDING), ("created_at", DESCENDING)]
        )
        return [Experience.from_document(document) async for document in cursor]

    async def count_for_user(self, user_id: str) -> int:
        return await self._collection.count_documents({"user_id": user_id})

    async def create(self, user_id: str, fields: dict[str, Any]) -> Experience:
        now = utc_now()
        document: dict[str, Any] = {
            **fields,
            "user_id": user_id,
            "source": FieldSource.USER.value,
            "verified_at": now,
            "created_at": now,
            "updated_at": now,
        }
        result = await self._collection.insert_one(document)
        document["_id"] = result.inserted_id
        return Experience.from_document(document)

    async def update(
        self, user_id: str, experience_id: str, fields: dict[str, Any]
    ) -> Experience | None:
        if not ObjectId.is_valid(experience_id):
            return None
        now = utc_now()
        document = await self._collection.find_one_and_update(
            {"_id": ObjectId(experience_id), "user_id": user_id},
            {
                "$set": {
                    **fields,
                    "source": FieldSource.USER.value,
                    "verified_at": now,
                    "updated_at": now,
                }
            },
            return_document=ReturnDocument.AFTER,
        )
        return Experience.from_document(document) if document else None

    async def delete(self, user_id: str, experience_id: str) -> bool:
        if not ObjectId.is_valid(experience_id):
            return False
        result = await self._collection.delete_one(
            {"_id": ObjectId(experience_id), "user_id": user_id}
        )
        return result.deleted_count == 1
