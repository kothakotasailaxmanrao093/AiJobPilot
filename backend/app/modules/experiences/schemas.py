"""Request and response bodies for /profile/experiences."""

from datetime import datetime
from typing import Annotated, Self

from pydantic import BaseModel, Field, model_validator

from app.common.schemas import ApiModel
from app.modules.experiences.models import Experience
from app.modules.profiles.models import FieldSource

YearMonth = Annotated[str, Field(pattern=r"^(19|20)\d{2}-(0[1-9]|1[0-2])$")]


class ExperienceRequest(ApiModel):
    """Create or replace an entry. Omit `end_month` for a current role."""

    title: str = Field(min_length=1, max_length=120)
    company: str = Field(min_length=1, max_length=120)
    location: str | None = Field(default=None, max_length=120)
    start_month: YearMonth
    end_month: YearMonth | None = None
    description: str | None = Field(default=None, max_length=4000)

    @model_validator(mode="after")
    def _end_after_start(self) -> Self:
        if self.end_month is not None and self.end_month < self.start_month:
            raise ValueError("end_month must not be before start_month")
        return self


class ExperienceResponse(BaseModel):
    id: str
    title: str
    company: str
    location: str | None
    start_month: str
    end_month: str | None
    description: str | None
    source: FieldSource
    verified_at: datetime
    updated_at: datetime

    @classmethod
    def from_experience(cls, experience: Experience) -> "ExperienceResponse":
        return cls(**experience.model_dump(exclude={"user_id", "created_at"}))
