"""Preparing, approving and tracking applications.

Status changes are atomic (they only apply if the status is still the one
the user saw) and every change is written to the application's timeline.
"""

from dataclasses import dataclass
from typing import Any

from app.core.clock import utc_now
from app.core.errors import AppError, NotFoundError, ValidationFailedError
from app.modules.applications.models import (
    ALLOWED_TRANSITIONS,
    CLOSED_STATUSES,
    EDITABLE_STATUSES,
    Application,
    ApplicationEvent,
    ApplicationOrigin,
    ApplicationStatus,
    JobSnapshot,
)
from app.modules.applications.packet import build_answers, draft_cover_letter
from app.modules.applications.repository import ApplicationEventRepository, ApplicationRepository
from app.modules.audit.models import AuditAction, RequestMetadata
from app.modules.audit.service import AuditService
from app.modules.experiences.repository import ExperienceRepository
from app.modules.jobs.repositories import JobRepository
from app.modules.matching.models import CheckStatus, EligibilityCheck
from app.modules.matching.service import MatchingService
from app.modules.profiles.models import Profile
from app.modules.profiles.repository import ProfileRepository
from app.modules.resumes.repository import ResumeRepository
from app.modules.users.models import User

# Statuses the user sets by hand after applying.
OUTCOME_STATUSES = frozenset(
    {ApplicationStatus.INTERVIEWING, ApplicationStatus.OFFER, ApplicationStatus.REJECTED}
)


@dataclass(frozen=True, slots=True)
class PreparedApplication:
    application: Application
    # Preference checks the job fails, so the user sees them before approving.
    warnings: list[EligibilityCheck]


@dataclass(frozen=True, slots=True)
class BatchPrepareResult:
    prepared: list[Application]
    already_prepared: int  # Matching jobs that already had an application.
    failed: int  # Jobs that closed or could not be prepared meanwhile.


