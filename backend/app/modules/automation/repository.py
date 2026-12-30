"""Data access for automation_settings and automation_runs."""

from datetime import datetime
from typing import Any

from bson import ObjectId
from pymongo import DESCENDING, ReturnDocument
from pymongo.errors import DuplicateKeyError

from app.db import collections
from app.db.mongo import Database
from app.modules.automation.models import AutomationRun, AutomationSettings, RunStatus, RunType


class AutomationSettingsRepository:
    def __init__(self, database: Database) -> None:
        self._collection = database[collections.AUTOMATION_SETTINGS]

    async def find(self, user_id: str) -> AutomationSettings | None:
        document = await self._collection.find_one({"user_id": user_id})
        return AutomationSettings.from_document(document) if document else None

    async def save(self, user_id: str, fields: dict[str, Any]) -> AutomationSettings:
        document = await self._collection.find_one_and_update(
            {"user_id": user_id},
            {"$set": fields, "$setOnInsert": {"user_id": user_id}},
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        assert document is not None  # noqa: S101 - an upsert always returns a document
        return AutomationSettings.from_document(document)

    async def enabled_user_ids(self) -> set[str]:
        cursor = self._collection.find({"enabled": True}, {"user_id": 1})
        return {document["user_id"] async for document in cursor}

    async def delete_for_user(self, user_id: str) -> None:
        await self._collection.delete_one({"user_id": user_id})


class AutomationRunRepository:
    def __init__(self, database: Database) -> None:
        self._collection = database[collections.AUTOMATION_RUNS]

    async def claim(
        self, run_type: RunType, user_id: str | None, local_date: str, *, now: datetime
    ) -> str | None:
        """Start a run. None if this task already ran (or is running) for that date.

        The unique {user_id, run_type, local_date} index makes this safe when
        two schedulers fire at once: only one insert can win.
        """
        try:
            result = await self._collection.insert_one(
                {
                    "run_type": run_type.value,
                    "user_id": user_id,
                    "local_date": local_date,
                    "status": RunStatus.RUNNING.value,
                    "started_at": now,
                    "finished_at": None,
                    "count": 0,
                    "detail": "",
                }
            )
        except DuplicateKeyError:
            return None
        return str(result.inserted_id)

    async def finish(
        self, run_id: str, status: RunStatus, *, count: int, detail: str, now: datetime
    ) -> None:
        await self._collection.update_one(
            {"_id": ObjectId(run_id)},
            {
                "$set": {
                    "status": status.value,
                    "count": count,
                    "detail": detail[:500],
                    "finished_at": now,
                }
            },
        )

    async def recent(self, *, skip: int, limit: int) -> tuple[list[AutomationRun], int]:
        cursor = self._collection.find({}).sort("started_at", DESCENDING).skip(skip).limit(limit)
        runs = [AutomationRun.from_document(document) async for document in cursor]
        return runs, await self._collection.count_documents({})

    async def latest(self, run_type: RunType) -> AutomationRun | None:
        document = await self._collection.find_one(
            {"run_type": run_type.value}, sort=[("started_at", DESCENDING)]
        )
        return AutomationRun.from_document(document) if document else None

    async def count_failed_since(self, since: datetime) -> int:
        return await self._collection.count_documents(
            {"status": RunStatus.FAILED.value, "started_at": {"$gte": since}}
        )

    async def delete_for_user(self, user_id: str) -> None:
        await self._collection.delete_many({"user_id": user_id})
