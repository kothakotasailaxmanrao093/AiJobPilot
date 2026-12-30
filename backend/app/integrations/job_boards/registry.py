"""Builds the right client for a provider."""

import httpx

from app.core.config import Settings
from app.integrations.job_boards.adzuna import AdzunaClient
from app.integrations.job_boards.ashby import AshbyClient
from app.integrations.job_boards.base import JobBoardClient, JobProvider, SearchQuery
from app.integrations.job_boards.greenhouse import GreenhouseClient
from app.integrations.job_boards.himalayas import HimalayasClient
from app.integrations.job_boards.jobicy import JobicyClient
from app.integrations.job_boards.lever import LeverClient
from app.integrations.job_boards.recruitee import RecruiteeClient
from app.integrations.job_boards.smartrecruiters import SmartRecruitersClient
from app.integrations.job_boards.workable import WorkableClient


def create_job_board_client(
    provider: JobProvider,
    http_client: httpx.AsyncClient,
    settings: Settings,
    *,
    searches: list[SearchQuery] | None = None,
) -> JobBoardClient:
    options = {
        "max_response_bytes": settings.job_board_max_response_bytes,
        "max_description_chars": settings.job_description_max_chars,
    }
    match provider:
        case JobProvider.GREENHOUSE:
            return GreenhouseClient(http_client, **options)
        case JobProvider.LEVER:
            return LeverClient(http_client, **options)
        case JobProvider.ASHBY:
            return AshbyClient(http_client, **options)
        case JobProvider.WORKABLE:
            return WorkableClient(http_client, **options)
        case JobProvider.SMARTRECRUITERS:
            return SmartRecruitersClient(
                http_client, max_jobs=settings.job_source_max_jobs, **options
            )
        case JobProvider.RECRUITEE:
            return RecruiteeClient(http_client, **options)
        case JobProvider.ADZUNA:
            return AdzunaClient(
                http_client,
                app_id=settings.adzuna_app_id,
                app_key=settings.adzuna_app_key,
                searches=searches or [],
                pages_per_search=settings.adzuna_pages_per_search,
                **options,
            )
        case JobProvider.HIMALAYAS:
            return HimalayasClient(http_client, searches=searches or [], **options)
        case JobProvider.JOBICY:
            return JobicyClient(http_client, **options)
