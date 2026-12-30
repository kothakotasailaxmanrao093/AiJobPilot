"""Data access for the `profiles` collection. Every method is scoped by `user_id`."""

from collections.abc import Sequence
from typing import Any

from pymongo import ReturnDocument

from app.core.clock import utc_now
from app.db import collections
from app.db.mongo import Database
from app.modules.profiles.models import FieldProvenance, Profile


class ProfileRepository:
    def __init__(self, database: Database) -> None:
        self._collection = database[collections.PROFILES]

    async def find(self, user_id: str) -> Profile | None:
        document = await self._collection.find_one({"user_id": user_id})
        return Profile.from_document(document) if document else None

    async def save_fields(
        self,
        user_id: str,
        values: dict[str, Any],
        provenance: dict[str, FieldProvenance],
    ) -> Profile:
        """Upsert `values` and their provenance; untouched fields keep theirs."""
        now = utc_now()
        update: dict[str, Any] = {**values, "updated_at": now}
        for field_name, field_provenance in provenance.items():
            update[f"field_sources.{field_name}"] = field_provenance.model_dump()
        document = await self._collection.find_one_and_update(
            {"user_id": user_id},
            {"$set": update, "$setOnInsert": {"user_id": user_id, "created_at": now}},
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        if document is None:  # cannot happen with upsert=True; keeps the type exact
            raise RuntimeError("upsert returned no document")
        return Profile.from_document(document)

    async def remove_provenance(self, user_id: str, field_names: Sequence[str]) -> None:
        """Forget provenance for fields the user cleared."""
        if field_names:
            await self._collection.update_one(
                {"user_id": user_id},
                {"$unset": {f"field_sources.{name}": "" for name in field_names}},
            )
