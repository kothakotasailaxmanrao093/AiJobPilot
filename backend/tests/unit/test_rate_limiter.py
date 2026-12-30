import pytest

from app.core.errors import RateLimitedError
from app.core.rate_limiter import InMemoryRateLimiter


async def test_allows_requests_up_to_the_limit() -> None:
    limiter = InMemoryRateLimiter()

    for _ in range(3):
        await limiter.hit("login:ip:1.2.3.4", limit=3, window_seconds=60)


async def test_rejects_request_over_the_limit_with_retry_after() -> None:
    limiter = InMemoryRateLimiter()
    for _ in range(3):
        await limiter.hit("key", limit=3, window_seconds=60)

    with pytest.raises(RateLimitedError) as error:
        await limiter.hit("key", limit=3, window_seconds=60)

    assert 1 <= error.value.retry_after_seconds <= 60


async def test_keys_are_counted_independently() -> None:
    limiter = InMemoryRateLimiter()
    await limiter.hit("first", limit=1, window_seconds=60)

    await limiter.hit("second", limit=1, window_seconds=60)


async def test_old_hits_leave_the_window(monkeypatch: pytest.MonkeyPatch) -> None:
    limiter = InMemoryRateLimiter()
    current_time = [1000.0]
    monkeypatch.setattr("app.core.rate_limiter.time.monotonic", lambda: current_time[0])
    await limiter.hit("key", limit=1, window_seconds=10)

    current_time[0] += 11

    await limiter.hit("key", limit=1, window_seconds=10)
