"""Request and response bodies for authentication endpoints."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.common.schemas import ApiModel
from app.modules.users.models import DEFAULT_TIMEZONE
from app.modules.users.schemas import FullName, NormalizedEmail, TimezoneName, UserResponse


class RegisterRequest(ApiModel):
    """Registration by invitation. There is no `email` field: the email comes
    from the invitation, so an invite link cannot be used for another address.
    There is no `role` field either: every sign-up is a USER, and
    `extra="forbid"` rejects any attempt to send one."""

    invitation_token: str = Field(min_length=20, max_length=200)
    password: str = Field(min_length=1, max_length=128)
    full_name: FullName
    timezone: TimezoneName = DEFAULT_TIMEZONE


class LoginRequest(ApiModel):
    email: NormalizedEmail
    password: str = Field(min_length=1, max_length=128)


class ForgotPasswordRequest(ApiModel):
    email: NormalizedEmail


class ResetPasswordRequest(ApiModel):
    token: str = Field(min_length=20, max_length=200)
    new_password: str = Field(min_length=1, max_length=128)


class AuthResponse(BaseModel):
    """Returned after login, registration and refresh.

    The refresh token is never in the body: it travels in an httpOnly cookie
    that page scripts cannot read.
    """

    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_at: datetime
    user: UserResponse


class MessageResponse(BaseModel):
    message: str
