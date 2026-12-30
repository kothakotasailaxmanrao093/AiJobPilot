"""Job sources (admin), syncing, and job search (users), against a fake board server."""

from collections.abc import AsyncIterator
from datetime import timedelta

import httpx
import pytest

from app.cli.create_super_admin import create_super_admin
from app.core.clock import utc_now
from app.db import collections
from tests.conftest import DEFAULT_TEST_PASSWORD, ApiTestContext, bearer, login, register_user
from tests.job_board_fakes import FakeJobBoards, greenhouse_job, lever_posting

SOURCES = "/api/v1/admin/job-sources"


@pytest.fixture
async def boards(context: ApiTestContext) -> AsyncIterator[FakeJobBoards]:
    fake = FakeJobBoards()
    real_client = context.app.state.http_client
    context.app.state.http_client = httpx.AsyncClient(transport=fake.transport())
    yield fake
    await context.app.state.http_client.aclose()
    context.app.state.http_client = real_client


async def _admin(context: ApiTestContext) -> dict[str, str]:
    await create_super_admin(
        context.database,
        email="admin@example.com",
        full_name="Admin",
        password=DEFAULT_TEST_PASSWORD,
    )
    response = await login(context.client, "admin@example.com", DEFAULT_TEST_PASSWORD)
    return bearer(response.json()["access_token"])


async def _user(context: ApiTestContext) -> dict[str, str]:
    return bearer(str((await register_user(context))["access_token"]))


async def _add(
    context: ApiTestContext, admin: dict[str, str], provider: str, token: str, name: str
) -> httpx.Response:
    return await context.client.post(
        SOURCES,
        json={"provider": provider, "board_token": token, "company_name": name},
        headers=admin,
    )


async def test_adding_a_board_syncs_it_and_users_can_browse_plain_text_jobs(
    context: ApiTestContext, boards: FakeJobBoards
) -> None:
    boards.greenhouse["acme"] = {
        "jobs": [greenhouse_job(1, "Backend Engineer"), greenhouse_job(2, "Designer", "Pune")]
    }
    admin = await _admin(context)
    user = await _user(context)

    added = await _add(context, admin, "GREENHOUSE", " Acme ", "Acme Corp")
    listing = await context.client.get("/api/v1/jobs", headers=user)

    assert added.status_code == 201, added.text
    body = added.json()
    assert body["succeeded"] is True
    assert body["added"] == 2
    assert body["source"]["board_token"] == "acme"
    assert body["source"]["health"] == "HEALTHY"
    assert body["source"]["sync"]["jobs_active"] == 2
    assert listing.json()["total"] == 2
    first = listing.json()["items"][0]
    assert first["company_name"] == "Acme Corp"  # the admin's name wins
    assert "description" not in first
    detail = await context.client.get(f"/api/v1/jobs/{first['id']}", headers=user)
    assert detail.json()["description"].startswith("Build & ship APIs.")
    assert "<" not in detail.json()["description"]
    assert detail.json()["apply_url"].startswith("https://job-boards.greenhouse.io/acme/jobs/")


async def test_a_missing_board_is_reported_and_not_saved(
    context: ApiTestContext, boards: FakeJobBoards
) -> None:
    admin = await _admin(context)

    response = await _add(context, admin, "LEVER", "no-such-company", "Nobody")
    bad_token = await _add(context, admin, "LEVER", "../../admin", "Nobody")

    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == "board_token"
    assert bad_token.status_code == 422
    assert await context.database[collections.JOB_SOURCES].count_documents({}) == 0
    assert all("admin" not in url for url in boards.requests)


async def test_the_same_board_cannot_be_added_twice(
    context: ApiTestContext, boards: FakeJobBoards
) -> None:
    boards.lever["globex"] = [lever_posting("a", "Engineer")]
    admin = await _admin(context)
    await _add(context, admin, "LEVER", "globex", "Globex")

    again = await _add(context, admin, "LEVER", "GLOBEX", "Globex again")

    assert again.status_code == 409


