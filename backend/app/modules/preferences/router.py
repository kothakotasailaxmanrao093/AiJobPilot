"""The signed-in user's job preferences: /api/v1/preferences."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.dependencies import CurrentUser, get_preferences_service
from app.modules.preferences.schemas import PreferencesResponse, UpdatePreferencesRequest
from app.modules.preferences.service import PreferencesService

router = APIRouter(prefix="/preferences", tags=["preferences"])

Preferences = Annotated[PreferencesService, Depends(get_preferences_service)]


@router.get("", response_model=PreferencesResponse)
async def get_preferences(
    current_user: CurrentUser, preferences: Preferences
) -> PreferencesResponse:
    """Saved preferences, or the defaults if none have been saved yet."""
    return PreferencesResponse.from_preferences(await preferences.get_preferences(current_user.id))


@router.put("", response_model=PreferencesResponse)
async def update_preferences(
    body: UpdatePreferencesRequest, current_user: CurrentUser, preferences: Preferences
) -> PreferencesResponse:
    saved = await preferences.update_preferences(current_user.id, body.model_dump(mode="json"))
    return PreferencesResponse.from_preferences(saved)
