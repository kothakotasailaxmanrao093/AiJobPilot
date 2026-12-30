"""Registration, login, refresh rotation and logout, end to end through the API."""

from datetime import timedelta

from app.core.clock import utc_now
from app.db import collections
from tests.conftest import (
    DEFAULT_TEST_PASSWORD,
    ApiTestContext,
    bearer,
    create_invitation_token,
    login,
    register_user,
)

REFRESH_COOKIE = "jp_refresh"


async def test_register_returns_session_and_never_exposes_password_hash(
    context: ApiTestContext,
) -> None:
    token = await create_invitation_token(context.database, "ada@example.com")

    response = await context.client.post(
        "/api/v1/auth/register",
        json={"invitation_token": token, "password": DEFAULT_TEST_PASSWORD, "full_name": "Ada"},
    )

    assert response.status_code == 201
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["user"]["email"] == "ada@example.com"
    assert body["user"]["role"] == "USER"
    assert "password_hash" not in body["user"]
    assert "password" not in response.text
    set_cookie = response.headers["set-cookie"].lower()
    assert "httponly" in set_cookie
    assert "path=/api/v1/auth" in set_cookie
    stored = await context.database[collections.USERS].find_one({"email": "ada@example.com"})
    assert stored is not None
    assert stored["password_hash"].startswith("$argon2id$")