async def test_resync_closes_removed_jobs_and_reopens_relisted_ones(
    context: ApiTestContext, boards: FakeJobBoards
) -> None:
    boards.greenhouse["acme"] = {"jobs": [greenhouse_job(1, "A"), greenhouse_job(2, "B")]}
    admin = await _admin(context)
    user = await _user(context)
    source_id = (await _add(context, admin, "GREENHOUSE", "acme", "Acme")).json()["source"]["id"]
    sync_url = f"{SOURCES}/{source_id}/sync"

    boards.greenhouse["acme"] = {"jobs": [greenhouse_job(2, "B"), greenhouse_job(3, "C")]}
    second = (await context.client.post(sync_url, headers=admin)).json()
    titles = {
        job["title"]
        for job in (await context.client.get("/api/v1/jobs", headers=user)).json()["items"]
    }
    closed = await context.database[collections.JOBS].find_one({"external_id": "1"})

    assert (second["added"], second["closed"], second["seen"]) == (1, 1, 2)
    assert titles == {"B", "C"}
    assert closed is not None and closed["is_active"] is False and closed["closed_at"]
    closed_detail = await context.client.get(f"/api/v1/jobs/{closed['_id']}", headers=user)
    assert closed_detail.json()["is_active"] is False  # still viewable, marked closed

    boards.greenhouse["acme"] = {
        "jobs": [greenhouse_job(1, "A"), greenhouse_job(2, "B"), greenhouse_job(3, "C")]
    }
    third = (await context.client.post(sync_url, headers=admin)).json()
    assert (third["added"], third["closed"]) == (0, 0)
    assert third["source"]["sync"]["jobs_active"] == 3
    assert await context.database[collections.JOBS].count_documents({}) == 3


async def test_a_failed_read_closes_nothing_and_marks_the_source_failing(
    context: ApiTestContext, boards: FakeJobBoards
) -> None:
    boards.greenhouse["acme"] = {"jobs": [greenhouse_job(1, "A")]}
    admin = await _admin(context)
    source_id = (await _add(context, admin, "GREENHOUSE", "acme", "Acme")).json()["source"]["id"]

    boards.greenhouse["acme"] = httpx.ConnectError("network down")
    failed = (await context.client.post(f"{SOURCES}/{source_id}/sync", headers=admin)).json()

    assert failed["succeeded"] is False
    assert "could not be reached" in failed["error"]
    assert failed["source"]["health"] == "FAILING"
    assert failed["source"]["sync"]["consecutive_failures"] == 1
    assert failed["source"]["sync"]["status"] == "IDLE"
    assert await context.database[collections.JOBS].count_documents({"is_active": True}) == 1

    boards.greenhouse["acme"] = {"jobs": [greenhouse_job(1, "A")]}
    recovered = (await context.client.post(f"{SOURCES}/{source_id}/sync", headers=admin)).json()
    assert recovered["source"]["health"] == "HEALTHY"
    assert recovered["source"]["sync"]["last_error"] is None


async def test_a_running_sync_blocks_another_until_it_goes_stale(
    context: ApiTestContext, boards: FakeJobBoards
) -> None:
    boards.lever["globex"] = [lever_posting("a", "Engineer")]
    admin = await _admin(context)
    source_id = (await _add(context, admin, "LEVER", "globex", "Globex")).json()["source"]["id"]
    sources = context.database[collections.JOB_SOURCES]
    await sources.update_one(
        {}, {"$set": {"sync.status": "RUNNING", "sync.last_started_at": utc_now()}}
    )

    blocked = await context.client.post(f"{SOURCES}/{source_id}/sync", headers=admin)
    await sources.update_one({}, {"$set": {"sync.last_started_at": utc_now() - timedelta(hours=1)}})
    taken_over = await context.client.post(f"{SOURCES}/{source_id}/sync", headers=admin)

    assert blocked.status_code == 409
    assert taken_over.status_code == 200


async def test_the_same_job_on_two_boards_is_listed_once(
    context: ApiTestContext, boards: FakeJobBoards
) -> None:
    boards.greenhouse["acme"] = {
        "jobs": [greenhouse_job(1, "Platform Engineer", "Bengaluru, India")]
    }
    boards.lever["acme-lever"] = [lever_posting("x", "Platform Engineer!")]
    admin = await _admin(context)
    user = await _user(context)
    greenhouse_id = (await _add(context, admin, "GREENHOUSE", "acme", "Acme")).json()["source"][
        "id"
    ]
    await _add(context, admin, "LEVER", "acme-lever", "ACME")

    listing = (await context.client.get("/api/v1/jobs", headers=user)).json()
    assert [item["provider"] for item in listing["items"]] == ["GREENHOUSE"]

    # When the original closes, the other listing becomes visible.
    boards.greenhouse["acme"] = {"jobs": []}
    await context.client.post(f"{SOURCES}/{greenhouse_id}/sync", headers=admin)
    listing = (await context.client.get("/api/v1/jobs", headers=user)).json()
    assert [item["provider"] for item in listing["items"]] == ["LEVER"]


