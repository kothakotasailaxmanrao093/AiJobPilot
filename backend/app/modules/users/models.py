"""User domain model: roles, statuses and the stored user record."""

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel


class UserRole(StrEnum):
    """Roles, ordered from least to most privileged.

    New roles (e.g. SUPPORT_AGENT) are added here and granted permissions in
    `app.api.dependencies`; no other code checks role strings directly.
    """

    USER = "USER"
    SUPER_ADMIN = "SUPER_ADMIN"


class UserStatus(StrEnum):
    ACTIVE = "ACTIVE"
    SUSPENDED = "SUSPENDED"


DEFAULT_TIMEZONE = "UTC"


class User(BaseModel):
    """A user as stored in the `users` collection."""

    id: str
    email: str
    full_name: str
    password_hash: str
    role: UserRole
    status: UserStatus
    timezone: str
    created_at: datetime
    updated_at: datetime
    last_login_at: datetime | None = None
    password_changed_at: datetime | None = None

    @property
    def is_active(self) -> bool:
        return self.status is UserStatus.ACTIVE

    @property
    def is_super_admin(self) -> bool:
        return self.role is UserRole.SUPER_ADMIN

    @classmethod
    def from_document(cls, document: dict[str, Any]) -> "User":
        return cls(id=str(document["_id"]), **{k: v for k, v in document.items() if k != "_id"})
