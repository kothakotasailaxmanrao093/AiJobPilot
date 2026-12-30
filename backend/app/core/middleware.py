"""ASGI middleware applied to every request.

Written as plain ASGI (not BaseHTTPMiddleware) so they work with streaming
bodies and keep context variables visible to the endpoint.
"""

import logging
import re
import time
import uuid

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.errors import PayloadTooLargeError, build_error_response
from app.core.logging import correlation_id_var

logger = logging.getLogger("jobpilot.request")

CORRELATION_ID_HEADER = "X-Request-ID"
# Accept a caller's id only if it is short and harmless; otherwise mint our own.
_SAFE_CORRELATION_ID = re.compile(r"^[A-Za-z0-9._-]{8,64}$")

_SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    # The API only serves JSON; the interactive docs page sets its own CSP needs.
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
}
_DOCS_PATHS = ("/docs", "/redoc", "/openapi.json")


class RequestContextMiddleware:
    """Assigns a correlation id, adds security headers and logs each request."""

    def __init__(self, app: ASGIApp, *, enable_hsts: bool) -> None:
        self.app = app
        self.enable_hsts = enable_hsts

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        incoming_id = _header_value(scope, b"x-request-id")
        correlation_id = (
            incoming_id
            if incoming_id and _SAFE_CORRELATION_ID.match(incoming_id)
            else uuid.uuid4().hex
        )
        token = correlation_id_var.set(correlation_id)
        started = time.perf_counter()
        status_code = 500
        path: str = scope["path"]

        async def send_with_headers(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                headers = MutableHeaders(scope=message)
                headers[CORRELATION_ID_HEADER] = correlation_id
                for name, value in _SECURITY_HEADERS.items():
                    if name == "Content-Security-Policy" and path.startswith(_DOCS_PATHS):
                        continue
                    headers.setdefault(name, value)
                if self.enable_hsts:
                    headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
            await send(message)

        try:
            await self.app(scope, receive, send_with_headers)
        finally:
            logger.info(
                "request completed",
                extra={
                    "method": scope["method"],
                    "path": path,  # path only: query strings may carry tokens.
                    "status_code": status_code,
                    "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                },
            )
            correlation_id_var.reset(token)


class BodySizeLimitMiddleware:
    """Rejects request bodies above the limit, declared or streamed.

    `path_limits` raises the limit for specific paths (exact match), such as
    file uploads; every other path gets `max_body_bytes`.
    """

    def __init__(
        self, app: ASGIApp, *, max_body_bytes: int, path_limits: dict[str, int] | None = None
    ) -> None:
        self.app = app
        self.max_body_bytes = max_body_bytes
        self.path_limits = path_limits or {}

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        max_body_bytes = self.path_limits.get(scope["path"].rstrip("/"), self.max_body_bytes)
        declared_length = _header_value(scope, b"content-length")
        if declared_length and declared_length.isdigit() and int(declared_length) > max_body_bytes:
            await _send_payload_too_large(scope, receive, send)
            return

        received_bytes = 0

        async def limited_receive() -> Message:
            nonlocal received_bytes
            message = await receive()
            if message["type"] == "http.request":
                received_bytes += len(message.get("body", b""))
                if received_bytes > max_body_bytes:
                    raise PayloadTooLargeError()
            return message

        await self.app(scope, limited_receive, send)


async def _send_payload_too_large(scope: Scope, receive: Receive, send: Send) -> None:
    response = build_error_response(
        PayloadTooLargeError.status_code, PayloadTooLargeError.code, PayloadTooLargeError.message
    )
    await response(scope, receive, send)


def _header_value(scope: Scope, name: bytes) -> str | None:
    for header_name, header_value in scope["headers"]:
        if header_name == name:
            return str(header_value.decode("latin-1"))
    return None
