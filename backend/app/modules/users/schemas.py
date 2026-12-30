"""Request and response bodies for user endpoints.

Responses are explicit allow-lists of fields: a stored field (such as
`password_hash`) can only reach a client if it is added here on purpose.
"""

from datetime import datetime
from typing import Annotated
from zoneinfo import available_timezones

from pydantic import AfterValidator, BaseModel, EmailStr, Field

from app.common.schemas import ApiModel
from app.modules.users.models import User, UserRole, UserStatus

_VALID_TIMEZONES = frozenset(available_timezones())


def _validate_timezone(value: str) -> str:
    if value not in _VALID_TIMEZONES:
        raise ValueError("Unknown timezone. Use an IANA name such as 'Asia/Kolkata'.")
    return value


TimezoneName = Annotated[str, AfterValidator(_validate_timezone)]
FullName = Annotated[str, Field(min_length=1, max_length=120)]
NormalizedEmail = Annotated[EmailStr, AfterValidator(lambda value: value.lower())]


class UserResponse(BaseModel):
    id: str
    email: str
    full_name: str
    role: UserRole
    status: UserStatus
    timezone: str
    created_at: datetime
    last_login_at: datetime | None

    @classmethod
    def from_user(cls, user: User) -> "UserResponse":
        return cls.model_validate(user.model_dump(exclude={"password_hash"}))


class UpdateCurrentUserRequest(ApiModel):
    full_name: FullName | None = None
    timezone: TimezoneName | None = None


class ChangePasswordRequest(ApiModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=1, max_length=128)


class DeleteAccountRequest(ApiModel):
    # Not stripped or checked against the policy: it must match exactly what was set.
    password: str = Field(min_length=1, max_length=256)
