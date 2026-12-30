"""Himalayas remote jobs API: https://himalayas.app/api (no key needed).

GET https://himalayas.app/jobs/api/search?q=…&country=India&sort=recent&page=N
returns remote jobs (20 a page) from many companies that people in that
country may apply for. The searches come from users' desired titles (Job
preferences); with none, the newest jobs are read.

Terms (https://himalayas.app/api): show a visible link back to himalayas.app
and say the data comes from Himalayas (the job page does both); use
`applicationLink` unchanged for Apply; do not pass the jobs on to other job
boards; remove jobs once they expire (`expires_at` closes them on time).
"""

import asyncio
import logging
from datetime import datetime
from typing import Any, Final
from urllib.parse import urlencode

import httpx

from app.core.clock import utc_now
from app.integrations.job_boards.base import (
    FetchedJob,
    JobBoardError,
    JobProvider,
    SalaryRange,
    SearchQuery,
    Workplace,
    as_number_or_digits,
    clean,
    get_json,
    is_web_url,
    parse_employment_type,
    parse_unix_seconds,
)
from app.integrations.job_boards.html_text import html_to_text

logger = logging.getLogger(__name__)

SEARCH_URL: Final = "https://himalayas.app/jobs/api/search"
RESULTS_PER_PAGE: Final = 20  # Himalayas' page size.
PAGES_PER_SEARCH: Final = 2
MAX_SEARCHES: Final = 10
PAGES_WITHOUT_SEARCHES: Final = 5
# No key means a shared public allowance: stay gentle.
DEFAULT_PAUSE_SECONDS: Final = 2.0
# The board token of a Himalayas source, as the country name Himalayas expects.
_COUNTRIES: Final = {"india": "India"}


def _strings(value: Any) -> list[str]:
    return [item for item in value if isinstance(item, str)] if isinstance(value, list) else []


class HimalayasClient:
    provider = JobProvider.HIMALAYAS

    def __init__(
        self,
        http_client: httpx.AsyncClient,
        *,
        max_response_bytes: int,
        max_description_chars: int,
        searches: list[SearchQuery],
        pause_seconds: float | None = None,
    ) -> None:
        self._http = http_client
        self._max_bytes = max_response_bytes
        self._max_chars = max_description_chars
        self._searches = searches[:MAX_SEARCHES]
        self._pause = DEFAULT_PAUSE_SECONDS if pause_seconds is None else pause_seconds

    async def fetch_jobs(self, board_token: str) -> list[FetchedJob]:
        """`board_token` is the region, e.g. "india"."""
        country = _COUNTRIES.get(board_token)
        if country is None:
            raise JobBoardError(f"Himalayas is not set up for '{board_token}'.")
        # Titles only: every Himalayas job is remote, so places do not narrow it.
        titles = list(dict.fromkeys(search.what for search in self._searches))
        plan: list[tuple[str | None, int]] = (
            [(title, page) for title in titles for page in range(1, PAGES_PER_SEARCH + 1)]
            if titles
            else [(None, page) for page in range(1, PAGES_WITHOUT_SEARCHES + 1)]
        )
        now = utc_now()
        jobs: dict[str, FetchedJob] = {}
        finished: set[str | None] = set()
        request_count = 0
        for title, page in plan:
            if title in finished:
                continue
            if request_count:
                await asyncio.sleep(self._pause)
            request_count += 1
            results = await self._search(country, title, page)
            for raw in results:
                job = self._parse(raw, now)
                if job is not None:
                    jobs.setdefault(job.external_id, job)
            if len(results) < RESULTS_PER_PAGE:
                finished.add(title)  # No more pages for this search.
        logger.info("himalayas searched", extra={"searches": request_count, "jobs": len(jobs)})
        return list(jobs.values())

    async def _search(self, country: str, title: str | None, page: int) -> list[Any]:
        params: dict[str, str | int] = {"country": country, "sort": "recent", "page": page}
        if title:
            params["q"] = title
        payload = await get_json(
            self._http,
            f"{SEARCH_URL}?{urlencode(params)}",
            max_bytes=self._max_bytes,
            board_label=f"Himalayas search '{title or 'newest jobs'}'",
        )
        if not isinstance(payload, dict) or not isinstance(payload.get("jobs"), list):
            raise JobBoardError("Himalayas returned an unexpected format.")
        results: list[Any] = payload["jobs"]
        return results

    def _parse(self, raw: Any, now: datetime) -> FetchedJob | None:
        if not isinstance(raw, dict):
            return None
        title = clean(raw.get("title"))
        company_name = clean(raw.get("companyName"))
        apply_url = raw.get("applicationLink")
        job_id = raw.get("guid") or apply_url
        if not job_id or not title or not company_name or not is_web_url(apply_url):
            return None
        expires_at = parse_unix_seconds(raw.get("expiryDate"))
        if expires_at is not None and expires_at <= now:
            return None  # Expired listings must not be shown.
        countries = _strings(raw.get("locationRestrictions"))
        location = clean(", ".join(countries)) if countries else "Anywhere"
        categories = _strings(raw.get("parentCategories"))
        return FetchedJob(
            external_id=str(job_id)[:300],
            title=title,
            company_name=company_name,
            location=f"Remote ({location})",
            workplace=Workplace.REMOTE,
            employment_type=parse_employment_type(clean(raw.get("employmentType"))),
            department=clean(categories[0]) if categories else None,
            description=html_to_text(raw.get("description"), max_chars=self._max_chars),
            apply_url=str(apply_url),
            posted_at=parse_unix_seconds(raw.get("pubDate")),
            source_updated_at=None,
            salary=self._salary(raw),
            expires_at=expires_at,
        )

    @staticmethod
    def _salary(raw: dict[str, Any]) -> SalaryRange | None:
        minimum = as_number_or_digits(raw.get("minSalary"))
        maximum = as_number_or_digits(raw.get("maxSalary"))
        if minimum is None and maximum is None:
            return None
        return SalaryRange(
            minimum=minimum,
            maximum=maximum,
            currency=clean(raw.get("currency"), max_chars=3),
            interval=clean(raw.get("salaryPeriod"), max_chars=20),
        )
