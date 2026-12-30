"""Match results: a score, the factors behind it, and eligibility checks.

Every number comes with a plain-language reason. When a job posting does not
say something, the factor or check is UNKNOWN (and scored neutrally), never
guessed.
"""

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel


class FactorStatus(StrEnum):
    MATCH = "MATCH"
    PARTIAL = "PARTIAL"
    MISS = "MISS"
    UNKNOWN = "UNKNOWN"


class CheckStatus(StrEnum):
    PASS = "PASS"  # noqa: S105 - a status name, not a password.
    FAIL = "FAIL"
    UNKNOWN = "UNKNOWN"


class FactorKey(StrEnum):
    ROLE = "ROLE"
    SKILLS = "SKILLS"
    EXPERIENCE = "EXPERIENCE"
    LOCATION = "LOCATION"


class CheckKey(StrEnum):
    OPEN = "OPEN"
    COMPANY = "COMPANY"
    WORKPLACE = "WORKPLACE"
    EMPLOYMENT_TYPE = "EMPLOYMENT_TYPE"
    LOCATION = "LOCATION"
    SALARY = "SALARY"


class MatchFactor(BaseModel):
    key: FactorKey
    label: str
    weight: int
    score: float  # 0..1
    status: FactorStatus
    reason: str


class EligibilityCheck(BaseModel):
    key: CheckKey
    label: str
    status: CheckStatus
    reason: str


class MatchResult(BaseModel):
    score: int  # 0..100
    eligible: bool  # False when any check FAILs; UNKNOWN never blocks.
    factors: list[MatchFactor]
    checks: list[EligibilityCheck]
    matched_skills: list[str]
    missing_skills: list[str]


class JobMatch(MatchResult):
    """A stored match in `job_matches` (one per user and job, best jobs only)."""

    user_id: str
    job_id: str
    posted_at: datetime | None = None
    computed_at: datetime

    @classmethod
    def from_document(cls, document: dict[str, Any]) -> "JobMatch":
        return cls(**{k: v for k, v in document.items() if k != "_id"})
