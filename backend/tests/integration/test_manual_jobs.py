"""Jobs added by link: private to their owner, matched and prepared like any other."""

import io
import json
import zipfile

from app.db import collections
from tests.conftest import DEFAULT_TEST_PASSWORD, ApiTestContext, bearer, register_user
from tests.integration.test_matches import _board, _candidate
from tests.job_board_fakes import FakeJobBoards, greenhouse_job

JOBS = "/api/v1/jobs"
LINKEDIN_JOB = {
    "url": "https://www.linkedin.com/jobs/view/4000000001/",
    "title": "Backend Engineer",
    "company_name": "Initech",
    "location": "Bengaluru, India",
    "workplace": "HYBRID",
    "employment_type": "FULL_TIME",
    "description": "We build APIs with Python and MongoDB. 3+ years of experience.",
}


async def _add_manual(context: ApiTestContext, headers: dict[str, str], **changes: object):  # type: ignore[no-untyped-def]
    return await context.client.post(
        f"{JOBS}/manual", json={**LINKEDIN_JOB, **changes}, headers=headers
    )


async def test_a_job_added_by_link_is_private_and_matched_for_its_owner(
    context: ApiTestContext, boards: FakeJobBoards
) -> None:
    await _board(context, boards)
    owner = await _candidate(context)
    other = await _candidate(context)

    response = await _add_manual(context, owner)

    assert response.status_code == 201, response.text
    job = response.json()
    assert job["added_by_you"] is True
    assert job["provider"] is None
    assert job["apply_url"] == LINKEDIN_JOB["url"]
    assert job["description"] == LINKEDIN_JOB["description"]
    job_id = job["id"]

    mine = (await context.client.get(JOBS, params={"q": "initech"}, headers=owner)).json()
    assert [item["id"] for item in mine["items"]] == [job_id]
    only_mine = await context.client.get(JOBS, params={"added_by_me": "true"}, headers=owner)
    assert [item["id"] for item in only_mine.json()["items"]] == [job_id]
    matches = (await context.client.get("/api/v1/matches", headers=owner)).json()
    matched = next(item for item in matches["items"] if item["job"]["id"] == job_id)
    assert matched["matched_skills"] == ["Python", "MongoDB"]
    assert matched["job"]["added_by_you"] is True

    # Nobody else can see, open, match, prepare for or remove it.
    theirs = (await context.client.get(JOBS, params={"q": "initech"}, headers=other)).json()
    assert theirs["items"] == []
    assert (await context.client.get(f"{JOBS}/{job_id}", headers=other)).status_code == 404
    other_matches = (await context.client.get("/api/v1/matches", headers=other)).json()
    assert job_id not in [item["job"]["id"] for item in other_matches["items"]]
    # Not even scored for them behind the scenes (automation reads stored matches).
    stored = await context.database[collections.JOB_MATCHES].distinct("user_id", {"job_id": job_id})
    assert len(stored) == 1
    assert (await context.client.get(f"/api/v1/matches/{job_id}", headers=other)).status_code == 404
    prepare = await context.client.post(
        "/api/v1/applications", json={"job_id": job_id}, headers=other
    )
    assert prepare.status_code == 404
    assert (await context.client.delete(f"{JOBS}/{job_id}", headers=other)).status_code == 404
    # The shared catalogue count (dashboard, system status) leaves it out.
    assert (await context.client.get(JOBS, headers=other)).json()["total"] == 3


async def test_the_owner_prepares_and_removes_it_and_the_application_stays(
    context: ApiTestContext, boards: FakeJobBoards
) -> None:
    await _board(context, boards)
    owner = await _candidate(context)
    job_id = (await _add_manual(context, owner)).json()["id"]

    prepared = await context.client.post(
        "/api/v1/applications", json={"job_id": job_id}, headers=owner
    )
    assert prepared.status_code == 201, prepared.text
    application = prepared.json()["application"]
    assert application["job"]["apply_url"] == LINKEDIN_JOB["url"]

    assert (await context.client.delete(f"{JOBS}/{job_id}", headers=owner)).status_code == 204

    assert (await context.client.get(f"{JOBS}/{job_id}", headers=owner)).status_code == 404
    matches = (await context.client.get("/api/v1/matches", headers=owner)).json()
    assert job_id not in [item["job"]["id"] for item in matches["items"]]
    kept = await context.client.get(f"/api/v1/applications/{application['id']}", headers=owner)
    assert kept.status_code == 200
    assert kept.json()["job"]["title"] == "Backend Engineer"
    # Jobs from company boards cannot be removed by users.
    board_job = (await context.client.get(JOBS, headers=owner)).json()["items"][0]
    removed = await context.client.delete(f"{JOBS}/{board_job['id']}", headers=owner)
    assert removed.status_code == 404


