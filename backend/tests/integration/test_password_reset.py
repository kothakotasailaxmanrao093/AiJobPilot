"""Forgot-password and reset-password flows."""

import re

from app.db import collections
from tests.conftest import DEFAULT_TEST_PASSWORD, ApiTestContext, login, register_user

NEW_PASSWORD = "a-brand-new-passphrase"


def _token_from_last_email(context: ApiTestContext) -> str:
    match = re.search(r"reset-password\?token=([\w-]+)", context.emails.sent[-1].text_body)
    assert match, "reset email should contain a reset link"
    return match.group(1)


async def test_unknown_and_known_emails_get_the_same_response(context: ApiTestContext) -> None:
    await register_user(context, email="known@example.com")

    known = await context.client.post(
        "/api/v1/auth/forgot-password", json={"email": "known@example.com"}
    )
    unknown = await context.client.post(
        "/api/v1/auth/forgot-password", json={"email": "unknown@example.com"}
    )

    assert known.status_code == unknown.status_code == 202
    assert known.json() == unknown.json()
    assert [email.to_address for email in context.emails.sent] == ["known@example.com"]


async def test_reset_changes_password_and_signs_out_existing_sessions(
    context: ApiTestContext,
) -> None:
    await register_user(context, email="reset@example.com")
    await context.client.post("/api/v1/auth/forgot-password", json={"email": "reset@example.com"})
    token = _token_from_last_email(context)

    response = await context.client.post(
        "/api/v1/auth/reset-password", json={"token": token, "new_password": NEW_PASSWORD}
    )

    assert response.status_code == 200
    assert (await context.client.post("/api/v1/auth/refresh")).status_code == 401
    assert (
        await login(context.client, "reset@example.com", DEFAULT_TEST_PASSWORD)
    ).status_code == 401
    assert (await login(context.client, "reset@example.com", NEW_PASSWORD)).status_code == 200


async def test_reset_token_works_only_once(context: ApiTestContext) -> None:
    await register_user(context, email="once@example.com")
    await context.client.post("/api/v1/auth/forgot-password", json={"email": "once@example.com"})
    token = _token_from_last_email(context)
    payload = {"token": token, "new_password": NEW_PASSWORD}

    first = await context.client.post("/api/v1/auth/reset-password", json=payload)
    second = await context.client.post("/api/v1/auth/reset-password", json=payload)

    assert first.status_code == 200
    assert second.status_code == 422


async def test_weak_new_password_does_not_burn_the_reset_link(context: ApiTestContext) -> None:
    await register_user(context, email="weak@example.com")
    await context.client.post("/api/v1/auth/forgot-password", json={"email": "weak@example.com"})
    token = _token_from_last_email(context)

    weak = await context.client.post(
        "/api/v1/auth/reset-password", json={"token": token, "new_password": "short"}
    )
    strong = await context.client.post(
        "/api/v1/auth/reset-password", json={"token": token, "new_password": NEW_PASSWORD}
    )

    assert weak.status_code == 422
    assert strong.status_code == 200


async def test_requesting_a_new_link_invalidates_the_previous_one(context: ApiTestContext) -> None:
    await register_user(context, email="twice@example.com")
    await context.client.post("/api/v1/auth/forgot-password", json={"email": "twice@example.com"})
    first_token = _token_from_last_email(context)
    await context.client.post("/api/v1/auth/forgot-password", json={"email": "twice@example.com"})

    response = await context.client.post(
        "/api/v1/auth/reset-password", json={"token": first_token, "new_password": NEW_PASSWORD}
    )

    assert response.status_code == 422


async def test_reset_tokens_are_stored_only_as_hashes(context: ApiTestContext) -> None:
    await register_user(context, email="hash@example.com")
    await context.client.post("/api/v1/auth/forgot-password", json={"email": "hash@example.com"})
    token = _token_from_last_email(context)

    stored = await context.database[collections.PASSWORD_RESET_TOKENS].find_one({})

    assert stored is not None
    assert token not in str(stored)
