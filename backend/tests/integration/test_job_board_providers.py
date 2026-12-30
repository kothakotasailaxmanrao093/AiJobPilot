"""Admin: boards from every supported provider, and the starter list."""

from app.db import collections
from app.integrations.job_boards.base import JobProvider, board_page_url, is_valid_board_token
from app.modules.jobs.suggestions import SUGGESTED_BOARDS
from tests.conftest import ApiTestContext
from tests.integration.test_jobs import _add, _admin, _user
from tests.job_board_fakes import (
    FakeJobBoards,
    ashby_job,
    recruitee_offer,
    smartrecruiters_detail,
    smartrecruiters_posting,
    workable_job,
)

SUGGESTIONS = "/api/v1/admin/job-sources/suggestions"


async def test_boards_from_the_new_providers_sync_and_list(
    context: ApiTestContext, boards: FakeJobBoards
) -> None:
    boards.ashby["initech"] = {"jobs": [ashby_job("a1", "Backend Engineer")]}
    boards.workable["globex"] = {"name": "Globex", "jobs": [workable_job("W1", "ML Engineer")]}
    boards.smartrecruiters["umbrella"] = [smartrecruiters_posting("7", "Data Engineer")]
    boards.smartrecruiters_details["7"] = smartrecruiters_detail("7")
    boards.recruitee["hooli"] = {"offers": [recruitee_offer(3, "Accountant")]}
    admin = await _admin(context)
    user = await _user(context)

    expected_urls = {
        "ASHBY": "https://jobs.ashbyhq.com/initech",
        "WORKABLE": "https://apply.workable.com/globex/",
        "SMARTRECRUITERS": "https://careers.smartrecruiters.com/umbrella",
        "RECRUITEE": "https://hooli.recruitee.com",
    }
    for provider, token in (("ASHBY", "initech"), ("WORKABLE", "globex"),
                            ("SMARTRECRUITERS", "Umbrella"), ("RECRUITEE", "hooli")):  # fmt: skip
        response = await _add(context, admin, provider, token, token.title())
        assert response.status_code == 201, response.text
        result = response.json()
        assert result["succeeded"] is True
        assert result["added"] == 1
        assert result["source"]["board_url"] == expected_urls[provider]

    listing = (await context.client.get("/api/v1/jobs", headers=user)).json()
    assert {item["provider"] for item in listing["items"]} == set(expected_urls)
    assert {item["title"] for item in listing["items"]} == {
        "Backend Engineer", "ML Engineer", "Data Engineer", "Accountant",
    }  # fmt: skip
    salary = await context.database[collections.JOBS].find_one({"external_id": "a1"}) or {}
    assert salary["salary"]["currency"] == "INR"


async def test_recruitee_names_must_be_host_safe(
    context: ApiTestContext, boards: FakeJobBoards
) -> None:
    admin = await _admin(context)

    response = await _add(context, admin, "RECRUITEE", "evil.com", "Evil")

    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == "board_token"
    assert boards.requests == []
    assert await context.database[collections.JOB_SOURCES].count_documents({}) == 0


async def test_starter_list_leaves_out_boards_already_added(
    context: ApiTestContext, boards: FakeJobBoards
) -> None:
    admin = await _admin(context)
    user = await _user(context)
    first = SUGGESTED_BOARDS[0]

    before = (await context.client.get(SUGGESTIONS, headers=admin)).json()
    assert len(before) == len(SUGGESTED_BOARDS)
    assert before[0] == {
        "provider": first.provider.value,
        "board_token": first.board_token,
        "company_name": first.company_name,
        "group": first.group.value,
        "board_url": board_page_url(first.provider, first.board_token),
    }
    boards.ashby[first.board_token] = {"jobs": []}
    added = await _add(context, admin, first.provider.value, first.board_token, first.company_name)
    assert added.status_code == 201

    after = (await context.client.get(SUGGESTIONS, headers=admin)).json()
    assert first.board_token not in [item["board_token"] for item in after]
    assert len(after) == len(SUGGESTED_BOARDS) - 1
    assert (await context.client.get(SUGGESTIONS, headers=user)).status_code == 403


def test_starter_list_entries_are_unique_and_valid() -> None:
    keys = [(board.provider, board.board_token) for board in SUGGESTED_BOARDS]
    assert len(keys) == len(set(keys))
    assert all(is_valid_board_token(token, provider) for provider, token in keys)
    assert SUGGESTED_BOARDS[0].provider is JobProvider.ASHBY  # The fake above serves Ashby.
