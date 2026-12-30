"""Data access for `applications` and `application_events`. Every method takes `user_id`."""

from datetime import datetime
from typing import Any

from bson import ObjectId
from pymongo import ASCENDING, DESCENDING, ReturnDocument
from pymongo.errors import DuplicateKeyError

from app.core.errors import ConflictError
from app.db import collections
from app.db.mongo import Database
from app.modules.applications.models import Application, ApplicationEvent, ApplicationStatus


def _object_id(raw_id: str) -> ObjectId | None:
    return ObjectId(raw_id) if ObjectId.is_valid(raw_id) else None


class ApplicationRepository:
    def __init__(self, database: Database) -> None:
        self._collection = database[collections.APPLICATIONS]

    async def create(self, user_id: str, fields: dict[str, Any]) -> Application:
        document = {**fields, "user_id": user_id}
        try:
            result = await self._collection.insert_one(document)
        except DuplicateKeyError as exc:
            # The unique {user_id, job_id} index: one application per job, even
            # when two requests (or automation and the user) race.
            raise ConflictError("You already have an application for this job.") from exc
        return Application.from_document({**document, "_id": result.inserted_id})

    async def find(self, user_id: str, application_id: str) -> Application | None:
        object_id = _object_id(application_id)
        if object_id is None:
            return None
        document = await self._collection.find_one({"_id": object_id, "user_id": user_id})
        return Application.from_document(document) if document else None

    async def find_for_job(self, user_id: str, job_id: str) -> Application | None:
        document = await self._collection.find_one({"user_id": user_id, "job_id": job_id})
        return Application.from_document(document) if document else None

    async def search(
        self,
        user_id: str,
        *,
        statuses: list[ApplicationStatus] | None,
        job_id: str | None,
        skip: int,
        limit: int,
    ) -> tuple[list[Application], int]:
        query: dict[str, Any] = {"user_id": user_id}
        if statuses:
            query["status"] = {"$in": [status.value for status in statuses]}
        if job_id:
            query["job_id"] = job_id
        total = await self._collection.count_documents(query)
        cursor = (
            self._collection.find(query, {"cover_letter": 0})
            .sort([("updated_at", DESCENDING), ("_id", DESCENDING)])
            .skip(skip)
            .limit(limit)
        )
        return [Application.from_document(document) async for document in cursor], total

    async def update_if_status(
        self,
        user_id: str,
        application_id: str,
        *,
        expected: ApplicationStatus,
        fields: dict[str, Any],
    ) -> Application | None:
        """Update only if the status is still `expected` (guards against double clicks)."""
        object_id = _object_id(application_id)
        if object_id is None:
            return None
        document = await self._collection.find_one_and_update(
            {"_id": object_id, "user_id": user_id, "status": expected.value},
            {"$set": fields},
            return_document=ReturnDocument.AFTER,
        )
        return Application.from_document(document) if document else None

    async def count_by_status(self, user_id: str) -> dict[str, int]:
        pipeline: list[dict[str, Any]] = [
            {"$match": {"user_id": user_id}},
            {"$group": {"_id": "$status", "count": {"$sum": 1}}},
        ]
        cursor = await self._collection.aggregate(pipeline)
        return {document["_id"]: document["count"] async for document in cursor}

    async def count_created_since(self, user_id: str, since: datetime, *, origin: str) -> int:
        return await self._collection.count_documents(
            {"user_id": user_id, "origin": origin, "created_at": {"$gte": since}}
        )

    async def count_submitted_since(self, user_id: str, since: datetime) -> int:
        return await self._collection.count_documents(
            {"user_id": user_id, "submitted_at": {"$gte": since}}
        )

    async def submitted_times_since(self, user_id: str, since: datetime) -> list[datetime]:
        cursor = self._collection.find(
            {"user_id": user_id, "submitted_at": {"$gte": since}}, {"submitted_at": 1}
        )
        return [document["submitted_at"] async for document in cursor]

    async def submitted_without_news(self, *, submitted_before: datetime) -> list[Application]:
        """Across users: applications still at SUBMITTED since before the cutoff (for reminders)."""
        cursor = self._collection.find(
            {
                "status": ApplicationStatus.SUBMITTED.value,
                "status_changed_at": {"$lt": submitted_before},
                "follow_up_reminded_at": None,
            },
            {"cover_letter": 0},
        )
        return [Application.from_document(document) async for document in cursor]

    async def mark_reminded(self, user_id: str, application_id: str, at: datetime) -> None:
        object_id = _object_id(application_id)
        if object_id is not None:
            await self._collection.update_one(
                {"_id": object_id, "user_id": user_id}, {"$set": {"follow_up_reminded_at": at}}
            )

    async def all_for_user(self, user_id: str) -> list[dict[str, Any]]:
        cursor = self._collection.find({"user_id": user_id})
        return [document async for document in cursor]


class ApplicationEventRepository:
    def __init__(self, database: Database) -> None:
        self._collection = database[collections.APPLICATION_EVENTS]

    async def add(
        self,
        user_id: str,
        application_id: str,
        *,
        from_status: ApplicationStatus | None,
        to_status: ApplicationStatus,
        note: str | None,
        at: datetime,
    ) -> None:
        await self._collection.insert_one(
            {
                "user_id": user_id,
                "application_id": application_id,
                "from_status": from_status.value if from_status else None,
                "to_status": to_status.value,
                "note": note,
                "created_at": at,
            }
        )

    async def list_for_application(
        self, user_id: str, application_id: str
    ) -> list[ApplicationEvent]:
        cursor = self._collection.find({"user_id": user_id, "application_id": application_id}).sort(
            [("created_at", ASCENDING), ("_id", ASCENDING)]
        )
        return [ApplicationEvent.from_document(document) async for document in cursor]
