"""Role-based access control, privilege escalation and admin user management."""

import pytest

from app.cli.create_super_admin import create_super_admin
from app.db import collections
from tests.conftest import DEFAULT_TEST_PASSWORD, ApiTestContext, bearer, login, register_user

ADMIN_EMAIL = "admin@example.com"

ADMIN_ENDPOINTS = [
    ("GET", "/api/v1/admin/users"),
    ("GET", "/api/v1/admin/users/000000000000000000000000"),
    ("POST", "/api/v1/admin/users/000000000000000000000000/suspend"),
    ("POST", "/api/v1/admin/users/000000000000000000000000/reactivate"),
    ("GET", "/api/v1/admin/audit-logs"),
    ("GET", "/api/v1/admin/invitations"),
    ("POST", "/api/v1/admin/invitations"),
    ("POST", "/api/v1/admin/invitations/000000000000000000000000/revoke"),
    ("GET", "/api/v1/admin/job-sources"),
    ("POST", "/api/v1/admin/job-sources"),
    ("PATCH", "/api/v1/admin/job-sources/000000000000000000000000"),
    ("DELETE", "/api/v1/admin/job-sources/000000000000000000000000"),
    ("POST", "/api/v1/admin/job-sources/000000000000000000000000/sync"),
    ("POST", "/api/v1/admin/job-sources/sync-all"),
]


async def _admin_token(context: ApiTestContext) -> str:
    await create_super_admin(
        context.database, email=ADMIN_EMAIL, full_name="Admin", password=DEFAULT_TEST_PASSWORD
    )
    response = await login(context.client, ADMIN_EMAIL, DEFAULT_TEST_PASSWORD)
    token: str = response.json()["access_token"]
    return token


