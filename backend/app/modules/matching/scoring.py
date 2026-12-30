"""Scores one job for one person and explains why. Pure functions: no I/O.

Score (0-100) = weighted factors:
    Role 35 · Skills 35 · Experience 15 · Location 15
Each factor scores 0..1. A factor the job posting does not inform (UNKNOWN)
gets half credit, so missing information neither helps nor sinks a job.

Eligibility checks are separate from the score: a FAIL (closed job, excluded
company, wrong workplace or job type, an on-site or hybrid job outside the
user's locations, pay below the user's minimum) makes the job ineligible
however well it scores. UNKNOWN never blocks.
"""

import re
from dataclasses import dataclass
from typing import Final

from app.common.skills import expand_skill_keys, skill_key
from app.integrations.job_boards.base import EmploymentType, Workplace
from app.modules.jobs.sync_service import normalize_key
from app.modules.matching.candidate import Candidate
from app.modules.matching.models import (
    CheckKey,
    CheckStatus,
    EligibilityCheck,
    FactorKey,
    FactorStatus,
    MatchFactor,
    MatchResult,
)
from app.modules.preferences.models import WorkplacePreference

WEIGHTS: Final = {
    FactorKey.ROLE: 35,
    FactorKey.SKILLS: 35,
    FactorKey.EXPERIENCE: 15,
    FactorKey.LOCATION: 15,
}
UNKNOWN_CREDIT: Final = 0.5
# A posting that names many skills rarely needs all of them: covering this
# many of the skills it names counts as a full skills match.
SKILLS_FOR_FULL_CREDIT: Final = 6
MAX_LISTED_MISSING_SKILLS: Final = 8

_EMPLOYMENT_LABELS: Final = {
    "FULL_TIME": "full-time",
    "PART_TIME": "part-time",
    "CONTRACT": "contract",
    "INTERNSHIP": "internship",
}
_WORKPLACE_LABELS: Final = {"REMOTE": "remote", "HYBRID": "hybrid", "ONSITE": "on-site"}


@dataclass(frozen=True, slots=True)
class JobFacts:
    """The parts of a job that matching reads."""

    title: str
    company_name: str
    location: str | None
    workplace: Workplace
    employment_type: EmploymentType | None
    salary_minimum: float | None
    salary_maximum: float | None
    salary_currency: str | None
    salary_interval: str | None
    is_active: bool
    skills: tuple[str, ...]
    min_years_experience: int | None


def score_job(candidate: Candidate, job: JobFacts) -> MatchResult:
    skills_factor, matched, missing = _skills_factor(candidate, job)
    location_factor = _location_factor(candidate, job)
    factors = [
        _role_factor(candidate, job),
        skills_factor,
        _experience_factor(candidate, job),
        location_factor,
    ]
    total_weight = sum(factor.weight for factor in factors)
    earned = sum(
        factor.weight * (UNKNOWN_CREDIT if factor.status is FactorStatus.UNKNOWN else factor.score)
        for factor in factors
    )
    checks = _eligibility_checks(candidate, job, location_factor)
    return MatchResult(
        score=round(100 * earned / total_weight),
        eligible=all(check.status is not CheckStatus.FAIL for check in checks),
        factors=factors,
        checks=checks,
        matched_skills=matched,
        missing_skills=missing[:MAX_LISTED_MISSING_SKILLS],
    )


def _factor(
    key: FactorKey, label: str, score: float, status: FactorStatus, reason: str
) -> MatchFactor:
    return MatchFactor(
        key=key,
        label=label,
        weight=WEIGHTS[key],
        score=round(score, 3),
        status=status,
        reason=reason,
    )


# --- Role -------------------------------------------------------------------

