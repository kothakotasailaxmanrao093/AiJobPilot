"""Rule-based suggestions for the profile, found in a resume's text.

Deliberately conservative: it only picks out things that can be recognised
reliably (a phone number, LinkedIn/GitHub/portfolio links, and skills from a
known list). Everything it finds is a *suggestion* the user reviews; nothing
is written to the profile until they accept it. Job history is not guessed
from free text; the user enters it.
"""

import re
from typing import Any, Final

from pydantic import BaseModel

from app.common.skills import find_skills_in_resume

SUGGESTION_FIELDS: Final = ("phone", "linkedin_url", "github_url", "portfolio_url", "skills")

_PHONE: Final = re.compile(r"(?<![\w+])(\+?\d[\d\s().-]{8,18}\d)(?!\w)")
_URL: Final = re.compile(r"(?:https?://)?(?:www\.)?[a-z0-9.-]+\.[a-z]{2,}(?:/[^\s,;|()<>]*)?", re.I)
_EMAIL: Final = re.compile(r"\S+@\S+")


class ResumeSuggestions(BaseModel):
    phone: str | None = None
    linkedin_url: str | None = None
    github_url: str | None = None
    portfolio_url: str | None = None
    skills: list[str] = []

    def non_empty(self) -> dict[str, Any]:
        return {name: value for name, value in self.model_dump().items() if value}


def suggest_profile_fields(text: str) -> ResumeSuggestions:
    return ResumeSuggestions(
        phone=_find_phone(text),
        linkedin_url=_find_profile_url(text, "linkedin.com/in/"),
        github_url=_find_profile_url(text, "github.com/"),
        portfolio_url=_find_portfolio_url(text),
        skills=find_skills_in_resume(text),
    )


def _find_phone(text: str) -> str | None:
    for match in _PHONE.finditer(text):
        candidate = " ".join(match.group(1).split())
        digits = re.sub(r"\D", "", candidate)
        # 10-15 digits covers national and international formats; dates and
        # year ranges ("2019 - 2023") have fewer or are excluded by this.
        if 10 <= len(digits) <= 15 and not re.fullmatch(r"(19|20)\d{2}\D+(19|20)\d{2}", candidate):
            return candidate
    return None


def _urls(text: str) -> list[str]:
    without_emails = _EMAIL.sub(" ", text)
    return [match.group(0).rstrip("./") for match in _URL.finditer(without_emails)]


def _as_https(url: str) -> str:
    url = re.sub(r"^https?://", "", url, flags=re.I)
    return f"https://{url}"


def _find_profile_url(text: str, marker: str) -> str | None:
    for url in _urls(text):
        lowered = url.lower()
        position = lowered.find(marker)
        if position != -1 and len(lowered) > position + len(marker):
            return _as_https(url)
    return None


_NOT_PORTFOLIO: Final = ("linkedin.com", "github.com", "gmail.com", "outlook.com", "yahoo.com")


def _find_portfolio_url(text: str) -> str | None:
    for url in _urls(text):
        lowered = url.lower()
        # Only explicit web addresses count; "Node.js" or "e.g." are not sites.
        if not lowered.startswith(("http://", "https://", "www.")):
            continue
        if any(domain in lowered for domain in _NOT_PORTFOLIO):
            continue
        return _as_https(url)
    return None
