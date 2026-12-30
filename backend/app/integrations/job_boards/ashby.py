"""Ashby Posting API: https://developers.ashbyhq.com/docs/public-job-posting-api

GET https://api.ashbyhq.com/posting-api/job-board/{board}?includeCompensation=true
returns every listed job on the board in one response. Public; no key.
"""

import logging
from typing import Any, Final

import httpx

from app.integrations.job_boards.base import (
    FetchedJob,
    JobBoardError,
    JobProvider,
    SalaryRange,
    Workplace,
    as_number,
    clean,
    get_json,
    is_web_url,
    parse_datetime,
    parse_employment_type,
)
from app.integrations.job_boards.html_text import html_to_text

logger = logging.getLogger(__name__)

API_BASE_URL: Final = "https://api.ashbyhq.com/posting-api/job-board"

_WORKPLACES: Final = {
    "remote": Workplace.REMOTE,
    "hybrid": Workplace.HYBRID,
    "onsite": Workplace.ONSITE,
}


def ashby_salary(compensation: Any) -> SalaryRange | None:
    """The first base-salary component Ashby publishes (equity and bonus are skipped)."""
    if not isinstance(compensation, dict):
        return None
    components: list[Any] = list(compensation.get("summaryComponents") or [])
    for tier in compensation.get("compensationTiers") or []:
        if isinstance(tier, dict):
            components.extend(tier.get("components") or [])
    for component in components:
        if not isinstance(component, dict) or component.get("compensationType") != "Salary":
            continue
        minimum = as_number(component.get("minValue"))
        maximum = as_number(component.get("maxValue"))
        if minimum is None and maximum is None:
            continue
        return SalaryRange(
            minimum=minimum,
            maximum=maximum,
            currency=(clean(component.get("currencyCode"), 3) or "").upper() or None,
            interval=clean(component.get("interval"), 40),  # e.g. "1 YEAR"
        )
    return None


class AshbyClient:
    provider = JobProvider.ASHBY

    def __init__(
        self, http_client: httpx.AsyncClient, *, max_response_bytes: int, max_description_chars: int
    ) -> None:
        self._http = http_client
        self._max_bytes = max_response_bytes
        self._max_chars = max_description_chars

    async def fetch_jobs(self, board_token: str) -> list[FetchedJob]:
        payload = await get_json(
            self._http,
            f"{API_BASE_URL}/{board_token}?includeCompensation=true",
            max_bytes=self._max_bytes,
            board_label=f"Ashby board '{board_token}'",
        )
        if not isinstance(payload, dict) or not isinstance(payload.get("jobs"), list):
            raise JobBoardError(f"Ashby board '{board_token}' returned an unexpected format.")
        jobs: list[FetchedJob] = []
        for raw in payload["jobs"]:
            job = self._parse(raw, board_token)
            if job is not None:
                jobs.append(job)
        return jobs

    def _parse(self, raw: Any, board_token: str) -> FetchedJob | None:
        if not isinstance(raw, dict) or raw.get("isListed") is False:
            return None  # Unlisted jobs are only reachable by direct link; respect that.
        title = clean(raw.get("title"))
        job_url = raw.get("jobUrl") or raw.get("applyUrl")
        if not raw.get("id") or not title or not is_web_url(job_url):
            logger.info("skipping incomplete ashby job", extra={"board": board_token})
            return None
        workplace = _WORKPLACES.get(
            str(raw.get("workplaceType") or "").lower().replace("-", ""), Workplace.UNKNOWN
        )
        if workplace is Workplace.UNKNOWN and raw.get("isRemote") is True:
            workplace = Workplace.REMOTE
        description = clean(raw.get("descriptionPlain"), self._max_chars) or html_to_text(
            raw.get("descriptionHtml"), max_chars=self._max_chars
        )
        published = parse_datetime(raw.get("publishedAt"))
        return FetchedJob(
            external_id=str(raw["id"]),
            title=title,
            company_name=board_token,  # The posting API has no display name.
            location=clean(raw.get("location")),
            workplace=workplace,
            employment_type=parse_employment_type(raw.get("employmentType")),
            department=clean(raw.get("department")) or clean(raw.get("team")),
            description=description,
            apply_url=str(job_url),
            posted_at=published,
            source_updated_at=published,
            salary=ashby_salary(raw.get("compensation")),
        )
