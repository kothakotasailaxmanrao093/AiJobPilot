"""Application entry point.

Run locally:      uvicorn app.main:app --reload
Run in production: see render.yaml (uvicorn with proxy headers enabled).
"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_v1_router
from app.core.config import Settings, get_settings
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging
from app.core.middleware import BodySizeLimitMiddleware, RequestContextMiddleware
from app.core.rate_limiter import InMemoryRateLimiter
from app.core.security.tokens import AccessTokenService
from app.db.indexes import create_indexes
from app.db.mongo import create_mongo_client
from app.integrations.email.sender import create_email_sender
from app.integrations.job_boards.base import create_http_client
from app.modules.resumes.router import MULTIPART_OVERHEAD_BYTES, RESUME_UPLOAD_PATH

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the FastAPI application. Tests call this with their own settings."""
    settings = settings or get_settings()
    configure_logging(settings.log_level, settings.log_format)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        mongo_client = create_mongo_client(settings)
        database = mongo_client[settings.mongodb_db_name]
        app.state.settings = settings
        app.state.database = database
        app.state.rate_limiter = InMemoryRateLimiter()
        app.state.email_sender = create_email_sender(settings)
        app.state.access_token_service = AccessTokenService(settings)
        app.state.http_client = create_http_client(settings)
        await create_indexes(database)
        logger.info("api started", extra={"environment": settings.app_env.value})
        try:
            yield
        finally:
            await app.state.http_client.aclose()
            await mongo_client.close()
            logger.info("api stopped")

    docs_enabled = settings.enable_api_docs
    app = FastAPI(
        title="JobPilot AI API",
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/docs" if docs_enabled else None,
        redoc_url=None,
        openapi_url="/openapi.json" if docs_enabled else None,
    )

    register_error_handlers(app)
    app.include_router(api_v1_router)

    # Starlette runs the middleware added last first: request context wraps everything.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID", "Retry-After"],
        max_age=600,
    )
    app.add_middleware(
        BodySizeLimitMiddleware,
        max_body_bytes=settings.max_request_body_bytes,
        # Resume uploads may be larger; multipart framing adds a little on top of the file.
        path_limits={RESUME_UPLOAD_PATH: settings.resume_max_file_bytes + MULTIPART_OVERHEAD_BYTES},
    )
    app.add_middleware(RequestContextMiddleware, enable_hsts=settings.is_production)
    return app


app = create_app()
