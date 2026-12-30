"""The signed-in user's profile and work history: /api/v1/profile.

Every route acts on the caller's own data; the user id always comes from the
access token, never from the request.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.api.dependencies import (
    CurrentUser,
    get_experience_service,
    get_preferences_service,
    get_profile_service,
    get_resume_service,
)
from app.common.schemas import parse_object_id
from app.modules.experiences.schemas import ExperienceRequest, ExperienceResponse
from app.modules.experiences.service import ExperienceService
from app.modules.preferences.service import PreferencesService
from app.modules.profiles.schemas import (
    OnboardingStatusResponse,
    ProfileResponse,
    UpdateProfileRequest,
)
from app.modules.profiles.service import ProfileService
from app.modules.resumes.service import ResumeService

router = APIRouter(prefix="/profile", tags=["profile"])

Profiles = Annotated[ProfileService, Depends(get_profile_service)]
Experiences = Annotated[ExperienceService, Depends(get_experience_service)]


@router.get("", response_model=ProfileResponse)
async def get_profile(current_user: CurrentUser, profiles: Profiles) -> ProfileResponse:
    return ProfileResponse.from_profile(await profiles.get_profile(current_user.id))


@router.put("", response_model=ProfileResponse)
async def update_profile(
    body: UpdateProfileRequest, current_user: CurrentUser, profiles: Profiles
) -> ProfileResponse:
    profile = await profiles.update_profile(current_user.id, body.model_dump())
    return ProfileResponse.from_profile(profile)


@router.get("/onboarding-status", response_model=OnboardingStatusResponse)
async def get_onboarding_status(
    current_user: CurrentUser,
    profiles: Profiles,
    experiences: Experiences,
    resumes: ResumeService = Depends(get_resume_service),
    preferences: PreferencesService = Depends(get_preferences_service),
) -> OnboardingStatusResponse:
    profile = await profiles.get_profile(current_user.id)
    return OnboardingStatusResponse(
        has_profile_basics=bool(profile.headline and profile.location and profile.skills),
        experience_count=len(await experiences.list_experiences(current_user.id)),
        resume_count=len(await resumes.list_resumes(current_user.id)),
        has_preferences=await preferences.has_saved_preferences(current_user.id),
    )


@router.get("/experiences", response_model=list[ExperienceResponse])
async def list_experiences(
    current_user: CurrentUser, experiences: Experiences
) -> list[ExperienceResponse]:
    items = await experiences.list_experiences(current_user.id)
    return [ExperienceResponse.from_experience(item) for item in items]


@router.post("/experiences", response_model=ExperienceResponse, status_code=status.HTTP_201_CREATED)
async def add_experience(
    body: ExperienceRequest, current_user: CurrentUser, experiences: Experiences
) -> ExperienceResponse:
    experience = await experiences.add_experience(current_user.id, body.model_dump())
    return ExperienceResponse.from_experience(experience)


@router.put("/experiences/{experience_id}", response_model=ExperienceResponse)
async def update_experience(
    experience_id: str,
    body: ExperienceRequest,
    current_user: CurrentUser,
    experiences: Experiences,
) -> ExperienceResponse:
    parse_object_id(experience_id)
    experience = await experiences.update_experience(
        current_user.id, experience_id, body.model_dump()
    )
    return ExperienceResponse.from_experience(experience)


@router.delete("/experiences/{experience_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_experience(
    experience_id: str, current_user: CurrentUser, experiences: Experiences
) -> None:
    parse_object_id(experience_id)
    await experiences.delete_experience(current_user.id, experience_id)
