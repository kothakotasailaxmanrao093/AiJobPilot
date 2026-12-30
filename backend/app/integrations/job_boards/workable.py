"""Workable's public jobs widget API (the one behind every Workable careers page).

GET https://apply.workable.com/api/v1/widget/accounts/{account}?details=true
returns the account's name and every published job in one response. Public; no key.
"""

import logging
from typing import Any, Final

import httpx

from app.integrations.job_boards.base import (
    FetchedJob,
    JobBoardError,
    JobProvider,
    Workplace,
    clean,
    get_json,
    is_web_url,
    parse_datetime,
    parse_employment_type,
)
from app.integrations.job_boards.html_text import html_to_text

logger = logging.getLogger(__name__)

API_BASE_URL: Final = "https://apply.workable.com/api/v1/widget/accounts"


def workable_location(raw: dict[str, Any]) -> str | None:
    """ "City, Region, Country" for the first visible location."""
    locations = [
        place
        for place in raw.get("locations") or []
        if isinstance(place, dict) and not place.get("hidden")
    ]
    place = locations[0] if locations else raw
    region = place.get("region") if locations else place.get("state")
    parts = [clean(place.get("city")), clean(region), clean(place.get("country"))]
    return ", ".join(part for part in parts if part)[:200] or None


class WorkableClient:
    provider = JobProvider.WORKABLE

    def __init__(
        self, http_client: httpx.AsyncClient, *, max_response_bytes: int, max_description_chars: int
    ) -> None:
        self._http = http_client
        self._max_bytes = max_response_bytes
        self._max_chars = max_description_chars

    async def fetch_jobs(self, board_token: str) -> list[FetchedJob]:
        payload = await get_json(
            self._http,
            f"{API_BASE_URL}/{board_token}?details=true",
            max_bytes=self._max_bytes,
            board_label=f"Workable account '{board_token}'",
        )
        if not isinstance(payload, dict) or not isinstance(payload.get("jobs"), list):
            raise JobBoardError(f"Workable account '{board_token}' returned an unexpected format.")
        company = clean(payload.get("name")) or board_token
        jobs: list[FetchedJob] = []
        for raw in payload["jobs"]:
            job = self._parse(raw, board_token, company)
            if job is not None:
                jobs.append(job)
        return jobs

    def _parse(self, raw: Any, board_token: str, company: str) -> FetchedJob | None:
        if not isinstance(raw, dict):
            return None
        title = clean(raw.get("title"))
        job_url = raw.get("url") or raw.get("shortlink") or raw.get("application_url")
        if not raw.get("shortcode") or not title or not is_web_url(job_url):
            logger.info("skipping incomplete workable job", extra={"board": board_token})
            return None
        return FetchedJob(
            external_id=str(raw["shortcode"]),
            title=title,
            company_name=company,
            location=workable_location(raw),
            # Workable only flags fully remote jobs; anything else is not guessed.
            workplace=Workplace.REMOTE if raw.get("telecommuting") is True else Workplace.UNKNOWN,
            employment_type=parse_employment_type(raw.get("employment_type")),
            department=clean(raw.get("department")),
            description=html_to_text(raw.get("description"), max_chars=self._max_chars),
            apply_url=str(job_url),
            posted_at=parse_datetime(raw.get("published_on"))
            or parse_datetime(raw.get("created_at")),
            source_updated_at=None,
        )
