"""Jobicy remote jobs API: https://jobicy.com/jobs-rss-feed (no key needed).

GET https://jobicy.com/api/jobs?count=100&geo=india returns remote jobs from
the last 7 days, 100 a page (`nextCursor` for more). JobPilot reads the regions
open to people in India: India itself, Asia-Pacific and anywhere.

Terms: credit Jobicy with a direct link (the job page does) and send Apply to
the job's original `url` unchanged. Expired listings are closed on time
(`expires_at`). Jobs older than 7 days leave the feed while still open, so
they are closed only by their expiry date or after 14 days unseen.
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
    Workplace,
    as_number_or_digits,
    clean,
    get_json,
    is_web_url,
    parse_datetime,
    parse_employment_type,
)
from app.integrations.job_boards.html_text import html_to_text

logger = logging.getLogger(__name__)

API_URL: Final = "https://jobicy.com/api/jobs"
RESULTS_PER_PAGE: Final = 100  # Jobicy's maximum.
MAX_PAGES_PER_REGION: Final = 3
DEFAULT_PAUSE_SECONDS: Final = 1.0
# The board token of a Jobicy source, as the Jobicy regions it covers.
_REGIONS: Final = {"india": ("india", "apac", "anywhere")}


def _first_string(value: Any) -> str | None:
    if isinstance(value, list):
        return next((clean(item) for item in value if isinstance(item, str)), None)
    return clean(value)


class JobicyClient:
    provider = JobProvider.JOBICY

    def __init__(
        self,
        http_client: httpx.AsyncClient,
        *,
        max_response_bytes: int,
        max_description_chars: int,
        pause_seconds: float | None = None,
    ) -> None:
        self._http = http_client
        self._max_bytes = max_response_bytes
        self._max_chars = max_description_chars
        self._pause = DEFAULT_PAUSE_SECONDS if pause_seconds is None else pause_seconds

    async def fetch_jobs(self, board_token: str) -> list[FetchedJob]:
        """`board_token` is the region, e.g. "india"."""
        regions = _REGIONS.get(board_token)
        if regions is None:
            raise JobBoardError(f"Jobicy is not set up for '{board_token}'.")
        now = utc_now()
        jobs: dict[str, FetchedJob] = {}
        request_count = 0
        for region in regions:
            cursor: str | None = None
            for _ in range(MAX_PAGES_PER_REGION):
                if request_count:
                    await asyncio.sleep(self._pause)
                request_count += 1
                results, cursor = await self._page(region, cursor)
                for raw in results:
                    job = self._parse(raw, now)
                    if job is not None:
                        jobs.setdefault(job.external_id, job)
                if not cursor:
                    break
        logger.info("jobicy read", extra={"requests": request_count, "jobs": len(jobs)})
        return list(jobs.values())

    async def _page(self, region: str, cursor: str | None) -> tuple[list[Any], str | None]:
        params = {"count": RESULTS_PER_PAGE, "geo": region}
        if cursor:
            params["cursor"] = cursor
        payload = await get_json(
            self._http,
            f"{API_URL}?{urlencode(params)}",
            max_bytes=self._max_bytes,
            board_label=f"Jobicy region '{region}'",
        )
        if not isinstance(payload, dict) or not isinstance(payload.get("jobs"), list):
            raise JobBoardError("Jobicy returned an unexpected format.")
        next_cursor = payload.get("nextCursor") if payload.get("hasMore") else None
        results: list[Any] = payload["jobs"]
        return results, next_cursor if isinstance(next_cursor, str) and next_cursor else None

    def _parse(self, raw: Any, now: datetime) -> FetchedJob | None:
        if not isinstance(raw, dict):
            return None
        title = clean(raw.get("jobTitle"))
        company_name = clean(raw.get("companyName"))
        apply_url = raw.get("url")
        if not raw.get("id") or not title or not company_name or not is_web_url(apply_url):
            return None
        expires_at = parse_datetime(raw.get("expiryDate"))
        if expires_at is not None and expires_at <= now:
            return None  # Expired listings must not be shown.
        region = clean(raw.get("jobGeo")) or "Anywhere"
        return FetchedJob(
            external_id=str(raw["id"]),
            title=title,
            company_name=company_name,
            location=f"Remote ({region})",
            workplace=Workplace.REMOTE,
            employment_type=parse_employment_type(_first_string(raw.get("jobType"))),
            department=_first_string(raw.get("jobIndustry")),
            description=html_to_text(raw.get("jobDescription"), max_chars=self._max_chars),
            apply_url=str(apply_url),
            posted_at=parse_datetime(raw.get("pubDate")),
            source_updated_at=None,
            salary=self._salary(raw),
            expires_at=expires_at,
        )

    @staticmethod
    def _salary(raw: dict[str, Any]) -> SalaryRange | None:
        minimum = as_number_or_digits(raw.get("salaryMin"))
        maximum = as_number_or_digits(raw.get("salaryMax"))
        if minimum is None and maximum is None:
            return None
        return SalaryRange(
            minimum=minimum,
            maximum=maximum,
            currency=clean(raw.get("salaryCurrency"), max_chars=3),
            interval=clean(raw.get("salaryPeriod"), max_chars=20),
        )
