"""The contract every job-board client fulfils, and its shared HTTP helper.

Only official, public, unauthenticated job-board APIs are used (Greenhouse Job
Board API, Lever Postings API, Ashby Posting API, Workable widget API,
SmartRecruiters Posting API, Recruitee Careers Site API). Each provider
publishes these for exactly this purpose: listing a company's open jobs on
other sites. No scraping, no logins, no CAPTCHA handling.
"""

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Any, Final, Protocol

import httpx

if TYPE_CHECKING:
    from app.core.config import Settings

# Board tokens are company slugs such as "gitlab". Restricting the characters
# means a token can never change which host or path is requested.
BOARD_TOKEN_PATTERN: Final = re.compile(r"^[a-z0-9][a-z0-9._-]{0,99}$")
# Recruitee tokens become part of a host name ({token}.recruitee.com), so only
# letters, digits and inner hyphens are allowed (a DNS label).
HOST_LABEL_PATTERN: Final = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
USER_AGENT: Final = "JobPilotAI/1.0 (job board reader)"


class JobProvider(StrEnum):
    GREENHOUSE = "GREENHOUSE"
    LEVER = "LEVER"
    ASHBY = "ASHBY"
    WORKABLE = "WORKABLE"
    SMARTRECRUITERS = "SMARTRECRUITERS"
    RECRUITEE = "RECRUITEE"
    # Job feeds rather than one company's board: jobs from many companies.
    ADZUNA = "ADZUNA"  # Search engine; needs a free key.
    HIMALAYAS = "HIMALAYAS"  # Remote jobs; search API, no key.
    JOBICY = "JOBICY"  # Remote jobs; feed API, no key.


# Feeds list jobs from many companies, so each job keeps its own company name,
# and a job missing from one day's results is not necessarily closed.
FEED_PROVIDERS: Final = frozenset({JobProvider.ADZUNA, JobProvider.HIMALAYAS, JobProvider.JOBICY})
# Feeds that are searched with users' desired titles (from Job preferences).
SEARCH_PROVIDERS: Final = frozenset({JobProvider.ADZUNA, JobProvider.HIMALAYAS})

# Regions the no-key remote feeds are read for (the board token of their source).
REMOTE_FEED_REGIONS: Final = frozenset({"india"})

# Adzuna's country sites (the board token of an Adzuna source), with their web domain.
ADZUNA_COUNTRIES: Final = {
    "in": "adzuna.in", "gb": "adzuna.co.uk", "us": "adzuna.com", "au": "adzuna.com.au",
    "ca": "adzuna.ca", "de": "adzuna.de", "fr": "adzuna.fr", "nl": "adzuna.nl",
    "sg": "adzuna.sg", "nz": "adzuna.co.nz", "za": "adzuna.co.za", "it": "adzuna.it",
    "es": "adzuna.es", "pl": "adzuna.pl", "at": "adzuna.at", "be": "adzuna.be",
    "br": "adzuna.com.br", "ch": "adzuna.ch", "mx": "adzuna.com.mx",
}  # fmt: skip


@dataclass(frozen=True, slots=True)
class SearchQuery:
    """One search for a search provider: what (job title) and where (location)."""

    what: str
    where: str | None = None


# The public careers page of a board, shown to admins so they can check it.
_BOARD_PAGE_URLS: Final = {
    JobProvider.GREENHOUSE: "https://job-boards.greenhouse.io/{token}",
    JobProvider.LEVER: "https://jobs.lever.co/{token}",
    JobProvider.ASHBY: "https://jobs.ashbyhq.com/{token}",
    JobProvider.WORKABLE: "https://apply.workable.com/{token}/",
    JobProvider.SMARTRECRUITERS: "https://careers.smartrecruiters.com/{token}",
    JobProvider.RECRUITEE: "https://{token}.recruitee.com",
}


def board_page_url(provider: JobProvider, board_token: str) -> str:
    if provider is JobProvider.ADZUNA:
        return f"https://www.{ADZUNA_COUNTRIES.get(board_token, 'adzuna.com')}"
    if provider is JobProvider.HIMALAYAS:
        return "https://himalayas.app/jobs"
    if provider is JobProvider.JOBICY:
        return "https://jobicy.com/jobs"
    return _BOARD_PAGE_URLS[provider].format(token=board_token)


class Workplace(StrEnum):
    REMOTE = "REMOTE"
    HYBRID = "HYBRID"
    ONSITE = "ONSITE"
    UNKNOWN = "UNKNOWN"  # The source did not say; never guessed as on-site.


class EmploymentType(StrEnum):
    FULL_TIME = "FULL_TIME"
    PART_TIME = "PART_TIME"
    CONTRACT = "CONTRACT"
    INTERNSHIP = "INTERNSHIP"


@dataclass(frozen=True, slots=True)
class SalaryRange:
    minimum: float | None
    maximum: float | None
    currency: str | None
    interval: str | None  # As published, e.g. "per-year-salary".


