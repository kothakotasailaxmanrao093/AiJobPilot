"""Facts read from a job posting once, at sync time, for matching.

Only what can be read reliably: skills from the shared vocabulary, and a
stated minimum number of years of experience. Anything not stated stays
unknown; nothing is guessed from the job title.
"""

import re
from typing import Any, Final

from app.common.skills import find_skills_in_posting

# Bump when extraction changes: stored jobs with an older version are
# re-read from their description the next time matches are calculated.
SIGNALS_VERSION: Final = 1

MAX_PLAUSIBLE_YEARS: Final = 20

_NUMBER_WORDS: Final = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "fifteen": 15,
}  # fmt: skip
_NUMBER: Final = rf"(\d{{1,2}}|{'|'.join(_NUMBER_WORDS)})"

# Up to five words may sit between "years" and "experience", within one
# sentence (dots only inside words such as ASP.NET).
# "5+ years of experience", "3-5 years' professional experience",
# "minimum of 4 years", "at least three years of hands-on experience".
_YEARS_PATTERNS: Final = (
    re.compile(
        rf"\b{_NUMBER}\s*(?:\+|plus)?\s*(?:(?:-|\u2013|to)\s*\d{{1,2}}\s*\+?\s*)?"
        r"(?:years?|yrs?)['\u2019]?\s+(?:of\s+)?(?:[\w/+#,-]+(?:\.\w+)*\s+){0,5}?"
        r"(?:experience|exp\b|work(?:ing)?\s+in)",
        re.IGNORECASE,
    ),
    re.compile(rf"\b(?:minimum|at\s+least)\s+(?:of\s+)?{_NUMBER}\s*\+?\s*(?:years?|yrs?)\b", re.I),
)


def extract_min_years_experience(text: str) -> int | None:
    """The first stated minimum years of experience, or None if none is stated."""
    earliest: tuple[int, int] | None = None
    for pattern in _YEARS_PATTERNS:
        position = 0
        # Search again from just after each rejected start: a match on
        # "25 years ago. 2 years experience" must not hide the "2 years".
        while match := pattern.search(text, position):
            position = match.start() + 1
            raw = match.group(1).lower()
            years = int(raw) if raw.isdigit() else _NUMBER_WORDS[raw]
            if not 1 <= years <= MAX_PLAUSIBLE_YEARS:
                continue  # "founded 25 years ago": keep looking.
            if earliest is None or match.start() < earliest[0]:
                earliest = (match.start(), years)
            break
    return earliest[1] if earliest else None


def extract_job_signals(title: str, description: str) -> dict[str, Any]:
    """Fields stored on a job document for matching."""
    return {
        "skills": find_skills_in_posting(f"{title}\n{description}"),
        "min_years_experience": extract_min_years_experience(description),
        "signals_version": SIGNALS_VERSION,
    }
