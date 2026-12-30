"""Job-board clients: parsing, HTML to text, and failure handling."""

import httpx
import pytest

from app.integrations.job_boards import smartrecruiters
from app.integrations.job_boards.ashby import AshbyClient
from app.integrations.job_boards.base import (
    BoardNotFoundError,
    EmploymentType,
    JobBoardError,
    JobProvider,
    Workplace,
    board_page_url,
    is_valid_board_token,
    parse_employment_type,
)
from app.integrations.job_boards.greenhouse import GreenhouseClient, infer_workplace
from app.integrations.job_boards.html_text import html_to_text
from app.integrations.job_boards.lever import LeverClient
from app.integrations.job_boards.recruitee import RecruiteeClient
from app.integrations.job_boards.smartrecruiters import SmartRecruitersClient
from app.integrations.job_boards.workable import WorkableClient
from tests.job_board_fakes import (
    FakeJobBoards,
    ashby_job,
    greenhouse_job,
    lever_posting,
    recruitee_offer,
    smartrecruiters_detail,
    smartrecruiters_posting,
    workable_job,
)

LIMITS = {"max_response_bytes": 1_000_000, "max_description_chars": 5000}


async def _fetch(boards: FakeJobBoards, client_class: type, token: str) -> list:
    async with httpx.AsyncClient(transport=boards.transport()) as http:
        return await client_class(http, **LIMITS).fetch_jobs(token)


def test_html_becomes_plain_text_without_scripts() -> None:
    text = html_to_text(
        "<h2>Role</h2><p>Build&nbsp;things &amp; more</p><script>alert(1)</script>"
        "<style>p{}</style><ul><li>One</li><li>Two</li></ul>",
        max_chars=1000,
    )

    assert text == "Role\n\nBuild things & more\n\n• One\n\n• Two"
    assert "alert" not in text
    assert "<" not in text


def test_board_tokens_are_restricted_to_safe_slugs() -> None:
    assert is_valid_board_token("gitlab")
    assert is_valid_board_token("acme-corp.io_2")
    for bad in ("", "../admin", "acme/jobs", "acme?x=1", "Acme", "a" * 101, "-acme"):
        assert not is_valid_board_token(bad), bad


def test_recruitee_tokens_must_be_safe_host_names() -> None:
    assert is_valid_board_token("bunq", JobProvider.RECRUITEE)
    assert is_valid_board_token("my-company2", JobProvider.RECRUITEE)
    # Fine as a path segment elsewhere, but would change the host for Recruitee.
    for bad in ("evil.com", "a_b", "acme-", "x" * 64, "a@b"):
        assert not is_valid_board_token(bad, JobProvider.RECRUITEE), bad
    assert is_valid_board_token("acme.io", JobProvider.ASHBY)


@pytest.mark.parametrize(
    ("provider", "url"),
    [(JobProvider.GREENHOUSE, "https://job-boards.greenhouse.io/acme"),
     (JobProvider.LEVER, "https://jobs.lever.co/acme"),
     (JobProvider.ASHBY, "https://jobs.ashbyhq.com/acme"),
     (JobProvider.WORKABLE, "https://apply.workable.com/acme/"),
     (JobProvider.SMARTRECRUITERS, "https://careers.smartrecruiters.com/acme"),
     (JobProvider.RECRUITEE, "https://acme.recruitee.com")],
)  # fmt: skip
def test_every_provider_has_a_public_board_page(provider: JobProvider, url: str) -> None:
    assert board_page_url(provider, "acme") == url


async def test_greenhouse_jobs_are_parsed_and_unescaped() -> None:
    boards = FakeJobBoards()
    boards.greenhouse["acme"] = {
        "jobs": [
            greenhouse_job(1, "Backend Engineer"),
            greenhouse_job(2, "", location="Pune"),  # no title: skipped
            greenhouse_job(3, "Designer", absolute_url="javascript:alert(1)"),  # unsafe: skipped
        ]
    }

    jobs = await _fetch(boards, GreenhouseClient, "acme")

    assert [job.title for job in jobs] == ["Backend Engineer"]
    job = jobs[0]
    assert job.external_id == "1"
    assert job.workplace is Workplace.REMOTE
    assert job.employment_type is None
    assert job.department == "Engineering"
    assert job.description == "Build & ship APIs.\n\n• Python\n\n• MongoDB"
    assert job.posted_at is not None and job.posted_at.year == 2026


