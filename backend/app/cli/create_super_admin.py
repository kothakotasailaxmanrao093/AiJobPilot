"""Bootstrap a SUPER_ADMIN account. The only way to create one.

Usage (from the backend folder, with MONGODB_URI configured):

    python -m app.cli.create_super_admin --email admin@example.com --name "Ada Admin"

The password is prompted for (never pass it as an argument: it would end up
in shell history). For non-interactive use, set SUPER_ADMIN_PASSWORD.
"""

import argparse
import asyncio
import getpass
import os
import sys

from pydantic import TypeAdapter, ValidationError

from app.core.config import get_settings
from app.core.errors import ConflictError
from app.core.security.passwords import find_password_policy_violation, hash_password
from app.db.indexes import create_indexes
from app.db.mongo import Database, create_mongo_client
from app.modules.audit.models import AuditAction, RequestMetadata
from app.modules.audit.repository import AuditLogRepository
from app.modules.audit.service import AuditService
from app.modules.users.models import DEFAULT_TIMEZONE, User, UserRole
from app.modules.users.repository import UserRepository
from app.modules.users.schemas import NormalizedEmail

_PASSWORD_ENV_VAR = "SUPER_ADMIN_PASSWORD"  # noqa: S105 - the variable's name, not a password.


class SuperAdminCreationError(Exception):
    """Raised when the super admin cannot be created; the message is shown to the operator."""


async def create_super_admin(
    database: Database, *, email: str, full_name: str, password: str
) -> User:
    """Validate the input and insert the SUPER_ADMIN user."""
    try:
        normalized_email: str = TypeAdapter(NormalizedEmail).validate_python(email)
    except ValidationError as exc:
        raise SuperAdminCreationError(f"Invalid email address: {email}") from exc

    violation = find_password_policy_violation(password, normalized_email)
    if violation:
        raise SuperAdminCreationError(violation)

    await create_indexes(database)
    try:
        user = await UserRepository(database).create(
            email=normalized_email,
            full_name=full_name.strip(),
            password_hash=hash_password(password),
            role=UserRole.SUPER_ADMIN,
            timezone=DEFAULT_TIMEZONE,
        )
    except ConflictError as exc:
        raise SuperAdminCreationError(
            f"An account with email {normalized_email} already exists."
        ) from exc

    await AuditService(AuditLogRepository(database)).record(
        AuditAction.SUPER_ADMIN_CREATED,
        RequestMetadata(user_agent="cli/create_super_admin"),
        target_user_id=user.id,
    )
    return user


def _read_password() -> str:
    from_environment = os.environ.get(_PASSWORD_ENV_VAR)
    if from_environment:
        return from_environment
    password = getpass.getpass("Password: ")
    if password != getpass.getpass("Repeat password: "):
        raise SuperAdminCreationError("Passwords do not match.")
    return password


async def _run(email: str, full_name: str) -> None:
    settings = get_settings()
    client = create_mongo_client(settings)
    try:
        user = await create_super_admin(
            client[settings.mongodb_db_name],
            email=email,
            full_name=full_name,
            password=_read_password(),
        )
    finally:
        await client.close()
    print(f"Created SUPER_ADMIN {user.email} (id {user.id}).")


def main() -> None:
    parser = argparse.ArgumentParser(description="Create a JobPilot AI super admin account.")
    parser.add_argument("--email", required=True)
    parser.add_argument("--name", required=True, help="Full name")
    arguments = parser.parse_args()
    try:
        asyncio.run(_run(arguments.email, arguments.name))
    except SuperAdminCreationError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
