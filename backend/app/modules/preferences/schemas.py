"""Request and response bodies for /preferences."""

from datetime import datetime
from typing import Annotated, Self

from pydantic import AfterValidator, BaseModel, Field, model_validator

from app.common.schemas import ApiModel
from app.modules.preferences.models import (
    ApplicationPreferences,
    EmploymentType,
    WorkplacePreference,
)


def _clean_list(values: list[str]) -> list[str]:
    """Trim, drop blanks and case-insensitive duplicates, keep order."""
    seen: set[str] = set()
    cleaned: list[str] = []
    for raw in values:
        value = " ".join(raw.split())
        if value and value.lower() not in seen:
            seen.add(value.lower())
            cleaned.append(value)
    return cleaned


ShortText = Annotated[str, Field(max_length=100)]
CleanList = AfterValidator(_clean_list)


class UpdatePreferencesRequest(ApiModel):
    desired_titles: Annotated[list[ShortText], Field(max_length=20), CleanList] = Field(
        default_factory=list
    )
    locations: Annotated[list[ShortText], Field(max_length=20), CleanList] = Field(
        default_factory=list
    )
    workplace: WorkplacePreference = WorkplacePreference.ANY
    employment_types: Annotated[list[EmploymentType], Field(min_length=1, max_length=4)] = Field(
        default_factory=lambda: [EmploymentType.FULL_TIME]
    )
    minimum_salary: int | None = Field(default=None, ge=0, le=1_000_000_000)
    salary_currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    excluded_companies: Annotated[list[ShortText], Field(max_length=50), CleanList] = Field(
        default_factory=list
    )

    @model_validator(mode="after")
    def _currency_with_salary(self) -> Self:
        if self.minimum_salary is not None and self.salary_currency is None:
            raise ValueError("salary_currency is required when minimum_salary is set")
        self.employment_types = list(dict.fromkeys(self.employment_types))
        return self


class PreferencesResponse(BaseModel):
    desired_titles: list[str]
    locations: list[str]
    workplace: WorkplacePreference
    employment_types: list[EmploymentType]
    minimum_salary: int | None
    salary_currency: str | None
    excluded_companies: list[str]
    updated_at: datetime | None

    @classmethod
    def from_preferences(cls, preferences: ApplicationPreferences) -> "PreferencesResponse":
        return cls(**preferences.model_dump(exclude={"user_id"}))
