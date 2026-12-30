"""Matching rules: skills vocabulary, posting signals, candidate facts and scoring."""

from dataclasses import replace
from datetime import UTC, date, datetime

import pytest

from app.common.skills import expand_skill_keys, find_skills_in_posting, skill_key
from app.integrations.job_boards.base import EmploymentType, Workplace
from app.modules.experiences.models import Experience
from app.modules.matching.candidate import Candidate, build_candidate, total_years
from app.modules.matching.job_signals import extract_min_years_experience
from app.modules.matching.models import CheckKey, CheckStatus, FactorKey, FactorStatus
from app.modules.matching.scoring import JobFacts, score_job, title_coverage, yearly_amount
from app.modules.preferences.models import (
    ApplicationPreferences,
    WorkplacePreference,
)
from app.modules.preferences.models import EmploymentType as WantedType
from app.modules.profiles.models import Profile

NOW = datetime(2026, 12, 28, tzinfo=UTC)


def candidate(**overrides: object) -> Candidate:
    base = Candidate(
        skills=("Python", "FastAPI", "PostgreSQL", "Docker"),
        desired_titles=("Backend Engineer",),
        experience_titles=("Software Engineer",),
        years_of_experience=5.0,
        years_source="profile",
        locations=("Bengaluru, India",),
        workplace=WorkplacePreference.ANY,
        employment_types=(WantedType.FULL_TIME,),
        minimum_salary=None,
        salary_currency=None,
        excluded_companies=(),
    )
    return replace(base, **overrides)  # type: ignore[arg-type]


def job(**overrides: object) -> JobFacts:
    base = JobFacts(
        title="Senior Backend Developer",
        company_name="Acme",
        location="Bengaluru, Karnataka, India",
        workplace=Workplace.HYBRID,
        employment_type=EmploymentType.FULL_TIME,
        salary_minimum=None,
        salary_maximum=None,
        salary_currency=None,
        salary_interval=None,
        is_active=True,
        skills=("Python", "FastAPI", "SQL", "Kubernetes"),
        min_years_experience=4,
    )
    return replace(base, **overrides)  # type: ignore[arg-type]


def factor(result, key: FactorKey):  # type: ignore[no-untyped-def]
    return next(item for item in result.factors if item.key is key)


def check(result, key: CheckKey):  # type: ignore[no-untyped-def]
    return next(item for item in result.checks if item.key is key)


# --- vocabulary and signals ---------------------------------------------------


def test_posting_skills_ignore_ordinary_english_words() -> None:
    text = (
        "Go-to-market team. Spring cleaning! We excel at rest. Strong communication.\n"
        "Stack: Spring Boot, REST APIs, Postgres, k8s, React.js and Golang."
    )
    found = find_skills_in_posting(text)
    assert found == ["Golang", "PostgreSQL", "React", "Spring", "Spring Boot", "REST", "Kubernetes"]
    assert "Excel" not in found and "Communication" not in found


def test_skill_keys_fold_spellings_and_only_literal_implications() -> None:
    assert skill_key(" Postgres ") == skill_key("PostgreSQL")
    assert skill_key("JS") == skill_key("javascript")
    assert {"sql", "spring"} <= expand_skill_keys(["MySQL", "Spring Boot"])
    assert "python" not in expand_skill_keys(["Django"])  # no guessing


@pytest.mark.parametrize(
    ("text", "years"),
    [
        ("5+ years of experience in Python", 5),
        ("3\u20135 years\u2019 professional engineering experience", 3),
        ("A minimum of 4 years", 4),
        ("at least three years of hands-on experience", 3),
        ("Founded 25 years ago. 2 years experience required", 2),
        ("2+ years with Go. 5+ years of experience", 5),  # stays within one sentence
        ("We have 100 years of history", None),
        ("No requirement stated.", None),
    ],
)
def test_required_years_are_read_only_when_stated(text: str, years: int | None) -> None:
    assert extract_min_years_experience(text) == years


# --- candidate ----------------------------------------------------------------


def _experience(start: str, end: str | None, title: str = "Engineer") -> Experience:
    return Experience(
        id="e", user_id="u", title=title, company="c", start_month=start, end_month=end,
        verified_at=NOW, created_at=NOW, updated_at=NOW,
    )  # fmt: skip


