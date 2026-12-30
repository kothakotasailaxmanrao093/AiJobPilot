"""The signed-in user's resumes: /api/v1/resumes.

Files are uploaded as multipart form data (field `file`). Downloads are only
ever served to the owner, as attachments, so a browser never renders them
inline on our origin.
"""

from typing import Annotated, Final
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Response, UploadFile, status

from app.api.dependencies import (
    CurrentUser,
    RequestMetadataDependency,
    get_resume_service,
    get_settings_dependency,
)
from app.common.schemas import parse_object_id
from app.core.config import Settings
from app.modules.profiles.schemas import ProfileResponse
from app.modules.resumes.schemas import (
    ApplySuggestionsRequest,
    ResumeDetailResponse,
    ResumeResponse,
)
from app.modules.resumes.service import ResumeService

RESUME_UPLOAD_PATH: Final = "/api/v1/resumes"
# Room for multipart boundaries and part headers on top of the file itself.
MULTIPART_OVERHEAD_BYTES: Final = 64 * 1024

router = APIRouter(prefix="/resumes", tags=["resumes"])

Resumes = Annotated[ResumeService, Depends(get_resume_service)]


@router.get("", response_model=list[ResumeResponse])
async def list_resumes(current_user: CurrentUser, resumes: Resumes) -> list[ResumeResponse]:
    return [
        ResumeResponse.from_resume(item) for item in await resumes.list_resumes(current_user.id)
    ]


@router.post("", response_model=ResumeDetailResponse, status_code=status.HTTP_201_CREATED)
async def upload_resume(
    current_user: CurrentUser,
    request_metadata: RequestMetadataDependency,
    resumes: Resumes,
    file: Annotated[UploadFile, File(description="A PDF or DOCX resume.")],
    settings: Settings = Depends(get_settings_dependency),
) -> ResumeDetailResponse:
    # Read one byte past the limit so an oversized file is detected without
    # reading all of it into memory.
    content = await file.read(settings.resume_max_file_bytes + 1)
    resume = await resumes.upload_resume(current_user.id, file.filename, content, request_metadata)
    return ResumeDetailResponse.from_resume(resume)


@router.get("/{resume_id}", response_model=ResumeDetailResponse)
async def get_resume(
    resume_id: str, current_user: CurrentUser, resumes: Resumes
) -> ResumeDetailResponse:
    parse_object_id(resume_id)
    return ResumeDetailResponse.from_resume(await resumes.get_resume(current_user.id, resume_id))


@router.get("/{resume_id}/file", response_class=Response)
async def download_resume_file(
    resume_id: str, current_user: CurrentUser, resumes: Resumes
) -> Response:
    parse_object_id(resume_id)
    resume, content = await resumes.read_file(current_user.id, resume_id)
    return Response(
        content=content,
        media_type=resume.content_type,
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(resume.filename)}",
            "Cache-Control": "private, no-store",
        },
    )


@router.post("/{resume_id}/default", response_model=ResumeResponse)
async def make_default_resume(
    resume_id: str, current_user: CurrentUser, resumes: Resumes
) -> ResumeResponse:
    parse_object_id(resume_id)
    return ResumeResponse.from_resume(await resumes.make_default(current_user.id, resume_id))


@router.post("/{resume_id}/suggestions/apply", response_model=ProfileResponse)
async def apply_resume_suggestions(
    resume_id: str, body: ApplySuggestionsRequest, current_user: CurrentUser, resumes: Resumes
) -> ProfileResponse:
    """Copy the accepted suggestions into the profile, marked as from this resume."""
    parse_object_id(resume_id)
    profile = await resumes.accept_suggestions(current_user.id, resume_id, list(body.fields))
    return ProfileResponse.from_profile(profile)


@router.delete("/{resume_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_resume(
    resume_id: str,
    current_user: CurrentUser,
    request_metadata: RequestMetadataDependency,
    resumes: Resumes,
) -> None:
    parse_object_id(resume_id)
    await resumes.delete_resume(current_user.id, resume_id, request_metadata)
