"""Browsing discovered jobs: /api/v1/jobs. Any signed-in user.

Jobs from company job boards are shared (the same listing for everyone); a
user's preferences only filter what they see. Jobs a user added by link are
private to that user.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.api.dependencies import CurrentUser, get_job_search_service, get_manual_job_service
from app.common.schemas import Page, PageQuery, parse_object_id
from app.integrations.job_boards.base import EmploymentType, Workplace
from app.modules.jobs.manual_jobs import ManualJobService
from app.modules.jobs.schemas import AddManualJobRequest, JobDetailResponse, JobSummaryResponse
from app.modules.jobs.service import JobSearchService

router = APIRouter(prefix="/jobs", tags=["jobs"])

JobSearch = Annotated[JobSearchService, Depends(get_job_search_service)]
ManualJobs = Annotated[ManualJobService, Depends(get_manual_job_service)]


@router.get("", response_model=Page[JobSummaryResponse])
async def search_jobs(
    current_user: CurrentUser,
    job_search: JobSearch,
    paging: Annotated[PageQuery, Depends()],
    q: Annotated[str | None, Query(max_length=100, description="Title, company or team")] = None,
    location: Annotated[str | None, Query(max_length=100)] = None,
    workplace: Workplace | None = None,
    employment_type: EmploymentType | None = None,
    posted_within_days: Annotated[int | None, Query(ge=1, le=365)] = None,
    hide_excluded_companies: bool = True,
    added_by_me: Annotated[bool, Query(description="Only the jobs you added by link")] = False,
) -> Page[JobSummaryResponse]:
    jobs, total = await job_search.search(
        current_user.id,
        text=q,
        location=location,
        workplace=workplace,
        employment_type=employment_type,
        posted_within_days=posted_within_days,
        hide_excluded_companies=hide_excluded_companies,
        added_by_me=added_by_me,
        skip=paging.skip,
        limit=paging.page_size,
    )
    return Page(
        items=[JobSummaryResponse.from_job(job) for job in jobs],
        total=total,
        page=paging.page,
        page_size=paging.page_size,
    )


@router.get("/{job_id}", response_model=JobDetailResponse)
async def get_job(
    job_id: str, current_user: CurrentUser, job_search: JobSearch
) -> JobDetailResponse:
    parse_object_id(job_id)
    return JobDetailResponse.from_job(await job_search.get_job(current_user.id, job_id))


@router.post("/manual", response_model=JobDetailResponse, status_code=status.HTTP_201_CREATED)
async def add_manual_job(
    body: AddManualJobRequest, current_user: CurrentUser, manual_jobs: ManualJobs
) -> JobDetailResponse:
    """Add a job you found elsewhere (e.g. LinkedIn or Naukri) by pasting its
    link and details. JobPilot does not open the link; only you see the job."""
    job = await manual_jobs.add(current_user.id, **body.model_dump())
    return JobDetailResponse.from_job(job)


@router.delete("/{job_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_manual_job(
    job_id: str, current_user: CurrentUser, manual_jobs: ManualJobs
) -> None:
    """Remove a job you added. Jobs from company job boards cannot be removed."""
    parse_object_id(job_id)
    await manual_jobs.delete(current_user.id, job_id)
