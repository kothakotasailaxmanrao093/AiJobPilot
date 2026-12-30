"""Greenhouse Job Board API: https://developers.greenhouse.io/job-board.html

GET https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs?content=true
returns every published job on the board in one response. Public; no key.
"""

import logging
from typing import Any, Final

import httpx

from app.integrations.job_boards.base import (
    FetchedJob,
    JobBoardError,
    JobProvider,
    Workplace,
    get_json,
    is_web_url,
    parse_datetime,
)
from app.integrations.job_boards.html_text import unescape_then_text

logger = logging.getLogger(__name__)

API_BASE_URL: Final = "https://boards-api.greenhouse.io/v1/boards"


def infer_workplace(location: str | None) -> Workplace:
    """Greenhouse has no workplace field; only say what the location text says."""
    lowered = (location or "").lower()
    if "hybrid" in lowered:
        return Workplace.HYBRID
    if "remote" in lowered:
        return Workplace.REMOTE
    return Workplace.UNKNOWN


class GreenhouseClient:
    provider = JobProvider.GREENHOUSE

    def __init__(
        self, http_client: httpx.AsyncClient, *, max_response_bytes: int, max_description_chars: int
    ) -> None:
        self._http = http_client
        self._max_bytes = max_response_bytes
        self._max_chars = max_description_chars

    async def fetch_jobs(self, board_token: str) -> list[FetchedJob]:
        payload = await get_json(
            self._http,
            f"{API_BASE_URL}/{board_token}/jobs?content=true",
            max_bytes=self._max_bytes,
            board_label=f"Greenhouse board '{board_token}'",
        )
        if not isinstance(payload, dict) or not isinstance(payload.get("jobs"), list):
            raise JobBoardError(f"Greenhouse board '{board_token}' returned an unexpected format.")
        jobs: list[FetchedJob] = []
        for raw in payload["jobs"]:
            job = self._parse(raw, board_token)
            if job is not None:
                jobs.append(job)
        return jobs

    def _parse(self, raw: Any, board_token: str) -> FetchedJob | None:
        if not isinstance(raw, dict):
            return None
        title = str(raw.get("title") or "").strip()
        apply_url = raw.get("absolute_url")
        if not raw.get("id") or not title or not is_web_url(apply_url):
            logger.info("skipping incomplete greenhouse job", extra={"board": board_token})
            return None
        location = (
            (raw.get("location") or {}).get("name")
            if isinstance(raw.get("location"), dict)
            else None
        )
        departments = raw.get("departments") or []
        department = (
            departments[0].get("name") if departments and isinstance(departments[0], dict) else None
        )
        return FetchedJob(
            external_id=str(raw["id"]),
            title=title[:200],
            company_name=str(raw.get("company_name") or board_token).strip()[:200],
            location=(location or "").strip()[:200] or None,
            workplace=infer_workplace(location),
            employment_type=None,  # Not published by the Greenhouse board API.
            department=(department or "").strip()[:200] or None,
            description=unescape_then_text(raw.get("content"), max_chars=self._max_chars),
            apply_url=str(apply_url),
            posted_at=parse_datetime(raw.get("first_published"))
            or parse_datetime(raw.get("updated_at")),
            source_updated_at=parse_datetime(raw.get("updated_at")),
        )
