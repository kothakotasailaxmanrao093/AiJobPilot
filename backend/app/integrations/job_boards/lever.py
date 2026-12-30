"""Lever Postings API: https://github.com/lever/postings-api

GET https://api.lever.co/v0/postings/{company}?mode=json returns every
published posting in one response. Public; no key.
"""

import logging
from datetime import UTC, datetime
from typing import Any, Final

import httpx

from app.integrations.job_boards.base import (
    FetchedJob,
    JobBoardError,
    JobProvider,
    SalaryRange,
    Workplace,
    as_number,
    get_json,
    is_web_url,
    parse_employment_type,
)
from app.integrations.job_boards.html_text import html_to_text

logger = logging.getLogger(__name__)

API_BASE_URL: Final = "https://api.lever.co/v0/postings"

_WORKPLACES: Final = {
    "remote": Workplace.REMOTE,
    "hybrid": Workplace.HYBRID,
    "onsite": Workplace.ONSITE,
    "on-site": Workplace.ONSITE,
}


class LeverClient:
    provider = JobProvider.LEVER

    def __init__(
        self, http_client: httpx.AsyncClient, *, max_response_bytes: int, max_description_chars: int
    ) -> None:
        self._http = http_client
        self._max_bytes = max_response_bytes
        self._max_chars = max_description_chars

    async def fetch_jobs(self, board_token: str) -> list[FetchedJob]:
        payload = await get_json(
            self._http,
            f"{API_BASE_URL}/{board_token}?mode=json",
            max_bytes=self._max_bytes,
            board_label=f"Lever board '{board_token}'",
        )
        if not isinstance(payload, list):
            raise JobBoardError(f"Lever board '{board_token}' returned an unexpected format.")
        jobs: list[FetchedJob] = []
        for raw in payload:
            job = self._parse(raw, board_token)
            if job is not None:
                jobs.append(job)
        return jobs

    def _description(self, raw: dict[str, Any]) -> str:
        parts = [html_to_text(raw.get("description"), max_chars=self._max_chars)]
        for section in raw.get("lists") or []:
            if isinstance(section, dict):
                heading = str(section.get("text") or "").strip()
                body = html_to_text(
                    f"<ul>{section.get('content') or ''}</ul>", max_chars=self._max_chars
                )
                parts.append(f"{heading}\n{body}".strip())
        parts.append(html_to_text(raw.get("additional"), max_chars=self._max_chars))
        return "\n\n".join(part for part in parts if part)[: self._max_chars]

    def _parse(self, raw: Any, board_token: str) -> FetchedJob | None:
        if not isinstance(raw, dict):
            return None
        title = str(raw.get("text") or "").strip()
        apply_url = raw.get("hostedUrl") or raw.get("applyUrl")
        if not raw.get("id") or not title or not is_web_url(apply_url):
            logger.info("skipping incomplete lever posting", extra={"board": board_token})
            return None
        raw_categories = raw.get("categories")
        categories: dict[str, Any] = raw_categories if isinstance(raw_categories, dict) else {}
        created_ms = raw.get("createdAt")
        posted_at = (
            datetime.fromtimestamp(created_ms / 1000, tz=UTC)
            if isinstance(created_ms, int | float)
            else None
        )
        salary_raw = raw.get("salaryRange")
        salary = None
        if isinstance(salary_raw, dict) and (salary_raw.get("min") or salary_raw.get("max")):
            salary = SalaryRange(
                minimum=as_number(salary_raw.get("min")),
                maximum=as_number(salary_raw.get("max")),
                currency=str(salary_raw.get("currency") or "")[:3].upper() or None,
                interval=str(salary_raw.get("interval") or "")[:40] or None,
            )
        location = str(categories.get("location") or "").strip()
        return FetchedJob(
            external_id=str(raw["id"]),
            title=title[:200],
            # The public API does not include the company's display name.
            company_name=board_token,
            location=location[:200] or None,
            workplace=_WORKPLACES.get(
                str(raw.get("workplaceType") or "").lower(), Workplace.UNKNOWN
            ),
            employment_type=parse_employment_type(categories.get("commitment")),
            department=str(categories.get("team") or categories.get("department") or "").strip()[
                :200
            ]
            or None,
            description=self._description(raw),
            apply_url=str(apply_url),
            posted_at=posted_at,
            source_updated_at=None,
            salary=salary,
        )
