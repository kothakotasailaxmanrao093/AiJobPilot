"""Applications: prepare, approve, confirm submission, track; privacy and safety."""

import asyncio

from bson import ObjectId

from app.core.clock import utc_now
from app.db import collections
from tests.conftest import ApiTestContext, bearer, register_user
from tests.integration.test_matches import PREFERENCES, _board, _candidate
from tests.job_board_fakes import FakeJobBoards
from tests.resume_fixtures import build_pdf

BASE = "/api/v1/applications"


async def _job_id(context: ApiTestContext, external_id: str = "1") -> str:
    job = await context.database[collections.JOBS].find_one({"external_id": external_id})
    assert job is not None
    return str(job["_id"])


async def _prepare(context: ApiTestContext, headers: dict[str, str], job_id: str):  # type: ignore[no-untyped-def]
    return await context.client.post(BASE, json={"job_id": job_id}, headers=headers)


async def _post(
    context: ApiTestContext, headers: dict[str, str], path: str, body: dict | None = None
):  # type: ignore[no-untyped-def,type-arg]
    return await context.client.post(f"{BASE}/{path}", json=body, headers=headers)


async def test_preparing_builds_a_packet_from_the_profile(
    context: ApiTestContext, boards: FakeJobBoards
) -> None:
    await _board(context, boards)
    user = await _candidate(context)
    upload = await context.client.post(
        "/api/v1/resumes", files={"file": ("cv.pdf", build_pdf(), "application/pdf")}, headers=user
    )
    assert upload.status_code == 201
    job_id = await _job_id(context)

    response = await _prepare(context, user, job_id)

    assert response.status_code == 201, response.text
    body = response.json()
    application = body["application"]
    assert body["warnings"] == []
    assert application["status"] == "PREPARED"
    assert application["origin"] == "USER"
    assert application["job"]["title"] == "Senior Backend Engineer"
    assert application["job"]["apply_url"].startswith("https://job-boards.greenhouse.io/")
    assert application["resume_filename"] == "cv.pdf"
    assert application["match_score"] >= 80
    assert "Python and MongoDB" in application["cover_letter"]
    answers = {answer["key"]: answer["value"] for answer in application["answers"]}
    assert answers["location"] == "Bengaluru, India"
    assert answers["work_authorization"] is None
    assert application["allowed_next"] == ["APPROVED", "WITHDRAWN"]

    again = await _prepare(context, user, job_id)
    assert again.status_code == 409
    missing = await _prepare(context, user, str(ObjectId()))
    assert missing.status_code == 404


async def test_full_lifecycle_with_a_timeline_and_refused_shortcuts(
    context: ApiTestContext, boards: FakeJobBoards
) -> None:
    await _board(context, boards)
    user = await _candidate(context)
    app_id = (await _prepare(context, user, await _job_id(context))).json()["application"]["id"]

    too_early = await _post(context, user, f"{app_id}/submitted")
    approved = await _post(context, user, f"{app_id}/approve")
    submitted = await _post(context, user, f"{app_id}/submitted", {"note": "Applied on their site"})
    interviewing = await _post(context, user, f"{app_id}/outcome", {"status": "INTERVIEWING"})
    offer = await _post(context, user, f"{app_id}/outcome", {"status": "OFFER", "note": "Yay"})
    back_to_rejected = await _post(context, user, f"{app_id}/outcome", {"status": "REJECTED"})

    assert too_early.status_code == 422
    assert approved.json()["status"] == "APPROVED" and approved.json()["approved_at"]
    assert submitted.json()["submitted_at"]
    assert interviewing.json()["status"] == "INTERVIEWING"
    assert offer.json()["allowed_next"] == ["WITHDRAWN"]
    assert back_to_rejected.status_code == 422
    timeline = (await context.client.get(f"{BASE}/{app_id}/events", headers=user)).json()
    assert [(e["from_status"], e["to_status"]) for e in timeline] == [
        (None, "PREPARED"),
        ("PREPARED", "APPROVED"),
        ("APPROVED", "SUBMITTED"),
        ("SUBMITTED", "INTERVIEWING"),
        ("INTERVIEWING", "OFFER"),
    ]
    assert timeline[2]["note"] == "Applied on their site"
    actions = await context.database[collections.AUDIT_LOGS].distinct("action")
    assert {"APPLICATION_PREPARED", "APPLICATION_SUBMITTED"} <= set(actions)


