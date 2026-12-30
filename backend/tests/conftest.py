"""Shared test fixtures.

Integration tests need a real MongoDB, given by MONGODB_TEST_URI, e.g.
    MONGODB_TEST_URI=mongodb://localhost:27017 pytest
Each test gets its own throwaway database, dropped afterwards.
"""

import os
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import timedelta

import httpx
import pytest
from fastapi import FastAPI

from app.core.clock import utc_now
from app.core.config import AppEnvironment, Settings
from app.core.security.tokens import generate_opaque_token, hash_opaque_token
from app.db.mongo import Database
from app.integrations.email.sender import OutgoingEmail
from app.main import create_app
from app.modules.invitations.repository import InvitationRepository

MONGODB_TEST_URI = os.environ.get("MONGODB_TEST_URI")
DEFAULT_TEST_PASSWORD = "correct-horse-battery"


class RecordingEmailSender:
    """Captures emails instead of sending them."""

    def __init__(self) -> None:
        self.sent: list[OutgoingEmail] = []

    async def send(self, email: OutgoingEmail) -> None:
        self.sent.append(email)


@dataclass
class ApiTestContext:
    app: FastAPI
    client: httpx.AsyncClient
    database: Database
    emails: RecordingEmailSender
    settings: Settings


def build_test_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "app_env": AppEnvironment.TEST,
        "mongodb_uri": MONGODB_TEST_URI or "mongodb://localhost:27017",
        "mongodb_db_name": f"jobpilot_test_{uuid.uuid4().hex[:12]}",
        "mongodb_server_selection_timeout_ms": 3000,
        "jwt_secret_key": "test-secret-key-that-is-long-enough-for-hs256-signing",
        "log_level": "WARNING",
        "cors_allowed_origins": "http://localhost:5173",
        "max_request_body_bytes": 10_000,
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)  # type: ignore[call-arg]


@pytest.fixture
async def context() -> AsyncIterator[ApiTestContext]:
    if not MONGODB_TEST_URI:
        pytest.skip("MONGODB_TEST_URI is not set; integration tests need a MongoDB server")

    settings = build_test_settings()
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        emails = RecordingEmailSender()
        app.state.email_sender = emails
        database: Database = app.state.database
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            yield ApiTestContext(
                app=app, client=client, database=database, emails=emails, settings=settings
            )
        await database.client.drop_database(settings.mongodb_db_name)


def bearer(access_token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {access_token}"}


async def create_invitation_token(database: Database, email: str) -> str:
    """Seed a pending invitation directly (as an admin would) and return its raw token."""
    token = generate_opaque_token()
    await InvitationRepository(database).create(
        email=email.lower(),
        invited_by="test-admin",
        token_hash=hash_opaque_token(token),
        expires_at=utc_now() + timedelta(days=7),
    )
    return token


async def register_user(
    context: ApiTestContext,
    email: str | None = None,
    password: str = DEFAULT_TEST_PASSWORD,
    full_name: str = "Test User",
) -> dict[str, object]:
    """Invite `email`, then register through the public API; returns the AuthResponse body."""
    token = await create_invitation_token(
        context.database, email or f"user-{uuid.uuid4().hex[:8]}@example.com"
    )
    response = await context.client.post(
        "/api/v1/auth/register",
        json={"invitation_token": token, "password": password, "full_name": full_name},
    )
    assert response.status_code == 201, response.text
    body: dict[str, object] = response.json()
    return body


async def login(client: httpx.AsyncClient, email: str, password: str) -> httpx.Response:
    return await client.post("/api/v1/auth/login", json={"email": email, "password": password})
