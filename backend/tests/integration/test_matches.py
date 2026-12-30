"""Job matches: ranking, explanations, automatic recalculation and privacy."""

from datetime import timedelta

from bson import ObjectId

from app.core.clock import utc_now
from app.db import collections
from app.modules.matching.repository import RUNNING
from tests.conftest import ApiTestContext, bearer, register_user
from tests.integration.test_jobs import _add, _admin
from tests.job_board_fakes import FakeJobBoards, greenhouse_job

PROFILE = {
    "location": "Bengaluru, India",
    "skills": ["Python", "MongoDB"],
    "years_of_experience": 4,
}
PREFERENCES = {
    "desired_titles": ["Backend Engineer"],
    "locations": ["Bengaluru"],
    "workplace": "ANY",
    "employment_types": ["FULL_TIME"],
}


async def _candidate(context: ApiTestContext, profile: dict | None = None) -> dict[str, str]:  # type: ignore[type-arg]
    headers = bearer(str((await register_user(context))["access_token"]))
    await context.client.put("/api/v1/profile", json=profile or PROFILE, headers=headers)
    await context.client.put("/api/v1/preferences", json=PREFERENCES, headers=headers)
    return headers


async def _board(context: ApiTestContext, boards: FakeJobBoards) -> tuple[dict[str, str], str]:
    boards.greenhouse["acme"] = {
        "jobs": [
            greenhouse_job(1, "Senior Backend Engineer", "Bengaluru, India"),
            greenhouse_job(2, "Sales Engineer", "London, UK"),
            greenhouse_job(3, "Product Designer", "Remote, India"),
        ]
    }
    admin = await _admin(context)
    added = await _add(context, admin, "GREENHOUSE", "acme", "Acme")
    return admin, added.json()["source"]["id"]


