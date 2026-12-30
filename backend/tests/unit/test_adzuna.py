"""Adzuna job search client, against a fake Adzuna."""

from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from app.integrations.job_boards.adzuna import AdzunaClient
from app.integrations.job_boards.base import (
    EmploymentType,
    JobBoardError,
    JobProvider,
    SearchQuery,
    Workplace,
    board_page_url,
    is_valid_board_token,
)
from tests.job_board_fakes import FakeJobBoards, adzuna_result

LIMITS = {"max_response_bytes": 1_000_000, "max_description_chars": 5000}
SEARCHES = [SearchQuery("Backend Engineer", "Bengaluru"), SearchQuery("Data Engineer")]


async def _fetch(boards: FakeJobBoards, *, app_key: str = "secret-key", searches=SEARCHES):  # type: ignore[no-untyped-def]
    async with httpx.AsyncClient(transport=boards.transport()) as http:
        client = AdzunaClient(
            http, app_id="app-1", app_key=app_key, searches=searches, pause_seconds=0, **LIMITS
        )
        return await client.fetch_jobs("in")


async def test_results_become_jobs_from_many_companies() -> None:
    boards = FakeJobBoards()
    boards.adzuna_results = [
        adzuna_result("1", "<strong>Backend</strong> Engineer"),
        adzuna_result("2", "Remote Data Engineer", company="Acme", contract_time="part_time",
                      salary_is_predicted="1"),
        adzuna_result("3", "No company", company=""),
        adzuna_result("4", "Bad link", redirect_url="javascript:alert(1)"),
    ]  # fmt: skip

    jobs = await _fetch(boards)

    # Both searches return the same results; each job is kept once.
    assert [job.external_id for job in jobs] == ["1", "2"]
    first, second = jobs
    assert first.title == "Backend Engineer"
    assert first.company_name == "Wayne Enterprises"
    assert first.location == "Bengaluru, Karnataka"
    assert first.description == "We need Python and MongoDB skills…"
    assert first.apply_url == "https://www.adzuna.in/details/1"
    assert first.employment_type is EmploymentType.FULL_TIME
    assert first.department == "IT Jobs"
    assert first.salary is not None
    assert (first.salary.minimum, first.salary.currency, first.salary.interval) == (
        1800000, "INR", "year",
    )  # fmt: skip
    assert first.posted_at is not None
    assert second.company_name == "Acme"
    assert second.workplace is Workplace.REMOTE
    assert second.employment_type is EmploymentType.PART_TIME
    assert second.salary is None  # Adzuna's own estimate, not the employer's.


async def test_each_search_is_sent_with_its_title_and_place() -> None:
    boards = FakeJobBoards()
    boards.adzuna_results = []

    await _fetch(boards)

    assert len(boards.requests) == 2
    first = urlparse(boards.requests[0])
    assert first.path == "/v1/api/jobs/in/search/1"
    query = parse_qs(first.query)
    assert query["what"] == ["Backend Engineer"]
    assert query["where"] == ["Bengaluru"]
    assert query["results_per_page"] == ["50"]
    assert "where" not in parse_qs(urlparse(boards.requests[1]).query)


async def test_full_pages_continue_to_the_next_page() -> None:
    boards = FakeJobBoards()
    boards.adzuna_results = [adzuna_result(str(i), f"Role {i}") for i in range(50)]

    async with httpx.AsyncClient(transport=boards.transport()) as http:
        client = AdzunaClient(
            http, app_id="a", app_key="k", searches=SEARCHES[:1], pages_per_search=3,
            pause_seconds=0, **LIMITS,
        )  # fmt: skip
        jobs = await client.fetch_jobs("in")

    assert len(jobs) == 50
    # Page 1 was full, so page 2 was read; it was empty, so page 3 was not.
    assert [urlparse(url).path.rsplit("/", 1)[1] for url in boards.requests] == ["1", "2"]


async def test_missing_keys_and_errors_never_reveal_the_key() -> None:
    boards = FakeJobBoards()

    with pytest.raises(JobBoardError, match="not set up"):
        await _fetch(boards, app_key="")
    assert boards.requests == []

    boards.adzuna_results = None  # Adzuna answers 404
    with pytest.raises(JobBoardError) as error:
        await _fetch(boards)
    assert "secret-key" not in str(error.value)

    boards.adzuna_results = {"not": "a list"}  # type: ignore[assignment]  # a reply in the wrong shape
    with pytest.raises(JobBoardError, match="unexpected format") as error:
        await _fetch(boards)
    assert "secret-key" not in str(error.value)


def test_adzuna_board_is_a_supported_country() -> None:
    assert is_valid_board_token("in", JobProvider.ADZUNA)
    assert not is_valid_board_token("xx", JobProvider.ADZUNA)
    assert not is_valid_board_token("evil.com", JobProvider.ADZUNA)
    assert board_page_url(JobProvider.ADZUNA, "in") == "https://www.adzuna.in"
