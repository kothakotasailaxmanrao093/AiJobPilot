"""Invitation domain model. JobPilot is invite-only: every account starts as one."""

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel

from app.core.clock import utc_now


class InvitationStatus(StrEnum):
    PENDING = "PENDING"
    ACCEPTED = "ACCEPTED"
    REVOKED = "REVOKED"
    EXPIRED = "EXPIRED"


class Invitation(BaseModel):
    """An invitation as stored in the `invitations` collection (without its token hash)."""

    id: str
    email: str
    invited_by: str
    created_at: datetime
    expires_at: datetime
    accepted_at: datetime | None = None
    accepted_user_id: str | None = None
    revoked_at: datetime | None = None
    email_sent: bool = False

    @property
    def status(self) -> InvitationStatus:
        """Derived, never stored, so it can never disagree with the timestamps."""
        if self.accepted_at:
            return InvitationStatus.ACCEPTED
        if self.revoked_at:
            return InvitationStatus.REVOKED
        if self.expires_at <= utc_now():
            return InvitationStatus.EXPIRED
        return InvitationStatus.PENDING

    @classmethod
    def from_document(cls, document: dict[str, Any]) -> "Invitation":
        fields = {k: v for k, v in document.items() if k not in ("_id", "token_hash")}
        return cls(id=str(document["_id"]), **fields)