@dataclass(frozen=True, slots=True)
class FetchedJob:
    """One job as read from a board, already converted to plain text."""

    external_id: str
    title: str
    company_name: str
    location: str | None
    workplace: Workplace
    employment_type: EmploymentType | None
    department: str | None
    description: str
    apply_url: str
    posted_at: datetime | None
    source_updated_at: datetime | None
    salary: SalaryRange | None = None
    # When the source says the listing ends; the job is closed then.
    expires_at: datetime | None = None
    extra: dict[str, Any] = field(default_factory=dict)


class JobBoardError(Exception):
    """The board could not be read. The message is safe to show an admin."""


class BoardNotFoundError(JobBoardError):
    pass


class JobBoardClient(Protocol):
    provider: JobProvider

    async def fetch_jobs(self, board_token: str) -> list[FetchedJob]: ...


def create_http_client(settings: "Settings") -> httpx.AsyncClient:
    """One shared client (connection reuse) for all outbound job-board requests."""
    return httpx.AsyncClient(
        timeout=httpx.Timeout(settings.job_board_timeout_seconds, connect=10),
        headers={"User-Agent": USER_AGENT},
        follow_redirects=False,
    )


def is_valid_board_token(token: str, provider: JobProvider | None = None) -> bool:
    if provider is JobProvider.RECRUITEE:
        return bool(HOST_LABEL_PATTERN.fullmatch(token))
    if provider is JobProvider.ADZUNA:
        return token in ADZUNA_COUNTRIES
    if provider in (JobProvider.HIMALAYAS, JobProvider.JOBICY):
        return token in REMOTE_FEED_REGIONS
    return bool(BOARD_TOKEN_PATTERN.fullmatch(token))


def is_web_url(url: str | None) -> bool:
    return bool(url) and str(url).lower().startswith(("https://", "http://"))


async def get_json(
    http_client: httpx.AsyncClient, url: str, *, max_bytes: int, board_label: str
) -> Any:
    """GET a JSON document, refusing bodies larger than `max_bytes`."""
    try:
        async with http_client.stream(
            "GET", url, headers={"Accept": "application/json"}
        ) as response:
            if response.status_code == httpx.codes.NOT_FOUND:
                raise BoardNotFoundError(f"No public job board was found for {board_label}.")
            if response.status_code != httpx.codes.OK:
                raise JobBoardError(
                    f"The job board for {board_label} answered with HTTP {response.status_code}."
                )
            chunks: list[bytes] = []
            received = 0
            async for chunk in response.aiter_bytes():
                received += len(chunk)
                if received > max_bytes:
                    raise JobBoardError(f"The job board for {board_label} returned too much data.")
                chunks.append(chunk)
    except httpx.TimeoutException as exc:
        raise JobBoardError(f"The job board for {board_label} did not answer in time.") from exc
    except httpx.HTTPError as exc:
        raise JobBoardError(f"The job board for {board_label} could not be reached.") from exc
    try:
        return httpx.Response(200, content=b"".join(chunks)).json()
    except ValueError as exc:
        raise JobBoardError(f"The job board for {board_label} returned unreadable data.") from exc


def parse_datetime(value: Any) -> datetime | None:
    """Reads the date formats the boards use ("2026-12-15T10:26:39Z",
    "2026-12-15 10:26:39 UTC", "2026-12-15"); a time without a zone is UTC."""
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip().removesuffix(" UTC")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def parse_unix_seconds(value: Any) -> datetime | None:
    """A Unix timestamp in seconds, given as a number or as digits in a string."""
    if isinstance(value, str) and value.strip().isdigit():
        value = int(value.strip())
    if not isinstance(value, int | float) or isinstance(value, bool) or value <= 0:
        return None
    return datetime.fromtimestamp(value, tz=UTC)


def as_number_or_digits(value: Any) -> float | None:
    """Like `as_number`, but also reads numbers sent as text ("120000", "95000.5")."""
    if isinstance(value, str):
        try:
            value = float(value.strip())
        except ValueError:
            return None
        return value if value > 0 else None
    number = as_number(value)
    return number if number else None


def as_number(value: Any) -> float | None:
    return float(value) if isinstance(value, int | float) and not isinstance(value, bool) else None


def parse_employment_type(label: str | None) -> EmploymentType | None:
    """Maps a board's free-text type ("Full-time", "FullTime", "fulltime_permanent",
    "Fixed-Term", "Internship") to ours; anything else stays unknown."""
    lowered = (label or "").lower()
    if "intern" in lowered:
        return EmploymentType.INTERNSHIP
    if "part" in lowered:
        return EmploymentType.PART_TIME
    if any(word in lowered for word in ("contract", "fixed", "temporary", "temp", "freelance")):
        return EmploymentType.CONTRACT
    if "full" in lowered or "permanent" in lowered:
        return EmploymentType.FULL_TIME
    return None


def clean(value: Any, max_chars: int = 200) -> str | None:
    """A trimmed, length-capped string, or None for empty or non-text values."""
    if not isinstance(value, str | int | float) or isinstance(value, bool):
        return None
    return str(value).strip()[:max_chars] or None
