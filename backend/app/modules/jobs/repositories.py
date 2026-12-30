"""Data access for `job_sources` and `jobs`."""

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from bson import ObjectId
from pymongo import DESCENDING, ReturnDocument, UpdateOne
from pymongo.errors import DuplicateKeyError

from app.core.clock import utc_now
from app.core.errors import ConflictError
from app.db import collections
from app.db.mongo import Database
from app.integrations.job_boards.base import EmploymentType, JobProvider, Workplace
from app.modules.jobs.models import Job, JobSource, SyncState, SyncStatus

# The description can be long; lists never need it.
_WITHOUT_DESCRIPTION = {"description": 0}
_MATCHING_FIELDS = {
    field: 1
    for field in (
        "title", "company_name", "location", "workplace", "employment_type", "salary",
        "is_active", "posted_at", "skills", "min_years_experience", "signals_version",
    )
}  # fmt: skip
# Board jobs only: a job some user added by hand is not part of the shared catalogue.
_SHARED: dict[str, Any] = {"owner_user_id": None}


def visible_to(viewer_id: str) -> dict[str, Any]:
    """Board jobs plus the jobs this user added by hand; never another user's."""
    return {"owner_user_id": {"$in": [None, viewer_id]}}


class JobSourceRepository:
    def __init__(self, database: Database) -> None:
        self._collection = database[collections.JOB_SOURCES]

    async def create(
        self, *, provider: JobProvider, board_token: str, company_name: str, created_by: str
    ) -> JobSource:
        document: dict[str, Any] = {
            "provider": provider.value,
            "board_token": board_token,
            "company_name": company_name,
            "is_enabled": True,
            "created_by": created_by,
            "created_at": utc_now(),
            "sync": SyncState().model_dump(),
        }
        try:
            result = await self._collection.insert_one(document)
        except DuplicateKeyError as exc:
            raise ConflictError("This job board has already been added.") from exc
        document["_id"] = result.inserted_id
        return JobSource.from_document(document)

    async def list_all(self) -> list[JobSource]:
        cursor = self._collection.find({}).sort("company_name", 1)
        return [JobSource.from_document(document) async for document in cursor]

    async def list_enabled(self) -> list[JobSource]:
        cursor = self._collection.find({"is_enabled": True}).sort("company_name", 1)
        return [JobSource.from_document(document) async for document in cursor]

    async def find(self, source_id: str) -> JobSource | None:
        if not ObjectId.is_valid(source_id):
            return None
        document = await self._collection.find_one({"_id": ObjectId(source_id)})
        return JobSource.from_document(document) if document else None

    async def update_fields(self, source_id: str, fields: dict[str, Any]) -> JobSource | None:
        if not ObjectId.is_valid(source_id):
            return None
        document = await self._collection.find_one_and_update(
            {"_id": ObjectId(source_id)}, {"$set": fields}, return_document=ReturnDocument.AFTER
        )
        return JobSource.from_document(document) if document else None

    async def latest_sync_finished_at(self) -> datetime | None:
        """When the most recent sync of any source finished."""
        document = await self._collection.find_one(
            {"sync.last_finished_at": {"$ne": None}},
            {"sync.last_finished_at": 1},
            sort=[("sync.last_finished_at", DESCENDING)],
        )
        return document["sync"]["last_finished_at"] if document else None

    async def delete(self, source_id: str) -> bool:
        if not ObjectId.is_valid(source_id):
            return False
        result = await self._collection.delete_one({"_id": ObjectId(source_id)})
        return result.deleted_count == 1

    async def claim_for_sync(self, source_id: str, *, stale_before: datetime) -> JobSource | None:
        """Mark the source RUNNING unless another sync holds it (a lock).

        A RUNNING state older than `stale_before` is treated as abandoned
        (for example the server restarted mid-sync) and can be taken over.
        """
        document = await self._collection.find_one_and_update(
            {
                "_id": ObjectId(source_id),
                "$or": [
                    {"sync.status": {"$ne": SyncStatus.RUNNING.value}},
                    {"sync.last_started_at": {"$lt": stale_before}},
                ],
            },
            {"$set": {"sync.status": SyncStatus.RUNNING.value, "sync.last_started_at": utc_now()}},
            return_document=ReturnDocument.AFTER,
        )
        return JobSource.from_document(document) if document else None

    async def record_sync_success(
        self, source_id: str, *, jobs_active: int, added: int, closed: int
    ) -> JobSource | None:
        now = utc_now()
        return await self.update_fields(
            source_id,
            {
                "sync.status": SyncStatus.IDLE.value,
                "sync.last_finished_at": now,
                "sync.last_success_at": now,
                "sync.last_error": None,
                "sync.consecutive_failures": 0,
                "sync.jobs_active": jobs_active,
                "sync.jobs_added_last_run": added,
                "sync.jobs_closed_last_run": closed,
            },
        )

    async def record_sync_failure(self, source_id: str, error: str) -> JobSource | None:
        document = await self._collection.find_one_and_update(
            {"_id": ObjectId(source_id)},
            {
                "$set": {
                    "sync.status": SyncStatus.IDLE.value,
                    "sync.last_finished_at": utc_now(),
                    "sync.last_error": error[:500],
                },
                "$inc": {"sync.consecutive_failures": 1},
            },
            return_document=ReturnDocument.AFTER,
        )
        return JobSource.from_document(document) if document else None


