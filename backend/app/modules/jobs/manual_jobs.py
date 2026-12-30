"""Jobs a user adds by hand: "Add a job by link".

For jobs seen on sites JobPilot cannot read (LinkedIn, Naukri, a company
careers page without a public API). The user pastes the link and copies the
details themselves; JobPilot never opens the link or reads the page. The job is
then matched, prepared and tracked like any other, but only its owner sees it.
"""

from typing import Any, Final
from uuid import uuid4

from app.core.clock import utc_now
from app.core.errors import ConflictError, NotFoundError
from app.integrations.job_boards.base import EmploymentType, Workplace
from app.modules.jobs.models import Job, manual_source_id
from app.modules.jobs.repositories import JobRepository
from app.modules.jobs.sync_service import dedupe_fingerprint, normalize_key
from app.modules.matching.job_signals import extract_job_signals

MAX_MANUAL_JOBS_PER_USER: Final = 200


class ManualJobService:
    def __init__(self, jobs: JobRepository) -> None:
        self._jobs = jobs

    async def add(
        self,
        user_id: str,
        *,
        url: str,
        title: str,
        company_name: str,
        location: str | None,
        workplace: Workplace,
        employment_type: EmploymentType | None,
        description: str,
    ) -> Job:
        """Save a job the user found elsewhere. The same link twice is refused."""
        existing = await self._jobs.find_manual_by_url(user_id, url)
        if existing is not None:
            raise ConflictError(
                f"You already added this job ({existing.title} at {existing.company_name})."
            )
        if await self._jobs.count_manual(user_id) >= MAX_MANUAL_JOBS_PER_USER:
            raise ConflictError(
                f"You can keep up to {MAX_MANUAL_JOBS_PER_USER} jobs you added. "
                "Remove some you no longer need first."
            )
        now = utc_now()
        now = now.replace(microsecond=now.microsecond // 1000 * 1000)  # MongoDB keeps ms.
        document: dict[str, Any] = {
            "source_id": manual_source_id(user_id),
            "provider": None,
            "owner_user_id": user_id,
            "external_id": uuid4().hex,
            "title": title,
            "company_name": company_name,
            "company_key": normalize_key(company_name),
            "location": location,
            "workplace": workplace.value,
            "employment_type": employment_type.value if employment_type else None,
            "department": None,
            "description": description,
            "apply_url": url,
            "salary": None,
            "posted_at": now,  # The date it was added: the real posting date is unknown.
            "source_updated_at": None,
            "is_active": True,
            "duplicate_of": None,
            "first_seen_at": now,
            "last_seen_at": now,
            "closed_at": None,
            "dedupe_fingerprint": dedupe_fingerprint(company_name, title, location),
            "search_text": f"{title} {company_name}".lower(),
            **extract_job_signals(title, description),
        }
        return await self._jobs.insert_manual(document)

    async def delete(self, user_id: str, job_id: str) -> None:
        """Remove a job the user added. Applications made for it keep their copy
        of the job's title, company and link."""
        if not await self._jobs.delete_manual(user_id, job_id):
            raise NotFoundError("Job not found among the jobs you added.")
