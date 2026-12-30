"""Invite-only registration: admin invitations, lookup, acceptance, revocation."""

from datetime import timedelta

from app.cli.create_super_admin import create_super_admin
from app.core.clock import utc_now
from app.db import collections
from app.integrations.email.sender import OutgoingEmail
from tests.conftest import (
    DEFAULT_TEST_PASSWORD,
    ApiTestContext,
    bearer,
    create_invitation_token,
    login,
    register_user,
)

ADMIN_EMAIL = "admin@example.com"


async def _admin_headers(context: ApiTestContext) -> dict[str, str]:
    await create_super_admin(
        context.database, email=ADMIN_EMAIL, full_name="Admin", password=DEFAULT_TEST_PASSWORD
    )
    response = await login(context.client, ADMIN_EMAIL, DEFAULT_TEST_PASSWORD)
    return bearer(response.json()["access_token"])


def _token_from_link(link: str) -> str:
    return link.split("token=", 1)[1]


async def _register(context: ApiTestContext, token: str) -> int:
    response = await context.client.post(
        "/api/v1/auth/register",
        json={"invitation_token": token, "password": DEFAULT_TEST_PASSWORD, "full_name": "New"},
    )
    return response.status_code


async def test_admin_invite_returns_link_emails_it_and_the_link_registers_once(
    context: ApiTestContext,
) -> None:
    headers = await _admin_headers(context)

    created = await context.client.post(
        "/api/v1/admin/invitations", json={"email": "Friend@Example.com"}, headers=headers
    )

    assert created.status_code == 201
    body = created.json()
    assert body["email"] == "friend@example.com"
    assert body["status"] == "PENDING"
    assert body["email_sent"] is True
    assert body["invite_link"].startswith(f"{context.settings.frontend_base_url}/accept-invite?")
    assert len(context.emails.sent) == 1
    assert body["invite_link"] in context.emails.sent[0].text_body
    stored = await context.database[collections.INVITATIONS].find_one({})
    assert stored is not None
    token = _token_from_link(body["invite_link"])
    assert token not in str(stored)  # only the hash is stored

    lookup = await context.client.post("/api/v1/auth/invitations/lookup", json={"token": token})
    assert lookup.status_code == 200
    assert lookup.json()["email"] == "friend@example.com"

    assert await _register(context, token) == 201
    assert await _register(context, token) == 422  # single use

    listed = await context.client.get("/api/v1/admin/invitations", headers=headers)
    assert listed.json()["items"][0]["status"] == "ACCEPTED"


async def test_invite_still_works_when_email_cannot_be_sent(context: ApiTestContext) -> None:
    class FailingEmailSender:
        async def send(self, email: OutgoingEmail) -> None:
            raise OSError("smtp is down")

    headers = await _admin_headers(context)
    context.app.state.email_sender = FailingEmailSender()

    created = await context.client.post(
        "/api/v1/admin/invitations", json={"email": "offline@example.com"}, headers=headers
    )

    assert created.status_code == 201
    assert created.json()["email_sent"] is False
    assert await _register(context, _token_from_link(created.json()["invite_link"])) == 201


async def test_inviting_an_existing_account_is_a_conflict(context: ApiTestContext) -> None:
    headers = await _admin_headers(context)
    await register_user(context, email="member@example.com")

    response = await context.client.post(
        "/api/v1/admin/invitations", json={"email": "member@example.com"}, headers=headers
    )

    assert response.status_code == 409


async def test_reinviting_replaces_the_earlier_link(context: ApiTestContext) -> None:
    headers = await _admin_headers(context)
    first = await context.client.post(
        "/api/v1/admin/invitations", json={"email": "again@example.com"}, headers=headers
    )
    second = await context.client.post(
        "/api/v1/admin/invitations", json={"email": "again@example.com"}, headers=headers
    )

    assert await _register(context, _token_from_link(first.json()["invite_link"])) == 422
    assert await _register(context, _token_from_link(second.json()["invite_link"])) == 201


async def test_revoked_invitation_cannot_be_used_and_is_audited(context: ApiTestContext) -> None:
    headers = await _admin_headers(context)
    created = await context.client.post(
        "/api/v1/admin/invitations", json={"email": "revoke@example.com"}, headers=headers
    )
    invitation_id = created.json()["id"]

    revoked = await context.client.post(
        f"/api/v1/admin/invitations/{invitation_id}/revoke", headers=headers
    )
    again = await context.client.post(
        f"/api/v1/admin/invitations/{invitation_id}/revoke", headers=headers
    )

    assert revoked.status_code == 200
    assert revoked.json()["status"] == "REVOKED"
    assert again.status_code == 409
    assert await _register(context, _token_from_link(created.json()["invite_link"])) == 422
    actions = await context.database[collections.AUDIT_LOGS].distinct("action")
    assert {"INVITATION_CREATED", "INVITATION_REVOKED"} <= set(actions)


async def test_expired_invitation_cannot_be_used(context: ApiTestContext) -> None:
    token = await create_invitation_token(context.database, "late@example.com")
    await context.database[collections.INVITATIONS].update_many(
        {}, {"$set": {"expires_at": utc_now() - timedelta(minutes=1)}}
    )

    lookup = await context.client.post("/api/v1/auth/invitations/lookup", json={"token": token})

    assert lookup.status_code == 422
    assert await _register(context, token) == 422


async def test_registration_without_an_invitation_is_rejected(context: ApiTestContext) -> None:
    response = await context.client.post(
        "/api/v1/auth/register",
        json={"email": "x@example.com", "password": DEFAULT_TEST_PASSWORD, "full_name": "X"},
    )

    assert response.status_code == 422
    assert await _register(context, "not-a-real-invitation-token-at-all") == 422
    assert await context.database[collections.USERS].count_documents({}) == 0