@dataclass(frozen=True, slots=True)
class JobSearchFilter:
    text: str | None = None
    location: str | None = None
    workplace: Workplace | None = None
    employment_type: EmploymentType | None = None
    posted_after: datetime | None = None
    source_id: str | None = None
    excluded_company_keys: tuple[str, ...] = ()
    added_by_viewer: bool = False  # Only the jobs the viewer added by hand.


@dataclass(frozen=True, slots=True)
class UpsertResult:
    added_ids: list[str]
    seen: int


class JobRepository:
    def __init__(self, database: Database) -> None:
        self._collection = database[collections.JOBS]

    async def upsert_many(
        self, documents: list[dict[str, Any]], *, seen_at: datetime
    ) -> UpsertResult:
        """Insert new jobs and refresh known ones, keyed by (source_id, external_id).

        Seeing a job again re-opens it if it had been closed.
        """
        if not documents:
            return UpsertResult(added_ids=[], seen=0)
        operations = [
            UpdateOne(
                {"source_id": document["source_id"], "external_id": document["external_id"]},
                {
                    "$set": {
                        **document,
                        "is_active": True,
                        "closed_at": None,
                        "last_seen_at": seen_at,
                    },
                    "$setOnInsert": {"first_seen_at": seen_at, "duplicate_of": None},
                },
                upsert=True,
            )
            for document in documents
        ]
        result = await self._collection.bulk_write(operations, ordered=False)
        return UpsertResult(
            added_ids=[str(object_id) for object_id in (result.upserted_ids or {}).values()],
            seen=len(documents),
        )

    async def close_unseen(self, source_id: str, *, seen_before: datetime) -> list[str]:
        """Close this source's active jobs that were not in the latest successful read."""
        cursor = self._collection.find(
            {"source_id": source_id, "is_active": True, "last_seen_at": {"$lt": seen_before}},
            {"_id": 1},
        )
        ids = [document["_id"] async for document in cursor]
        if ids:
            await self._collection.update_many(
                {"_id": {"$in": ids}}, {"$set": {"is_active": False, "closed_at": utc_now()}}
            )
        return [str(object_id) for object_id in ids]

    async def close_expired(self, source_id: str, *, now: datetime) -> list[str]:
        """Close this source's active jobs whose listing has ended (`expires_at` passed)."""
        cursor = self._collection.find(
            {"source_id": source_id, "is_active": True, "expires_at": {"$lte": now}}, {"_id": 1}
        )
        ids = [document["_id"] async for document in cursor]
        if ids:
            await self._collection.update_many(
                {"_id": {"$in": ids}}, {"$set": {"is_active": False, "closed_at": utc_now()}}
            )
        return [str(object_id) for object_id in ids]

    async def mark_cross_source_duplicates(self, source_id: str, job_ids: list[str]) -> int:
        """Hide newly added jobs that another source already lists (same company,
        title and location). The earlier listing stays the visible one."""
        if not job_ids:
            return 0
        cursor = self._collection.find(
            {"_id": {"$in": [ObjectId(job_id) for job_id in job_ids]}},
            {"_id": 1, "dedupe_fingerprint": 1},
        )
        marked = 0
        async for document in cursor:
            original = await self._collection.find_one(
                {
                    "dedupe_fingerprint": document["dedupe_fingerprint"],
                    "source_id": {"$ne": source_id},
                    "is_active": True,
                    "duplicate_of": None,
                    **_SHARED,  # A private job never hides a shared one.
                },
                {"_id": 1},
                sort=[("first_seen_at", 1)],
            )
            if original:
                await self._collection.update_one(
                    {"_id": document["_id"]}, {"$set": {"duplicate_of": str(original["_id"])}}
                )
                marked += 1
        return marked

    async def release_duplicates_of(self, job_ids: list[str]) -> None:
        """When an original closes, its duplicates become visible again."""
        if job_ids:
            await self._collection.update_many(
                {"duplicate_of": {"$in": job_ids}}, {"$set": {"duplicate_of": None}}
            )

    async def count_active(self, source_id: str) -> int:
        return await self._collection.count_documents({"source_id": source_id, "is_active": True})

    async def delete_closed_before(self, cutoff: datetime) -> int:
        result = await self._collection.delete_many(
            {"is_active": False, "closed_at": {"$lt": cutoff}, **_SHARED}
        )
        return result.deleted_count

    async def delete_for_source(self, source_id: str) -> int:
        result = await self._collection.delete_many({"source_id": source_id})
        return result.deleted_count

    async def count_listed(self) -> int:
        """Open board jobs that are not duplicates: the shared catalogue."""
        return await self._collection.count_documents(
            {"is_active": True, "duplicate_of": None, **_SHARED}
        )

    async def listed_for_matching(self, viewer_id: str) -> list[dict[str, Any]]:
        """Every job listed for this user, with only the fields matching reads."""
        cursor = self._collection.find(
            {"is_active": True, "duplicate_of": None, **visible_to(viewer_id)}, _MATCHING_FIELDS
        )
        return [document async for document in cursor]

    async def descriptions(self, job_ids: list[ObjectId]) -> dict[ObjectId, dict[str, Any]]:
        """Title and description for the given jobs (used to backfill signals)."""
        cursor = self._collection.find({"_id": {"$in": job_ids}}, {"title": 1, "description": 1})
        return {document["_id"]: document async for document in cursor}

    async def save_signals(self, signals_by_id: dict[ObjectId, dict[str, Any]]) -> None:
        if signals_by_id:
            await self._collection.bulk_write(
                [
                    UpdateOne({"_id": job_id}, {"$set": signals})
                    for job_id, signals in signals_by_id.items()
                ],
                ordered=False,
            )

    async def find_many(self, job_ids: list[str], *, viewer_id: str) -> dict[str, Job]:
        """Jobs by id, without descriptions. Unknown and hidden ids are left out."""
        object_ids = [ObjectId(job_id) for job_id in job_ids if ObjectId.is_valid(job_id)]
        cursor = self._collection.find(
            {"_id": {"$in": object_ids}, **visible_to(viewer_id)}, _WITHOUT_DESCRIPTION
        )
        return {str(document["_id"]): Job.from_document(document) async for document in cursor}

    async def find(self, job_id: str, *, viewer_id: str) -> Job | None:
        """One job, if this user may see it (another user's private job is None)."""
        if not ObjectId.is_valid(job_id):
            return None
        document = await self._collection.find_one(
            {"_id": ObjectId(job_id), **visible_to(viewer_id)}
        )
        return Job.from_document(document) if document else None

    async def search(
        self, search: JobSearchFilter, *, viewer_id: str, skip: int, limit: int
    ) -> tuple[list[Job], int]:
        query: dict[str, Any] = {"is_active": True, "duplicate_of": None, **visible_to(viewer_id)}
        if search.added_by_viewer:
            query["owner_user_id"] = viewer_id
        if search.text:
            query["search_text"] = {"$regex": re.escape(search.text.lower())}
        if search.location:
            query["location"] = {"$regex": re.escape(search.location), "$options": "i"}
        if search.workplace:
            query["workplace"] = search.workplace.value
        if search.employment_type:
            query["employment_type"] = search.employment_type.value
        if search.posted_after:
            query["posted_at"] = {"$gte": search.posted_after}
        if search.source_id:
            query["source_id"] = search.source_id
        if search.excluded_company_keys:
            query["company_key"] = {"$nin": list(search.excluded_company_keys)}
        total = await self._collection.count_documents(query)
        cursor = (
            self._collection.find(query, _WITHOUT_DESCRIPTION)
            .sort([("posted_at", DESCENDING), ("_id", DESCENDING)])
            .skip(skip)
            .limit(limit)
        )
        return [Job.from_document(document) async for document in cursor], total

    async def database_used_mb(self) -> float:
        """Data plus indexes of this database, as Atlas counts it against the quota."""
        stats = await self._collection.database.command("dbStats")
        used = int(stats.get("dataSize", 0)) + int(stats.get("indexSize", 0))
        return used / 1_000_000

    # Jobs a user added by hand. Every method filters by owner.

    async def insert_manual(self, document: dict[str, Any]) -> Job:
        result = await self._collection.insert_one(document)
        return Job.from_document({**document, "_id": result.inserted_id})

    async def count_manual(self, owner_user_id: str) -> int:
        return await self._collection.count_documents({"owner_user_id": owner_user_id})

    async def find_manual_by_url(self, owner_user_id: str, apply_url: str) -> Job | None:
        document = await self._collection.find_one(
            {"owner_user_id": owner_user_id, "apply_url": apply_url}, _WITHOUT_DESCRIPTION
        )
        return Job.from_document(document) if document else None

    async def delete_manual(self, owner_user_id: str, job_id: str) -> bool:
        if not ObjectId.is_valid(job_id):
            return False
        result = await self._collection.delete_one(
            {"_id": ObjectId(job_id), "owner_user_id": owner_user_id}
        )
        return result.deleted_count == 1

    async def manual_version(self, owner_user_id: str) -> str:
        """Changes whenever the user adds or removes a job (matching recalculates)."""
        count = await self.count_manual(owner_user_id)
        newest = await self._collection.find_one(
            {"owner_user_id": owner_user_id}, {"_id": 1}, sort=[("_id", DESCENDING)]
        )
        return f"{count}-{newest['_id'] if newest else '-'}"
