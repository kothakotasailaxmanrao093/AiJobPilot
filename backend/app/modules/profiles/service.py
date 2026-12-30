"""Profile use cases: read, edit, and accept suggestions from a resume."""

from typing import Any

from app.core.clock import utc_now
from app.modules.profiles.models import (
    PROFILE_FIELD_NAMES,
    FieldProvenance,
    FieldSource,
    Profile,
    is_blank,
)
from app.modules.profiles.repository import ProfileRepository


class ProfileService:
    def __init__(self, profiles: ProfileRepository) -> None:
        self._profiles = profiles

    async def get_profile(self, user_id: str) -> Profile:
        return await self._profiles.find(user_id) or Profile.empty(user_id)

    async def update_profile(self, user_id: str, values: dict[str, Any]) -> Profile:
        """Save the user's edits. Only fields whose value changed get new
        provenance (typed by the user); unchanged fields keep theirs, so a value
        accepted from a resume stays marked as such until it is edited."""
        current = await self.get_profile(user_id)
        now = utc_now()
        changed = {
            name: FieldProvenance(source=FieldSource.USER, verified_at=now)
            for name in PROFILE_FIELD_NAMES
            if values.get(name) != getattr(current, name) and not is_blank(values.get(name))
        }
        cleared = [
            name
            for name in PROFILE_FIELD_NAMES
            if is_blank(values.get(name)) and name in current.field_sources
        ]
        await self._profiles.remove_provenance(user_id, cleared)
        return await self._profiles.save_fields(
            user_id, {name: values.get(name) for name in PROFILE_FIELD_NAMES}, changed
        )

    async def accept_resume_suggestions(
        self, user_id: str, resume_id: str, suggestions: dict[str, Any]
    ) -> Profile:
        """Copy values the user accepted from a resume. Accepting is the user's
        confirmation, so these fields are verified now, with the resume as source.
        Skills are merged into the existing list rather than replacing it."""
        current = await self.get_profile(user_id)
        now = utc_now()
        values: dict[str, Any] = {}
        for name, value in suggestions.items():
            if name == "skills":
                existing = {skill.lower() for skill in current.skills}
                values[name] = current.skills + [s for s in value if s.lower() not in existing]
            else:
                values[name] = value
        provenance = {
            name: FieldProvenance(
                source=FieldSource.RESUME_EXTRACTION, resume_id=resume_id, verified_at=now
            )
            for name in values
        }
        return await self._profiles.save_fields(user_id, values, provenance)
