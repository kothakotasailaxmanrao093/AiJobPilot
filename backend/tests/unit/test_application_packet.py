"""The application packet only uses what the user confirmed."""

from datetime import UTC, datetime

from app.modules.applications.models import ALLOWED_TRANSITIONS, ApplicationStatus
from app.modules.applications.packet import build_answers, draft_cover_letter
from app.modules.experiences.models import Experience
from app.modules.profiles.models import Profile
from app.modules.users.models import User, UserRole, UserStatus

NOW = datetime(2026, 12, 28, tzinfo=UTC)
USER = User(
    id="u1", email="ada@example.com", full_name="Ada Lovelace", role=UserRole.USER,
    status=UserStatus.ACTIVE, timezone="Asia/Kolkata", password_hash="x",
    created_at=NOW, updated_at=NOW,
)  # fmt: skip


def test_answers_come_from_the_profile_and_gaps_stay_empty() -> None:
    profile = Profile(user_id="u1", phone="+91 98765 43210", years_of_experience=0)
    answers = {answer.key: answer.value for answer in build_answers(USER, profile)}
    assert answers["full_name"] == "Ada Lovelace"
    assert answers["email"] == "ada@example.com"
    assert answers["phone"] == "+91 98765 43210"
    assert answers["years_of_experience"] == "0"
    assert answers["work_authorization"] is None  # never guessed


def test_cover_letter_uses_only_confirmed_facts() -> None:
    profile = Profile(
        user_id="u1",
        headline="Backend engineer.",
        years_of_experience=5,
        skills=["Python", "PostgreSQL"],
        summary="I build reliable APIs.",
    )
    current = Experience(
        id="e1", user_id="u1", title="Senior Engineer", company="Globex", start_month="2022-01",
        verified_at=NOW, created_at=NOW, updated_at=NOW,
    )  # fmt: skip
    letter = draft_cover_letter(
        user=USER, profile=profile, experiences=[current], job_title="Platform Engineer",
        company_name="Acme", job_skills=["Python", "SQL", "Kubernetes"],
    )  # fmt: skip

    assert letter.startswith("Dear Acme hiring team,")
    assert "I am applying for the Platform Engineer role at Acme." in letter
    assert "I am a Backend engineer with 5 years of experience." in letter
    assert "I currently work as Senior Engineer at Globex." in letter
    assert "The role asks for Python and SQL" in letter  # SQL via PostgreSQL
    assert "Kubernetes" not in letter  # not in the profile, so not claimed
    assert "I build reliable APIs." in letter
    assert letter.endswith("Kind regards,\nAda Lovelace")


def test_an_empty_profile_gives_a_short_honest_draft() -> None:
    letter = draft_cover_letter(
        user=USER, profile=Profile(user_id="u1"), experiences=[], job_title="Designer",
        company_name="Acme", job_skills=["Figma"],
    )  # fmt: skip
    assert "I am a " not in letter and "currently work" not in letter and "Figma" not in letter


def test_closed_statuses_are_final() -> None:
    assert ALLOWED_TRANSITIONS[ApplicationStatus.REJECTED] == frozenset()
    assert ALLOWED_TRANSITIONS[ApplicationStatus.WITHDRAWN] == frozenset()
    assert ApplicationStatus.SUBMITTED not in ALLOWED_TRANSITIONS[ApplicationStatus.PREPARED]
