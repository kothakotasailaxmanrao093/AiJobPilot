"""Work experience use cases."""

from typing import Any, Final

from app.core.errors import ConflictError, NotFoundError
from app.modules.experiences.models import Experience
from app.modules.experiences.repository import ExperienceRepository

MAX_EXPERIENCES_PER_USER: Final = 50


class ExperienceService:
    def __init__(self, experiences: ExperienceRepository) -> None:
        self._experiences = experiences

    async def list_experiences(self, user_id: str) -> list[Experience]:
        return await self._experiences.list_for_user(user_id)

    async def add_experience(self, user_id: str, fields: dict[str, Any]) -> Experience:
        if await self._experiences.count_for_user(user_id) >= MAX_EXPERIENCES_PER_USER:
            raise ConflictError(f"You can keep at most {MAX_EXPERIENCES_PER_USER} entries.")
        return await self._experiences.create(user_id, fields)

    async def update_experience(
        self, user_id: str, experience_id: str, fields: dict[str, Any]
    ) -> Experience:
        experience = await self._experiences.update(user_id, experience_id, fields)
        if experience is None:
            raise NotFoundError("Experience entry not found.")
        return experience

    async def delete_experience(self, user_id: str, experience_id: str) -> None:
        if not await self._experiences.delete(user_id, experience_id):
            raise NotFoundError("Experience entry not found.")
