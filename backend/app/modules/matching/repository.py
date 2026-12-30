"""Data access for `job_matches` and `match_runs`. Every method takes `user_id`."""

from datetime import datetime
from typing import Any

from pymongo import DESCENDING, ReplaceOne
from pymongo.errors import DuplicateKeyError

from app.db import collections
from app.db.mongo import Database
from app.modules.matching.models import JobMatch

RUNNING = "RUNNING"
IDLE = "IDLE"


class JobMatchRepository:
    def __init__(self, database: Database) -> None:
        self._collection = database[collections.JOB_MATCHES]

    async def save_run(
        self, user_id: str, matches: list[JobMatch], *, computed_at: datetime
    ) -> None:
        """Store this run's matches, then drop the user's matches from older runs."""
        if matches:
            await self._collection.bulk_write(
                [
                    ReplaceOne(
                        {"user_id": user_id, "job_id": match.job_id},
                        match.model_dump(mode="python"),
                        upsert=True,
                    )
                    for match in matches
                ],
                ordered=False,
            )
        await self._collection.delete_many(
            {"user_id": user_id, "computed_at": {"$lt": computed_at}}
        )

    async def list(
        self, user_id: str, *, min_score: int, include_ineligible: bool, skip: int, limit: int
    ) -> tuple[list[JobMatch], int]:
        query: dict[str, Any] = {"user_id": user_id, "score": {"$gte": min_score}}
        if not include_ineligible:
            query["eligible"] = True
        total = await self._collection.count_documents(query)
        cursor = (
            self._collection.find(query)
            .sort([("score", DESCENDING), ("posted_at", DESCENDING), ("job_id", DESCENDING)])
            .skip(skip)
            .limit(limit)
        )
        return [JobMatch.from_document(document) async for document in cursor], total

    async def strong_job_ids(self, user_id: str, *, min_score: int) -> set[str]:
        cursor = self._collection.find(
            {"user_id": user_id, "eligible": True, "score": {"$gte": min_score}}, {"job_id": 1}
        )
        return {document["job_id"] async for document in cursor}

    async def counts(self, user_id: str, *, strong_score: int) -> tuple[int, int, int | None]:
        """(eligible matches, strong eligible matches, best eligible score)."""
        eligible = await self._collection.count_documents({"user_id": user_id, "eligible": True})
        strong = await self._collection.count_documents(
            {"user_id": user_id, "eligible": True, "score": {"$gte": strong_score}}
        )
        best = await self._collection.find_one(
            {"user_id": user_id, "eligible": True}, {"score": 1}, sort=[("score", DESCENDING)]
        )
        return eligible, strong, best["score"] if best else None

    async def delete_for_user(self, user_id: str) -> None:
        await self._collection.delete_many({"user_id": user_id})


class MatchRunRepository:
    """One document per user: what the stored matches were calculated from.

    `status = RUNNING` is a lock so two requests do not recalculate at once.
    """

    def __init__(self, database: Database) -> None:
        self._collection = database[collections.MATCH_RUNS]

    async def find(self, user_id: str) -> dict[str, Any] | None:
        return await self._collection.find_one({"user_id": user_id}, {"_id": 0})

    async def claim(self, user_id: str, *, now: datetime, stale_before: datetime) -> bool:
        """Take the lock. False if another calculation is already running."""
        try:
            await self._collection.update_one(
                {
                    "user_id": user_id,
                    "$or": [{"status": {"$ne": RUNNING}}, {"started_at": {"$lt": stale_before}}],
                },
                {"$set": {"status": RUNNING, "started_at": now}},
                upsert=True,
            )
        except DuplicateKeyError:
            return False  # The document exists and is locked by someone else.
        return True

    async def finish(
        self, user_id: str, *, inputs_fingerprint: str, catalogue_version: str,
        computed_at: datetime, jobs_scored: int, matches_stored: int,
    ) -> dict[str, Any]:  # fmt: skip
        state = {
            "status": IDLE,
            "inputs_fingerprint": inputs_fingerprint,
            "catalogue_version": catalogue_version,
            "computed_at": computed_at,
            "jobs_scored": jobs_scored,
            "matches_stored": matches_stored,
        }
        await self._collection.update_one({"user_id": user_id}, {"$set": state})
        return {"user_id": user_id, **state}

    async def release(self, user_id: str) -> None:
        await self._collection.update_one({"user_id": user_id}, {"$set": {"status": IDLE}})
