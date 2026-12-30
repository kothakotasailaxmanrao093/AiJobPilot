"""Adzuna search feed, adding the whole starter list, and preparing all matches."""

from datetime import timedelta
from urllib.parse import parse_qs, urlparse

import pytest

from app.core.clock import utc_now
from app.db import collections
from app.integrations.job_boards import adzuna, himalayas, jobicy
from app.modules.jobs import bulk_add
from app.modules.jobs.suggestions import SUGGESTED_BOARDS
from tests.conftest import ApiTestContext
from tests.integration.test_jobs import _add, _admin, _user
from tests.integration.test_matches import _board, _candidate
from tests.job_board_fakes import FakeJobBoards, adzuna_result, himalayas_job, jobicy_job

SOURCES = "/api/v1/admin/job-sources"


def _configure_adzuna(context: ApiTestContext) -> None:
    context.app.state.settings = context.settings.model_copy(
        update={"adzuna_app_id": "app-1", "adzuna_app_key": "secret-key"}
    )


async def test_adzuna_needs_its_key_before_it_can_be_added(
    context: ApiTestContext, boards: FakeJobBoards
) -> None:
    admin = await _admin(context)

    feeds = (await context.client.get(f"{SOURCES}/feeds", headers=admin)).json()
    response = await _add(context, admin, "ADZUNA", "in", "Adzuna")

    assert feeds[2] == {"provider": "ADZUNA", "name": "Adzuna job search", "country": "in",
                        "configured": False, "source_id": None}  # fmt: skip
    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == "provider"
    assert boards.requests == []


