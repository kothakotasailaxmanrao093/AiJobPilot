"""Schemas and helpers shared by several modules."""

from bson import ObjectId
from bson.errors import InvalidId
from pydantic import BaseModel, ConfigDict, Field

from app.core.errors import NotFoundError

DEFAULT_PAGE_SIZE = 20
MAXIMUM_PAGE_SIZE = 100


class ApiModel(BaseModel):
    """Base for request bodies: unknown fields are rejected, not silently ignored.

    Rejecting unknown fields is what stops a client sending e.g. `"role": "SUPER_ADMIN"`
    at registration and having it slip through.
    """

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class PageQuery(BaseModel):
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=DEFAULT_PAGE_SIZE, ge=1, le=MAXIMUM_PAGE_SIZE)

    @property
    def skip(self) -> int:
        return (self.page - 1) * self.page_size


class Page[ItemT](BaseModel):
    items: list[ItemT]
    total: int
    page: int
    page_size: int


def parse_object_id(raw_id: str) -> ObjectId:
    """Parse a path id. A malformed id is reported as not found, never as a 500."""
    try:
        return ObjectId(raw_id)
    except (InvalidId, TypeError) as exc:
        raise NotFoundError() from exc
