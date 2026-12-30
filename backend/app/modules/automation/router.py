"""Automation endpoints.

- /api/v1/automation/settings: the signed-in user's rules.
- /api/v1/internal/cron: runs the daily tasks; needs the X-Cron-Secret header.
  Admin views of the runs live in the admin router.
"""

import hmac
from typing import Annotated

from fastapi import APIRouter, Depends, Header

from app.api.dependencies import (
    CurrentUser,
    RequestMetadataDependency,
    get_automation_settings_service,
    get_scheduled_tasks,
    get_settings_dependency,
)
from app.core.config import Settings
from app.core.errors import NotFoundError
from app.modules.automation.schemas import (
    AutomationSettingsResponse,
    CronRunResponse,
    TaskReportResponse,
    UpdateAutomationSettingsRequest,
)
from app.modules.automation.service import AutomationSettingsService, ScheduledTasks

router = APIRouter(tags=["automation"])

SettingsService = Annotated[AutomationSettingsService, Depends(get_automation_settings_service)]


@router.get("/automation/settings", response_model=AutomationSettingsResponse)
async def get_automation_settings(
    current_user: CurrentUser, service: SettingsService
) -> AutomationSettingsResponse:
    return AutomationSettingsResponse.from_settings(await service.get_settings(current_user.id))


@router.put("/automation/settings", response_model=AutomationSettingsResponse)
async def update_automation_settings(
    body: UpdateAutomationSettingsRequest,
    current_user: CurrentUser,
    service: SettingsService,
    request_metadata: RequestMetadataDependency,
) -> AutomationSettingsResponse:
    saved = await service.update_settings(
        current_user,
        enabled=body.enabled,
        min_score=body.min_score,
        daily_limit=body.daily_limit,
        request_metadata=request_metadata,
    )
    return AutomationSettingsResponse.from_settings(saved)


def require_cron_secret(
    settings: Annotated[Settings, Depends(get_settings_dependency)],
    x_cron_secret: Annotated[str | None, Header()] = None,
) -> None:
    """Only the scheduler knows the secret. Unconfigured or wrong both look like 404."""
    expected = settings.cron_secret
    if not expected or x_cron_secret is None:
        raise NotFoundError()
    # Constant-time comparison, so response timing reveals nothing about the secret.
    if not hmac.compare_digest(x_cron_secret.encode(), expected.encode()):
        raise NotFoundError()


@router.post(
    "/internal/cron",
    response_model=CronRunResponse,
    include_in_schema=False,
    dependencies=[Depends(require_cron_secret)],
)
async def run_scheduled_tasks(
    tasks: Annotated[ScheduledTasks, Depends(get_scheduled_tasks)],
) -> CronRunResponse:
    reports = await tasks.run_all()
    return CronRunResponse(tasks=[TaskReportResponse.from_report(report) for report in reports])