async def test_adzuna_searches_what_users_want_and_keeps_each_company(
    context: ApiTestContext, boards: FakeJobBoards, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(adzuna, "DEFAULT_PAUSE_SECONDS", 0)
    _configure_adzuna(context)
    boards.adzuna_results = [
        adzuna_result("1", "Backend Engineer"),
        adzuna_result("2", "Data Engineer", company="Acme Analytics"),
    ]
    admin = await _admin(context)
    user = await _user(context)
    await context.client.put(
        "/api/v1/preferences",
        json={"desired_titles": ["Backend Engineer"], "locations": ["Bengaluru", "Remote"]},
        headers=user,
    )

    added = await _add(context, admin, "ADZUNA", "in", "Adzuna")

    assert added.status_code == 201, added.text
    assert added.json()["added"] == 2
    searched = [parse_qs(urlparse(url).query) for url in boards.requests]
    assert [(q["what"][0], q.get("where", [None])[0]) for q in searched] == [
        ("Backend Engineer", "Bengaluru")
    ]
    listing = (await context.client.get("/api/v1/jobs", headers=user)).json()
    assert {item["company_name"] for item in listing["items"]} == {
        "Wayne Enterprises", "Acme Analytics",
    }  # fmt: skip
    assert {item["provider"] for item in listing["items"]} == {"ADZUNA"}
    feeds = (await context.client.get(f"{SOURCES}/feeds", headers=admin)).json()
    assert feeds[2]["configured"] is True
    assert feeds[2]["source_id"] == added.json()["source"]["id"]

    # A job missing from one day's search results is not closed straight away...
    source_id = added.json()["source"]["id"]
    boards.adzuna_results = [adzuna_result("1", "Backend Engineer")]
    await context.client.post(f"{SOURCES}/{source_id}/sync", headers=admin)
    jobs = context.database[collections.JOBS]
    assert (await jobs.find_one({"external_id": "2"}) or {})["is_active"] is True
    # ...only after it has not been seen for 14 days.
    await jobs.update_one(
        {"external_id": "2"}, {"$set": {"last_seen_at": utc_now() - timedelta(days=15)}}
    )
    await context.client.post(f"{SOURCES}/{source_id}/sync", headers=admin)
    assert (await jobs.find_one({"external_id": "2"}) or {})["is_active"] is False


async def test_add_all_adds_every_starter_board_and_reports(
    context: ApiTestContext, boards: FakeJobBoards, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(bulk_add, "PAUSE_BETWEEN_BOARDS_SECONDS", 0)
    first, second = SUGGESTED_BOARDS[0], SUGGESTED_BOARDS[1]
    empty = {"ASHBY": {"jobs": []}, "SMARTRECRUITERS": [], "GREENHOUSE": {"jobs": []}}
    for board in (first, second):  # The rest answer "not found".
        fake = getattr(boards, board.provider.value.lower())
        fake[board.board_token] = empty[board.provider.value]
    admin = await _admin(context)
    user = await _user(context)

    response = await context.client.post(f"{SOURCES}/suggestions/add-all", headers=admin)

    assert response.status_code == 202
    assert response.json() == {"status": "started", "count": len(SUGGESTED_BOARDS)}
    sources = (await context.client.get(SOURCES, headers=admin)).json()
    assert {s["board_token"] for s in sources} == {first.board_token, second.board_token}
    notices = (await context.client.get("/api/v1/notifications", headers=admin)).json()
    notice = notices["items"][0]
    assert notice["kind"] == "JOB_SOURCES"
    assert notice["body"].startswith("2 companies added with 0 open jobs. Could not add:")
    denied = await context.client.post(f"{SOURCES}/suggestions/add-all", headers=user)
    assert denied.status_code == 403


async def test_add_all_stops_before_the_database_fills_up(
    context: ApiTestContext, boards: FakeJobBoards, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(bulk_add, "PAUSE_BETWEEN_BOARDS_SECONDS", 0)
    context.app.state.settings = context.settings.model_copy(
        update={"database_storage_limit_mb": 0}
    )
    admin = await _admin(context)

    response = await context.client.post(f"{SOURCES}/suggestions/add-all", headers=admin)

    assert response.status_code == 202
    assert (await context.client.get(SOURCES, headers=admin)).json() == []
    assert boards.requests == []
    notices = (await context.client.get("/api/v1/notifications", headers=admin)).json()
    assert "Stopped early" in notices["items"][0]["body"]


async def test_prepare_all_matches_drafts_each_once_and_sends_nothing(
    context: ApiTestContext, boards: FakeJobBoards
) -> None:
    await _board(context, boards)
    user = await _candidate(context)

    first = await context.client.post(
        "/api/v1/applications/prepare-matches", json={"min_score": 50}, headers=user
    )

    assert first.status_code == 200, first.text
    prepared = first.json()["prepared"]
    assert prepared, "the strong backend match should be prepared"
    assert {item["status"] for item in prepared} == {"PREPARED"}
    assert first.json()["already_prepared"] == 0
    again = await context.client.post(
        "/api/v1/applications/prepare-matches", json={"min_score": 50}, headers=user
    )
    assert again.json()["prepared"] == []
    assert again.json()["already_prepared"] == len(prepared)
    applications = context.database[collections.APPLICATIONS]
    assert await applications.count_documents({}) == len(prepared)
    assert await applications.count_documents({"status": {"$ne": "PREPARED"}}) == 0
    too_low = await context.client.post(
        "/api/v1/applications/prepare-matches", json={"min_score": 10}, headers=user
    )
    assert too_low.status_code == 422


async def test_free_remote_feeds_turn_on_without_a_key_and_close_expired_jobs(
    context: ApiTestContext, boards: FakeJobBoards, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(himalayas, "DEFAULT_PAUSE_SECONDS", 0)
    monkeypatch.setattr(jobicy, "DEFAULT_PAUSE_SECONDS", 0)
    boards.himalayas["Backend Engineer"] = [himalayas_job("b", "Backend Engineer")]
    boards.jobicy["india"] = [jobicy_job("7", "Java Developer")]
    admin = await _admin(context)
    user = await _user(context)
    await context.client.put(
        "/api/v1/preferences", json={"desired_titles": ["Backend Engineer"]}, headers=user
    )

    feeds = (await context.client.get(f"{SOURCES}/feeds", headers=admin)).json()
    added_h = await _add(context, admin, "HIMALAYAS", "india", "Himalayas remote jobs")
    added_j = await _add(context, admin, "JOBICY", "india", "Jobicy remote jobs")

    assert [(f["provider"], f["country"], f["configured"]) for f in feeds[:2]] == [
        ("HIMALAYAS", "india", True), ("JOBICY", "india", True),
    ]  # fmt: skip
    assert added_h.status_code == 201, added_h.text
    assert added_h.json()["added"] == 1 and added_j.json()["added"] == 1
    listing = (await context.client.get("/api/v1/jobs", headers=user)).json()
    assert {(item["provider"], item["company_name"]) for item in listing["items"]} == {
        ("HIMALAYAS", "Wayne Enterprises"), ("JOBICY", "Acme Remote"),
    }  # fmt: skip
    assert (await _add(context, admin, "JOBICY", "in", "x")).status_code == 422

    # Jobicy drops jobs after 7 days while they are still open, so a missing job
    # stays open (14-day rule)... unless its listing end date has passed.
    jobs = context.database[collections.JOBS]
    boards.jobicy["india"] = []
    source_id = added_j.json()["source"]["id"]
    await context.client.post(f"{SOURCES}/{source_id}/sync", headers=admin)
    assert (await jobs.find_one({"external_id": "7"}) or {})["is_active"] is True
    await jobs.update_one(
        {"external_id": "7"}, {"$set": {"expires_at": utc_now() - timedelta(minutes=1)}}
    )
    synced = (await context.client.post(f"{SOURCES}/{source_id}/sync", headers=admin)).json()
    assert synced["closed"] == 1
    assert (await jobs.find_one({"external_id": "7"}) or {})["is_active"] is False
