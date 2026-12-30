"""Request bodies for admin endpoints."""

from pydantic import Field

from app.common.schemas import ApiModel


class SuspendUserRequest(ApiModel):
    reason: str = Field(min_length=3, max_length=500)
