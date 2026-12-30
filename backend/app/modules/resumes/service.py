"""Resume use cases: upload, list, download, delete, choose default, and
accept suggestions into the profile."""

import asyncio
import logging
from typing import Final

from app.core.config import Settings
from app.core.errors import ConflictError, NotFoundError, ValidationFailedError
from app.integrations.storage.resume_file_storage import ResumeFileStorage
from app.modules.audit.models import AuditAction, RequestMetadata
from app.modules.audit.service import AuditService
from app.modules.profiles.models import Profile
from app.modules.profiles.service import ProfileService
from app.modules.resumes.file_validation import ResumeFileKind, validate_resume_file
from app.modules.resumes.models import Resume, ResumeStatus
from app.modules.resumes.repository import ResumeRepository
from app.modules.resumes.suggestions import ResumeSuggestions, suggest_profile_fields
from app.modules.resumes.text_extraction import ExtractedText, extract_text

logger = logging.getLogger(__name__)

PARSE_TIMEOUT_SECONDS: Final = 20


class ResumeService:
    def __init__(
        self,
        settings: Settings,
        resumes: ResumeRepository,
        file_storage: ResumeFileStorage,
        profiles: ProfileService,
        audit: AuditService,
    ) -> None:
        self._settings = settings
        self._resumes = resumes
        self._file_storage = file_storage
        self._profiles = profiles
        self._audit = audit

    async def list_resumes(self, user_id: str) -> list[Resume]:
        return await self._resumes.list_for_user(user_id)

    async def get_resume(self, user_id: str, resume_id: str) -> Resume:
        resume = await self._resumes.find(user_id, resume_id)
        if resume is None:
            raise NotFoundError("Resume not found.")
        return resume

    async def upload_resume(
        self,
        user_id: str,
        raw_filename: str | None,
        content: bytes,
        request_metadata: RequestMetadata,
    ) -> Resume:
        existing_count = await self._resumes.count_for_user(user_id)
        if existing_count >= self._settings.resume_max_per_user:
            raise ConflictError(
                f"You can keep at most {self._settings.resume_max_per_user} resumes. "
                "Delete one to upload another."
            )
        validated = validate_resume_file(
            raw_filename, content, max_bytes=self._settings.resume_max_file_bytes
        )
        extracted = await self._extract_text_with_timeout(validated.kind, content)
        suggestions = (
            suggest_profile_fields(extracted.text)
            if extracted.error is None
            else ResumeSuggestions()
        )

        stored = await self._file_storage.save(
            owner_user_id=user_id,
            filename=validated.filename,
            content_type=validated.content_type,
            content=content,
        )
        try:
            resume = await self._resumes.create(
                user_id,
                {
                    "file_id": stored.file_id,
                    "filename": validated.filename,
                    "content_type": validated.content_type,
                    "kind": validated.kind.value,
                    "size_bytes": stored.size_bytes,
                    "status": (
                        ResumeStatus.PARSED
                        if extracted.error is None
                        else ResumeStatus.PARSE_FAILED
                    ).value,
                    "parse_error": extracted.error,
                    "page_count": extracted.page_count,
                    "text": extracted.text,
                    "suggestions": suggestions.model_dump(),
                    "is_default": existing_count == 0,
                },
            )
        except Exception:
            # Do not leave an orphaned file behind if the record could not be saved.
            await self._file_storage.delete(owner_user_id=user_id, file_id=stored.file_id)
            raise

        await self._audit.record(
            AuditAction.RESUME_UPLOADED,
            request_metadata,
            actor_id=user_id,
            metadata={"resume_id": resume.id, "size_bytes": resume.size_bytes, "kind": resume.kind},
        )
        return resume

    async def read_file(self, user_id: str, resume_id: str) -> tuple[Resume, bytes]:
        resume = await self.get_resume(user_id, resume_id)
        content = await self._file_storage.read(owner_user_id=user_id, file_id=resume.file_id)
        if content is None:
            logger.error("resume record has no stored file", extra={"resume_id": resume.id})
            raise NotFoundError("The file for this resume is missing.")
        return resume, content

    async def delete_resume(
        self, user_id: str, resume_id: str, request_metadata: RequestMetadata
    ) -> None:
        resume = await self._resumes.delete(user_id, resume_id)
        if resume is None:
            raise NotFoundError("Resume not found.")
        await self._file_storage.delete(owner_user_id=user_id, file_id=resume.file_id)
        if resume.is_default:
            newest_id = await self._resumes.find_newest_id(user_id)
            if newest_id:
                await self._resumes.set_default(user_id, newest_id)
        await self._audit.record(
            AuditAction.RESUME_DELETED,
            request_metadata,
            actor_id=user_id,
            metadata={"resume_id": resume.id},
        )

    async def make_default(self, user_id: str, resume_id: str) -> Resume:
        if not await self._resumes.set_default(user_id, resume_id):
            raise NotFoundError("Resume not found.")
        return await self.get_resume(user_id, resume_id)

    async def accept_suggestions(
        self, user_id: str, resume_id: str, field_names: list[str]
    ) -> Profile:
        resume = await self.get_resume(user_id, resume_id)
        found = resume.suggestions.non_empty()
        accepted = {name: found[name] for name in dict.fromkeys(field_names) if name in found}
        if not accepted:
            raise ValidationFailedError("This resume has no suggestions for those fields.")
        return await self._profiles.accept_resume_suggestions(user_id, resume.id, accepted)

    async def _extract_text_with_timeout(
        self, kind: ResumeFileKind, content: bytes
    ) -> ExtractedText:
        try:
            return await asyncio.wait_for(
                asyncio.to_thread(extract_text, kind, content),
                timeout=PARSE_TIMEOUT_SECONDS,
            )
        except TimeoutError:
            return ExtractedText(text="", page_count=None, error="The file took too long to read.")
