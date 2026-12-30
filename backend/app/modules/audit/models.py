"""Audit trail domain model."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel


class AuditAction(StrEnum):
    USER_REGISTERED = "USER_REGISTERED"
    LOGIN_SUCCEEDED = "LOGIN_SUCCEEDED"
    LOGIN_FAILED = "LOGIN_FAILED"
    LOGOUT = "LOGOUT"
    PASSWORD_CHANGED = "PASSWORD_CHANGED"
    PASSWORD_RESET_REQUESTED = "PASSWORD_RESET_REQUESTED"
    PASSWORD_RESET_COMPLETED = "PASSWORD_RESET_COMPLETED"
    REFRESH_TOKEN_REUSE_DETECTED = "REFRESH_TOKEN_REUSE_DETECTED"
    USER_SUSPENDED = "USER_SUSPENDED"
    USER_REACTIVATED = "USER_REACTIVATED"
    SUPER_ADMIN_CREATED = "SUPER_ADMIN_CREATED"
    INVITATION_CREATED = "INVITATION_CREATED"
    INVITATION_REVOKED = "INVITATION_REVOKED"
    RESUME_UPLOADED = "RESUME_UPLOADED"
    RESUME_DELETED = "RESUME_DELETED"
    JOB_SOURCE_CREATED = "JOB_SOURCE_CREATED"
    JOB_SOURCE_UPDATED = "JOB_SOURCE_UPDATED"
    JOB_SOURCE_DELETED = "JOB_SOURCE_DELETED"
    JOB_SOURCE_SYNCED = "JOB_SOURCE_SYNCED"
    APPLICATION_PREPARED = "APPLICATION_PREPARED"
    APPLICATION_SUBMITTED = "APPLICATION_SUBMITTED"
    APPLICATION_WITHDRAWN = "APPLICATION_WITHDRAWN"
    AUTOMATION_SETTINGS_CHANGED = "AUTOMATION_SETTINGS_CHANGED"
    DATA_EXPORTED = "DATA_EXPORTED"
    ACCOUNT_DELETED = "ACCOUNT_DELETED"


@dataclass(frozen=True, slots=True)
class RequestMetadata:
    """Who/where a request came from, for audit entries and session records."""

    ip_address: str | None = None
    user_agent: str | None = None
    correlation_id: str | None = None


class AuditLogEntry(BaseModel):
    id: str
    action: AuditAction
    actor_id: str | None
    target_type: str | None
    target_id: str | None
    metadata: dict[str, Any]
    ip_address: str | None
    correlation_id: str | None
    created_at: datetime