_TITLE_PHRASES: Final = (
    (re.compile(r"\bfront[\s-]?end\b"), "frontend"),
    (re.compile(r"\bback[\s-]?end\b"), "backend"),
    (re.compile(r"\bfull[\s-]?stack\b"), "fullstack"),
    (re.compile(r"\bdev[\s-]?ops\b"), "devops"),
    (re.compile(r"\b(?:swe|sde)\b"), "software engineer"),
    (re.compile(r"\bml\b"), "machine learning"),
    (re.compile(r"\bqa\b"), "quality assurance"),
    (re.compile(r"\bui\s*/\s*ux\b|\bux\s*/\s*ui\b"), "ui ux"),
)
_TITLE_SYNONYMS: Final = {
    "developer": "engineer", "programmer": "engineer", "dev": "engineer", "eng": "engineer",
    "engineering": "engineer", "mgr": "manager", "sr": "senior", "jr": "junior",
}  # fmt: skip
# Seniority is judged by the experience factor, not by the title words.
_TITLE_IGNORED: Final = frozenset({
    "senior", "junior", "staff", "principal", "associate", "intern", "entry", "level", "mid",
    "i", "ii", "iii", "iv", "v", "1", "2", "3", "new", "grad", "graduate", "of", "and", "the",
    "a", "an", "for", "in", "at", "to", "with", "remote", "contract", "temporary",
})  # fmt: skip
# Generic role nouns count half: "Sales Engineer" is not half a "Backend Engineer".
_GENERIC_TITLE_WORDS: Final = frozenset({
    "engineer", "manager", "analyst", "specialist", "consultant", "representative",
    "lead", "officer", "executive", "coordinator",
})  # fmt: skip


def title_words(title: str) -> set[str]:
    text = title.lower()
    for pattern, replacement in _TITLE_PHRASES:
        text = pattern.sub(replacement, text)
    words = re.sub(r"[^a-z0-9+#]+", " ", text).split()
    return {_TITLE_SYNONYMS.get(word, word) for word in words} - _TITLE_IGNORED


def title_coverage(wanted_title: str, job_title: str) -> float:
    """Share of the wanted title's words found in the job title (generic words count half)."""
    wanted = title_words(wanted_title)
    if not wanted:
        return 0.0
    job = title_words(job_title)

    def weight(word: str) -> float:
        return 0.5 if word in _GENERIC_TITLE_WORDS else 1.0

    return sum(weight(word) for word in wanted & job) / sum(weight(word) for word in wanted)


def _role_factor(candidate: Candidate, job: JobFacts) -> MatchFactor:
    label = "Role"
    if candidate.desired_titles:
        titles, basis = candidate.desired_titles, "target roles"
    elif candidate.experience_titles:
        titles, basis = candidate.experience_titles[:1], "most recent role"
    else:
        return _factor(
            FactorKey.ROLE, label, 0, FactorStatus.UNKNOWN,
            "Add the job titles you want in Job preferences to compare roles.",
        )  # fmt: skip
    best_title = max(titles, key=lambda title: title_coverage(title, job.title))
    coverage = title_coverage(best_title, job.title)
    if coverage >= 0.99:
        return _factor(
            FactorKey.ROLE,
            label,
            1,
            FactorStatus.MATCH,
            f'Matches your {_singular(basis)} "{best_title}".',
        )
    if coverage >= 0.5:
        return _factor(
            FactorKey.ROLE, label, coverage, FactorStatus.PARTIAL,
            f'Partly matches your {_singular(basis)} "{best_title}".',
        )  # fmt: skip
    listed = ", ".join(f'"{title}"' for title in titles[:3])
    return _factor(
        FactorKey.ROLE, label, coverage, FactorStatus.MISS, f"Not close to your {basis} ({listed})."
    )


def _singular(basis: str) -> str:
    return "target role" if basis == "target roles" else basis


# --- Skills -----------------------------------------------------------------


def _skills_factor(candidate: Candidate, job: JobFacts) -> tuple[MatchFactor, list[str], list[str]]:
    label = "Skills"
    if not job.skills:
        factor = _factor(
            FactorKey.SKILLS, label, 0, FactorStatus.UNKNOWN,
            "The posting names no skills we can compare.",
        )  # fmt: skip
        return factor, [], []
    have = expand_skill_keys(candidate.skills)
    matched = [skill for skill in job.skills if skill_key(skill) in have]
    missing = [skill for skill in job.skills if skill_key(skill) not in have]
    if not candidate.skills:
        factor = _factor(
            FactorKey.SKILLS, label, 0, FactorStatus.MISS,
            f"The posting asks for {_list(job.skills, 4)}. "
            "Add your skills to your profile to compare.",
        )  # fmt: skip
        return factor, [], missing
    needed = min(len(job.skills), SKILLS_FOR_FULL_CREDIT)
    score = min(1.0, len(matched) / needed)
    if score >= 0.75:
        status, reason = FactorStatus.MATCH, f"You have {_list(matched, 4)}."
    elif matched:
        status = FactorStatus.PARTIAL if score >= 0.34 else FactorStatus.MISS
        reason = f"You have {_list(matched, 3)}; the posting also mentions {_list(missing, 3)}."
    else:
        status, reason = (
            FactorStatus.MISS,
            f"The posting asks for {_list(missing, 4)}, none of which are in your profile.",
        )
    return _factor(FactorKey.SKILLS, label, score, status, reason), matched, missing


