"""A user managing their own account."""

import httpx

from tests.conftest import DEFAULT_TEST_PASSWORD, ApiTestContext, bearer, login, register_user

NEW_PASSWORD = "another-strong-passphrase"


async def test_user_updates_name_and_timezone(context: ApiTestContext) -> None:
    user = await register_user(context)

    response = await context.client.patch(
        "/api/v1/users/me",
        headers=bearer(str(user["access_token"])),
        json={"full_name": "  Grace Hopper ", "timezone": "Asia/Kolkata"},
    )

    assert response.status_code == 200
    assert response.json()["full_name"] == "Grace Hopper"
    assert response.json()["timezone"] == "Asia/Kolkata"


async def test_invalid_timezone_is_rejected(context: ApiTestContext) -> None:
    user = await register_user(context)

    response = await context.client.patch(
        "/api/v1/users/me",
        headers=bearer(str(user["access_token"])),
        json={"timezone": "Mars/Base"},
    )

    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == "timezone"


async def test_change_password_requires_the_current_password(context: ApiTestContext) -> None:
    user = await register_user(context)

    response = await context.client.post(
        "/api/v1/auth/change-password",
        headers=bearer(str(user["access_token"])),
        json={"current_password": "wrong-current-password", "new_password": NEW_PASSWORD},
    )

    assert response.status_code == 401


async def test_change_password_keeps_this_device_and_signs_out_others(
    context: ApiTestContext,
) -> None:
    user = await register_user(context, email="devices@example.com")
    transport = context.client._transport  # same app, separate cookie jar
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as other_device:
        assert (
            await login(other_device, "devices@example.com", DEFAULT_TEST_PASSWORD)
        ).status_code == 200

        response = await context.client.post(
            "/api/v1/auth/change-password",
            headers=bearer(str(user["access_token"])),
            json={"current_password": DEFAULT_TEST_PASSWORD, "new_password": NEW_PASSWORD},
        )

        assert response.status_code == 204
        assert (await context.client.post("/api/v1/auth/refresh")).status_code == 200
        assert (await other_device.post("/api/v1/auth/refresh")).status_code == 401
