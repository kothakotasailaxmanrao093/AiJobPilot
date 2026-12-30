"""The super-admin bootstrap command."""

import pytest

from app.cli.create_super_admin import SuperAdminCreationError, create_super_admin
from app.db import collections
from tests.conftest import DEFAULT_TEST_PASSWORD, ApiTestContext


async def test_creates_super_admin_and_audits_it(context: ApiTestContext) -> None:
    user = await create_super_admin(
        context.database,
        email="Root@Example.com",
        full_name=" Root ",
        password=DEFAULT_TEST_PASSWORD,
    )

    assert user.email == "root@example.com"
    assert user.role == "SUPER_ADMIN"
    assert user.full_name == "Root"
    audit = await context.database[collections.AUDIT_LOGS].find_one(
        {"action": "SUPER_ADMIN_CREATED"}
    )
    assert audit is not None and audit["target_id"] == user.id


async def test_refuses_duplicate_email(context: ApiTestContext) -> None:
    await create_super_admin(
        context.database, email="root@example.com", full_name="Root", password=DEFAULT_TEST_PASSWORD
    )

    with pytest.raises(SuperAdminCreationError, match="already exists"):
        await create_super_admin(
            context.database,
            email="root@example.com",
            full_name="Root",
            password=DEFAULT_TEST_PASSWORD,
        )


async def test_refuses_weak_password(context: ApiTestContext) -> None:
    with pytest.raises(SuperAdminCreationError, match="at least"):
        await create_super_admin(
            context.database, email="root@example.com", full_name="Root", password="short"
        )


async def test_refuses_invalid_email(context: ApiTestContext) -> None:
    with pytest.raises(SuperAdminCreationError, match="Invalid email"):
        await create_super_admin(
            context.database, email="not-an-email", full_name="Root", password=DEFAULT_TEST_PASSWORD
        )
