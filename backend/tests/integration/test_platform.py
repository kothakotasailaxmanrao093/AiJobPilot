"""Cross-cutting HTTP behaviour: health, headers, error envelope, limits, CORS."""

from tests.conftest import ApiTestContext


async def test_liveness_and_readiness(context: ApiTestContext) -> None:
    live = await context.client.get("/api/v1/health/live")
    ready = await context.client.get("/api/v1/health/ready")

    assert live.json() == {"status": "ok"}
    assert ready.status_code == 200
    assert ready.json()["checks"]["database"] == "ok"


async def test_every_response_carries_a_correlation_id_and_security_headers(
    context: ApiTestContext,
) -> None:
    response = await context.client.get("/api/v1/health/live")

    assert len(response.headers["x-request-id"]) >= 8
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert "default-src 'none'" in response.headers["content-security-policy"]


async def test_safe_incoming_correlation_id_is_kept_and_unsafe_one_replaced(
    context: ApiTestContext,
) -> None:
    kept = await context.client.get("/api/v1/health/live", headers={"X-Request-ID": "abc12345-xyz"})
    replaced = await context.client.get(
        "/api/v1/health/live", headers={"X-Request-ID": "<script>alert(1)</script>"}
    )

    assert kept.headers["x-request-id"] == "abc12345-xyz"
    assert "<" not in replaced.headers["x-request-id"]


async def test_errors_use_the_standard_envelope_with_correlation_id(
    context: ApiTestContext,
) -> None:
    response = await context.client.get("/api/v1/does-not-exist")

    assert response.status_code == 404
    error = response.json()["error"]
    assert error["code"] == "not_found"
    assert error["correlation_id"] == response.headers["x-request-id"]


async def test_validation_errors_never_echo_submitted_values(context: ApiTestContext) -> None:
    response = await context.client.post(
        "/api/v1/auth/login", json={"email": "not-an-email", "password": "my-secret-password"}
    )

    assert response.status_code == 422
    assert "my-secret-password" not in response.text


async def test_oversized_body_is_rejected(context: ApiTestContext) -> None:
    oversized = "x" * (context.settings.max_request_body_bytes + 1)

    response = await context.client.post(
        "/api/v1/auth/login", json={"email": "a@example.com", "password": oversized}
    )

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "payload_too_large"


async def test_cors_allows_configured_origin_only(context: ApiTestContext) -> None:
    preflight = {"Access-Control-Request-Method": "POST"}
    allowed = await context.client.options(
        "/api/v1/auth/login", headers={"Origin": "http://localhost:5173", **preflight}
    )
    blocked = await context.client.options(
        "/api/v1/auth/login", headers={"Origin": "https://evil.example.com", **preflight}
    )

    assert allowed.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "access-control-allow-origin" not in blocked.headers
