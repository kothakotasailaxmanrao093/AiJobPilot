"""Himalayas and Jobicy remote-job clients, against fakes shaped like the live APIs."""

from datetime import UTC, datetime
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from app.integrations.job_boards.base import (
    EmploymentType,
    JobBoardError,
    JobProvider,
    SearchQuery,
    Workplace,
    is_valid_board_token,
)
from app.integrations.job_boards.himalayas import HimalayasClient
from app.integrations.job_boards.jobicy import JobicyClient
from tests.job_board_fakes import FakeJobBoards, himalayas_job, jobicy_job

LIMITS = {"max_response_bytes": 1_000_000, "max_description_chars": 5000}


async def _himalayas(boards: FakeJobBoards, searches: list[SearchQuery]):  # type: ignore[no-untyped-def]
    async with httpx.AsyncClient(transport=boards.transport()) as http:
        client = HimalayasClient(http, searches=searches, pause_seconds=0, **LIMITS)
        return await client.fetch_jobs("india")


async def _jobicy(boards: FakeJobBoards):  # type: ignore[no-untyped-def]
    async with httpx.AsyncClient(transport=boards.transport()) as http:
        return await JobicyClient(http, pause_seconds=0, **LIMITS).fetch_jobs("india")


async def test_himalayas_searches_each_title_for_india_and_reads_jobs() -> None:
    boards = FakeJobBoards()
    boards.himalayas["Backend Engineer"] = [himalayas_job("backend", "Backend Engineer")]
    searches = [SearchQuery("Backend Engineer", "Bengaluru"), SearchQuery("Backend Engineer")]

    jobs = await _himalayas(boards, searches)

    sent = [parse_qs(urlparse(url).query) for url in boards.requests]
    # One search per distinct title; a short first page means no second page.
    assert [(q["q"][0], q["country"][0], q["page"][0]) for q in sent] == [
        ("Backend Engineer", "India", "1")
    ]
    [job] = jobs
    assert job.title == "Backend Engineer"
    assert job.company_name == "Wayne Enterprises"
    assert job.location == "Remote (India)"
    assert job.workplace is Workplace.REMOTE
    assert job.employment_type is EmploymentType.FULL_TIME
    assert job.department == "Engineering"
    assert job.description == "We need Python and MongoDB."
    assert job.apply_url == job.external_id  # Apply goes to Himalayas' link, unchanged.
    assert job.salary is not None and job.salary.minimum == 1_200_000
    assert job.salary.currency == "INR" and job.salary.interval == "annual"
    assert job.posted_at == datetime.fromtimestamp(1798427896, tz=UTC)
    assert job.expires_at == datetime.fromtimestamp(1903611896, tz=UTC)


async def test_himalayas_without_searches_reads_the_newest_jobs_and_skips_expired() -> None:
    boards = FakeJobBoards()
    boards.himalayas[""] = [
        himalayas_job("open", "Data Engineer", locationRestrictions=[]),
        himalayas_job("gone", "Old Role", expiryDate="1600000000"),
        {"title": "No company"},
    ]

    jobs = await _himalayas(boards, [])

    assert [job.title for job in jobs] == ["Data Engineer"]
    assert jobs[0].location == "Remote (Anywhere)"
    assert "q" not in parse_qs(urlparse(boards.requests[0]).query)


async def test_jobicy_reads_the_regions_open_to_india_and_skips_expired() -> None:
    boards = FakeJobBoards()
    boards.jobicy["india"] = [jobicy_job("1", "Java Developer")]
    boards.jobicy["apac"] = [
        jobicy_job("1", "Java Developer"),  # Listed in two regions: kept once.
        jobicy_job("2", "SRE", jobGeo="APAC", jobType=["Contract"]),
        jobicy_job("3", "Expired", expiryDate="2020-01-01T00:00:00+00:00"),
    ]

    jobs = await _jobicy(boards)

    regions = [parse_qs(urlparse(url).query)["geo"][0] for url in boards.requests]
    assert regions == ["india", "apac", "anywhere"]
    assert {job.external_id: job.location for job in jobs} == {
        "1": "Remote (India)", "2": "Remote (APAC)",
    }  # fmt: skip
    java = next(job for job in jobs if job.external_id == "1")
    assert java.apply_url.startswith("https://jobicy.com/jobs/1-")
    assert java.department == "Software Engineering"
    assert java.description == "Kafka and Java."
    assert java.salary is not None and java.salary.maximum == 60000
    sre = next(job for job in jobs if job.external_id == "2")
    assert sre.employment_type is EmploymentType.CONTRACT


async def test_unexpected_replies_and_regions_are_errors() -> None:
    boards = FakeJobBoards()
    async with httpx.AsyncClient(transport=boards.transport()) as http:
        with pytest.raises(JobBoardError, match="not set up"):
            await JobicyClient(http, pause_seconds=0, **LIMITS).fetch_jobs("mars")
        with pytest.raises(JobBoardError, match="not set up"):
            await HimalayasClient(http, searches=[], pause_seconds=0, **LIMITS).fetch_jobs("mars")
    assert boards.requests == []


def test_remote_feeds_accept_only_their_regions() -> None:
    for provider in (JobProvider.HIMALAYAS, JobProvider.JOBICY):
        assert is_valid_board_token("india", provider)
        assert not is_valid_board_token("in", provider)
        assert not is_valid_board_token("../x", provider)
