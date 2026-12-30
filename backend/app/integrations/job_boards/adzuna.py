"""Adzuna job search API: https://developer.adzuna.com/

GET https://api.adzuna.com/v1/api/jobs/{country}/search/{page}?app_id=…&app_key=…
&what=…&where=…&results_per_page=50 returns jobs from many companies and job
sites that Adzuna collects under agreement. Needs a free key (ADZUNA_APP_ID,
ADZUNA_APP_KEY). Adzuna only gives a short description snippet; the full
posting is on the page `redirect_url` leads to, which is also where the user
applies.

Unlike a company job board, a search returns whatever matches the query, so
the searches come from users' job preferences (desired titles and locations).
The key is sent as a query parameter, so request URLs are never logged.

Note: this machine could not reach adzuna.com when this was written (the
network blocked it), so the field names follow Adzuna's published format and
are tested against a fake; check the first live sync on the deployed API.
"""

import asyncio
import logging
from typing import Any, Final
from urllib.parse import urlencode

import httpx

from app.integrations.job_boards.base import (
    EmploymentType,
    FetchedJob,
    JobBoardError,
    JobProvider,
    SalaryRange,
    SearchQuery,
    Workplace,
    as_number,
    clean,
    get_json,
    is_web_url,
    parse_datetime,
)
from app.integrations.job_boards.html_text import html_to_text

logger = logging.getLogger(__name__)

API_BASE_URL: Final = "https://api.adzuna.com/v1/api/jobs"
RESULTS_PER_PAGE: Final = 50  # Adzuna's maximum.
MAX_DAYS_OLD: Final = 30
# Adzuna's free plan allows a limited number of calls a minute; stay well under.
DEFAULT_PAUSE_SECONDS: Final = 3.0
_CURRENCIES: Final = {
    "in": "INR", "gb": "GBP", "us": "USD", "au": "AUD", "ca": "CAD", "sg": "SGD", "nz": "NZD",
    "za": "ZAR", "br": "BRL", "mx": "MXN", "ch": "CHF", "pl": "PLN",
}  # fmt: skip
_EURO_COUNTRIES: Final = frozenset({"de", "fr", "nl", "it", "es", "at", "be"})


def adzuna_employment_type(raw: dict[str, Any]) -> EmploymentType | None:
    if str(raw.get("contract_type") or "").lower() == "contract":
        return EmploymentType.CONTRACT
    contract_time = str(raw.get("contract_time") or "").lower()
    if contract_time == "part_time":
        return EmploymentType.PART_TIME
    if contract_time == "full_time":
        return EmploymentType.FULL_TIME
    return None


def adzuna_salary(raw: dict[str, Any], country: str) -> SalaryRange | None:
    """Only salaries the employer published: Adzuna's own estimates are left out."""
    if str(raw.get("salary_is_predicted") or "0") not in ("0", "False", "false"):
        return None
    minimum, maximum = as_number(raw.get("salary_min")), as_number(raw.get("salary_max"))
    if minimum is None and maximum is None:
        return None
    currency = "EUR" if country in _EURO_COUNTRIES else _CURRENCIES.get(country)
    return SalaryRange(minimum=minimum, maximum=maximum, currency=currency, interval="year")


def _object(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _workplace(*texts: str | None) -> Workplace:
    lowered = " ".join(text or "" for text in texts).lower()
    if "hybrid" in lowered:
        return Workplace.HYBRID
    if "remote" in lowered or "work from home" in lowered:
        return Workplace.REMOTE
    return Workplace.UNKNOWN


class AdzunaClient:
    provider = JobProvider.ADZUNA

    def __init__(
        self,
        http_client: httpx.AsyncClient,
        *,
        max_response_bytes: int,
        max_description_chars: int,
        app_id: str,
        app_key: str,
        searches: list[SearchQuery],
        pages_per_search: int = 1,
        pause_seconds: float | None = None,
    ) -> None:
        self._http = http_client
        self._max_bytes = max_response_bytes
        self._max_chars = max_description_chars
        self._app_id = app_id
        self._app_key = app_key
        self._searches = searches
        self._pages = pages_per_search
        self._pause = DEFAULT_PAUSE_SECONDS if pause_seconds is None else pause_seconds

    async def fetch_jobs(self, board_token: str) -> list[FetchedJob]:
        """`board_token` is the country, e.g. "in" for India."""
        if not (self._app_id and self._app_key):
            raise JobBoardError(
                "Adzuna is not set up: add ADZUNA_APP_ID and ADZUNA_APP_KEY to the API settings."
            )
        jobs: dict[str, FetchedJob] = {}
        request_count = 0
        for search in self._searches:
            for page in range(1, self._pages + 1):
                if request_count:
                    await asyncio.sleep(self._pause)
                request_count += 1
                results = await self._search(board_token, search, page)
                for raw in results:
                    job = self._parse(raw, board_token)
                    if job is not None:
                        jobs.setdefault(job.external_id, job)
                if len(results) < RESULTS_PER_PAGE:
                    break  # No more pages for this search.
        logger.info("adzuna searched", extra={"searches": request_count, "jobs": len(jobs)})
        return list(jobs.values())

    async def _search(self, country: str, search: SearchQuery, page: int) -> list[Any]:
        params = {
            "app_id": self._app_id,
            "app_key": self._app_key,
            "results_per_page": RESULTS_PER_PAGE,
            "what": search.what,
            "max_days_old": MAX_DAYS_OLD,
            "sort_by": "date",
            "content-type": "application/json",
        }
        if search.where:
            params["where"] = search.where
        payload = await get_json(
            self._http,
            f"{API_BASE_URL}/{country}/search/{page}?{urlencode(params)}",
            max_bytes=self._max_bytes,
            board_label=f"Adzuna search '{search.what}'",
        )
        if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
            raise JobBoardError("Adzuna returned an unexpected format.")
        results: list[Any] = payload["results"]
        return results

    def _parse(self, raw: Any, country: str) -> FetchedJob | None:
        if not isinstance(raw, dict):
            return None
        title = clean(html_to_text(raw.get("title"), max_chars=200))
        job_url = raw.get("redirect_url")
        company = _object(raw.get("company"))
        company_name = clean(company.get("display_name"))
        if not raw.get("id") or not title or not company_name or not is_web_url(job_url):
            return None  # Adzuna lists some jobs without a company; they cannot be matched.
        location = _object(raw.get("location"))
        place = clean(location.get("display_name"))
        description = html_to_text(raw.get("description"), max_chars=self._max_chars)
        category = _object(raw.get("category"))
        return FetchedJob(
            external_id=str(raw["id"]),
            title=title,
            company_name=company_name,
            location=place,
            workplace=_workplace(title, place),
            employment_type=adzuna_employment_type(raw),
            department=clean(category.get("label")),
            description=description,
            apply_url=str(job_url),
            posted_at=parse_datetime(raw.get("created")),
            source_updated_at=None,
            salary=adzuna_salary(raw, country),
        )