async def test_registration_cannot_choose_a_role(context: ApiTestContext) -> None:
    token = await create_invitation_token(context.database, "mallory@example.com")

    response = await context.client.post(
        "/api/v1/auth/register",
        json={
            "invitation_token": token,
            "password": DEFAULT_TEST_PASSWORD,
            "full_name": "Mallory",
            "role": "SUPER_ADMIN",
        },
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_failed"
    assert await context.database[collections.USERS].count_documents({}) == 0


async def test_registration_cannot_choose_an_email(context: ApiTestContext) -> None:
    token = await create_invitation_token(context.database, "invited@example.com")

    response = await context.client.post(
        "/api/v1/auth/register",
        json={
            "invitation_token": token,
            "email": "someone-else@example.com",
            "password": DEFAULT_TEST_PASSWORD,
            "full_name": "Sneaky",
        },
    )

    assert response.status_code == 422
    assert await context.database[collections.USERS].count_documents({}) == 0


async def test_duplicate_email_is_rejected(context: ApiTestContext) -> None:
    await register_user(context, email="dup@example.com")
    # An invitation can only exist for an existing account if it was made before
    # the account; seed one directly to prove the database still refuses it.
    token = await create_invitation_token(context.database, "DUP@example.com")

    response = await context.client.post(
        "/api/v1/auth/register",
        json={"invitation_token": token, "password": DEFAULT_TEST_PASSWORD, "full_name": "Two"},
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"


async def test_weak_password_is_rejected_and_keeps_the_invitation_usable(
    context: ApiTestContext,
) -> None:
    token = await create_invitation_token(context.database, "weak@example.com")

    response = await context.client.post(
        "/api/v1/auth/register",
        json={"invitation_token": token, "password": "short", "full_name": "Weak"},
    )

    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == "password"
    retry = await context.client.post(
        "/api/v1/auth/register",
        json={"invitation_token": token, "password": DEFAULT_TEST_PASSWORD, "full_name": "Weak"},
    )
    assert retry.status_code == 201


async def test_login_succeeds_and_updates_last_login(context: ApiTestContext) -> None:
    await register_user(context, email="login@example.com")

    response = await login(context.client, "LOGIN@example.com", DEFAULT_TEST_PASSWORD)

    assert response.status_code == 200
    me = await context.client.get(
        "/api/v1/users/me", headers=bearer(response.json()["access_token"])
    )
    assert me.json()["last_login_at"] is not None


async def test_wrong_password_and_unknown_email_get_identical_errors(
    context: ApiTestContext,
) -> None:
    await register_user(context, email="known@example.com")

    wrong_password = await login(context.client, "known@example.com", "not-the-password")
    unknown_email = await login(context.client, "nobody@example.com", "not-the-password")

    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json()["error"]["code"] == unknown_email.json()["error"]["code"]
    assert wrong_password.json()["error"]["message"] == unknown_email.json()["error"]["message"]


async def test_protected_endpoint_requires_a_valid_token(context: ApiTestContext) -> None:
    missing = await context.client.get("/api/v1/users/me")
    garbage = await context.client.get("/api/v1/users/me", headers=bearer("not.a.jwt"))

    assert missing.status_code == 401
    assert garbage.status_code == 401


async def test_refresh_rotates_the_cookie_and_issues_a_new_access_token(
    context: ApiTestContext,
) -> None:
    await register_user(context)
    first_cookie = context.client.cookies.get(REFRESH_COOKIE)

    response = await context.client.post("/api/v1/auth/refresh")

    assert response.status_code == 200
    second_cookie = context.client.cookies.get(REFRESH_COOKIE)
    assert second_cookie and second_cookie != first_cookie
    me = await context.client.get(
        "/api/v1/users/me", headers=bearer(response.json()["access_token"])
    )
    assert me.status_code == 200


async def test_refresh_without_cookie_is_unauthenticated(context: ApiTestContext) -> None:
    response = await context.client.post("/api/v1/auth/refresh")

    assert response.status_code == 401


async def test_replaying_a_rotated_refresh_token_revokes_the_whole_session(
    context: ApiTestContext,
) -> None:
    await register_user(context)
    stolen_token = context.client.cookies.get(REFRESH_COOKIE)
    assert (await context.client.post("/api/v1/auth/refresh")).status_code == 200
    legitimate_token = context.client.cookies.get(REFRESH_COOKIE)
    # Move the rotation outside the concurrent-refresh grace window.
    await context.database[collections.REFRESH_SESSIONS].update_many(
        {"revoked_reason": "ROTATED"}, {"$set": {"revoked_at": utc_now() - timedelta(minutes=1)}}
    )

    context.client.cookies.set(REFRESH_COOKIE, stolen_token, path="/api/v1/auth")
    replay = await context.client.post("/api/v1/auth/refresh")
    context.client.cookies.set(REFRESH_COOKIE, legitimate_token, path="/api/v1/auth")
    after_replay = await context.client.post("/api/v1/auth/refresh")

    assert replay.status_code == 401
    assert after_replay.status_code == 401, "the legitimate session must be revoked too"
    audit = await context.database[collections.AUDIT_LOGS].find_one(
        {"action": "REFRESH_TOKEN_REUSE_DETECTED"}
    )
    assert audit is not None


async def test_logout_revokes_the_refresh_token(context: ApiTestContext) -> None:
    await register_user(context)
    refresh_token = context.client.cookies.get(REFRESH_COOKIE)

    logout_response = await context.client.post("/api/v1/auth/logout")
    context.client.cookies.set(REFRESH_COOKIE, refresh_token, path="/api/v1/auth")
    refresh_response = await context.client.post("/api/v1/auth/refresh")

    assert logout_response.status_code == 204
    assert refresh_response.status_code == 401


async def test_refresh_tokens_are_stored_only_as_hashes(context: ApiTestContext) -> None:
    await register_user(context)
    refresh_token = context.client.cookies.get(REFRESH_COOKIE)

    stored = await context.database[collections.REFRESH_SESSIONS].find_one({})

    assert stored is not None
    assert refresh_token not in str(stored)


async def test_login_is_rate_limited_per_email(context: ApiTestContext) -> None:
    await register_user(context, email="target@example.com")

    statuses = [
        (await login(context.client, "target@example.com", "wrong-password-guess")).status_code
        for _ in range(11)
    ]

    assert statuses[:10] == [401] * 10
    assert statuses[10] == 429