async def test_only_real_web_links_and_no_duplicates(context: ApiTestContext) -> None:
    owner = bearer(str((await register_user(context))["access_token"]))

    for bad_url in ("javascript:alert(1)", "ftp://example.com/job", "https://", "not a link"):
        response = await _add_manual(context, owner, url=bad_url)
        assert response.status_code == 422, bad_url
    blank = await _add_manual(context, owner, title="   ")
    assert blank.status_code == 422
    unknown = await _add_manual(context, owner, owner_user_id="someone-else")
    assert unknown.status_code == 422  # Unknown fields are refused, never stored.
    minimal = await context.client.post(
        f"{JOBS}/manual",
        json={"url": " https://www.naukri.com/job-listings-123 ", "title": "SDE 2",
              "company_name": "Globex"},
        headers=owner,
    )  # fmt: skip
    assert minimal.status_code == 201, minimal.text
    assert minimal.json()["apply_url"] == "https://www.naukri.com/job-listings-123"
    assert minimal.json()["workplace"] == "UNKNOWN"

    again = await context.client.post(
        f"{JOBS}/manual",
        json={"url": "https://www.naukri.com/job-listings-123", "title": "Other",
              "company_name": "Globex"},
        headers=owner,
    )  # fmt: skip
    assert again.status_code == 409
    assert "already added" in again.json()["error"]["message"]
    # Another user may add the same link: each user's jobs are separate.
    someone = bearer(str((await register_user(context))["access_token"]))
    assert (
        await _add_manual(context, someone, url="https://www.naukri.com/job-listings-123")
    ).status_code == 201


async def test_board_syncs_never_hide_or_close_a_job_added_by_link(
    context: ApiTestContext, boards: FakeJobBoards
) -> None:
    admin, source_id = await _board(context, boards)
    owner = await _candidate(context)
    # Same company, title and location as a job the board will list later.
    job_id = (
        await _add_manual(
            context, owner, company_name="Acme", title="Platform Engineer",
            location="Pune, India",
        )
    ).json()["id"]  # fmt: skip

    boards.greenhouse["acme"]["jobs"].append(greenhouse_job(9, "Platform Engineer", "Pune, India"))
    synced = await context.client.post(f"/api/v1/admin/job-sources/{source_id}/sync", headers=admin)
    assert synced.status_code == 200, synced.text

    board_copy = await context.database[collections.JOBS].find_one({"external_id": "9"})
    assert board_copy is not None
    assert board_copy["duplicate_of"] is None  # Still visible to everyone else.
    mine = await context.database[collections.JOBS].find_one({"owner_user_id": {"$ne": None}})
    assert mine is not None and str(mine["_id"]) == job_id
    assert mine["is_active"] is True
    assert mine["duplicate_of"] is None


async def test_export_and_account_deletion_include_jobs_added_by_link(
    context: ApiTestContext,
) -> None:
    owner = bearer(str((await register_user(context))["access_token"]))
    await _add_manual(context, owner)

    export = await context.client.get("/api/v1/users/me/export", headers=owner)
    assert export.status_code == 200
    with zipfile.ZipFile(io.BytesIO(export.content)) as archive:
        data = json.loads(archive.read("jobpilot-data.json"))
    assert [job["title"] for job in data["jobs_you_added"]] == ["Backend Engineer"]

    deleted = await context.client.post(
        "/api/v1/users/me/delete", json={"password": DEFAULT_TEST_PASSWORD}, headers=owner
    )
    assert deleted.status_code == 204
    assert await context.database[collections.JOBS].count_documents({}) == 0