def _list(items: list[str] | tuple[str, ...], limit: int) -> str:
    shown = list(items[:limit])
    extra = len(items) - len(shown)
    text = ", ".join(shown)
    return f"{text} and {extra} more" if extra > 0 else text


# --- Experience -------------------------------------------------------------


def _experience_factor(candidate: Candidate, job: JobFacts) -> MatchFactor:
    label = "Experience"
    required = job.min_years_experience
    have = candidate.years_of_experience
    if required is None:
        return _factor(
            FactorKey.EXPERIENCE,
            label,
            0,
            FactorStatus.UNKNOWN,
            "The posting does not state the years of experience needed.",
        )
    if have is None:
        return _factor(
            FactorKey.EXPERIENCE, label, 0, FactorStatus.MISS,
            f"Asks for {required}+ years. Add your work experience to compare.",
        )  # fmt: skip
    source = "you stated" if candidate.years_source == "profile" else "from your work history"
    have_text = f"{_years(have)} ({source})"
    if have >= required:
        return _factor(
            FactorKey.EXPERIENCE,
            label,
            1,
            FactorStatus.MATCH,
            f"Asks for {required}+ years; you have {have_text}.",
        )
    if have >= required - 1:
        return _factor(
            FactorKey.EXPERIENCE,
            label,
            0.6,
            FactorStatus.PARTIAL,
            f"Asks for {required}+ years; you have {have_text}, just under.",
        )
    return _factor(
        FactorKey.EXPERIENCE, label, 0.5 * have / required, FactorStatus.MISS,
        f"Asks for {required}+ years; you have {have_text}.",
    )  # fmt: skip


def _years(value: float) -> str:
    rounded = int(value) if value == int(value) else value
    return f"{rounded} year" if rounded == 1 else f"{rounded} years"


# --- Location ---------------------------------------------------------------

_PLACE_ALIASES: Final = (
    (re.compile(r"\bbangalore\b"), "bengaluru"), (re.compile(r"\bgurgaon\b"), "gurugram"),
    (re.compile(r"\bbombay\b"), "mumbai"), (re.compile(r"\bmadras\b"), "chennai"),
    (re.compile(r"\bcalcutta\b"), "kolkata"), (re.compile(r"\bnyc\b"), "new york"),
    (re.compile(r"\bsf\b"), "san francisco"), (re.compile(r"\buk\b"), "united kingdom"),
    (re.compile(r"\b(?:usa|us|u s|u s a)\b"), "united states"),
    (re.compile(r"\buae\b"), "united arab emirates"),
)  # fmt: skip
_PLACE_FILLER: Final = frozenset({
    "remote", "hybrid", "onsite", "on", "site", "office", "anywhere", "worldwide", "global",
    "work", "from", "home", "wfh", "fully", "100", "area", "greater", "metro", "region",
    "or", "and", "in", "based", "only", "flexible",
})  # fmt: skip


def place_words(place: str) -> set[str]:
    text = normalize_key(place)
    for pattern, replacement in _PLACE_ALIASES:
        text = pattern.sub(replacement, text)
    return set(text.split()) - _PLACE_FILLER


def _city_words(place: str) -> set[str]:
    return place_words(place.split(",")[0]) or place_words(place)


def _country_words(place: str) -> set[str]:
    # Usually the last comma-separated part: "Pune, Maharashtra, India" -> india.
    return place_words(place.split(",")[-1])


