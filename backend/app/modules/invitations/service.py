"""Invitation use cases: invite, revoke, look up and accept.

Email delivery is best-effort: the invite link is also returned to the admin
who created it (once), so an invitation never depends on email working.
"""

import logging
from dataclasses import dataclass
from datetime import timedelta

from app.core.clock import utc_now
from app.core.config import Settings
from app.core.errors import ConflictError, NotFoundError, ValidationFailedError
from app.core.security.tokens import generate_opaque_token, hash_opaque_token
from app.integrations.email.sender import EmailSender, OutgoingEmail
from app.modules.audit.models import AuditAction, RequestMetadata
from app.modules.audit.service import AuditService
from app.modules.invitations.models import Invitation
from app.modules.invitations.repository import InvitationRepository
from app.modules.users.models import User
from app.modules.users.repository import UserRepository

logger = logging.getLogger(__name__)

INVALID_INVITATION_MESSAGE = (
    "This invitation link is invalid, expired or already used. Ask the admin for a new one."
)


@dataclass(frozen=True, slots=True)
class CreatedInvitation:
    invitation: Invitation
    invite_link: str


class InvitationService:
    def __init__(
        self,
        settings: Settings,
        invitations: InvitationRepository,
        users: UserRepository,
        email_sender: EmailSender,
        audit: AuditService,
    ) -> None:
        self._settings = settings
        self._invitations = invitations
        self._users = users
        self._email_sender = email_sender
        self._audit = audit

    async def invite(
        self, admin: User, email: str, request_metadata: RequestMetadata
    ) -> CreatedInvitation:
        """Invite `email`. Re-inviting cancels the earlier unused link."""
        if await self._users.find_by_email(email):
            raise ConflictError("An account with this email already exists.")

        await self._invitations.revoke_open_for_email(email)
        token = generate_opaque_token()
        invitation = await self._invitations.create(
            email=email,
            invited_by=admin.id,
            token_hash=hash_opaque_token(token),
            expires_at=utc_now() + timedelta(days=self._settings.invitation_ttl_days),
        )
        invite_link = f"{self._settings.frontend_base_url.rstrip('/')}/accept-invite?token={token}"

        if await self._try_send_invitation_email(admin, email, invite_link):
            await self._invitations.mark_email_sent(invitation.id)
            invitation = invitation.model_copy(update={"email_sent": True})

        await self._audit.record(
            AuditAction.INVITATION_CREATED,
            request_metadata,
            actor_id=admin.id,
            metadata={"email": email, "email_sent": invitation.email_sent},
        )
        return CreatedInvitation(invitation=invitation, invite_link=invite_link)

    async def revoke(
        self, admin: User, invitation_id: str, request_metadata: RequestMetadata
    ) -> Invitation:
        revoked = await self._invitations.revoke(invitation_id)
        if revoked is None:
            if await self._invitations.find_by_id(invitation_id) is None:
                raise NotFoundError("Invitation not found.")
            raise ConflictError("Only pending invitations can be revoked.")
        await self._audit.record(
            AuditAction.INVITATION_REVOKED,
            request_metadata,
            actor_id=admin.id,
            metadata={"email": revoked.email},
        )
        return revoked

    async def list_invitations(self, *, skip: int, limit: int) -> tuple[list[Invitation], int]:
        return await self._invitations.list_recent(skip=skip, limit=limit)

    async def find_usable(self, token: str) -> Invitation:
        """The pending invitation for `token`, or a validation error."""
        invitation = await self._invitations.find_usable_by_token_hash(hash_opaque_token(token))
        if invitation is None:
            raise ValidationFailedError(INVALID_INVITATION_MESSAGE)
        return invitation

    async def mark_accepted(self, invitation: Invitation, user_id: str) -> None:
        if not await self._invitations.mark_accepted(invitation.id, user_id):
            # Another request accepted it first; the unique email index already
            # prevented a duplicate account, so this is only logged.
            logger.warning("invitation was accepted concurrently")

    async def _try_send_invitation_email(self, admin: User, email: str, invite_link: str) -> bool:
        days = self._settings.invitation_ttl_days
        try:
            await self._email_sender.send(
                OutgoingEmail(
                    to_address=email,
                    subject="You're invited to JobPilot AI",
                    text_body=(
                        f"Hi,\n\n{admin.full_name} has invited you to JobPilot AI.\n\n"
                        f"Create your account with this link (valid for {days} days, "
                        f"works once):\n\n{invite_link}\n\n"
                        "If you were not expecting this, you can ignore this email."
                    ),
                )
            )
        except Exception:
            # Best effort by design: the admin still gets the link to share.
            logger.warning("invitation email could not be sent", exc_info=True)
            return False
        return True
