"""Request and response bodies for automation, the cron endpoint and system status."""

from datetime import datetime

from pydantic import BaseModel, Field

from app.common.schemas import ApiModel
from app.modules.automation.models import (
    DAILY_LIMIT_CAP,
    MIN_SCORE_FLOOR,
    AutomationRun,
    AutomationSettings,
    RunStatus,
    RunType,
)
from app.modules.automation.service import SystemStatus, TaskReport


class UpdateAutomationSettingsRequest(ApiModel):
    enabled: bool
    min_score: int = Field(ge=MIN_SCORE_FLOOR, le=100)
    daily_limit: int = Field(ge=1, le=DAILY_LIMIT_CAP)


class AutomationSettingsResponse(BaseModel):
    enabled: bool
    min_score: int
    daily_limit: int
    min_score_floor: int = MIN_SCORE_FLOOR
    daily_limit_cap: int = DAILY_LIMIT_CAP
    updated_at: datetime | None

    @classmethod
    def from_settings(cls, settings: AutomationSettings) -> "AutomationSettingsResponse":
        return cls(
            enabled=settings.enabled,
            min_score=settings.min_score,
            daily_limit=settings.daily_limit,
            updated_at=settings.updated_at,
        )


class TaskReportResponse(BaseModel):
    task: RunType
    user_id: str | None
    outcome: str
    count: int
    detail: str

    @classmethod
    def from_report(cls, report: TaskReport) -> "TaskReportResponse":
        return cls(
            task=report.task,
            user_id=report.user_id,
            outcome=report.outcome,
            count=report.count,
            detail=report.detail,
        )


class CronRunResponse(BaseModel):
    tasks: list[TaskReportResponse]


class AutomationRunResponse(BaseModel):
    id: str
    run_type: RunType
    user_id: str | None
    user_email: str | None = None  # filled in for the admin list; None if the user is gone
    local_date: str
    status: RunStatus
    started_at: datetime
    finished_at: datetime | None
    count: int
    detail: str

    @classmethod
    def from_run(cls, run: AutomationRun, user_email: str | None = None) -> "AutomationRunResponse":
        return cls(**run.model_dump(), user_email=user_email)


class SystemStatusResponse(BaseModel):
    cron_configured: bool
    job_sources_by_health: dict[str, int]
    last_job_sync_at: datetime | None
    listed_jobs: int
    latest_runs: list[AutomationRunResponse]
    failed_runs_last_7_days: int

    @classmethod
    def from_status(cls, status: SystemStatus) -> "SystemStatusResponse":
        return cls(
            cron_configured=status.cron_configured,
            job_sources_by_health=status.job_sources_by_health,
            last_job_sync_at=status.last_job_sync_at,
            listed_jobs=status.listed_jobs,
            latest_runs=[AutomationRunResponse.from_run(run) for run in status.latest_runs],
            failed_runs_last_7_days=status.failed_runs_last_7_days,
        )
