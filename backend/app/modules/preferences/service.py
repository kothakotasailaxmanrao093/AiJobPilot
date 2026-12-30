"""Job preference use cases."""

from typing import Any

from app.modules.preferences.models import ApplicationPreferences
from app.modules.preferences.repository import PreferencesRepository


class PreferencesService:
    def __init__(self, preferences: PreferencesRepository) -> None:
        self._preferences = preferences

    async def get_preferences(self, user_id: str) -> ApplicationPreferences:
        return await self._preferences.find(user_id) or ApplicationPreferences.defaults(user_id)

    async def has_saved_preferences(self, user_id: str) -> bool:
        return await self._preferences.find(user_id) is not None

    async def update_preferences(
        self, user_id: str, values: dict[str, Any]
    ) -> ApplicationPreferences:
        return await self._preferences.save(user_id, values)
