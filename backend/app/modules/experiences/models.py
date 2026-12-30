"""Work experience entries. Entered and confirmed by the user."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel

from app.modules.profiles.models import FieldSource


class Experience(BaseModel):
    """An entry in the `experiences` collection."""

    id: str
    user_id: str
    title: str
    company: str
    location: str | None = None
    start_month: str  # "YYYY-MM"; sorts correctly as a string.
    end_month: str | None = None  # None means "current role".
    description: str | None = None
    source: FieldSource = FieldSource.USER
    verified_at: datetime
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_document(cls, document: dict[str, Any]) -> "Experience":
        return cls(id=str(document["_id"]), **{k: v for k, v in document.items() if k != "_id"})