@pytest.mark.parametrize(("method", "path"), ADMIN_ENDPOINTS)
async def test_regular_user_is_forbidden_from_every_admin_endpoint(
    context: ApiTestContext, method: str, path: str
) -> None:
    user = await register_user(context)

    response = await context.client.request(
        method, path, headers=bearer(str(user["access_token"])), json={"reason": "testing"}
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "permission_denied"


@pytest.mark.parametrize(("method", "path"), ADMIN_ENDPOINTS)
async def test_anonymous_caller_is_unauthenticated_on_admin_endpoints(
    context: ApiTestContext, method: str, path: str
) -> None:
    response = await context.client.request(method, path, json={"reason": "testing"})

    assert response.status_code == 401


async def test_role_in_token_is_not_trusted_after_demotion(context: ApiTestContext) -> None:
    """Authorization reads the role from the database, not from the JWT claims."""
    admin_token = await _admin_token(context)
    await context.database[collections.USERS].update_one(
        {"email": ADMIN_EMAIL}, {"$set": {"role": "USER"}}
    )

    response = await context.client.get("/api/v1/admin/users", headers=bearer(admin_token))

    assert response.status_code == 403


async def test_user_cannot_promote_themselves_through_profile_update(
    context: ApiTestContext,
) -> None:
    user = await register_user(context)

    response = await context.client.patch(
        "/api/v1/users/me", headers=bearer(str(user["access_token"])), json={"role": "SUPER_ADMIN"}
    )

    assert response.status_code == 422
    stored = await context.database[collections.USERS].find_one({})
    assert stored is not None and stored["role"] == "USER"


async def test_users_only_ever_see_their_own_account(context: ApiTestContext) -> None:
    alice = await register_user(context, email="alice@example.com")
    bob = await register_user(context, email="bob@example.com")

    alice_view = await context.client.get(
        "/api/v1/users/me", headers=bearer(str(alice["access_token"]))
    )
    bob_view = await context.client.get(
        "/api/v1/users/me", headers=bearer(str(bob["access_token"]))
    )

    assert alice_view.json()["email"] == "alice@example.com"
    assert bob_view.json()["email"] == "bob@example.com"


async def test_admin_lists_and_searches_users(context: ApiTestContext) -> None:
    admin_token = await _admin_token(context)
    await register_user(context, email="findme@example.com")
    await register_user(context, email="other@example.com")

    everyone = await context.client.get("/api/v1/admin/users", headers=bearer(admin_token))
    searched = await context.client.get(
        "/api/v1/admin/users", params={"search": "FINDME"}, headers=bearer(admin_token)
    )
    only_users = await context.client.get(
        "/api/v1/admin/users", params={"role": "USER"}, headers=bearer(admin_token)
    )

    assert everyone.json()["total"] == 3
    assert [user["email"] for user in searched.json()["items"]] == ["findme@example.com"]
    assert only_users.json()["total"] == 2
    assert all("password_hash" not in user for user in everyone.json()["items"])


async def test_search_input_is_matched_literally_not_as_regex(context: ApiTestContext) -> None:
    admin_token = await _admin_token(context)
    await register_user(context, email="someone@example.com")

    response = await context.client.get(
        "/api/v1/admin/users", params={"search": ".*"}, headers=bearer(admin_token)
    )

    assert response.json()["total"] == 0


async def test_admin_paginates_users(context: ApiTestContext) -> None:
    admin_token = await _admin_token(context)
    for index in range(3):
        await register_user(context, email=f"page{index}@example.com")

    page_two = await context.client.get(
        "/api/v1/admin/users", params={"page": 2, "page_size": 2}, headers=bearer(admin_token)
    )

    assert page_two.json()["total"] == 4
    assert len(page_two.json()["items"]) == 2
    assert page_two.json()["page"] == 2


async def test_suspension_takes_effect_immediately_and_is_audited(context: ApiTestContext) -> None:
    admin_token = await _admin_token(context)
    user = await register_user(context, email="suspend@example.com")
    user_token = str(user["access_token"])
    user_id = str(user["user"]["id"])  # type: ignore[index]

    suspend = await context.client.post(
        f"/api/v1/admin/users/{user_id}/suspend",
        headers=bearer(admin_token),
        json={"reason": "Abuse report #42"},
    )

    assert suspend.status_code == 200
    assert suspend.json()["status"] == "SUSPENDED"
    me = await context.client.get("/api/v1/users/me", headers=bearer(user_token))
    assert me.status_code == 403
    assert me.json()["error"]["code"] == "account_suspended"
    assert (
        await login(context.client, "suspend@example.com", DEFAULT_TEST_PASSWORD)
    ).status_code == 403
    audit = await context.client.get(
        "/api/v1/admin/audit-logs", params={"action": "USER_SUSPENDED"}, headers=bearer(admin_token)
    )
    assert audit.json()["items"][0]["target_id"] == user_id
    assert audit.json()["items"][0]["metadata"] == {"reason": "Abuse report #42"}


async def test_reactivated_user_can_sign_in_again(context: ApiTestContext) -> None:
    admin_token = await _admin_token(context)
    user = await register_user(context, email="back@example.com")
    user_id = str(user["user"]["id"])  # type: ignore[index]
    await context.client.post(
        f"/api/v1/admin/users/{user_id}/suspend",
        headers=bearer(admin_token),
        json={"reason": "temp"},
    )

    reactivate = await context.client.post(
        f"/api/v1/admin/users/{user_id}/reactivate", headers=bearer(admin_token)
    )

    assert reactivate.json()["status"] == "ACTIVE"
    assert (
        await login(context.client, "back@example.com", DEFAULT_TEST_PASSWORD)
    ).status_code == 200


async def test_admin_cannot_suspend_themselves(context: ApiTestContext) -> None:
    admin_token = await _admin_token(context)
    me = await context.client.get("/api/v1/users/me", headers=bearer(admin_token))

    response = await context.client.post(
        f"/api/v1/admin/users/{me.json()['id']}/suspend",
        headers=bearer(admin_token),
        json={"reason": "oops"},
    )

    assert response.status_code == 403


async def test_malformed_and_unknown_user_ids_are_not_found(context: ApiTestContext) -> None:
    admin_token = await _admin_token(context)

    malformed = await context.client.get(
        "/api/v1/admin/users/not-an-id", headers=bearer(admin_token)
    )
    unknown = await context.client.get(
        "/api/v1/admin/users/000000000000000000000000", headers=bearer(admin_token)
    )

    assert malformed.status_code == unknown.status_code == 404
