"""Downloading all of your data, and deleting your account with all of it."""

import io
import json
import zipfile

from app.db import collections
from app.modules.privacy.service import USER_COLLECTIONS, pseudonym
from tests.conftest import DEFAULT_TEST_PASSWORD, ApiTestContext, bearer, login, register_user
from tests.integration.test_applications import _job_id, _post, _prepare
from tests.integration.test_jobs import _admin
from tests.integration.test_matches import PREFERENCES, PROFILE, _board
from tests.integration.test_resumes import upload
from tests.job_board_fakes import FakeJobBoards


async def _busy_user(context: ApiTestContext, email: str) -> tuple[str, dict[str, str]]:
    """A user with data in every feature: profile, resume, applications, automation..."""
    body = await register_user(context, email=email)
    user_id = str(body["user"]["id"])  # type: ignore[index]
    headers = bearer(str(body["access_token"]))
    await context.client.put("/api/v1/profile", json=PROFILE, headers=headers)
    await context.client.put("/api/v1/preferences", json=PREFERENCES, headers=headers)
    await context.client.post(
        "/api/v1/profile/experiences",
        json={"title": "Engineer", "company": "Acme", "start_month": "2020-01"},
        headers=headers,
    )
    assert (await upload(context, headers)).status_code == 201
    app_id = (await _prepare(context, headers, await _job_id(context, "1"))).json()["application"][
        "id"
    ]
    await _post(context, headers, f"{app_id}/approve")
    await context.client.put(
        "/api/v1/automation/settings",
        json={"enabled": True, "min_score": 80, "daily_limit": 2},
        headers=headers,
    )
    await context.database[collections.NOTIFICATIONS].insert_one(
        {"user_id": user_id, "kind": "FOLLOW_UP", "title": "t", "body": "b", "read_at": None}
    )
    return user_id, headers


async def _documents_of(context: ApiTestContext, user_id: str) -> dict[str, int]:
    found = {}
    for name in await context.database.list_collection_names():
        count = await context.database[name].count_documents({"user_id": user_id})
        if count:
            found[name] = count
    return found


async def test_export_has_all_my_data_and_nothing_else(
    context: ApiTestContext, boards: FakeJobBoards
) -> None:
    await _board(context, boards)
    user_id, headers = await _busy_user(context, "ada@example.com")
    await _busy_user(context, "grace@example.com")

    response = await context.client.get("/api/v1/users/me/export", headers=headers)

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/zip"
    assert "attachment" in response.headers["content-disposition"]
    archive = zipfile.ZipFile(io.BytesIO(response.content))
    names = archive.namelist()
    assert any(name.startswith("resumes/") and name.endswith("Ada CV.pdf") for name in names)
    data = json.loads(archive.read("jobpilot-data.json"))
    assert data["account"]["email"] == "ada@example.com"
    assert len(data["applications"]) == 1
    assert len(data["resumes"]) == 1
    assert data["automation_settings"][0]["daily_limit"] == 2
    raw = archive.read("jobpilot-data.json").decode()
    assert "grace@example.com" not in raw  # no one else's data
    assert "password_hash" not in raw and "token_hash" not in raw  # no secrets, even hashed
    assert any(entry["action"] == "APPLICATION_PREPARED" for entry in data["audit_log"])

    # Every collection holding this user's documents is exported or deliberately skipped.
    assert set(await _documents_of(context, user_id)) <= set(USER_COLLECTIONS)
    exported = await context.database[collections.AUDIT_LOGS].count_documents(
        {"action": "DATA_EXPORTED", "actor_id": user_id}
    )
    assert exported == 1


async def test_deleting_my_account_removes_everything(
    context: ApiTestContext, boards: FakeJobBoards
) -> None:
    await _board(context, boards)
    user_id, headers = await _busy_user(context, "ada@example.com")
    other_id, other = await _busy_user(context, "grace@example.com")
    files = context.database[f"{collections.RESUME_FILES_BUCKET}.files"]
    assert await files.count_documents({"metadata.owner_user_id": user_id}) == 1

    wrong = await context.client.post(
        "/api/v1/users/me/delete", json={"password": "not-my-password"}, headers=headers
    )
    assert wrong.status_code == 422
    assert await _documents_of(context, user_id)  # nothing deleted on a wrong password

    deleted = await context.client.post(
        "/api/v1/users/me/delete", json={"password": DEFAULT_TEST_PASSWORD}, headers=headers
    )

    assert deleted.status_code == 204
    assert await _documents_of(context, user_id) == {}
    assert await files.count_documents({"metadata.owner_user_id": user_id}) == 0
    assert (
        await context.database[collections.USERS].count_documents({"email": "ada@example.com"}) == 0
    )
    audit = context.database[collections.AUDIT_LOGS]
    assert (
        await audit.count_documents({"$or": [{"actor_id": user_id}, {"target_id": user_id}]}) == 0
    )
    assert await audit.count_documents({"metadata.email": "ada@example.com"}) == 0
    assert (
        await audit.count_documents({"action": "ACCOUNT_DELETED", "target_id": pseudonym(user_id)})
        == 1
    )
    assert (
        await login(context.client, "ada@example.com", DEFAULT_TEST_PASSWORD)
    ).status_code == 401
    assert (await context.client.get("/api/v1/users/me", headers=headers)).status_code == 401

    # Someone else's data is untouched.
    assert (await _documents_of(context, other_id)).get(collections.APPLICATIONS) == 1
    assert (await context.client.get("/api/v1/resumes", headers=other)).json()


async def test_the_only_administrator_cannot_delete_their_account(context: ApiTestContext) -> None:
    admin = await _admin(context)
    response = await context.client.post(
        "/api/v1/users/me/delete", json={"password": DEFAULT_TEST_PASSWORD}, headers=admin
    )
    assert response.status_code == 409
    assert (await context.client.get("/api/v1/users/me", headers=admin)).status_code == 200