async def test_lever_postings_are_parsed_with_salary_and_commitment() -> None:
    boards = FakeJobBoards()
    boards.lever["globex"] = [lever_posting("abc", "Platform Engineer")]

    [job] = await _fetch(boards, LeverClient, "globex")

    assert job.workplace is Workplace.HYBRID
    assert job.employment_type is EmploymentType.FULL_TIME
    assert job.department == "Platform"
    assert job.salary is not None and job.salary.currency == "INR"
    assert "We run the platform." in job.description
    assert "You will\n• Own services" in job.description
    assert job.apply_url == "https://jobs.lever.co/globex/abc"


@pytest.mark.parametrize(
    ("location", "expected"),
    [("Remote, US", Workplace.REMOTE), ("Hybrid - London", Workplace.HYBRID),
     ("Berlin", Workplace.UNKNOWN), (None, Workplace.UNKNOWN)],
)  # fmt: skip
def test_greenhouse_workplace_is_only_what_the_location_says(
    location: str | None, expected: Workplace
) -> None:
    assert infer_workplace(location) is expected


def test_employment_type_labels_map_to_our_types() -> None:
    assert parse_employment_type("Full-time") is EmploymentType.FULL_TIME
    assert parse_employment_type("FullTime") is EmploymentType.FULL_TIME
    assert parse_employment_type("fulltime_permanent") is EmploymentType.FULL_TIME
    assert parse_employment_type("Intern") is EmploymentType.INTERNSHIP
    assert parse_employment_type("Internship") is EmploymentType.INTERNSHIP
    assert parse_employment_type("Fixed-Term") is EmploymentType.CONTRACT
    assert parse_employment_type("Part Time") is EmploymentType.PART_TIME
    assert parse_employment_type("Volunteer") is None


async def test_board_failures_become_readable_errors() -> None:
    boards = FakeJobBoards()
    boards.greenhouse["down"] = httpx.Response(503)
    boards.greenhouse["garbage"] = httpx.Response(200, content=b"<html>not json")
    boards.greenhouse["huge"] = {"jobs": [greenhouse_job(i, "x" * 100) for i in range(2000)]}
    boards.greenhouse["slow"] = httpx.ReadTimeout("timed out")
    boards.greenhouse["wrong-shape"] = ["not", "an", "object"]

    with pytest.raises(BoardNotFoundError):
        await _fetch(boards, GreenhouseClient, "missing")
    for token, message in (
        ("down", "HTTP 503"),
        ("garbage", "unreadable"),
        ("huge", "too much data"),
        ("slow", "did not answer in time"),
        ("wrong-shape", "unexpected format"),
    ):
        with pytest.raises(JobBoardError, match=message):
            await _fetch(boards, GreenhouseClient, token)


async def test_ashby_jobs_are_parsed_with_base_salary_and_unlisted_skipped() -> None:
    boards = FakeJobBoards()
    boards.ashby["initech"] = {
        "jobs": [
            ashby_job("a1", "Backend Engineer"),
            ashby_job("a2", "Secret Role", isListed=False),
            ashby_job("a3", "Remote Role", workplaceType=None, isRemote=True, compensation=None),
        ]
    }

    jobs = await _fetch(boards, AshbyClient, "initech")

    assert [job.title for job in jobs] == ["Backend Engineer", "Remote Role"]
    first, remote = jobs
    assert first.workplace is Workplace.HYBRID
    assert first.employment_type is EmploymentType.FULL_TIME
    assert first.department == "Engineering"
    assert first.description == "Build APIs in Python."
    assert first.apply_url == "https://jobs.ashbyhq.com/initech/a1"
    # The equity component is skipped; the salary component is used.
    assert first.salary is not None
    assert (first.salary.minimum, first.salary.maximum) == (3000000, 4000000)
    assert (first.salary.currency, first.salary.interval) == ("INR", "1 YEAR")
    assert remote.workplace is Workplace.REMOTE
    assert remote.salary is None