async def _matches(context: ApiTestContext, headers: dict[str, str], **params: object) -> dict:  # type: ignore[type-arg]
    response = await context.client.get("/api/v1/matches", params=params, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


async def test_jobs_are_ranked_and_every_score_is_explained(
    context: ApiTestContext, boards: FakeJobBoards
) -> None:
    await _board(context, boards)
    user = await _candidate(context)

    body = await _matches(context, user)

    assert body["items"][0]["job"]["title"] == "Senior Backend Engineer"
    best = body["items"][0]
    assert best["score"] >= 80
    assert best["eligible"] is True
    assert best["matched_skills"] == ["Python", "MongoDB"]  # read from the description at sync
    assert {factor["key"] for factor in best["factors"]} == {
        "ROLE",
        "SKILLS",
        "EXPERIENCE",
        "LOCATION",
    }
    assert all(factor["reason"] for factor in best["factors"])
    scores = [item["score"] for item in body["items"]]
    assert scores == sorted(scores, reverse=True)
    assert body["computed_at"] is not None
    assert body["missing_inputs"] == []
    assert "description" not in best["job"]
    assert "Sales Engineer" not in [item["job"]["title"] for item in body["items"]]
    everything = await _matches(context, user, include_ineligible="true")
    london = next(i for i in everything["items"] if i["job"]["title"] == "Sales Engineer")
    location = next(c for c in london["checks"] if c["key"] == "LOCATION")
    assert london["eligible"] is False
    assert location == {
        "key": "LOCATION",
        "label": "Location",
        "status": "FAIL",
        "reason": "In London, UK, outside your preferred locations.",
    }


async def test_matches_follow_preference_and_job_changes_automatically(
    context: ApiTestContext, boards: FakeJobBoards
) -> None:
    admin, source_id = await _board(context, boards)
    user = await _candidate(context)
    first = await _matches(context, user)
    unchanged = await _matches(context, user)
    assert unchanged["computed_at"] == first["computed_at"]  # nothing changed, nothing recalculated

    await context.client.put(
        "/api/v1/preferences", json={**PREFERENCES, "excluded_companies": ["acme"]}, headers=user
    )
    excluded = await _matches(context, user)
    everything = await _matches(context, user, include_ineligible="true")
    assert excluded["total"] == 0
    assert everything["total"] == 3
    company = next(c for c in everything["items"][0]["checks"] if c["key"] == "COMPANY")
    assert company["status"] == "FAIL"

    await context.client.put("/api/v1/preferences", json=PREFERENCES, headers=user)
    boards.greenhouse["acme"]["jobs"].append(greenhouse_job(4, "Backend Developer", "Bengaluru"))
    synced = await context.client.post(f"/api/v1/admin/job-sources/{source_id}/sync", headers=admin)
    assert synced.status_code == 200
    after_sync = await _matches(context, user)
    assert after_sync["total"] == 3  # the London job is outside the user's locations
    assert {item["job"]["title"] for item in after_sync["items"][:2]} == {
        "Senior Backend Engineer",
        "Backend Developer",
    }


async def test_filters_by_minimum_score_and_pages(
    context: ApiTestContext, boards: FakeJobBoards
) -> None:
    await _board(context, boards)
    user = await _candidate(context)
    everything = await _matches(context, user)
    cutoff = everything["items"][0]["score"]

    strong = await _matches(context, user, min_score=cutoff)
    second_page = await _matches(context, user, page=2, page_size=1)

    assert [item["job"]["title"] for item in strong["items"]] == ["Senior Backend Engineer"]
    assert second_page["items"][0]["job"]["id"] == everything["items"][1]["job"]["id"]
    rejected = await context.client.get("/api/v1/matches", params={"min_score": 101}, headers=user)
    assert rejected.status_code == 422


async def test_each_user_gets_their_own_matches(
    context: ApiTestContext, boards: FakeJobBoards
) -> None:
    await _board(context, boards)
    engineer = await _candidate(context)
    newcomer = bearer(str((await register_user(context))["access_token"]))

    engineer_body = await _matches(context, engineer)
    newcomer_body = await _matches(context, newcomer)

    assert newcomer_body["missing_inputs"] == [
        "DESIRED_TITLES",
        "SKILLS",
        "EXPERIENCE",
        "LOCATIONS",
    ]
    assert newcomer_body["items"][0]["score"] < engineer_body["items"][0]["score"]
    stored = context.database[collections.JOB_MATCHES]
    owners = await stored.distinct("user_id")
    assert len(owners) == 2
    for owner in owners:
        assert await stored.count_documents({"user_id": owner}) == 3


async def test_one_job_is_explained_live_even_when_closed(
    context: ApiTestContext, boards: FakeJobBoards
) -> None:
    await _board(context, boards)
    user = await _candidate(context)
    job = await context.database[collections.JOBS].find_one({"external_id": "1"})
    assert job is not None
    await context.database[collections.JOBS].update_one(
        {"_id": job["_id"]}, {"$set": {"is_active": False, "closed_at": utc_now()}}
    )

    response = await context.client.get(f"/api/v1/jobs/{job['_id']}/match", headers=user)

    assert response.status_code == 200
    body = response.json()
    assert body["job_id"] == str(job["_id"])
    assert body["eligible"] is False
    assert next(c for c in body["checks"] if c["key"] == "OPEN")["status"] == "FAIL"
    for missing_id in (str(ObjectId()), "not-an-id"):
        missing = await context.client.get(f"/api/v1/jobs/{missing_id}/match", headers=user)
        assert missing.status_code == 404


async def test_jobs_synced_before_matching_existed_are_backfilled(
    context: ApiTestContext, boards: FakeJobBoards
) -> None:
    await _board(context, boards)
    jobs = context.database[collections.JOBS]
    await jobs.update_many(
        {}, {"$unset": {"skills": "", "min_years_experience": "", "signals_version": ""}}
    )
    user = await _candidate(context)

    body = await _matches(context, user)

    assert body["items"][0]["matched_skills"] == ["Python", "MongoDB"]
    assert await jobs.count_documents({"signals_version": {"$exists": False}}) == 0


async def test_a_running_calculation_is_not_started_twice(
    context: ApiTestContext, boards: FakeJobBoards
) -> None:
    await _board(context, boards)
    user = await _candidate(context)
    me = (await context.client.get("/api/v1/users/me", headers=user)).json()
    await context.database[collections.MATCH_RUNS].insert_one(
        {"user_id": me["id"], "status": RUNNING, "started_at": utc_now()}
    )

    busy = await _matches(context, user)

    assert busy["is_updating"] is True
    assert busy["total"] == 0  # nothing stored yet, and no second calculation started
    await context.database[collections.MATCH_RUNS].update_one(
        {"user_id": me["id"]}, {"$set": {"started_at": utc_now() - timedelta(minutes=5)}}
    )
    recovered = await _matches(context, user, include_ineligible="true")  # a stuck lock expires
    assert recovered["is_updating"] is False
    assert recovered["total"] == 3


async def test_matches_need_a_signed_in_user(context: ApiTestContext) -> None:
    assert (await context.client.get("/api/v1/matches")).status_code == 401
    assert (await context.client.get(f"/api/v1/jobs/{ObjectId()}/match")).status_code == 401
