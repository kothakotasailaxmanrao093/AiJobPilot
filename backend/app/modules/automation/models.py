"""Automation rules per user, and the record of each scheduled task run."""

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel

# Bounds for the user's rules. Automation only prepares drafts, which wait in
# the Apply queue for the user to submit; 50 matches the queue's "Prepare all".
MIN_SCORE_FLOOR = 50
DAILY_LIMIT_CAP = 50


class AutomationSettings(BaseModel):
    """What the daily run may do for one user. Off until the user turns it on."""

    user_id: str
    enabled: bool = False
    min_score: int = 80
    daily_limit: int = 3
    updated_at: datetime | None = None

    @classmethod
    def from_document(cls, document: dict[str, Any]) -> "AutomationSettings":
        return cls(**{k: v for k, v in document.items() if k != "_id"})


class RunType(StrEnum):
    JOB_SYNC = "JOB_SYNC"  # once a day for the whole platform (user_id is None)
    MATCH_REFRESH = "MATCH_REFRESH"
    AUTO_PREPARE = "AUTO_PREPARE"
    FOLLOW_UPS = "FOLLOW_UPS"  # once a day for the whole platform


class RunStatus(StrEnum):
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"


class AutomationRun(BaseModel):
    id: str
    run_type: RunType
    user_id: str | None
    local_date: str  # YYYY-MM-DD in the user's timezone (UTC for platform runs)
    status: RunStatus
    started_at: datetime
    finished_at: datetime | None = None
    count: int = 0  # boards synced, applications prepared, reminders sent...
    detail: str = ""

    @classmethod
    def from_document(cls, document: dict[str, Any]) -> "AutomationRun":
        return cls(id=str(document["_id"]), **{k: v for k, v in document.items() if k != "_id"})
