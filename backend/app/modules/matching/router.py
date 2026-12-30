"""Job matches for the signed-in user: /api/v1/matches and /api/v1/jobs/{id}/match.

Always the caller's own matches; the user id comes from the access token.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import CurrentUser, get_matching_service
from app.common.schemas import PageQuery, parse_object_id
from app.modules.matching.schemas import JobMatchResponse, MatchExplanation, MatchPageResponse
from app.modules.matching.service import MatchingService

router = APIRouter(tags=["matches"])

Matching = Annotated[MatchingService, Depends(get_matching_service)]


@router.get("/matches", response_model=MatchPageResponse)
async def list_matches(
    current_user: CurrentUser,
    matching: Matching,
    paging: Annotated[PageQuery, Depends()],
    min_score: Annotated[int, Query(ge=0, le=100)] = 0,
    include_ineligible: bool = False,
) -> MatchPageResponse:
    """Best-fitting open jobs first. Recalculated automatically when inputs change."""
    listing = await matching.list_matches(
        current_user.id,
        min_score=min_score,
        include_ineligible=include_ineligible,
        skip=paging.skip,
        limit=paging.page_size,
    )
    return MatchPageResponse.from_listing(listing, page=paging.page, page_size=paging.page_size)


@router.get("/jobs/{job_id}/match", response_model=JobMatchResponse)
async def explain_job_match(
    job_id: str, current_user: CurrentUser, matching: Matching
) -> JobMatchResponse:
    """How well one job fits the caller, factor by factor."""
    parse_object_id(job_id)
    result, missing = await matching.explain(current_user.id, job_id)
    return JobMatchResponse(
        **MatchExplanation.from_result(result).model_dump(),
        job_id=job_id,
        missing_inputs=missing,
    )
