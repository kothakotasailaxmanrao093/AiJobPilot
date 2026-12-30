"""Recruitee Careers Site API: https://docs.recruitee.com/reference/offers

GET https://{company}.recruitee.com/api/offers/ returns every published offer
in one response. Public; no key. The company name is part of the host name,
which is why Recruitee board names are limited to letters, digits and hyphens.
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
    is_valid_board_token,
    is_web_url,
    parse_datetime,
    parse_employment_type,
)
from app.integrations.job_boards.html_text import html_to_text

logger = logging.getLogger(__name__)

API_URL_TEMPLATE: Final = "https://{token}.recruitee.com/api/offers/"


def recruitee_workplace(raw: dict[str, Any]) -> Workplace:
    if raw.get("remote") is True:
        return Workplace.REMOTE
    if raw.get("hybrid") is True:
        return Workplace.HYBRID
    if raw.get("on_site") is True:
        return Workplace.ONSITE
    return Workplace.UNKNOWN


def recruitee_salary(raw: Any) -> SalaryRange | None:
    if not isinstance(raw, dict):
        return None
    minimum, maximum = _amount(raw.get("min")), _amount(raw.get("max"))
    if minimum is None and maximum is None:
        return None
    return SalaryRange(
        minimum=minimum,
        maximum=maximum,
        currency=(clean(raw.get("currency"), 3) or "").upper() or None,
        interval=clean(raw.get("period"), 40),  # e.g. "year", "month"
    )


def _amount(value: Any) -> float | None:
    """Recruitee sometimes sends amounts as strings ("50000")."""
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            return None
    return as_number(value)


class RecruiteeClient:
    provider = JobProvider.RECRUITEE

    def __init__(
        self, http_client: httpx.AsyncClient, *, max_response_bytes: int, max_description_chars: int
    ) -> None:
        self._http = http_client
        self._max_bytes = max_response_bytes
        self._max_chars = max_description_chars

    async def fetch_jobs(self, board_token: str) -> list[FetchedJob]:
        # Checked again here because the token becomes a host name.
        if not is_valid_board_token(board_token, JobProvider.RECRUITEE):
            raise JobBoardError(f"'{board_token}' is not a valid Recruitee company name.")
        payload = await get_json(
            self._http,
            API_URL_TEMPLATE.format(token=board_token),
            max_bytes=self._max_bytes,
            board_label=f"Recruitee company '{board_token}'",
        )
        if not isinstance(payload, dict) or not isinstance(payload.get("offers"), list):
            raise JobBoardError(f"Recruitee company '{board_token}' returned an unexpected format.")
        jobs: list[FetchedJob] = []
        for raw in payload["offers"]:
            job = self._parse(raw, board_token)
            if job is not None:
                jobs.append(job)
        return jobs

    def _description(self, raw: dict[str, Any]) -> str:
        parts = [
            html_to_text(raw.get("description"), max_chars=self._max_chars),
            html_to_text(raw.get("requirements"), max_chars=self._max_chars),
        ]
        return "\n\n".join(part for part in parts if part)[: self._max_chars]

    def _parse(self, raw: Any, board_token: str) -> FetchedJob | None:
        if not isinstance(raw, dict):
            return None
        title = clean(raw.get("title"))
        job_url = raw.get("careers_url") or raw.get("careers_apply_url")
        if not raw.get("id") or not title or not is_web_url(job_url):
            logger.info("skipping incomplete recruitee offer", extra={"board": board_token})
            return None
        return FetchedJob(
            external_id=str(raw["id"]),
            title=title,
            company_name=clean(raw.get("company_name")) or board_token,
            location=clean(raw.get("location")),
            workplace=recruitee_workplace(raw),
            employment_type=parse_employment_type(raw.get("employment_type_code")),
            department=clean(raw.get("department")),
            description=self._description(raw),
            apply_url=str(job_url),
            posted_at=parse_datetime(raw.get("published_at")),
            source_updated_at=parse_datetime(raw.get("updated_at")),
            salary=recruitee_salary(raw.get("salary")),
        )