def test_overlapping_roles_are_counted_once() -> None:
    experiences = [
        _experience("2020-01", "2021-12"),  # 24 months
        _experience("2021-01", "2022-12"),  # overlaps 12, adds 12
        _experience("2024-01", "2024-06"),  # 6 months after a gap
    ]
    assert total_years(experiences, today=date(2026, 12, 28)) == pytest.approx(42 / 12)


def test_stated_years_win_and_current_role_comes_first() -> None:
    profile = Profile(user_id="u", years_of_experience=7, location="Pune, India")
    preferences = ApplicationPreferences(user_id="u", locations=["Pune, India", "Remote"])
    experiences = [
        _experience("2019-01", "2021-01", "Analyst"),
        _experience("2021-02", None, "Data Engineer"),
    ]

    built = build_candidate(profile, preferences, experiences, today=date(2026, 12, 28))

    assert built.years_of_experience == 7 and built.years_source == "profile"
    assert built.experience_titles == ("Data Engineer", "Analyst")
    assert built.locations == ("Pune, India", "Remote")  # no duplicate of the profile location
    assert (
        build_candidate(profile, preferences, experiences, today=date(2026, 12, 28)).fingerprint()
        == built.fingerprint()
    )
    assert replace(built, skills=("Rust",)).fingerprint() != built.fingerprint()


# --- scoring --------------------------------------------------------------------


def test_a_strong_fit_scores_high_and_explains_itself() -> None:
    result = score_job(candidate(), job())

    assert result.eligible
    assert result.score >= 85
    assert factor(result, FactorKey.ROLE).status is FactorStatus.MATCH  # seniority word ignored
    skills = factor(result, FactorKey.SKILLS)
    assert result.matched_skills == ["Python", "FastAPI", "SQL"]  # SQL via PostgreSQL
    assert result.missing_skills == ["Kubernetes"]
    assert skills.status is FactorStatus.MATCH
    assert "5 years (you stated)" in factor(result, FactorKey.EXPERIENCE).reason
    assert factor(result, FactorKey.LOCATION).status is FactorStatus.MATCH


def test_weights_add_up_and_unknowns_get_half_credit() -> None:
    result = score_job(candidate(), job(skills=(), min_years_experience=None, location=None))
    assert sum(item.weight for item in result.factors) == 100
    # Role 35 matched + three unknown factors at half credit (65 / 2).
    assert result.score == round(35 + 65 / 2)
    assert {
        factor(result, key).status
        for key in (FactorKey.SKILLS, FactorKey.EXPERIENCE, FactorKey.LOCATION)
    } == {FactorStatus.UNKNOWN}


def test_role_words_are_weighed_sensibly() -> None:
    assert title_coverage("Backend Engineer", "Back-end Software Developer II") == 1.0
    assert title_coverage("Backend Engineer", "Sales Engineer") == pytest.approx(1 / 3)
    assert title_coverage("Data Scientist", "Data Engineer") == 0.5
    assert title_coverage("Senior", "Senior Anything") == 0.0  # nothing left to compare


def test_role_falls_back_to_current_role_and_says_so() -> None:
    result = score_job(candidate(desired_titles=()), job(title="Software Engineer, Payments"))
    assert factor(result, FactorKey.ROLE).status is FactorStatus.MATCH
    assert "most recent role" in factor(result, FactorKey.ROLE).reason
    unknown = score_job(candidate(desired_titles=(), experience_titles=()), job())
    assert factor(unknown, FactorKey.ROLE).status is FactorStatus.UNKNOWN


def test_missing_profile_data_is_a_miss_with_a_hint_not_a_guess() -> None:
    result = score_job(candidate(skills=(), years_of_experience=None), job())
    assert factor(result, FactorKey.SKILLS).status is FactorStatus.MISS
    assert "Add your skills" in factor(result, FactorKey.SKILLS).reason
    assert result.missing_skills == ["Python", "FastAPI", "SQL", "Kubernetes"]
    assert "Add your work experience" in factor(result, FactorKey.EXPERIENCE).reason


def test_experience_shortfall_is_graded() -> None:
    assert (
        factor(score_job(candidate(years_of_experience=3.0), job()), FactorKey.EXPERIENCE).status
        is FactorStatus.PARTIAL
    )
    far = factor(score_job(candidate(years_of_experience=1.0), job()), FactorKey.EXPERIENCE)
    assert far.status is FactorStatus.MISS and far.score == pytest.approx(0.125)


