"""Data access for `application_preferences`. Scoped by `user_id`."""

from typing import Any, Final

from pymongo import ReturnDocument

from app.core.clock import utc_now
from app.db import collections
from app.db.mongo import Database
from app.integrations.job_boards.base import SearchQuery
from app.modules.preferences.models import ApplicationPreferences

_TITLES_PER_USER: Final = 3
_PLACES_PER_USER: Final = 2
_NOT_A_PLACE: Final = frozenset({"remote", "anywhere", "worldwide", "work from home"})


class PreferencesRepository:
    def __init__(self, database: Database) -> None:
        self._collection = database[collections.APPLICATION_PREFERENCES]

    async def search_queries(self, *, limit: int) -> list[SearchQuery]:
        """Searches for job search providers, from everyone's desired titles and
        locations: each user's first titles crossed with their first locations,
        most recently updated preferences first, without repeats."""
        queries: list[SearchQuery] = []
        seen: set[tuple[str, str | None]] = set()
        cursor = self._collection.find(
            {"desired_titles.0": {"$exists": True}},
            {"desired_titles": 1, "locations": 1},
            sort=[("updated_at", -1)],
        )
        async for document in cursor:
            places = [
                place.strip()
                for place in document.get("locations") or []
                if isinstance(place, str) and place.strip()
            ][:_PLACES_PER_USER]
            # "Remote" or "Anywhere" is not a place to search in.
            wheres: list[str | None] = [p for p in places if p.lower() not in _NOT_A_PLACE]
            wheres = wheres or [None]
            for title in (document.get("desired_titles") or [])[:_TITLES_PER_USER]:
                if not isinstance(title, str) or not title.strip():
                    continue
                for where in wheres:
                    key = (title.strip().lower(), where.lower() if where else None)
                    if key not in seen:
                        seen.add(key)
                        queries.append(SearchQuery(what=title.strip(), where=where))
                    if len(queries) >= limit:
                        return queries
        return queries

    async def find(self, user_id: str) -> ApplicationPreferences | None:
        document = await self._collection.find_one({"user_id": user_id})
        return ApplicationPreferences.from_document(document) if document else None

    async def save(self, user_id: str, values: dict[str, Any]) -> ApplicationPreferences:
        now = utc_now()
        document = await self._collection.find_one_and_update(
            {"user_id": user_id},
            {
                "$set": {**values, "updated_at": now},
                "$setOnInsert": {"user_id": user_id, "created_at": now},
            },
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        if document is None:  # cannot happen with upsert=True; keeps the type exact
            raise RuntimeError("upsert returned no document")
        return ApplicationPreferences.from_document(document)
