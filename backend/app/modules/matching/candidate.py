"""Everything matching needs to know about a person, gathered in one place.

Only facts the user entered or confirmed are used: profile fields (which hold
confirmed values only), work experience, and job preferences.
"""

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import date

from app.modules.experiences.models import Experience
from app.modules.preferences.models import (
    ApplicationPreferences,
    EmploymentType,
    WorkplacePreference,
)
from app.modules.profiles.models import Profile


@dataclass(frozen=True, slots=True)
class Candidate:
    skills: tuple[str, ...]
    desired_titles: tuple[str, ...]
    # Titles from work experience, current role first. Used for the role
    # factor only when no desired titles are set.
    experience_titles: tuple[str, ...]
    years_of_experience: float | None
    years_source: str | None  # "profile" (stated) or "experience" (added up).
    locations: tuple[str, ...]
    workplace: WorkplacePreference
    employment_types: tuple[EmploymentType, ...]
    minimum_salary: int | None
    salary_currency: str | None
    excluded_companies: tuple[str, ...]

    def fingerprint(self) -> str:
        """Changes whenever anything matching depends on changes."""
        payload = json.dumps(asdict(self), sort_keys=True, default=str)
        return hashlib.sha256(payload.encode()).hexdigest()


def build_candidate(
    profile: Profile,
    preferences: ApplicationPreferences,
    experiences: list[Experience],
    *,
    today: date,
) -> Candidate:
    ordered = sorted(
        experiences,
        key=lambda item: (item.end_month is None, item.end_month or "", item.start_month),
        reverse=True,
    )
    if profile.years_of_experience is not None:
        years: float | None = float(profile.years_of_experience)
        years_source: str | None = "profile"
    elif experiences:
        years = round(total_years(experiences, today=today), 1)
        years_source = "experience"
    else:
        years, years_source = None, None
    locations = list(preferences.locations)
    if profile.location and profile.location not in locations:
        locations.append(profile.location)
    return Candidate(
        skills=tuple(profile.skills),
        desired_titles=tuple(preferences.desired_titles),
        experience_titles=tuple(dict.fromkeys(item.title for item in ordered)),
        years_of_experience=years,
        years_source=years_source,
        locations=tuple(locations),
        workplace=preferences.workplace,
        employment_types=tuple(preferences.employment_types),
        minimum_salary=preferences.minimum_salary,
        salary_currency=preferences.salary_currency,
        excluded_companies=tuple(preferences.excluded_companies),
    )


def total_years(experiences: list[Experience], *, today: date) -> float:
    """Years worked, counting overlapping roles once."""
    current_month = today.year * 12 + today.month - 1
    spans: list[tuple[int, int]] = []
    for item in experiences:
        start = _month_index(item.start_month)
        end = _month_index(item.end_month) if item.end_month else current_month
        if end >= start:
            spans.append((start, end + 1))  # end month counts as worked.
    months = 0
    covered_until = -1
    for start, end in sorted(spans):
        start = max(start, covered_until)
        if end > start:
            months += end - start
        covered_until = max(covered_until, end)
    return months / 12


def _month_index(month: str) -> int:
    year, number = month.split("-")
    return int(year) * 12 + int(number) - 1