class ApplicationService:
    def __init__(
        self,
        applications: ApplicationRepository,
        events: ApplicationEventRepository,
        jobs: JobRepository,
        profiles: ProfileRepository,
        experiences: ExperienceRepository,
        resumes: ResumeRepository,
        matching: MatchingService,
        audit: AuditService,
    ) -> None:
        self._applications = applications
        self._events = events
        self._jobs = jobs
        self._profiles = profiles
        self._experiences = experiences
        self._resumes = resumes
        self._matching = matching
        self._audit = audit

    async def prepare(
        self,
        user: User,
        job_id: str,
        request_metadata: RequestMetadata,
        *,
        origin: ApplicationOrigin = ApplicationOrigin.USER,
    ) -> PreparedApplication:
        job = await self._jobs.find(job_id, viewer_id=user.id)
        if job is None:
            raise NotFoundError("Job not found.")
        if not job.is_active:
            raise ValidationFailedError(
                "This job has closed.",
                details=[{"field": "job_id", "message": "This job has closed."}],
            )
        match, _ = await self._matching.explain(user.id, job_id)
        profile = await self._profiles.find(user.id) or Profile.empty(user.id)
        experiences = await self._experiences.list_for_user(user.id)
        resume = next(
            (item for item in await self._resumes.list_for_user(user.id) if item.is_default), None
        )
        now = utc_now()
        application = await self._applications.create(
            user.id,
            {
                "job_id": job_id,
                "status": ApplicationStatus.PREPARED.value,
                "origin": origin.value,
                "job": JobSnapshot(
                    title=job.title,
                    company_name=job.company_name,
                    location=job.location,
                    apply_url=job.apply_url,
                ).model_dump(),
                "match_score": match.score,
                "resume_id": resume.id if resume else None,
                "resume_filename": resume.filename if resume else None,
                "cover_letter": draft_cover_letter(
                    user=user,
                    profile=profile,
                    experiences=experiences,
                    job_title=job.title,
                    company_name=job.company_name,
                    job_skills=job.skills,
                ),
                "answers": [answer.model_dump() for answer in build_answers(user, profile)],
                "notes": "",
                "created_at": now,
                "updated_at": now,
                "status_changed_at": now,
                "approved_at": None,
                "submitted_at": None,
                "closed_at": None,
                "follow_up_reminded_at": None,
            },
        )
        note = (
            "Prepared by your daily automation." if origin is ApplicationOrigin.AUTOMATION else None
        )
        await self._events.add(
            user.id, application.id, from_status=None, to_status=ApplicationStatus.PREPARED,
            note=note, at=now,
        )  # fmt: skip
        await self._audit.record(
            AuditAction.APPLICATION_PREPARED,
            request_metadata,
            actor_id=user.id,
            metadata={"application_id": application.id, "job_id": job_id, "origin": origin.value},
        )
        warnings = [check for check in match.checks if check.status is CheckStatus.FAIL]
        return PreparedApplication(application, warnings)

    async def prepare_for_matches(
        self,
        user: User,
        request_metadata: RequestMetadata,
        *,
        min_score: int,
        limit: int,
    ) -> BatchPrepareResult:
        """Prepare applications for the user's best eligible matches in one go.

        Drafts only, exactly like preparing them one by one: nothing is sent.
        Jobs that already have an application are skipped.
        """
        matches = await self._matching.best_eligible(
            user.id, min_score=min_score, limit=limit + 100
        )
        prepared: list[Application] = []
        already = failed = 0
        for match in matches:
            if len(prepared) >= limit:
                break
            if await self._applications.find_for_job(user.id, match.job_id):
                already += 1
                continue
            try:
                result = await self.prepare(user, match.job_id, request_metadata)
            except AppError:
                failed += 1  # Closed or prepared by another request just now.
                continue
            prepared.append(result.application)
        return BatchPrepareResult(prepared=prepared, already_prepared=already, failed=failed)

    async def list_applications(
        self,
        user_id: str,
        *,
        statuses: list[ApplicationStatus] | None,
        job_id: str | None,
        skip: int,
        limit: int,
    ) -> tuple[list[Application], int]:
        return await self._applications.search(
            user_id, statuses=statuses, job_id=job_id, skip=skip, limit=limit
        )

    async def get(self, user_id: str, application_id: str) -> Application:
        application = await self._applications.find(user_id, application_id)
        if application is None:
            raise NotFoundError("Application not found.")
        return application

    async def timeline(self, user_id: str, application_id: str) -> list[ApplicationEvent]:
        await self.get(user_id, application_id)
        return await self._events.list_for_application(user_id, application_id)

    async def update(
        self,
        user_id: str,
        application_id: str,
        *,
        cover_letter: str | None,
        notes: str | None,
        resume_id: str | None,
        clear_resume: bool,
    ) -> Application:
        """Edit the packet (and notes). Editing an approved packet needs re-approval."""
        application = await self.get(user_id, application_id)
        fields: dict[str, Any] = {}
        if notes is not None:
            fields["notes"] = notes
        packet_changed = False
        if cover_letter is not None and cover_letter != application.cover_letter:
            fields["cover_letter"] = cover_letter
            packet_changed = True
        if clear_resume and application.resume_id is not None:
            fields.update(resume_id=None, resume_filename=None)
            packet_changed = True
        elif resume_id is not None and resume_id != application.resume_id:
            resume = await self._resumes.find(user_id, resume_id)
            if resume is None:
                raise ValidationFailedError(
                    "Choose one of your resumes.",
                    details=[{"field": "resume_id", "message": "Choose one of your resumes."}],
                )
            fields.update(resume_id=resume.id, resume_filename=resume.filename)
            packet_changed = True
        if packet_changed and application.status not in EDITABLE_STATUSES:
            raise ValidationFailedError("The application has been sent; only notes can change now.")
        if not fields:
            return application
        now = utc_now()
        fields["updated_at"] = now
        reopen = packet_changed and application.status is ApplicationStatus.APPROVED
        if reopen:
            fields.update(
                status=ApplicationStatus.PREPARED.value, status_changed_at=now, approved_at=None
            )
        updated = await self._applications.update_if_status(
            user_id, application_id, expected=application.status, fields=fields
        )
        if updated is None:
            raise ValidationFailedError("The application changed meanwhile. Reload and try again.")
        if reopen:
            await self._events.add(
                user_id, application_id, from_status=ApplicationStatus.APPROVED,
                to_status=ApplicationStatus.PREPARED, note="Edited after approval; approve again.",
                at=now,
            )  # fmt: skip
        return updated

    async def change_status(
        self,
        user: User,
        application_id: str,
        to_status: ApplicationStatus,
        request_metadata: RequestMetadata,
        *,
        note: str | None = None,
    ) -> Application:
        application = await self.get(user.id, application_id)
        if to_status not in ALLOWED_TRANSITIONS[application.status]:
            raise ValidationFailedError(
                f"An application that is {application.status.value.lower()} cannot become "
                f"{to_status.value.lower()}."
            )
        now = utc_now()
        fields: dict[str, Any] = {
            "status": to_status.value,
            "status_changed_at": now,
            "updated_at": now,
        }
        if to_status is ApplicationStatus.APPROVED:
            fields["approved_at"] = now
        if to_status is ApplicationStatus.SUBMITTED:
            fields["submitted_at"] = now
        if to_status in CLOSED_STATUSES:
            fields["closed_at"] = now
        updated = await self._applications.update_if_status(
            user.id, application_id, expected=application.status, fields=fields
        )
        if updated is None:
            raise ValidationFailedError("The application changed meanwhile. Reload and try again.")
        await self._events.add(
            user.id, application_id, from_status=application.status, to_status=to_status,
            note=note, at=now,
        )  # fmt: skip
        if to_status in (ApplicationStatus.SUBMITTED, ApplicationStatus.WITHDRAWN):
            action = (
                AuditAction.APPLICATION_SUBMITTED
                if to_status is ApplicationStatus.SUBMITTED
                else AuditAction.APPLICATION_WITHDRAWN
            )
            await self._audit.record(
                action, request_metadata, actor_id=user.id,
                metadata={"application_id": application_id, "job_id": application.job_id},
            )  # fmt: skip
        return updated
