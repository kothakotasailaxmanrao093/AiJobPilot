"""SmartRecruiters Posting API: https://developers.smartrecruiters.com/docs/posting-api

GET https://api.smartrecruiters.com/v1/companies/{company}/postings?limit=100&offset=N
lists published postings 100 at a time, without their descriptions.
GET .../postings/{id} returns one posting with its full job ad. Public; no key.

Large employers list thousands of postings, so this client reads at most
`max_jobs` postings and fetches full descriptions only for the newest
`detail_limit` of them, a few at a time. The rest keep a short summary built
from the list (function, experience level), so they can still be matched.
"""

import asyncio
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

API_BASE_URL: Final = "https://api.smartrecruiters.com/v1/companies"
POSTING_PAGE_URL: Final = "https://jobs.smartrecruiters.com/{company}/{posting_id}"
PAGE_SIZE: Final = 100
DEFAULT_DETAIL_LIMIT: Final = 150
DETAIL_CONCURRENCY: Final = 4  # Polite: a few requests at a time, never a burst.
# The order the job-ad sections are shown in. The company blurb comes last: it
# says little about the role itself.
_SECTION_ORDER: Final = ("jobDescription", "qualifications", "additionalInformation",
                         "companyDescription")  # fmt: skip


def smartrecruiters_workplace(location: Any) -> Workplace:
    if not isinstance(location, dict):
        return Workplace.UNKNOWN
    if location.get("remote") is True:
        return Workplace.REMOTE
    if location.get("hybrid") is True:
        return Workplace.HYBRID
    return Workplace.UNKNOWN


def smartrecruiters_location(location: Any) -> str | None:
    if not isinstance(location, dict):
        return None
    full = clean(location.get("fullLocation"))
    if full:
        # "Tallinn, , Estonia" -> "Tallinn, Estonia"
        return ", ".join(part.strip() for part in full.split(",") if part.strip()) or None
    parts = [clean(location.get(key)) for key in ("city", "region", "country")]
    return ", ".join(part for part in parts if part) or None


def _label(value: Any) -> str | None:
    return clean(value.get("label")) if isinstance(value, dict) else None


class SmartRecruitersClient:
    provider = JobProvider.SMARTRECRUITERS

    def __init__(
        self,
        http_client: httpx.AsyncClient,
        *,
        max_response_bytes: int,
        max_description_chars: int,
        max_jobs: int = 1000,
        detail_limit: int = DEFAULT_DETAIL_LIMIT,
    ) -> None:
        self._http = http_client
        self._max_bytes = max_response_bytes
        self._max_chars = max_description_chars
        self._max_jobs = max_jobs
        self._detail_limit = detail_limit

    async def fetch_jobs(self, board_token: str) -> list[FetchedJob]:
        postings = await self._list_postings(board_token)
        # Newest first, so the full descriptions go to the jobs people see first.
        postings.sort(key=lambda raw: str(raw.get("releasedDate") or ""), reverse=True)
        semaphore = asyncio.Semaphore(DETAIL_CONCURRENCY)

        async def read(index: int, raw: dict[str, Any]) -> FetchedJob | None:
            detail = None
            if index < self._detail_limit:
                async with semaphore:
                    detail = await self._read_detail(board_token, str(raw["id"]))
            return self._parse(raw, detail, board_token)

        results = await asyncio.gather(*(read(i, raw) for i, raw in enumerate(postings)))
        return [job for job in results if job is not None]

    async def _list_postings(self, board_token: str) -> list[dict[str, Any]]:
        postings: list[dict[str, Any]] = []
        offset = 0
        while len(postings) < self._max_jobs:
            page = await get_json(
                self._http,
                f"{API_BASE_URL}/{board_token}/postings?limit={PAGE_SIZE}&offset={offset}",
                max_bytes=self._max_bytes,
                board_label=f"SmartRecruiters company '{board_token}'",
            )
            if not isinstance(page, dict) or not isinstance(page.get("content"), list):
                raise JobBoardError(
                    f"SmartRecruiters company '{board_token}' returned an unexpected format."
                )
            content = [raw for raw in page["content"] if isinstance(raw, dict) and raw.get("id")]
            postings.extend(content)
            offset += PAGE_SIZE
            total = page.get("totalFound")
            if not page["content"] or not isinstance(total, int) or offset >= total:
                break
        return postings[: self._max_jobs]

    async def _read_detail(self, board_token: str, posting_id: str) -> dict[str, Any] | None:
        """One posting's full ad. A failure here keeps the summary instead of
        failing the whole board."""
        try:
            detail = await get_json(
                self._http,
                f"{API_BASE_URL}/{board_token}/postings/{posting_id}",
                max_bytes=self._max_bytes,
                board_label=f"SmartRecruiters posting '{posting_id}'",
            )
        except JobBoardError:
            logger.info("smartrecruiters posting detail unavailable", extra={"board": board_token})
            return None
        return detail if isinstance(detail, dict) else None

    def _description(self, raw: dict[str, Any], detail: dict[str, Any] | None) -> str:
        sections = ((detail or {}).get("jobAd") or {}).get("sections") or {}
        parts: list[str] = []
        if isinstance(sections, dict):
            for key in _SECTION_ORDER:
                section = sections.get(key)
                if isinstance(section, dict):
                    body = html_to_text(section.get("text"), max_chars=self._max_chars)
                    if body:
                        heading = clean(section.get("title")) or ""
                        parts.append(f"{heading}\n{body}".strip())
        if not parts:
            summary = [
                f"{name}: {value}"
                for name, value in (
                    ("Function", _label(raw.get("function"))),
                    ("Experience level", _label(raw.get("experienceLevel"))),
                    ("Industry", _label(raw.get("industry"))),
                )
                if value
            ]
            parts.append("\n".join(summary))
        return "\n\n".join(part for part in parts if part)[: self._max_chars]

    def _parse(
        self, raw: dict[str, Any], detail: dict[str, Any] | None, board_token: str
    ) -> FetchedJob | None:
        title = clean(raw.get("name"))
        raw_company = raw.get("company")
        company: dict[str, Any] = raw_company if isinstance(raw_company, dict) else {}
        identifier = clean(company.get("identifier")) or board_token
        job_url = (detail or {}).get("postingUrl") or POSTING_PAGE_URL.format(
            company=identifier, posting_id=raw["id"]
        )
        if not title or not is_web_url(job_url):
            logger.info("skipping incomplete smartrecruiters posting", extra={"board": board_token})
            return None
        department = raw.get("department")
        return FetchedJob(
            external_id=str(raw["id"]),
            title=title,
            company_name=clean(company.get("name")) or board_token,
            location=smartrecruiters_location(raw.get("location")),
            workplace=smartrecruiters_workplace(raw.get("location")),
            employment_type=parse_employment_type(_label(raw.get("typeOfEmployment"))),
            department=_label(department) or _label(raw.get("function")),
            description=self._description(raw, detail),
            apply_url=str(job_url),
            posted_at=parse_datetime(raw.get("releasedDate")),
            source_updated_at=None,
        )
