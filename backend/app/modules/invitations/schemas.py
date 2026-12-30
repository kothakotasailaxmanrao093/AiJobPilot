"""Request and response bodies for invitation endpoints."""

from datetime import datetime

from pydantic import BaseModel, Field

from app.common.schemas import ApiModel
from app.modules.invitations.models import Invitation, InvitationStatus
from app.modules.users.schemas import NormalizedEmail


class CreateInvitationRequest(ApiModel):
    email: NormalizedEmail


class InvitationTokenRequest(ApiModel):
    """The invite code travels in the body, never the URL, so it is not logged."""

    token: str = Field(min_length=20, max_length=200)


class InvitationResponse(BaseModel):
    id: str
    email: str
    status: InvitationStatus
    email_sent: bool
    created_at: datetime
    expires_at: datetime
    accepted_at: datetime | None

    @classmethod
    def from_invitation(cls, invitation: Invitation) -> "InvitationResponse":
        return cls(
            id=invitation.id,
            email=invitation.email,
            status=invitation.status,
            email_sent=invitation.email_sent,
            created_at=invitation.created_at,
            expires_at=invitation.expires_at,
            accepted_at=invitation.accepted_at,
        )


class CreatedInvitationResponse(InvitationResponse):
    """Returned once, to the admin who created the invitation."""

    invite_link: str


class InvitationPreviewResponse(BaseModel):
    """What the invitee sees before accepting."""

    email: str
    expires_at: datetime
