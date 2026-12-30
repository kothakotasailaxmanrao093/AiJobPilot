"""User A's profile data is invisible and untouchable for user B (no IDOR).

Every route that takes an id is tried by another user; each must answer 404
(not 403, which would confirm the id exists) and leave A's data unchanged.
"""

import pytest

from app.db import collections
from tests.conftest import ApiTestContext, bearer, register_user
from tests.resume_fixtures import build_pdf

NEW_ENDPOINTS = [
    ("GET", "/api/v1/profile"),
    ("PUT", "/api/v1/profile"),
    ("GET", "/api/v1/profile/onboarding-status"),
    ("GET", "/api/v1/profile/experiences"),
    ("POST", "/api/v1/profile/experiences"),
    ("PUT", "/api/v1/profile/experiences/000000000000000000000000"),
    ("DELETE", "/api/v1/profile/experiences/000000000000000000000000"),
    ("GET", "/api/v1/preferences"),
    ("PUT", "/api/v1/preferences"),
    ("GET", "/api/v1/resumes"),
    ("POST", "/api/v1/resumes"),
    ("GET", "/api/v1/resumes/000000000000000000000000"),
    ("GET", "/api/v1/resumes/000000000000000000000000/file"),
    ("POST", "/api/v1/resumes/000000000000000000000000/default"),
    ("POST", "/api/v1/resumes/000000000000000000000000/suggestions/apply"),
    ("DELETE", "/api/v1/resumes/000000000000000000000000"),
]


@pytest.mark.parametrize(("method", "path"), NEW_ENDPOINTS)
async def test_every_new_endpoint_requires_sign_in(
    context: ApiTestContext, method: str, path: str
) -> None:
    response = await context.client.request(method, path)

    assert response.status_code == 401


async def test_another_user_cannot_reach_resumes_or_experiences(context: ApiTestContext) -> None:
    alice = bearer(str((await register_user(context, email="alice@example.com"))["access_token"]))
    bob = bearer(str((await register_user(context, email="bob@example.com"))["access_token"]))
    resume = (
        await context.client.post(
            "/api/v1/resumes",
            files={"file": ("alice.pdf", build_pdf(), "application/pdf")},
            headers=alice,
        )
    ).json()
    experience = (
        await context.client.post(
            "/api/v1/profile/experiences",
            json={"title": "Engineer", "company": "Acme", "start_month": "2020-01"},
            headers=alice,
        )
    ).json()
    await context.client.put("/api/v1/profile", json={"headline": "Alice"}, headers=alice)

    attempts = [
        ("GET", f"/api/v1/resumes/{resume['id']}", None),
        ("GET", f"/api/v1/resumes/{resume['id']}/file", None),
        ("POST", f"/api/v1/resumes/{resume['id']}/default", None),
        ("POST", f"/api/v1/resumes/{resume['id']}/suggestions/apply", {"fields": ["skills"]}),
        ("DELETE", f"/api/v1/resumes/{resume['id']}", None),
        (
            "PUT",
            f"/api/v1/profile/experiences/{experience['id']}",
            {"title": "Hacked", "company": "Evil", "start_month": "2020-01"},
        ),
        ("DELETE", f"/api/v1/profile/experiences/{experience['id']}", None),
    ]
    for method, path, body in attempts:
        response = await context.client.request(method, path, json=body, headers=bob)
        assert response.status_code == 404, (method, path)

    # Bob's own views show none of Alice's data.
    assert (await context.client.get("/api/v1/resumes", headers=bob)).json() == []
    assert (await context.client.get("/api/v1/profile/experiences", headers=bob)).json() == []
    assert (await context.client.get("/api/v1/profile", headers=bob)).json()["headline"] is None
    bob_profile = (await context.client.get("/api/v1/profile", headers=bob)).json()
    assert bob_profile["skills"] == []

    # Alice's data is untouched.
    alice_resume = await context.client.get(f"/api/v1/resumes/{resume['id']}", headers=alice)
    alice_experiences = (
        await context.client.get("/api/v1/profile/experiences", headers=alice)
    ).json()
    assert alice_resume.status_code == 200
    assert alice_experiences[0]["title"] == "Engineer"
    assert (
        await context.database[f"{collections.RESUME_FILES_BUCKET}.files"].count_documents({}) == 1
    )


async def test_a_resume_cannot_be_reached_through_its_storage_file_id(
    context: ApiTestContext,
) -> None:
    alice = bearer(str((await register_user(context, email="alice@example.com"))["access_token"]))
    bob = bearer(str((await register_user(context, email="bob@example.com"))["access_token"]))
    await context.client.post(
        "/api/v1/resumes",
        files={"file": ("alice.pdf", build_pdf(), "application/pdf")},
        headers=alice,
    )
    stored = await context.database[collections.RESUMES].find_one({})
    assert stored is not None

    response = await context.client.get(f"/api/v1/resumes/{stored['file_id']}/file", headers=bob)

    assert response.status_code == 404
