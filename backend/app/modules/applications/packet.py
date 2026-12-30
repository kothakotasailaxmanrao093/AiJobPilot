"""Builds the application packet from confirmed facts only. Pure functions.

The cover letter is a plain draft assembled from the user's own profile
(headline, years, current role, summary) and the posting's skills that are
also in the profile. It invents nothing; the user edits it before approving.
"""

from app.common.skills import expand_skill_keys, skill_key
from app.modules.applications.models import ApplicationAnswer
from app.modules.experiences.models import Experience
from app.modules.profiles.models import Profile
from app.modules.users.models import User


def build_answers(user: User, profile: Profile) -> list[ApplicationAnswer]:
    years = profile.years_of_experience
    values = [
        ("full_name", "Full name", user.full_name),
        ("email", "Email", user.email),
        ("phone", "Phone", profile.phone),
        ("location", "Current location", profile.location),
        ("linkedin_url", "LinkedIn", profile.linkedin_url),
        ("github_url", "GitHub", profile.github_url),
        ("portfolio_url", "Portfolio or website", profile.portfolio_url),
        ("work_authorization", "Work authorization", profile.work_authorization),
        ("years_of_experience", "Years of experience", str(years) if years is not None else None),
    ]
    return [
        ApplicationAnswer(key=key, label=label, value=value or None) for key, label, value in values
    ]


def _join(items: list[str]) -> str:
    if len(items) <= 1:
        return "".join(items)
    return f"{', '.join(items[:-1])} and {items[-1]}"


def draft_cover_letter(
    *,
    user: User,
    profile: Profile,
    experiences: list[Experience],
    job_title: str,
    company_name: str,
    job_skills: list[str],
) -> str:
    current = next((item for item in experiences if item.end_month is None), None)
    intro = [f"I am applying for the {job_title} role at {company_name}."]
    if profile.headline:
        about = f"I am a {profile.headline.rstrip('.')}"
        if profile.years_of_experience:
            about += f" with {profile.years_of_experience} years of experience"
        intro.append(about + ".")
    if current:
        intro.append(f"I currently work as {current.title} at {current.company}.")

    paragraphs = [f"Dear {company_name} hiring team,", " ".join(intro)]
    have = expand_skill_keys(profile.skills)
    shared = [skill for skill in job_skills if skill_key(skill) in have][:5]
    if shared:
        paragraphs.append(
            f"The role asks for {_join(shared)}, which are among the skills in my profile."
        )
    if profile.summary:
        paragraphs.append(profile.summary.strip())
    paragraphs.append("Thank you for considering my application. I would welcome a conversation.")
    paragraphs.append(f"Kind regards,\n{user.full_name}")
    return "\n\n".join(paragraphs)