@pytest.mark.parametrize(
    ("workplace", "location", "status"),
    [
        (Workplace.REMOTE, "Remote", FactorStatus.MATCH),
        (Workplace.REMOTE, "Remote - India", FactorStatus.MATCH),
        (Workplace.REMOTE, "Remote, United States", FactorStatus.PARTIAL),
        (Workplace.ONSITE, "Bangalore, IN", FactorStatus.MATCH),  # alias, city only
        (Workplace.ONSITE, "Pune, India", FactorStatus.PARTIAL),  # same country
        (Workplace.ONSITE, "London, UK", FactorStatus.MISS),
    ],
)
def test_location(workplace: Workplace, location: str, status: FactorStatus) -> None:
    result = score_job(
        candidate(locations=("Bengaluru, India",)), job(workplace=workplace, location=location)
    )
    assert factor(result, FactorKey.LOCATION).status is status


@pytest.mark.parametrize(
    ("workplace", "location", "status"),
    [
        (Workplace.ONSITE, "Washington, D.C.", CheckStatus.FAIL),  # would have to move
        (Workplace.UNKNOWN, "London, UK", CheckStatus.FAIL),
        (Workplace.HYBRID, "Pune, India", CheckStatus.PASS),  # same country
        (Workplace.REMOTE, "Remote, Poland", CheckStatus.UNKNOWN),  # flagged, not blocked
        (Workplace.REMOTE, "Remote - India", CheckStatus.PASS),
        (Workplace.ONSITE, None, CheckStatus.UNKNOWN),
    ],
)
def test_location_check(workplace: Workplace, location: str | None, status: CheckStatus) -> None:
    result = score_job(
        candidate(locations=("Bengaluru, India",)), job(workplace=workplace, location=location)
    )
    assert check(result, CheckKey.LOCATION).status is status
    assert result.eligible is (status is not CheckStatus.FAIL)


def test_no_location_check_without_preferred_locations() -> None:
    result = score_job(candidate(locations=("Remote",)), job(location="London, UK"))
    assert all(item.key is not CheckKey.LOCATION for item in result.checks)


def test_failed_checks_make_a_job_ineligible_but_unknowns_do_not() -> None:
    picky = candidate(
        workplace=WorkplacePreference.REMOTE_ONLY,
        excluded_companies=("ACME ",),
        employment_types=(WantedType.CONTRACT,),
    )
    result = score_job(picky, job(is_active=False))
    assert not result.eligible
    assert {item.key for item in result.checks if item.status is CheckStatus.FAIL} == {
        CheckKey.OPEN, CheckKey.COMPANY, CheckKey.WORKPLACE, CheckKey.EMPLOYMENT_TYPE,
    }  # fmt: skip

    unknowns = score_job(
        candidate(workplace=WorkplacePreference.REMOTE_ONLY),
        job(workplace=Workplace.UNKNOWN, employment_type=None),
    )
    assert unknowns.eligible
    assert check(unknowns, CheckKey.WORKPLACE).status is CheckStatus.UNKNOWN
    assert check(unknowns, CheckKey.EMPLOYMENT_TYPE).status is CheckStatus.UNKNOWN


def test_salary_is_only_compared_like_for_like() -> None:
    wants = candidate(minimum_salary=3_000_000, salary_currency="INR")
    assert all(item.key is not CheckKey.SALARY for item in score_job(candidate(), job()).checks)

    def salary_status(**pay: object) -> CheckStatus:
        return check(score_job(wants, job(**pay)), CheckKey.SALARY).status

    assert salary_status() is CheckStatus.UNKNOWN  # not published
    assert (
        salary_status(
            salary_maximum=2_000_000, salary_currency="INR", salary_interval="per-year-salary"
        )
        is CheckStatus.FAIL
    )
    assert (
        salary_status(
            salary_maximum=300_000, salary_currency="INR", salary_interval="per-month-salary"
        )
        is CheckStatus.PASS
    )
    assert (
        salary_status(
            salary_maximum=90_000, salary_currency="USD", salary_interval="per-year-salary"
        )
        is CheckStatus.UNKNOWN
    )
    assert (
        salary_status(salary_maximum=50, salary_currency="INR", salary_interval="per-hour-wage")
        is CheckStatus.UNKNOWN
    )
    assert yearly_amount(1000, "per-month-salary") == 12000