async def test_workable_jobs_use_the_account_name_and_visible_location() -> None:
    boards = FakeJobBoards()
    boards.workable["globex"] = {
        "name": "Globex Research",
        "jobs": [workable_job("W1", "ML Engineer"), workable_job("", "No code")],
    }

    [job] = await _fetch(boards, WorkableClient, "globex")

    assert job.external_id == "W1"
    assert job.company_name == "Globex Research"
    assert job.location == "Pune, Maharashtra, India"
    assert job.workplace is Workplace.REMOTE
    assert job.description == "Train models.\n\n• PyTorch"
    assert job.posted_at is not None and job.posted_at.tzinfo is not None
    assert "/widget/accounts/globex?details=true" in boards.requests[0]


async def test_recruitee_offers_are_parsed_with_string_salary() -> None:
    boards = FakeJobBoards()
    boards.recruitee["hooli"] = {"offers": [recruitee_offer(7, "Accountant")]}

    [job] = await _fetch(boards, RecruiteeClient, "hooli")

    assert job.company_name == "Hooli"
    assert job.workplace is Workplace.ONSITE
    assert job.employment_type is EmploymentType.FULL_TIME
    assert job.description == "Close the books.\n\n• Excel"
    assert job.salary is not None
    assert (job.salary.minimum, job.salary.maximum, job.salary.currency) == (50000, 70000, "EUR")
    assert job.posted_at is not None and job.posted_at.hour == 10
    assert boards.requests == ["https://hooli.recruitee.com/api/offers/"]


async def test_recruitee_refuses_a_token_that_would_change_the_host() -> None:
    boards = FakeJobBoards()

    with pytest.raises(JobBoardError, match="not a valid Recruitee"):
        await _fetch(boards, RecruiteeClient, "evil.com")
    assert boards.requests == []


async def test_smartrecruiters_pages_through_postings_and_reads_newest_details(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    boards = FakeJobBoards()
    postings = [
        smartrecruiters_posting(str(i), f"Role {i}", releasedDate=f"2026-12-{10 + i:02d}T00:00:00Z")
        for i in range(1, 6)
    ]
    boards.smartrecruiters["umbrella"] = postings
    boards.smartrecruiters_details = {str(i): smartrecruiters_detail(str(i)) for i in (5, 3)}

    monkeypatch.setattr(smartrecruiters, "PAGE_SIZE", 2)  # Small pages exercise paging.

    async with httpx.AsyncClient(transport=boards.transport()) as http:
        client = SmartRecruitersClient(http, **LIMITS, max_jobs=4, detail_limit=2)
        jobs = await client.fetch_jobs("umbrella")

    # Capped at max_jobs (the 5th posting is never read), newest first.
    assert [job.external_id for job in jobs] == ["4", "3", "2", "1"]
    list_requests = [url for url in boards.requests if "offset=" in url]
    assert len(list_requests) == 2
    # Details only for the newest two: "4" has none (404) so keeps the summary.
    detail_requests = [url for url in boards.requests if "offset=" not in url]
    assert sorted(url.rsplit("/", 1)[1] for url in detail_requests) == ["3", "4"]
    by_id = {job.external_id: job for job in jobs}
    assert by_id["3"].description.startswith("Job Description\nRun Kafka.")
    assert by_id["3"].description.endswith("Company Description\nWe make.")
    assert by_id["3"].apply_url == "https://jobs.smartrecruiters.com/Umbrella/3-role"
    assert by_id["4"].description == ("Function: Engineering\nExperience level: Mid-Senior Level")
    assert by_id["4"].apply_url == "https://jobs.smartrecruiters.com/Umbrella/4"
    assert by_id["1"].company_name == "Umbrella Corp"
    assert by_id["1"].location == "Hyderabad, India"
    assert by_id["1"].workplace is Workplace.HYBRID
    assert by_id["1"].employment_type is EmploymentType.FULL_TIME


async def test_new_providers_report_missing_boards() -> None:
    boards = FakeJobBoards()
    for client_class in (AshbyClient, WorkableClient, RecruiteeClient, SmartRecruitersClient):
        with pytest.raises(BoardNotFoundError):
            await _fetch(boards, client_class, "missing")
