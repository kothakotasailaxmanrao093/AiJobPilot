"""A user's own data: download all of it, or delete the account and all of it.

Both work across every module's collections, so they live here rather than in
each module. When a new collection holds user data, add it to USER_COLLECTIONS
(and the export test will remind you: it checks every collection is covered).
"""

import hashlib
import io
import json
import re
import zipfile
from datetime import datetime
from typing import Any

from bson import ObjectId

from app.core.clock import utc_now
from app.core.errors import ConflictError, ValidationFailedError
from app.core.security.passwords import verify_password
from app.db import collections
from app.db.mongo import Database
from app.integrations.storage.resume_file_storage import GridFsResumeFileStorage
from app.modules.audit.models import AuditAction, RequestMetadata
from app.modules.audit.service import AuditService
from app.modules.users.models import User, UserRole
from app.modules.users.repository import UserRepository

# Collections whose documents belong to one user through a `user_id` field,
# with the name each gets in the export (None: deleted but not exported,
# because it holds only secrets or derived bookkeeping).
USER_COLLECTIONS: dict[str, str | None] = {
    collections.PROFILES: "profile",
    collections.EXPERIENCES: "experiences",
    collections.APPLICATION_PREFERENCES: "preferences",
    collections.RESUMES: "resumes",
    collections.APPLICATIONS: "applications",
    collections.APPLICATION_EVENTS: "application_events",
    collections.NOTIFICATIONS: "notifications",
    collections.AUTOMATION_SETTINGS: "automation_settings",
    collections.JOB_MATCHES: "job_matches",
    collections.AUTOMATION_RUNS: None,
    collections.MATCH_RUNS: None,
    collections.REFRESH_SESSIONS: None,
    collections.PASSWORD_RESET_TOKENS: None,
}

_UNSAFE_FILENAME = re.compile(r"[^A-Za-z0-9._ -]+")
# Fields never exported: secrets, even hashed.
_SECRET_FIELDS = {"password_hash", "token_hash"}


def pseudonym(user_id: str) -> str:
    """Stable stand-in for a deleted user's id in the audit log. Not reversible."""
    return "deleted-" + hashlib.sha256(user_id.encode()).hexdigest()[:16]


def _plain(value: Any) -> Any:
    """Make a MongoDB document JSON-safe."""
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: _plain(item) for key, item in value.items() if key not in _SECRET_FIELDS}
    if isinstance(value, list):
        return [_plain(item) for item in value]
    return value


class AccountDataService:
    def __init__(
        self,
        database: Database,
        users: UserRepository,
        files: GridFsResumeFileStorage,
        audit: AuditService,
    ) -> None:
        self._database = database
        self._users = users
        self._files = files
        self._audit = audit

    async def export_archive(self, user: User, request_metadata: RequestMetadata) -> bytes:
        """A ZIP with everything stored about the user (JSON) and their resume files."""
        data: dict[str, Any] = {
            "exported_at": utc_now().isoformat(),
            "account": {
                "id": user.id,
                "email": user.email,
                "full_name": user.full_name,
                "role": user.role.value,
                "status": user.status.value,
                "timezone": user.timezone,
                "created_at": user.created_at.isoformat(),
                "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
            },
        }
        for collection, export_name in USER_COLLECTIONS.items():
            if export_name is None:
                continue
            cursor = self._database[collection].find({"user_id": user.id})
            data[export_name] = [_plain(document) async for document in cursor]
        # Jobs the user added by link are theirs too (owned via `owner_user_id`).
        jobs_cursor = self._database[collections.JOBS].find({"owner_user_id": user.id})
        data["jobs_you_added"] = [_plain(document) async for document in jobs_cursor]
        audit_cursor = self._database[collections.AUDIT_LOGS].find(
            {"$or": [{"actor_id": user.id}, {"target_id": user.id}]}, {"_id": 0}
        )
        data["audit_log"] = [_plain(document) async for document in audit_cursor]

        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("jobpilot-data.json", json.dumps(data, indent=2, ensure_ascii=False))
            for resume in data["resumes"]:
                content = await self._files.read(owner_user_id=user.id, file_id=resume["file_id"])
                if content is None:
                    continue
                safe_name = _UNSAFE_FILENAME.sub("_", resume["filename"])[:100] or "resume"
                archive.writestr(f"resumes/{resume['_id']}-{safe_name}", content)

        await self._audit.record(
            AuditAction.DATA_EXPORTED, request_metadata, actor_id=user.id, target_user_id=user.id
        )
        return buffer.getvalue()

    async def delete_account(
        self, user: User, *, password: str, request_metadata: RequestMetadata
    ) -> None:
        """Permanently delete the user and everything they own. Cannot be undone.

        The audit log keeps its entries (it is the platform's security record)
        but the user's id is replaced by a one-way pseudonym and the network
        details of their own actions are removed.
        """
        if not verify_password(password, user.password_hash):
            # 422, not 401: a 401 would make the web app refresh the session and retry.
            raise ValidationFailedError(
                "Password is incorrect.",
                details=[{"field": "password", "message": "Password is incorrect."}],
            )
        if user.role is UserRole.SUPER_ADMIN and await self._users.count_active_super_admins() <= 1:
            raise ConflictError(
                "You are the only administrator. Make someone else an administrator first."
            )

        await self._files.delete_all_for_owner(user.id)
        for collection in USER_COLLECTIONS:
            await self._database[collection].delete_many({"user_id": user.id})
        await self._database[collections.JOBS].delete_many({"owner_user_id": user.id})
        await self._database[collections.INVITATIONS].delete_many({"email": user.email})

        replacement = pseudonym(user.id)
        audit_logs = self._database[collections.AUDIT_LOGS]
        await audit_logs.update_many(
            {"actor_id": user.id},
            {"$set": {"actor_id": replacement, "ip_address": None, "user_agent": None}},
        )
        await audit_logs.update_many({"target_id": user.id}, {"$set": {"target_id": replacement}})
        await audit_logs.update_many(
            {"metadata.email": user.email}, {"$set": {"metadata.email": replacement}}
        )
        await self._database[collections.USERS].delete_one({"_id": ObjectId(user.id)})
        # Recorded without request details: the person is gone, only the fact remains.
        await self._audit.record(
            AuditAction.ACCOUNT_DELETED, RequestMetadata(), target_user_id=replacement
        )