async def test_old_closed_jobs_are_deleted_to_save_space(
    context: ApiTestContext, boards: FakeJobBoards
) -> None:
    boards.greenhouse["acme"] = {"jobs": [greenhouse_job(1, "A"), greenhouse_job(2, "B")]}
    admin = await _admin(context)
    source_id = (await _add(context, admin, "GREENHOUSE", "acme", "Acme")).json()["source"]["id"]
    jobs = context.database[collections.JOBS]
    old = utc_now() - timedelta(days=context.settings.closed_job_retention_days + 1)
    await jobs.update_one({"external_id": "1"}, {"$set": {"is_active": False, "closed_at": old}})
    boards.greenhouse["acme"] = {"jobs": [greenhouse_job(2, "B")]}

    await context.client.post(f"{SOURCES}/{source_id}/sync", headers=admin)

    assert await jobs.count_documents({}) == 1


async def test_search_filters_and_excluded_companies(
    context: ApiTestContext, boards: FakeJobBoards
) -> None:
    boards.greenhouse["acme"] = {
        "jobs": [
            greenhouse_job(1, "Senior Backend Engineer", "Remote, India"),
            greenhouse_job(2, "Product Designer", "Hyderabad, India"),
            greenhouse_job(3, "Old Role", "Remote", first_published="2025-01-01T00:00:00+00:00"),
        ]
    }
    boards.lever["globex"] = [
        lever_posting(
            "i1", "Data Intern", categories={"location": "Pune", "commitment": "Internship"}
        )
    ]
    admin = await _admin(context)
    user = await _user(context)
    await _add(context, admin, "GREENHOUSE", "acme", "Acme")
    await _add(context, admin, "LEVER", "globex", "Globex")

    async def titles(**params: object) -> list[str]:
        response = await context.client.get("/api/v1/jobs", params=params, headers=user)
        assert response.status_code == 200, response.text
        return sorted(item["title"] for item in response.json()["items"])

    assert await titles(q="backend eng") == ["Senior Backend Engineer"]
    assert await titles(q="GLOBEX") == ["Data Intern"]
    assert await titles(q=".*") == []  # matched literally, not as a regex
    assert await titles(location="hyderabad") == ["Product Designer"]
    assert await titles(workplace="REMOTE") == ["Old Role", "Senior Backend Engineer"]
    assert await titles(employment_type="INTERNSHIP") == ["Data Intern"]
    assert "Old Role" not in await titles(posted_within_days=30)

    await context.client.put(
        "/api/v1/preferences", json={"excluded_companies": ["ACME"]}, headers=user
    )
    assert await titles() == ["Data Intern"]
    assert len(await titles(hide_excluded_companies="false")) == 4


async def test_disabled_and_deleted_sources(context: ApiTestContext, boards: FakeJobBoards) -> None:
    boards.greenhouse["acme"] = {"jobs": [greenhouse_job(1, "A")]}
    boards.lever["globex"] = [lever_posting("a", "B")]
    admin = await _admin(context)
    acme = (await _add(context, admin, "GREENHOUSE", "acme", "Acme")).json()["source"]["id"]
    globex = (await _add(context, admin, "LEVER", "globex", "Globex")).json()["source"]["id"]

    disabled = await context.client.patch(
        f"{SOURCES}/{acme}", json={"is_enabled": False}, headers=admin
    )
    boards.requests.clear()
    started = await context.client.post(f"{SOURCES}/sync-all", headers=admin)

    assert disabled.json()["health"] == "DISABLED"
    assert started.status_code == 202
    assert [url for url in boards.requests if "greenhouse" in url] == []  # disabled: not read
    assert any("lever" in url for url in boards.requests)

    deleted = await context.client.delete(f"{SOURCES}/{globex}", headers=admin)
    assert deleted.status_code == 204
    assert await context.database[collections.JOBS].count_documents({"source_id": globex}) == 0
    actions = set(await context.database[collections.AUDIT_LOGS].distinct("action"))
    assert {"JOB_SOURCE_CREATED", "JOB_SOURCE_UPDATED", "JOB_SOURCE_DELETED"} <= actions


async def test_jobs_need_sign_in_and_unknown_ids_are_404(
    context: ApiTestContext, boards: FakeJobBoards
) -> None:
    user = await _user(context)

    assert (await context.client.get("/api/v1/jobs")).status_code == 401
    assert (
        await context.client.get("/api/v1/jobs/000000000000000000000000", headers=user)
    ).status_code == 404
    assert (await context.client.get("/api/v1/jobs/not-an-id", headers=user)).status_code == 404


async def test_per_source_job_cap(context: ApiTestContext, boards: FakeJobBoards) -> None:
    cap = context.settings.job_source_max_jobs
    boards.greenhouse["big"] = {"jobs": [greenhouse_job(i, f"Role {i}") for i in range(1, cap + 6)]}
    admin = await _admin(context)

    result = (await _add(context, admin, "GREENHOUSE", "big", "Big")).json()

    assert result["seen"] == cap
    assert await context.database[collections.JOBS].count_documents({}) == cap
