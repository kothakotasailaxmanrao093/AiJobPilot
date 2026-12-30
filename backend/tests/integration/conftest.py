"""Fixtures shared by the integration tests."""

from collections.abc import AsyncIterator

import httpx
import pytest

from tests.conftest import ApiTestContext
from tests.job_board_fakes import FakeJobBoards


@pytest.fixture
async def boards(context: ApiTestContext) -> AsyncIterator[FakeJobBoards]:
    """Job boards served from memory: tests never reach Greenhouse or Lever."""
    fake = FakeJobBoards()
    real_client = context.app.state.http_client
    context.app.state.http_client = httpx.AsyncClient(transport=fake.transport())
    yield fake
    await context.app.state.http_client.aclose()
    context.app.state.http_client = real_client