def _location_factor(candidate: Candidate, job: JobFacts) -> MatchFactor:
    label = "Location"
    wanted = [place for place in candidate.locations if place_words(place)]
    job_place = job.location or ""
    job_words = place_words(job_place)
    if job.workplace is Workplace.REMOTE:
        if not job_words:
            return _factor(
                FactorKey.LOCATION,
                label,
                1,
                FactorStatus.MATCH,
                "Remote, with no location limits stated.",
            )
        if not wanted:
            return _factor(
                FactorKey.LOCATION,
                label,
                0,
                FactorStatus.UNKNOWN,
                f"Remote ({job_place}). Add your location to compare.",
            )
        for place in wanted:
            if _city_words(place) <= job_words or (
                _country_words(place) and _country_words(place) <= job_words
            ):
                return _factor(
                    FactorKey.LOCATION, label, 1, FactorStatus.MATCH, f"Remote, open to {place}."
                )
        return _factor(
            FactorKey.LOCATION, label, 0.5, FactorStatus.PARTIAL,
            f'Remote, listed as "{job_place}". Check you can work from there.',
        )  # fmt: skip
    if not job_words:
        return _factor(
            FactorKey.LOCATION, label, 0, FactorStatus.UNKNOWN, "The posting gives no location."
        )
    if not wanted:
        return _factor(
            FactorKey.LOCATION,
            label,
            0,
            FactorStatus.UNKNOWN,
            f"In {job_place}. Add preferred locations to compare.",
        )
    for place in wanted:
        # The first part names the place ("Bengaluru, India" -> Bengaluru), so
        # "Bangalore, IN" still matches; a bare "India" matches anywhere in India.
        if _city_words(place) <= job_words:
            return _factor(
                FactorKey.LOCATION,
                label,
                1,
                FactorStatus.MATCH,
                f"In {job_place}, one of your locations.",
            )
    for place in wanted:
        country = _country_words(place)
        if country and country <= job_words:
            return _factor(
                FactorKey.LOCATION,
                label,
                0.5,
                FactorStatus.PARTIAL,
                f"In {job_place}: same country as {place}, different city.",
            )
    return _factor(
        FactorKey.LOCATION,
        label,
        0,
        FactorStatus.MISS,
        f"In {job_place}, outside your preferred locations.",
    )


# --- Eligibility ------------------------------------------------------------


def _eligibility_checks(
    candidate: Candidate, job: JobFacts, location: MatchFactor
) -> list[EligibilityCheck]:
    checks = [
        EligibilityCheck(
            key=CheckKey.OPEN, label="Still open",
            status=CheckStatus.PASS if job.is_active else CheckStatus.FAIL,
            reason="The job is open." if job.is_active else "The company has closed this job.",
        ),
        _company_check(candidate, job),
        _workplace_check(candidate, job),
        _employment_check(candidate, job),
    ]  # fmt: skip
    if any(place_words(place) for place in candidate.locations):
        checks.append(_location_check(job, location))
    if candidate.minimum_salary is not None:
        checks.append(_salary_check(candidate, job))
    return checks


def _location_check(job: JobFacts, location: MatchFactor) -> EligibilityCheck:
    """A job you would have to move for does not fit; remote work abroad is flagged, not blocked."""
    if location.status is FactorStatus.MISS and job.workplace is not Workplace.REMOTE:
        status = CheckStatus.FAIL
    elif location.status in (FactorStatus.MATCH, FactorStatus.PARTIAL) and not (
        job.workplace is Workplace.REMOTE and location.status is FactorStatus.PARTIAL
    ):
        status = CheckStatus.PASS
    else:
        status = CheckStatus.UNKNOWN
    return EligibilityCheck(
        key=CheckKey.LOCATION, label="Location", status=status, reason=location.reason
    )


def _company_check(candidate: Candidate, job: JobFacts) -> EligibilityCheck:
    company = normalize_key(job.company_name)
    excluded = any(normalize_key(name) == company for name in candidate.excluded_companies)
    return EligibilityCheck(
        key=CheckKey.COMPANY,
        label="Company",
        status=CheckStatus.FAIL if excluded else CheckStatus.PASS,
        reason=(
            f"You excluded {job.company_name} in your preferences."
            if excluded
            else f"{job.company_name} is not on your excluded list."
        ),
    )


_ALLOWED_WORKPLACES: Final = {
    WorkplacePreference.REMOTE_ONLY: {Workplace.REMOTE},
    WorkplacePreference.HYBRID_OR_REMOTE: {Workplace.REMOTE, Workplace.HYBRID},
    WorkplacePreference.ANY: {Workplace.REMOTE, Workplace.HYBRID, Workplace.ONSITE},
}
_WORKPLACE_PREFERENCE_TEXT: Final = {
    WorkplacePreference.REMOTE_ONLY: "remote only",
    WorkplacePreference.HYBRID_OR_REMOTE: "hybrid or remote",
    WorkplacePreference.ANY: "any workplace",
}