async def test_editing_an_approved_packet_needs_approval_again(
    context: ApiTestContext, boards: FakeJobBoards
) -> None:
    await _board(context, boards)
    user = await _candidate(context)
    app_id = (await _prepare(context, user, await _job_id(context))).json()["application"]["id"]
    await _post(context, user, f"{app_id}/approve")

    edited = await context.client.patch(
        f"{BASE}/{app_id}", json={"cover_letter": "My own words."}, headers=user
    )
    assert edited.json()["status"] == "PREPARED"
    assert edited.json()["cover_letter"] == "My own words."

    await _post(context, user, f"{app_id}/approve")
    await _post(context, user, f"{app_id}/submitted")
    late_edit = await context.client.patch(
        f"{BASE}/{app_id}", json={"cover_letter": "Too late"}, headers=user
    )
    notes = await context.client.patch(
        f"{BASE}/{app_id}", json={"notes": "Recruiter: Sam"}, headers=user
    )
    assert late_edit.status_code == 422
    assert notes.json()["notes"] == "Recruiter: Sam"
    unknown_field = await context.client.patch(
        f"{BASE}/{app_id}", json={"status": "OFFER"}, headers=user
    )
    assert unknown_field.status_code == 422


async def test_applications_are_private(context: ApiTestContext, boards: FakeJobBoards) -> None:
    await _board(context, boards)
    owner = await _candidate(context)
    other = bearer(str((await register_user(context))["access_token"]))
    other_resume = await context.client.post(
        "/api/v1/resumes", files={"file": ("x.pdf", build_pdf(), "application/pdf")}, headers=other
    )
    app_id = (await _prepare(context, owner, await _job_id(context))).json()["application"]["id"]

    assert (await context.client.get(f"{BASE}/{app_id}", headers=other)).status_code == 404
    assert (await context.client.get(f"{BASE}/{app_id}/events", headers=other)).status_code == 404
    assert (await _post(context, other, f"{app_id}/approve")).status_code == 404
    assert (
        await context.client.patch(f"{BASE}/{app_id}", json={"notes": "x"}, headers=other)
    ).status_code == 404
    assert (await context.client.get(BASE, headers=other)).json()["total"] == 0
    borrowed = await context.client.patch(
        f"{BASE}/{app_id}", json={"resume_id": other_resume.json()["id"]}, headers=owner
    )
    assert borrowed.status_code == 422  # someone else's resume cannot be attached
    assert (await context.client.get(BASE)).status_code == 401


async def test_simultaneous_prepares_create_one_application(
    context: ApiTestContext, boards: FakeJobBoards
) -> None:
    await _board(context, boards)
    user = await _candidate(context)
    job_id = await _job_id(context)

    results = await asyncio.gather(*(_prepare(context, user, job_id) for _ in range(5)))

    assert sorted(response.status_code for response in results) == [201, 409, 409, 409, 409]
    assert await context.database[collections.APPLICATIONS].count_documents({}) == 1


async def test_closed_and_unwanted_jobs(context: ApiTestContext, boards: FakeJobBoards) -> None:
    await _board(context, boards)
    user = await _candidate(context)
    await context.client.put(
        "/api/v1/preferences", json={**PREFERENCES, "excluded_companies": ["Acme"]}, headers=user
    )
    warned = await _prepare(context, user, await _job_id(context, "1"))
    assert warned.status_code == 201
    assert [check["key"] for check in warned.json()["warnings"]] == ["COMPANY"]

    closed_id = await _job_id(context, "3")
    await context.database[collections.JOBS].update_one(
        {"_id": ObjectId(closed_id)}, {"$set": {"is_active": False, "closed_at": utc_now()}}
    )
    closed = await _prepare(context, user, closed_id)
    assert closed.status_code == 422


async def test_list_filters_by_status_and_job(
    context: ApiTestContext, boards: FakeJobBoards
) -> None:
    await _board(context, boards)
    user = await _candidate(context)
    first = (await _prepare(context, user, await _job_id(context, "1"))).json()["application"]["id"]
    await _prepare(context, user, await _job_id(context, "2"))
    await _post(context, user, f"{first}/approve")

    approved = (await context.client.get(BASE, params={"status": "APPROVED"}, headers=user)).json()
    both = (
        await context.client.get(
            BASE, params=[("status", "APPROVED"), ("status", "PREPARED")], headers=user
        )
    ).json()
    for_job = (
        await context.client.get(BASE, params={"job_id": await _job_id(context, "2")}, headers=user)
    ).json()

    assert [item["id"] for item in approved["items"]] == [first]
    assert both["total"] == 2
    assert for_job["total"] == 1 and "cover_letter" not in for_job["items"][0]
