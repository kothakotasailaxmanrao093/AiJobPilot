"""Data access for the `resumes` collection. Every method is scoped by `user_id`."""

from typing import Any

from bson import ObjectId
from pymongo import DESCENDING

from app.core.clock import utc_now
from app.db import collections
from app.db.mongo import Database
from app.modules.resumes.models import Resume

# The extracted text can be long; lists never need it.
_WITHOUT_TEXT = {"text": 0}


class ResumeRepository:
    def __init__(self, database: Database) -> None:
        self._collection = database[collections.RESUMES]

    async def list_for_user(self, user_id: str) -> list[Resume]:
        cursor = self._collection.find({"user_id": user_id}, _WITHOUT_TEXT).sort(
            "created_at", DESCENDING
        )
        return [Resume.from_document(document) async for document in cursor]

    async def count_for_user(self, user_id: str) -> int:
        return await self._collection.count_documents({"user_id": user_id})

    async def find(self, user_id: str, resume_id: str) -> Resume | None:
        if not ObjectId.is_valid(resume_id):
            return None
        document = await self._collection.find_one({"_id": ObjectId(resume_id), "user_id": user_id})
        return Resume.from_document(document) if document else None

    async def create(self, user_id: str, fields: dict[str, Any]) -> Resume:
        document: dict[str, Any] = {**fields, "user_id": user_id, "created_at": utc_now()}
        result = await self._collection.insert_one(document)
        document["_id"] = result.inserted_id
        return Resume.from_document(document)

    async def delete(self, user_id: str, resume_id: str) -> Resume | None:
        if not ObjectId.is_valid(resume_id):
            return None
        document = await self._collection.find_one_and_delete(
            {"_id": ObjectId(resume_id), "user_id": user_id}
        )
        return Resume.from_document(document) if document else None

    async def set_default(self, user_id: str, resume_id: str) -> bool:
        """Make `resume_id` the only default resume of `user_id`."""
        if not ObjectId.is_valid(resume_id):
            return False
        result = await self._collection.update_one(
            {"_id": ObjectId(resume_id), "user_id": user_id}, {"$set": {"is_default": True}}
        )
        if result.matched_count == 0:
            return False
        await self._collection.update_many(
            {"user_id": user_id, "_id": {"$ne": ObjectId(resume_id)}, "is_default": True},
            {"$set": {"is_default": False}},
        )
        return True

    async def find_newest_id(self, user_id: str) -> str | None:
        document = await self._collection.find_one(
            {"user_id": user_id}, {"_id": 1}, sort=[("created_at", DESCENDING)]
        )
        return str(document["_id"]) if document else None
