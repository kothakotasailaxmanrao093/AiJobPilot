"""Dashboard numbers for the signed-in user: /api/v1/dashboard/summary."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.dependencies import CurrentUser, get_dashboard_service
from app.modules.dashboard.service import DashboardService, DashboardSummary

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/summary", response_model=DashboardSummary)
async def dashboard_summary(
    current_user: CurrentUser,
    dashboard: Annotated[DashboardService, Depends(get_dashboard_service)],
) -> DashboardSummary:
    return await dashboard.summary(current_user.id)
