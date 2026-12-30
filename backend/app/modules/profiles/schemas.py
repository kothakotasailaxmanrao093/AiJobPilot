"""Request and response bodies for /profile."""

from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field

from app.common.schemas import ApiModel
from app.modules.profiles.models import FieldProvenance, Profile

MAX_SKILLS = 100


def _validate_web_url(value: str | None) -> str | None:
    if value is None or value == "":
        return None
    if not value.lower().startswith(("https://", "http://")) or " " in value:
        raise ValueError("Enter a full web address starting with https://")
    return value


def _normalize_skills(values: list[str]) -> list[str]:
    """Trim, drop blanks and case-insensitive duplicates, keep the user's order."""
    seen: set[str] = set()
    skills: list[str] = []
    for raw in values:
        skill = " ".join(raw.split())
        if skill and skill.lower() not in seen:
            seen.add(skill.lower())
            skills.append(skill)
    return skills


def _blank_to_none(value: str | None) -> str | None:
    return value or None


# Optional text: limits apply to the text only (so null clears the field),
# and an empty string is stored as None.
Headline = Annotated[Annotated[str, Field(max_length=120)] | None, AfterValidator(_blank_to_none)]
Phone = Annotated[
    Annotated[str, Field(max_length=30, pattern=r"^[0-9+()\-. ]*$")] | None,
    AfterValidator(_blank_to_none),
]
Location = Headline
Summary = Annotated[Annotated[str, Field(max_length=2000)] | None, AfterValidator(_blank_to_none)]
WorkAuthorization = Annotated[
    Annotated[str, Field(max_length=200)] | None, AfterValidator(_blank_to_none)
]
WebUrl = Annotated[Annotated[str, Field(max_length=300)] | None, AfterValidator(_validate_web_url)]
Skill = Annotated[str, Field(max_length=60)]


class UpdateProfileRequest(ApiModel):
    """The whole editable profile (PUT semantics: omitted fields are cleared)."""

    headline: Headline = None
    phone: Phone = None
    location: Location = None
    linkedin_url: WebUrl = None
    github_url: WebUrl = None
    portfolio_url: WebUrl = None
    summary: Summary = None
    skills: Annotated[
        list[Skill], Field(max_length=MAX_SKILLS), AfterValidator(_normalize_skills)
    ] = Field(default_factory=list)
    years_of_experience: int | None = Field(default=None, ge=0, le=60)
    work_authorization: WorkAuthorization = None


class ProfileResponse(BaseModel):
    headline: str | None
    phone: str | None
    location: str | None
    linkedin_url: str | None
    github_url: str | None
    portfolio_url: str | None
    summary: str | None
    skills: list[str]
    years_of_experience: int | None
    work_authorization: str | None
    field_sources: dict[str, FieldProvenance]
    updated_at: datetime | None

    @classmethod
    def from_profile(cls, profile: Profile) -> "ProfileResponse":
        return cls(
            **profile.field_values(),
            field_sources=profile.field_sources,
            updated_at=profile.updated_at,
        )


class OnboardingStatusResponse(BaseModel):
    """Real progress through setup, computed from stored data."""

    has_profile_basics: bool
    experience_count: int
    resume_count: int
    has_preferences: bool