def _workplace_check(candidate: Candidate, job: JobFacts) -> EligibilityCheck:
    label = "Workplace"
    wanted = _WORKPLACE_PREFERENCE_TEXT[candidate.workplace]
    if candidate.workplace is WorkplacePreference.ANY:
        return EligibilityCheck(
            key=CheckKey.WORKPLACE,
            label=label,
            status=CheckStatus.PASS,
            reason="You are open to any workplace.",
        )
    if job.workplace is Workplace.UNKNOWN:
        return EligibilityCheck(
            key=CheckKey.WORKPLACE, label=label, status=CheckStatus.UNKNOWN,
            reason=f"The posting does not say if it is remote; you want {wanted}.",
        )  # fmt: skip
    allowed = job.workplace in _ALLOWED_WORKPLACES[candidate.workplace]
    return EligibilityCheck(
        key=CheckKey.WORKPLACE, label=label,
        status=CheckStatus.PASS if allowed else CheckStatus.FAIL,
        reason=f"The job is {_WORKPLACE_LABELS[job.workplace.value]}; you want {wanted}.",
    )  # fmt: skip


def _employment_check(candidate: Candidate, job: JobFacts) -> EligibilityCheck:
    label = "Job type"
    wanted = (
        ", ".join(_EMPLOYMENT_LABELS[item.value] for item in candidate.employment_types) or "any"
    )
    if job.employment_type is None:
        return EligibilityCheck(
            key=CheckKey.EMPLOYMENT_TYPE, label=label, status=CheckStatus.UNKNOWN,
            reason=f"The posting does not state the job type; you want {wanted}.",
        )  # fmt: skip
    allowed = job.employment_type.value in {item.value for item in candidate.employment_types}
    return EligibilityCheck(
        key=CheckKey.EMPLOYMENT_TYPE, label=label,
        status=CheckStatus.PASS if allowed else CheckStatus.FAIL,
        reason=f"The job is {_EMPLOYMENT_LABELS[job.employment_type.value]}; you want {wanted}.",
    )  # fmt: skip


def yearly_amount(amount: float, interval: str | None) -> float | None:
    """Converts a published amount to a yearly figure, or None if the period is unclear."""
    period = (interval or "").lower()
    if "year" in period or "annual" in period:
        return amount
    if "month" in period:
        return amount * 12
    return None  # Hourly or unstated: hours per year would be a guess.


def _salary_check(candidate: Candidate, job: JobFacts) -> EligibilityCheck:
    label = "Pay"
    minimum = candidate.minimum_salary or 0
    currency = candidate.salary_currency or ""
    wanted = f"{currency} {minimum:,} a year"
    top = job.salary_maximum if job.salary_maximum is not None else job.salary_minimum
    if top is None:
        return EligibilityCheck(
            key=CheckKey.SALARY,
            label=label,
            status=CheckStatus.UNKNOWN,
            reason=f"The posting does not show pay; your minimum is {wanted}.",
        )
    if (job.salary_currency or "").upper() != currency.upper():
        return EligibilityCheck(
            key=CheckKey.SALARY, label=label, status=CheckStatus.UNKNOWN,
            reason=(
                f"Pay is shown in {job.salary_currency or 'an unstated currency'}; "
                f"your minimum is in {currency}."
            ),
        )  # fmt: skip
    yearly_top = yearly_amount(top, job.salary_interval)
    if yearly_top is None:
        return EligibilityCheck(
            key=CheckKey.SALARY, label=label, status=CheckStatus.UNKNOWN,
            reason=f"Pay is not shown per month or year; your minimum is {wanted}.",
        )  # fmt: skip
    if yearly_top < minimum:
        return EligibilityCheck(
            key=CheckKey.SALARY, label=label, status=CheckStatus.FAIL,
            reason=(
                f"Pays up to {currency} {yearly_top:,.0f} a year, "
                f"below your minimum of {wanted}."
            ),
        )  # fmt: skip
    return EligibilityCheck(
        key=CheckKey.SALARY, label=label, status=CheckStatus.PASS,
        reason=f"Pays up to {currency} {yearly_top:,.0f} a year; your minimum is {wanted}.",
    )  # fmt: skip
